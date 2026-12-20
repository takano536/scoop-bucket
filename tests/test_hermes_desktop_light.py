import base64
import hashlib
import importlib.util
import json
import os
import socket
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/hermes-desktop-light.py"
spec = importlib.util.spec_from_file_location("light", SCRIPT)
assert spec is not None and spec.loader is not None
light = importlib.util.module_from_spec(spec)
spec.loader.exec_module(light)


class FeedFixtures:
    def __init__(self, *, version="26.1009.7.410", tag="v0.21.6+canary.20261009T070410Z", commit="a" * 40):
        self.feed = {
            "desktopVersion": version,
            "desktopFeedUrl": light.CANARY_FEED_URL,
            "desktopFeedEtag": '"feed-etag"',
            "desktopFeedLastModified": "Fri, 09 Oct 2026 08:04:40 GMT",
            "desktopArtifactUrl": f"{light.DESKTOP_PUBLIC_BASE}/releases/win32/canary/HermesBundled-{version}-win.msixbundle",
            "desktopArtifactSize": 123,
            "desktopArtifactEtag": '"artifact-etag"',
            "desktopArtifactLastModified": "Fri, 09 Oct 2026 08:04:40 GMT",
        }
        self.provenance = {
            **self.feed,
            "desktopTag": tag,
            "desktopReleaseTag": tag,
            "desktopSourceTag": tag,
            "desktopClaimTag": "",
            "desktopClaimObject": "",
            "desktopCommit": commit,
            "desktopTagObject": "b" * 40,
            "desktopArtifactSha256": "c" * 64,
            "desktopHandoffUrl": f"{light.DESKTOP_PUBLIC_BASE}/releases/tag/{tag}/handoff-windows-universal.json",
        }


class VersionTests(unittest.TestCase):
    def test_desktop_version_identity_has_no_bucket_revision(self):
        version = "v0.21.6+canary.20261009T070410Z"
        self.assertEqual(
            light.package_version("v0.21.6+canary.20261009T070410Z"),
            version,
        )
        self.assertEqual(
            light.release_tag(light.APP, version),
            f"{light.APP}/{version}",
        )
        self.assertEqual(
            light.artifact_name(light.APP, version),
            f"{light.APP}-{version}-windows-x64.zip",
        )
        self.assertEqual(light.package_version("rc.3-v0.22.0"), "v0.22.0-rc.3")

    def test_writeback_message_matches_the_bucket_update_format(self):
        version = "v0.23.3+canary.20261120T064609Z"
        self.assertEqual(
            light.writeback_message(light.APP_BY_CHANNEL["canary"], version),
            f"hermes-desktop-light-canary: Update to version {version}",
        )
        self.assertEqual(
            light.writeback_message(light.APP_BY_CHANNEL["stable"], "v0.22.0-rc.3"),
            "hermes-desktop-light: Update to version v0.22.0-rc.3",
        )

    def test_normal_scoop_ordering_moves_legacy_to_desktop_release(self):
        legacy = "0.0.0-alpha.dev.1-r1"
        revisioned = "v0.21.6+canary.20261009T070410Z-r1"
        first = "v0.21.6+canary.20261009T070410Z"
        future = "v0.21.6+canary.20261010T070410Z"
        self.assertLess(light.distribution_version_key(legacy), light.distribution_version_key(revisioned))
        self.assertLess(light.distribution_version_key(revisioned), light.distribution_version_key(first))
        self.assertLess(light.distribution_version_key(first), light.distribution_version_key(future))
        self.assertLess(
            light.distribution_version_key("v1.0.4-rc.5"),
            light.distribution_version_key("v1.0.7-rc.1"),
        )
        self.assertLess(
            light.distribution_version_key("rc.5-v1.0.4-r1"),
            light.distribution_version_key("v1.0.7-rc.1"),
        )

    def test_invalid_product_versions_fail_closed(self):
        for value in (
            "v0.21.6",
            "rc.3-v0.22",
            "v0.21.6-rc.0",
            "v0.21.6-rc.01",
            "rc.3-v0.22.0",
            "v0.21.6+canary.20261009T070410Z-r0",
            "rc.3-v0.22.0-r01",
        ):
            with self.assertRaises(ValueError):
                light.light_package_version(value)


class LicenseTests(unittest.TestCase):
    commit = "a" * 40

    def license_sha(self, content, spdx_id="MIT"):
        record = {
            "license": {"spdx_id": spdx_id},
            "content": base64.b64encode(content).decode("ascii"),
        }
        with patch.object(light, "api", return_value=record):
            return light.license_sha(self.commit)

    def test_reviewed_mit_license_is_admitted(self):
        self.assertEqual(
            self.license_sha(light.REVIEWED_MIT_LICENSE),
            hashlib.sha256(light.REVIEWED_MIT_LICENSE).hexdigest(),
        )

    def test_reviewed_notice_appendix_is_admitted_when_github_reports_noassertion(self):
        content = light.REVIEWED_MIT_LICENSE + light.REVIEWED_LICENSE_APPENDICES[0]
        with patch("builtins.print"):
            digest = self.license_sha(content, spdx_id="NOASSERTION")
        self.assertEqual(digest, hashlib.sha256(content).hexdigest())

    def test_unreviewed_appendix_fails_closed(self):
        content = light.REVIEWED_MIT_LICENSE + b"\n---\n\nNo redistribution\n"
        with self.assertRaisesRegex(ValueError, "unreviewed appendix"):
            self.license_sha(content, spdx_id="NOASSERTION")

    def test_changed_mit_grant_fails_closed_even_when_github_reports_mit(self):
        content = light.REVIEWED_MIT_LICENSE.replace(b"without restriction", b"with restrictions")
        with self.assertRaisesRegex(ValueError, "reviewed MIT text"):
            self.license_sha(content)

    def test_missing_license_content_fails_closed(self):
        with patch.object(light, "api", return_value={"license": {"spdx_id": "MIT"}}):
            with self.assertRaisesRegex(ValueError, "no readable LICENSE"):
                light.license_sha(self.commit)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = FeedFixtures()
        self.result = Mock()

    def run_plan(self, *, event="schedule", pointer=None, current=None, supported=True, channel=None):
        with tempfile.TemporaryDirectory() as directory:
            previous = Path.cwd()
            os.chdir(directory)
            resolved = channel or light.CHANNELS["canary"]
            app = light.app_for(resolved)
            try:
                if pointer is not None:
                    Path("metadata").mkdir()
                    Path(light.pointer_path(app)).write_text(json.dumps(pointer), encoding="utf-8")
                if current is not None:
                    Path("bucket").mkdir()
                    Path(f"bucket/{app}.json").write_text(json.dumps({"version": current}), encoding="utf-8")
                env = {"GITHUB_EVENT_NAME": event}
                with patch.dict(os.environ, env, clear=False), \
                     patch.object(light, "_desktop_feed", return_value=self.fixture.feed), \
                     patch.object(light, "_desktop_provenance", return_value=self.fixture.provenance), \
                     patch.object(light, "supports_light", return_value=supported) as supports, \
                     patch.object(light, "license_sha", return_value="e" * 64), \
                     patch.object(light, "conditions_fingerprint", return_value="d" * 64), \
                     patch.object(light, "output", self.result):
                    light.plan(light.CHANNELS["canary"])
                return supports
            finally:
                os.chdir(previous)

    def pointer(self, *, fingerprint="d" * 64, version="v0.21.6+canary.20261009T070410Z"):
        return {
            "desktopTag": self.fixture.provenance["desktopTag"],
            "commit": self.fixture.provenance["desktopCommit"],
            "version": version,
            "conditionsFingerprint": fingerprint,
        }

    def http_responses(self, *, handoff_commit=None):
        version = self.fixture.provenance["desktopVersion"]
        tag = self.fixture.provenance["desktopTag"]
        commit = handoff_commit or self.fixture.provenance["desktopCommit"]
        artifact_name = f"HermesBundled-{version}-win.msixbundle"
        artifact_url = self.fixture.provenance["desktopArtifactUrl"]
        archive_base = f"{light.DESKTOP_PUBLIC_BASE}/releases/tag/{light.quote(tag, safe='')}"
        handoff = {
            "schema": 1,
            "name": "windows-universal",
            "tag": tag,
            "commit": commit,
            "files": [{"path": artifact_name, "sha256": "c" * 64, "size": 123}],
        }
        metadata = {
            "commit": self.fixture.provenance["desktopCommit"],
            "tag": tag,
            "identity": light.CHANNELS["canary"].product_identity,
            "platform": "windows",
            "arch": "x64",
            "version": version,
            "executableVersion": version,
        }
        feed_xml = (
            f'<AppInstaller Version="{version}"><MainBundle Version="{version}" '
            f'Uri="{artifact_url}" /></AppInstaller>'
        ).encode()

        def fake_http(url, method="GET"):
            if url == light.CANARY_FEED_URL:
                return feed_xml, {
                    "etag": '"feed-etag"',
                    "last-modified": "Fri, 09 Oct 2026 08:04:40 GMT",
                }
            if url == artifact_url and method == "HEAD":
                return b"", {
                    "content-length": "123",
                    "etag": '"artifact-etag"',
                    "last-modified": "Fri, 09 Oct 2026 08:04:40 GMT",
                }
            if url == f"{archive_base}/handoff-windows-universal.json":
                return json.dumps(handoff).encode(), {"etag": '"handoff-etag"'}
            if url == f"{archive_base}/{light.quote(artifact_name, safe='')}" and method == "HEAD":
                return b"", {"content-length": "123", "etag": '"artifact-etag"'}
            if url == f"{archive_base}/metadata-windows-x64.json":
                return json.dumps(metadata).encode(), {"etag": '"metadata-etag"'}
            raise AssertionError(f"unexpected HTTP request: {method} {url}")

        return fake_http

    def test_only_main_advanced_is_not_a_new_desktop_release(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = Path.cwd()
            os.chdir(directory)
            try:
                Path("metadata").mkdir()
                Path(light.pointer_path(light.APP_BY_CHANNEL["canary"])).write_text(json.dumps(self.pointer()), encoding="utf-8")
                gh_calls = []
                api_calls = []
                main_head = "f" * 40
                newer_tag = "v0.21.6+canary.20261009T080410Z"

                def fake_gh(*args):
                    gh_calls.append(args)
                    return json.dumps([[
                        {"name": self.fixture.provenance["desktopTag"], "commit": {"sha": self.fixture.provenance["desktopCommit"]}},
                        {"name": newer_tag, "commit": {"sha": main_head}},
                    ]])

                def fake_api(endpoint):
                    api_calls.append(endpoint)
                    if "/git/ref/tags/" in endpoint:
                        return {"object": {"type": "tag", "sha": "b" * 40}}
                    if "/git/tags/" in endpoint:
                        return {"object": {"type": "commit", "sha": self.fixture.provenance["desktopCommit"]}}
                    raise AssertionError(f"unexpected GitHub API request: {endpoint}")

                with patch.dict(
                    os.environ,
                    {"GITHUB_EVENT_NAME": "schedule"},
                    clear=False,
                ), patch.object(light, "_http", side_effect=self.http_responses()), \
                     patch.object(light, "gh", side_effect=fake_gh), \
                     patch.object(light, "api", side_effect=fake_api), \
                     patch.object(light, "conditions_fingerprint", return_value="d" * 64), \
                     patch.object(light, "supports_light") as supports, \
                     patch.object(light, "output", self.result):
                    light.plan(light.CHANNELS["canary"])
                self.result.assert_called_once_with(
            build="false",
            app="hermes-desktop-light-canary",
            channel="desktop-release",
            upstream_channel="canary",
            status="idempotent",
        )
                supports.assert_not_called()
                self.assertTrue(gh_calls)
                self.assertTrue(api_calls)
                calls = " ".join(" ".join(call) for call in gh_calls) + " " + " ".join(api_calls)
                self.assertNotIn("refs/heads/main", calls)
                self.assertNotIn("/heads/", calls)
                self.assertNotIn("/commits/", calls)
            finally:
                os.chdir(previous)

    def test_new_published_desktop_build_plans_exact_source_commit(self):
        supports = self.run_plan(pointer=None)
        values = self.result.call_args.kwargs
        self.assertEqual(values["build"], "true")
        self.assertEqual(values["status"], "new-desktop-release")
        self.assertEqual(values["ref"], self.fixture.provenance["desktopCommit"])
        self.assertEqual(values["upstream_tag"], self.fixture.provenance["desktopTag"])
        self.assertEqual(values["upstream_channel"], "canary")
        self.assertEqual(values["desktop_version"], self.fixture.provenance["desktopVersion"])
        supports.assert_called_once_with(self.fixture.provenance["desktopCommit"])

    def test_unsupported_light_source_skips_without_manifest_change(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = Path.cwd()
            os.chdir(directory)
            try:
                Path("bucket").mkdir()
                target = Path("bucket/hermes-desktop-light-canary.json")
                original = {"version": "0.0.0-alpha.dev.1-r1"}
                target.write_text(json.dumps(original), encoding="utf-8")
                with patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}, clear=False), \
                     patch.object(light, "_desktop_feed", return_value=self.fixture.feed), \
                     patch.object(light, "_desktop_provenance", return_value=self.fixture.provenance), \
                     patch.object(light, "supports_light", return_value=False), \
                     patch.object(light, "output", self.result):
                    light.plan(light.CHANNELS["canary"])
                self.result.assert_called_once()
                self.assertEqual(self.result.call_args.kwargs["status"], "unsupported")
                self.assertEqual(json.loads(target.read_text(encoding="utf-8")), original)
            finally:
                os.chdir(previous)

    def test_same_published_desktop_build_is_idempotent(self):
        supports = self.run_plan(pointer=self.pointer(), current="v0.21.6+canary.20261009T070410Z")
        self.result.assert_called_once_with(
            build="false",
            app="hermes-desktop-light-canary",
            channel="desktop-release",
            upstream_channel="canary",
            status="idempotent",
        )
        supports.assert_not_called()

    def test_api_or_unknown_provenance_is_not_an_unsupported_skip(self):
        def assert_not_unsupported():
            self.assertFalse(
                any(call.kwargs.get("status") == "unsupported" for call in self.result.call_args_list)
            )

        with patch.object(light, "_desktop_feed", side_effect=light.ProvenanceError("feed unavailable")), \
             patch.object(light, "output", self.result):
            self.assertEqual(light.main(["plan", "--channel", "canary"]), 2)
        self.result.assert_not_called()

        self.result.reset_mock()
        api_failure = subprocess.CalledProcessError(1, ["gh", "api"], stderr="HTTP 500")
        with patch.object(light, "_desktop_feed", return_value=self.fixture.feed), \
             patch.object(light, "_repository_tags", return_value=[{"name": self.fixture.provenance["desktopTag"]}]), \
             patch.object(light, "gh", side_effect=api_failure), \
             patch.object(light, "output", self.result):
            self.assertEqual(light.main(["plan", "--channel", "canary"]), 2)
        self.result.assert_not_called()
        assert_not_unsupported()

        self.result.reset_mock()
        with patch.object(light, "_desktop_feed", return_value=self.fixture.feed), \
             patch.object(light, "_repository_tags", return_value=[]), \
             patch.object(light, "output", self.result):
            self.assertEqual(light.main(["plan", "--channel", "canary"]), 2)
        self.result.assert_not_called()
        assert_not_unsupported()

        self.result.reset_mock()
        with patch.object(light, "_desktop_feed", return_value=self.fixture.feed), \
             patch.object(light, "_repository_tags", return_value=[{"name": self.fixture.provenance["desktopTag"]}]), \
             patch.object(
                 light,
                 "api",
                 side_effect=[
                     {"object": {"type": "tag", "sha": "b" * 40}},
                     {"object": {"type": "commit", "sha": self.fixture.provenance["desktopCommit"]}},
                 ],
             ), patch.object(light, "_http", side_effect=self.http_responses(handoff_commit="e" * 40)), \
             patch.object(light, "output", self.result):
            self.assertEqual(light.main(["plan", "--channel", "canary"]), 2)
        self.result.assert_not_called()
        assert_not_unsupported()

        self.result.reset_mock()
        with patch.object(light, "_current_version", return_value=None), \
             patch.object(light, "_desktop_feed", return_value=self.fixture.feed), \
             patch.object(light, "_desktop_provenance", return_value=self.fixture.provenance), \
             patch.object(light, "supports_light", return_value=False), \
             patch.object(light, "output", self.result):
            self.assertEqual(light.main(["plan", "--channel", "canary"]), 0)
        self.assertEqual(self.result.call_args.kwargs["status"], "unsupported")

    def test_revisioned_pointer_migrates_to_current_version(self):
        supports = self.run_plan(
            pointer=self.pointer(version="v0.21.6+canary.20261009T070410Z-r1"),
            current="v0.21.6+canary.20261009T070410Z-r1",
        )
        self.assertEqual(self.result.call_args.kwargs["build"], "true")
        self.assertEqual(
            self.result.call_args.kwargs["version"],
            "v0.21.6+canary.20261009T070410Z",
        )
        supports.assert_called_once_with(self.fixture.provenance["desktopCommit"])

    def test_changed_conditions_on_published_version_do_not_republish(self):
        self.run_plan(pointer=self.pointer(fingerprint="e" * 64), event="schedule")
        self.assertEqual(self.result.call_args.kwargs["build"], "false")
        self.assertEqual(self.result.call_args.kwargs["status"], "already-published")

    def test_changed_conditions_on_published_version_fail_dispatch(self):
        with self.assertRaisesRegex(ValueError, "already published"):
            self.run_plan(pointer=self.pointer(fingerprint="e" * 64), event="workflow_dispatch")


class MappingTests(unittest.TestCase):
    def test_canary_product_version_maps_to_one_annotated_tag(self):
        tags = [{"name": "v0.21.6+canary.20261009T070410Z"}]
        with patch.object(light, "_repository_tags", return_value=tags):
            self.assertEqual(light._tag_for_product_version("26.1009.7.410"), tags[0]["name"])

    def test_canary_claim_tag_maps_to_a_legacy_ordered_version_identity(self):
        tag = "canary.20261123T065600Z-v0.23.3"
        with patch.object(light, "_repository_tags", return_value=[{"name": tag}]):
            self.assertEqual(light._tag_for_product_version("26.1123.6.5600"), tag)
        self.assertEqual(light._version_tag(tag), "v0.23.3+canary.20261123T065600Z")
        self.assertEqual(
            light._version_tag("v0.23.3+canary.20261120T064609Z"),
            "v0.23.3+canary.20261120T064609Z",
        )
        self.assertGreater(
            light.distribution_version_key(light.package_version(light._version_tag(tag))),
            light.distribution_version_key("v0.23.3+canary.20261120T064609Z-r1"),
        )

    def test_ambiguous_or_missing_tag_is_a_provenance_failure(self):
        for tags in ([], [{"name": "v0.21.6+canary.20261009T070410Z"}, {"name": "v0.21.5+canary.20261009T070410Z"}]):
            with self.subTest(tags=tags), patch.object(light, "_repository_tags", return_value=tags):
                with self.assertRaises(light.ProvenanceError):
                    light._tag_for_product_version("26.1009.7.410")


class HandoffSelectionTests(unittest.TestCase):
    """Only the sideload bundle a channel publishes may be selected."""

    NAME = "HermesBundled-2026.6864.2132.0-win.msixbundle"

    def test_a_store_submission_bundle_is_never_selected(self):
        files = [
            {"path": self.NAME, "sha256": "c" * 64, "size": 1},
            {"path": f"Store-{self.NAME}", "sha256": "d" * 64, "size": 2},
        ]
        for channel in light.CHANNELS.values():
            with self.subTest(channel=channel.name):
                self.assertEqual(light._handoff_artifact(files, self.NAME, channel)["sha256"], "c" * 64)

    def test_per_architecture_bundles_and_autoupdate_manifest_are_not_selected(self):
        # This is the shape of the canary receipt since upstream began staging
        # every built bundle under the core version, plus the AutoUpdate
        # recorder's digest-bound manifest.
        universal = "HermesBundled-26.1130.23.2922-win.msixbundle"
        files = [
            {"path": "HermesBundled-0.23.5+canary.20261130T232922Z-win-arm64.msixbundle", "sha256": "e" * 64, "size": 1},
            {"path": "HermesBundled-0.23.5+canary.20261130T232922Z-win-x64.msixbundle", "sha256": "f" * 64, "size": 2},
            {"path": universal, "sha256": "c" * 64, "size": 3},
            {"path": "Store-HermesBundled-2026.8015.1762.0-win.msixbundle", "sha256": "d" * 64, "size": 4},
            {"path": "windows-autoupdate.json", "sha256": "a" * 64, "size": 5},
        ]
        for channel in light.CHANNELS.values():
            with self.subTest(channel=channel.name):
                self.assertEqual(light._handoff_artifact(files, universal, channel)["sha256"], "c" * 64)

    def test_unknown_architecture_bundle_still_fails_closed(self):
        files = [
            {"path": self.NAME, "sha256": "c" * 64, "size": 1},
            {"path": "HermesBundled-0.23.5+canary.20261130T232922Z-win-ia64.msixbundle", "sha256": "e" * 64, "size": 2},
        ]
        with self.assertRaises(light.ProvenanceError):
            light._handoff_artifact(files, self.NAME, light.CHANNELS["stable"])

    def test_duplicate_missing_or_foreign_bundles_fail_closed(self):
        row = {"path": self.NAME, "sha256": "c" * 64, "size": 1}
        channel = light.CHANNELS["stable"]
        for files in (
            [],
            [row, dict(row)],
            [row, {"path": "other.msixbundle", "sha256": "d" * 64, "size": 2}],
        ):
            with self.subTest(files=files), self.assertRaises(light.ProvenanceError):
                light._handoff_artifact(files, self.NAME, channel)


STABLE_VERSION = "2026.6864.2132.0"
STABLE_BUILD_TAG = "rc.3-v0.22.0"
STABLE_RELEASE_TAG = "v0.22.0"


class StableChannelTests(unittest.TestCase):
    """The official stable channel is archived under its immutable build tag."""

    def setUp(self):
        self.channel = light.CHANNELS["stable"]
        self.commit = "9" * 40
        self.name = f"HermesBundled-{STABLE_VERSION}-win.msixbundle"
        self.base = f"{light.DESKTOP_PUBLIC_BASE}/releases/tag/{STABLE_BUILD_TAG}"

    def responses(self, *, identity="NousResearch.HermesBundled", metadata_tag=STABLE_RELEASE_TAG, files=None, tag=STABLE_BUILD_TAG):
        name = f"HermesBundled-{STABLE_VERSION}-win.msixbundle"
        base = f"{light.DESKTOP_PUBLIC_BASE}/releases/tag/{tag}"
        artifact_url = f"{base}/{name}"
        feed = (
            f'<AppInstaller Version="{STABLE_VERSION}"><MainBundle Version="{STABLE_VERSION}" '
            f'Uri="{artifact_url}" /></AppInstaller>'
        ).encode()
        handoff = {
            "schema": 1,
            "name": "windows-universal",
            "tag": tag,
            "commit": self.commit,
            "files": files
            if files is not None
            else [
                {"path": name, "sha256": "c" * 64, "size": 456},
                {"path": f"Store-{name}", "sha256": "d" * 64, "size": 789},
            ],
        }
        metadata = {
            "applicationId": "HermesBundled",
            "arch": "x64",
            "commit": self.commit,
            "executableVersion": STABLE_VERSION,
            "identity": identity,
            "platform": "windows",
            "tag": metadata_tag,
            "version": STABLE_VERSION,
        }

        def fake_http(url, method="GET"):
            if url == self.channel.feed_url:
                return feed, {"etag": '"feed-etag"', "last-modified": "Wed, 14 Oct 2026 04:06:51 GMT"}
            if url == artifact_url and method == "HEAD":
                return b"", {"content-length": "456", "etag": '"artifact-etag"'}
            if url == f"{base}/handoff-windows-universal.json":
                return json.dumps(handoff).encode(), {"etag": '"handoff-etag"'}
            if url == f"{base}/{name}" and method == "HEAD":
                return b"", {"content-length": "456", "etag": '"artifact-etag"'}
            if url == f"{base}/metadata-windows-x64.json":
                return json.dumps(metadata).encode(), {"etag": '"metadata-etag"'}
            raise AssertionError(f"unexpected HTTP request: {method} {url}")

        return fake_http

    def fake_api(self, extra=None):
        def fake(endpoint):
            if endpoint.endswith("/git/ref/tags/" + light.quote(STABLE_BUILD_TAG, safe="")):
                return {"object": {"type": "tag", "sha": "b" * 40}}
            if endpoint.endswith("/git/ref/tags/" + light.quote(STABLE_RELEASE_TAG, safe="")):
                return {"object": {"type": "tag", "sha": "e" * 40}}
            if "/git/tags/" in endpoint:
                return {"object": {"type": "commit", "sha": self.commit}}
            if extra is not None:
                return extra(endpoint)
            raise AssertionError(f"unexpected GitHub API request: {endpoint}")

        return fake

    def test_stable_feed_layout_names_the_immutable_build_tag(self):
        with patch.object(light, "_http", side_effect=self.responses()):
            feed = light._desktop_feed(self.channel)
        self.assertEqual(feed["desktopVersion"], STABLE_VERSION)
        self.assertEqual(feed["desktopBuildTag"], STABLE_BUILD_TAG)
        self.assertEqual(feed["desktopArchiveBase"], self.base)

    def test_stable_provenance_binds_build_tag_release_tag_and_commit(self):
        with patch.object(light, "_http", side_effect=self.responses()), patch.object(
            light, "api", side_effect=self.fake_api()
        ):
            feed = light._desktop_feed(self.channel)
            provenance = light._desktop_provenance(feed, self.channel)
        self.assertEqual(provenance["desktopTag"], STABLE_BUILD_TAG)
        self.assertEqual(provenance["desktopReleaseTag"], STABLE_RELEASE_TAG)
        self.assertEqual(provenance["desktopSourceTag"], STABLE_RELEASE_TAG)
        self.assertEqual(provenance["desktopClaimTag"], STABLE_BUILD_TAG)
        self.assertEqual(provenance["desktopClaimObject"], "b" * 40)
        self.assertEqual(provenance["desktopCommit"], self.commit)
        self.assertEqual(provenance["desktopArtifactSha256"], "c" * 64)
        self.assertEqual(
            light.package_version(provenance["desktopTag"]),
            "v0.22.0-rc.3",
        )

    def test_stable_plan_targets_stable_channel_and_version(self):
        result = Mock()
        with tempfile.TemporaryDirectory() as directory:
            previous = Path.cwd()
            os.chdir(directory)
            try:
                with patch.dict(
                    os.environ,
                    {"GITHUB_EVENT_NAME": "schedule"},
                    clear=False,
                ), patch.object(light, "_http", side_effect=self.responses()), \
                     patch.object(light, "api", side_effect=self.fake_api()), \
                     patch.object(light, "supports_light", return_value=True), \
                     patch.object(light, "license_sha", return_value="e" * 64), \
                     patch.object(light, "output", result):
                    light.plan(self.channel)
            finally:
                os.chdir(previous)
        values = result.call_args.kwargs
        self.assertEqual(values["build"], "true")
        self.assertEqual(values["upstream_channel"], "stable")
        self.assertEqual(values["version"], "v0.22.0-rc.3")
        self.assertEqual(values["release_tag"], "hermes-desktop-light/v0.22.0-rc.3")
        self.assertEqual(values["upstream_tag"], STABLE_BUILD_TAG)
        self.assertEqual(values["upstream_release_tag"], STABLE_RELEASE_TAG)
        self.assertEqual(values["upstream_source_tag"], STABLE_RELEASE_TAG)
        self.assertEqual(values["upstream_claim_tag"], STABLE_BUILD_TAG)
        self.assertEqual(values["upstream_claim_object"], "b" * 40)

    def test_stable_handoff_ignores_the_store_submission_bundle(self):
        # The sideload bundle is the only downloadable artifact; a Store-only
        # receipt must never be mistaken for it.
        store_only = [{"path": f"Store-{self.name}", "sha256": "d" * 64, "size": 789}]
        with patch.object(light, "_http", side_effect=self.responses(files=store_only)), patch.object(
            light, "api", side_effect=self.fake_api()
        ):
            feed = light._desktop_feed(self.channel)
            with self.assertRaises(light.ProvenanceError):
                light._desktop_provenance(feed, self.channel)

    def test_stable_provenance_rejects_wrong_identity_or_release_tag(self):
        for kwargs in (
            {"identity": "NousResearch.HermesBundledCanary"},
            {"metadata_tag": STABLE_BUILD_TAG},
        ):
            with self.subTest(**kwargs), patch.object(
                light, "_http", side_effect=self.responses(**kwargs)
            ), patch.object(light, "api", side_effect=self.fake_api()):
                feed = light._desktop_feed(self.channel)
                with self.assertRaises(light.ProvenanceError):
                    light._desktop_provenance(feed, self.channel)

    def test_stable_archive_without_a_release_claim_tag_is_rejected(self):
        with patch.object(light, "_http", side_effect=self.responses(tag=STABLE_RELEASE_TAG)):
            feed = light._desktop_feed(self.channel)
            with self.assertRaises(light.ProvenanceError):
                light._desktop_provenance(feed, self.channel)

    def test_stable_feed_rejects_a_non_tag_archive_layout(self):
        artifact = (
            f'<AppInstaller Version="{STABLE_VERSION}"><MainBundle Version="{STABLE_VERSION}" '
            f'Uri="{light.DESKTOP_PUBLIC_BASE}/releases/win32/stable/{self.name}" /></AppInstaller>'
        ).encode()
        with patch.object(light, "_http", return_value=(artifact, {})):
            with self.assertRaises(light.ProvenanceError):
                light._desktop_feed(self.channel)

    def test_stable_build_tag_must_be_an_official_tag(self):
        for tag in ("main", "rc.0-v0.22.0", "v0.22", "0.22.0"):
            with self.subTest(tag=tag), self.assertRaises(light.ProvenanceError):
                light._bundle_layout(
                    self.channel,
                    f"{light.DESKTOP_PUBLIC_BASE}/releases/tag/{tag}/{self.name}",
                    STABLE_VERSION,
                )


class TransientFetchRetryTests(unittest.TestCase):
    """runner 側の一時的な名前解決失敗で公開サイクルを落とさない。"""

    class Response:
        def __init__(self, body=b"{}"):
            self.body = body
            self.headers = {"ETag": '"feed-etag"'}

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def read(self):
            return self.body

    def test_transient_resolution_error_is_retried(self):
        failure = URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        responses = [failure, failure, self.Response()]
        with patch.object(light, "urlopen", side_effect=responses) as fetch, \
                patch.object(light.time, "sleep") as sleep:
            body, headers = light._http("https://example.test/canary.appinstaller")
        self.assertEqual((body, headers), (b"{}", {"etag": '"feed-etag"'}))
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], list(light._HTTP_RETRY_DELAYS))

    def test_exhausted_retries_still_fail_closed(self):
        failure = URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        with patch.object(light, "urlopen", side_effect=failure), patch.object(light.time, "sleep"):
            with self.assertRaises(light.ProvenanceError) as raised:
                light._http("https://example.test/canary.appinstaller")
        self.assertIn("Temporary failure in name resolution", str(raised.exception))

    def test_http_error_is_not_retried(self):
        failure = HTTPError("https://example.test/canary.appinstaller", 404, "Not Found", {}, None)
        with patch.object(light, "urlopen", side_effect=failure) as fetch, \
                patch.object(light.time, "sleep") as sleep:
            with self.assertRaises(light.ProvenanceError):
                light._http("https://example.test/canary.appinstaller")
        self.assertEqual(fetch.call_count, 1)
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
