#!/usr/bin/env python3
"""Plan, verify, and publish an unofficial Light build for an official Desktop release."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from typing import NamedTuple
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from distribution import (  # noqa: E402
    SEMVER,
    artifact_name,
    desktop_version_key,
    distribution_version_key,
    light_package_version,
    package_version,
    release_tag,
)

UPSTREAM = "NousResearch/hermes-agent"
APP = "hermes-desktop-light"
# The bucket publishes one package per official Desktop channel.  Both share
# the historical Release/tag namespace (versions encode the channel), while the
# package name, pointer and shortcut label differ so the two can coexist.
APP_BY_CHANNEL = {"stable": APP, "canary": f"{APP}-canary"}
SHORTCUT_LABEL_BY_CHANNEL = {
    "stable": "Hermes Desktop Light (Unofficial)",
    "canary": "Hermes Desktop Light Canary (Unofficial)",
}
DESKTOP_PUBLIC_BASE = "https://hermes-assets.nousresearch.com"
DESKTOP_VERSION_PATTERN = r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
# Upstream renamed its canary claim tag from `vX.Y.Z+canary.<stamp>` to
# `canary.<stamp>-vX.Y.Z`.  Accept both, but keep the retired build-metadata
# shape as the bucket version identity so existing Scoop versions still order
# across the rename.
CANARY_TAG = re.compile(
    r"^canary\.(?P<stamp>20\d{6}T\d{6}Z)-v(?P<core>(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))$"
)
LEGACY_CANARY_TAG = re.compile(
    r"^v(?P<core>(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))\+canary\.(?P<stamp>20\d{6}T\d{6}Z)$"
)
LIGHT_CANARY_FEED_PATH = "releases/win32/light/canary/canary.appinstaller"
LIGHT_PRODUCT_IDENTITY = "NousResearch.HermesLightCanary"
LIGHT_ARCH_MSIX = re.compile(
    r"^HermesLight-(?P<core>(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))_"
    r"(?P<stamp>canary\.20\d{6}T\d{6}Z)-win-x64\.msix$"
)
LIGHT_METADATA_NAME = "light-metadata-windows-x64.json"
LIGHT_MSIX_URL = re.compile(
    r"^https://hermes-assets\.nousresearch\.com/releases/tag/[A-Za-z0-9._%+-]+/"
    r"HermesLight-[A-Za-z0-9._+-]+-win-x64\.msix$"
)
# Stable Desktop bundles are archived under the build tag that produced them.
# They are cut from a release candidate, so the immutable build tag keeps the
# ``rc.N-`` prefix while the package metadata names the published release.
STABLE_BUILD_TAG = re.compile(r"^(?:rc\.[1-9]\d*-)?v\d+\.\d+\.\d+$")
FULL_SHA = re.compile(r"^[a-f0-9]{40}$")
SHA256 = re.compile(r"^[a-f0-9]{64}$")
SMOKE_NATIVE = "two native launches; renderer loaded; localStorage retained"
SMOKE_CANARY = "official MSIX install with pre_install normalization; no native launch"
SMOKE_BY_CHANNEL = {"stable": SMOKE_NATIVE, "canary": SMOKE_CANARY}
# The sideload receipt also carries the per-architecture bundles the universal
# one is built from; this bucket publishes only the universal bundle.
PER_ARCH_BUNDLE = re.compile(r"^HermesBundled-.+-win-(?:x64|arm64)\.msixbundle$")


class Channel(NamedTuple):
    """One official Desktop Windows channel that the Light build can track."""

    name: str
    feed_path: str
    executable: str
    product_identity: str

    @property
    def feed_url(self) -> str:
        return f"{DESKTOP_PUBLIC_BASE}/{self.feed_path}"


CHANNELS = {
    "canary": Channel(
        name="canary",
        feed_path=LIGHT_CANARY_FEED_PATH,
        executable="hermes-light-canary.exe",
        product_identity=LIGHT_PRODUCT_IDENTITY,
    ),
    "stable": Channel(
        name="stable",
        feed_path="releases/win32/stable/stable.appinstaller",
        executable="Hermes Light.exe",
        product_identity="NousResearch.HermesBundled",
    ),
}
DEFAULT_CHANNEL = "stable"
# Canary names kept for callers that still target the pre-stable channel.
CANARY_FEED_URL = CHANNELS["canary"].feed_url


def app_for(channel: Channel) -> str:
    """Return the bucket package that a Desktop channel publishes under."""
    return APP_BY_CHANNEL[channel.name]


POINTER_BY_CHANNEL = {
    # The published canary manifest already resolves its checkver against this
    # path, so the split keeps it for the canary package.
    "canary": Path(f"metadata/{APP}-release.json"),
    "stable": Path(f"metadata/{APP}-stable-release.json"),
}


def pointer_path(app: str) -> Path:
    """Return the tracked pointer file for one package."""
    for name, path in POINTER_BY_CHANNEL.items():
        if APP_BY_CHANNEL[name] == app:
            return path
    raise ValueError(f"{app} is not a Hermes Desktop Light package")


def shortcut_label(channel: Channel) -> str:
    return SHORTCUT_LABEL_BY_CHANNEL[channel.name]


def channel_for(name: str | None) -> Channel:
    """Resolve one official Desktop channel by name, failing closed."""
    resolved = (name or DEFAULT_CHANNEL).strip()
    if resolved not in CHANNELS:
        raise ValueError(f"Unknown official Desktop channel: {resolved!r}")
    return CHANNELS[resolved]


NOTICE_PATHS = {
    "upstreamLicense": "LICENSE",
    "thirdParty": "THIRD-PARTY-NOTICES.txt",
    "unofficial": "UNOFFICIAL-BUILD.txt",
}

# The managed upstream builder contract is deliberately checked at the exact
# source commit selected from the official Desktop feed.  No fallback to main
# is permitted.
CONDITION_REQUIRED_INPUTS = (
    "scripts/hermes-desktop-light.py",
    "scripts/build-hermes-desktop-light.ps1",
    "scripts/smoke-hermes-desktop-light.cjs",
    "scripts/accept-hermes-desktop-light.ps1",
    "scripts/hermes-desktop-light-notices.py",
    "scripts/hermes-desktop-light-bundle-graph.mjs",
    "scripts/hermes-desktop-light-license-overrides.json",
    "scripts/distribution.py",
    ".github/workflows/hermes-desktop-light.yml",
)


class ProvenanceError(RuntimeError):
    """The official Desktop publication cannot be mapped to immutable source."""


def _repository(repository: str) -> str:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("Invalid repository identity")
    return repository


def _commit(value: str) -> str:
    if not FULL_SHA.fullmatch(value or ""):
        raise ValueError("Invalid upstream commit identity")
    return value


def _digest(value: str) -> str:
    if not SHA256.fullmatch(value or ""):
        raise ValueError("Invalid artifact digest")
    return value


def _download_url(repository: str, tag: str, name: str) -> str:
    # Scoop substitutes the raw $matchVersion capture into autoupdate URLs.
    # Keep '+' raw here so the published and regenerated URLs are identical.
    return f"https://github.com/{_repository(repository)}/releases/download/{quote(tag, safe='+')}/{name}"


def _canary_msix_url(version: str) -> str:
    match = LEGACY_CANARY_TAG.fullmatch(version)
    if match is None:
        raise ValueError("Canary package version is malformed")
    stamp, core = match["stamp"], match["core"]
    return (
        f"{DESKTOP_PUBLIC_BASE}/releases/tag/canary.{stamp}-v{core}/"
        f"HermesLight-{core}_canary.{stamp}-win-x64.msix"
    )


def _canary_pre_install_script() -> list[str]:
    # The official Light MSIX is signed for Windows App Installer.  Scoop
    # extracts it without registering the package, so normalize the update
    # owner in both places the desktop reads it.  Do not touch app.asar: its
    # ASAR integrity hash is embedded in the executable.
    return [
        "$stampPath = Join-Path $dir 'resources/install-stamp.json'",
        "$stampText = [IO.File]::ReadAllText($stampPath, [Text.UTF8Encoding]::new($false))",
        "$stamp = $stampText | ConvertFrom-Json",
        "if ($stamp.payload -cne 'light' -or $stamp.updateMechanism -cne 'app-installer') { throw 'Unexpected Hermes Desktop Light install stamp' }",
        "if (Test-Path -LiteralPath (Join-Path $dir 'resources/agent-payload')) { throw 'Hermes Desktop Light unexpectedly contains a local agent' }",
        "$owners = [regex]::Matches($stampText, '\"updateMechanism\"\\s*:\\s*\"app-installer\"')",
        "if ($owners.Count -ne 1) { throw 'Hermes Desktop Light install stamp is not unique' }",
        "$stampText = $stampText.Remove($owners[0].Index, $owners[0].Length).Insert($owners[0].Index, $owners[0].Value.Replace('\"app-installer\"', '\"external\"'))",
        "[IO.File]::WriteAllText($stampPath, $stampText, [Text.UTF8Encoding]::new($false))",
        "$literal = 'updateMechanism:\"app-installer\"'",
        "$replacement = 'updateMechanism:\"external\"' + (' ' * ($literal.Length - 'updateMechanism:\"external\"'.Length))",
        "$distRoot = Join-Path $dir 'resources/app.asar.unpacked/dist'",
        "$files = @(Get-ChildItem -LiteralPath $distRoot -Recurse -File | Where-Object { $_.Extension -in '.mjs', '.js' } | Where-Object { [IO.File]::ReadAllText($_.FullName, [Text.UTF8Encoding]::new($false)).Contains($literal) })",
        "if ($files.Count -ne 1) { throw 'Hermes Desktop Light compiled install stamp is not unique' }",
        "$chunk = $files[0].FullName",
        "$text = [IO.File]::ReadAllText($chunk, [Text.UTF8Encoding]::new($false))",
        "if ([regex]::Matches($text, [regex]::Escape($literal)).Count -ne 1) { throw 'Hermes Desktop Light compiled install stamp is not unique' }",
        "$rewritten = $text.Replace($literal, $replacement)",
        "if ($rewritten.Length -ne $text.Length) { throw 'Hermes Desktop Light compiled install stamp rewrite changed the byte length' }",
        "[IO.File]::WriteAllText($chunk, $rewritten, [Text.UTF8Encoding]::new($false))",
    ]


def manifest(
    version: str,
    repository: str,
    digest: str,
    *,
    channel: Channel = CHANNELS[DEFAULT_CHANNEL],
    executable: str | None = None,
    source_url: str | None = None,
) -> dict:
    """Return the installable manifest for one immutable unofficial package."""
    light_package_version(version)
    digest = _digest(digest)
    executable = executable or channel.executable
    app = app_for(channel)
    pointer = f"https://raw.githubusercontent.com/{_repository(repository)}/main/{pointer_path(app).as_posix()}"
    label = shortcut_label(channel)
    # The Release tag and the Scoop version carry the channel's official build
    # identity without a bucket revision, so checkver only matches the tracked
    # channel.
    version_pattern = (
        rf"v{SEMVER}\+canary\.\d{{8}}T\d{{6}}Z"
        if channel.name == "canary"
        else rf"v{SEMVER}-rc\.[1-9]\d*"
    )
    if channel.name == "canary":
        msix_url = source_url or _canary_msix_url(version)
        if not LIGHT_MSIX_URL.fullmatch(msix_url):
            raise ValueError("Canary MSIX URL is not an official immutable tag archive artifact")
        checkver_regex = (
            rf'"version"\s*:\s*"(?<version>{version_pattern})"'
            r'[\s\S]*?"desktopArtifactUrl"\s*:\s*"(?<url>https://hermes-assets\.nousresearch\.com/'
            r'releases/tag/(?<tag>[A-Za-z0-9._%+-]+)/(?<file>HermesLight-[A-Za-z0-9._+-]+-win-x64\.msix))"'
            r'[\s\S]*?"desktopArtifactSha256"\s*:\s*"(?<sha>[a-f0-9]{64})"'
        )
        return {
            "version": version,
            "description": "Hermes Desktop Light unofficial remote-only package from the official Hermes Desktop canary MSIX",
            "homepage": "https://github.com/NousResearch/hermes-agent",
            "license": "MIT",
            "architecture": {"64bit": {"url": f"{msix_url}#/dl.7z", "hash": digest}},
            "extract_dir": "app",
            "pre_install": _canary_pre_install_script(),
            "shortcuts": [[executable, label]],
            "notes": (
                "Unofficial unsigned x64 Light package from the official Hermes Desktop "
                f"{channel.name} MSIX. No local Python or agent is bundled; connect to an existing Hermes gateway."
            ),
            "checkver": {"url": pointer, "regex": checkver_regex},
            "autoupdate": {
                "architecture": {
                    "64bit": {
                        "url": "https://hermes-assets.nousresearch.com/releases/tag/$matchTag/$matchFile#/dl.7z",
                        "hash": {"url": pointer, "jsonpath": "$.desktopArtifactSha256"},
                    }
                },
                "shortcuts": [[executable, label]],
            },
        }
    name = artifact_name(APP, version)
    tag = release_tag(APP, version)
    return {
        "version": version,
        "description": "Hermes Desktop Light unofficial remote-only build from an official Hermes Desktop stable",
        "homepage": "https://github.com/NousResearch/hermes-agent",
        "license": "MIT",
        "architecture": {"64bit": {"url": _download_url(repository, tag, name), "hash": digest}},
        "shortcuts": [[executable, label]],
        "checkver": {
            "url": pointer,
            "regex": rf'"version"\s*:\s*"(?<version>{version_pattern})"',
        },
        "autoupdate": {
            "architecture": {
                "64bit": {
                    "url": f"https://github.com/{_repository(repository)}/releases/download/{APP}%2F$matchVersion/{APP}-$matchVersion-windows-x64.zip",
                    "hash": {"url": pointer, "jsonpath": "$.sha256"},
                }
            },
            "shortcuts": [[executable, label]],
        },
        "notes": (
            "Unofficial unsigned x64 Light build from the official Hermes Desktop "
            f"{channel.name} source. No local Python or agent is bundled; connect to an existing Hermes gateway."
        ),
    }


def release_pointer(
    *,
    version: str,
    digest: str,
    commit: str,
    desktop_version: str,
    desktop_tag: str,
    desktop_feed_url: str,
    desktop_feed_etag: str,
    desktop_feed_last_modified: str,
    desktop_artifact_url: str,
    desktop_artifact_sha256: str,
    conditions_fingerprint: str,
    license_sha256: str,
    release_tag_value: str,
    artifact: str,
    channel: Channel = CHANNELS[DEFAULT_CHANNEL],
    bucket_commit: str = "",
) -> dict:
    light_package_version(version)
    _digest(digest)
    _commit(commit)
    desktop_version_key(desktop_version)
    _digest(desktop_artifact_sha256)
    _digest(conditions_fingerprint)
    _digest(license_sha256)
    if bucket_commit:
        _commit(bucket_commit)
    return {
        "schema": 2,
        "channel": "desktop-release",
        "distribution": "unofficial-light",
        "upstreamChannel": channel.name,
        "version": version,
        "sha256": digest,
        "commit": commit,
        "shortSha": commit[:7],
        "desktopVersion": desktop_version,
        "desktopTag": desktop_tag,
        "desktopFeedUrl": desktop_feed_url,
        "desktopFeedEtag": desktop_feed_etag,
        "desktopFeedLastModified": desktop_feed_last_modified,
        "desktopArtifactUrl": desktop_artifact_url,
        "desktopArtifactSha256": desktop_artifact_sha256,
        "releaseTag": release_tag_value,
        "artifact": artifact,
        "executable": channel.executable,
        "conditionsFingerprint": conditions_fingerprint,
        "bucketCommit": bucket_commit,
        "licenseSha256": license_sha256,
    }


def provenance_manifest(record: dict, repository: str) -> dict:
    channel = channel_for(record.get("upstreamChannel"))
    return manifest(
        record["version"],
        repository,
        record["sha256"],
        channel=channel,
        executable=record["executable"],
    )


def _release_notes(
    record: dict,
    live: dict,
    upstream_tag: str,
    source_ref: str,
    desktop_version: str,
    channel: Channel = CHANNELS[DEFAULT_CHANNEL],
) -> str:
    app = app_for(channel)
    return (
        f"Unofficial unsigned Hermes Desktop Light {channel.name} package for official Desktop {desktop_version}.\n\n"
        f"- Official Desktop channel: `{channel.name}`\n"
        f"- Official Desktop build: `{upstream_tag}`\n"
        f"- Install: `scoop install takano536/{app}`\n"
        f"- Update: `scoop update {app}`\n"
        "- This is a bucket distribution, not an official Hermes Desktop release.\n"
        "- No local Python or agent is bundled; connect to an existing Hermes gateway.\n"
        f"- SHA256: `{record['sha256']}`"
    )


def gh(*args: str, stdin: str | None = None) -> str:
    return subprocess.check_output(
        ["gh", *args], text=True, encoding="utf-8", stderr=subprocess.PIPE, input=stdin
    )


def api(endpoint: str, *args: str) -> dict | list:
    return json.loads(gh("api", endpoint, *args))


def api_write(endpoint: str, method: str, payload: dict) -> dict | list:
    # Send the exact JSON body. `gh api --field` infers JSON types from text
    # (`false` becomes a boolean), which the Releases API rejects for string
    # enums such as `make_latest`.
    return json.loads(gh("api", endpoint, "--method", method, "--input", "-", stdin=json.dumps(payload)))


def _command_failure(error: subprocess.CalledProcessError) -> str:
    command = [str(part) for part in error.cmd] if isinstance(error.cmd, (list, tuple)) else [str(error.cmd)]
    summary = " ".join(command[:3])
    if "--method" in command[:-1]:
        summary += f" --method {command[command.index('--method') + 1]}"
    detail = " ".join((error.stderr or "").split())[-2000:]
    message = f"{summary} exited with status {error.returncode}" + (f": {detail}" if detail else "")
    # Whitespace is collapsed above; escape `%` for the workflow-command parser.
    return message.replace("%", "%25")


# Runner 側の一時的な DNS 失敗や接続リセットで公開サイクル全体を落とさないよう、
# 取得だけを再試行する。取得内容は呼び出し側が期待値と照合するため公開ゲートは緩まない。
_HTTP_RETRY_DELAYS = (2, 5)


def _http(url: str, method: str = "GET") -> tuple[bytes, dict[str, str]]:
    request = Request(url, method=method, headers={"User-Agent": "takano536-scoop-bucket"})
    attempt = 0
    while True:
        try:
            with urlopen(request, timeout=60) as response:
                headers = {key.lower(): value for key, value in response.headers.items()}
                return (response.read() if method != "HEAD" else b""), headers
        except HTTPError as exc:
            raise ProvenanceError(f"Official Desktop distribution request failed: {url}: {exc}") from exc
        except (URLError, TimeoutError) as exc:
            if attempt >= len(_HTTP_RETRY_DELAYS):
                raise ProvenanceError(f"Official Desktop distribution request failed: {url}: {exc}") from exc
            time.sleep(_HTTP_RETRY_DELAYS[attempt])
            attempt += 1


def _json_url(url: str) -> tuple[dict, dict[str, str]]:
    body, headers = _http(url)
    try:
        value = json.loads(body.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProvenanceError(f"Official Desktop metadata is not valid JSON: {url}") from exc
    if not isinstance(value, dict):
        raise ProvenanceError(f"Official Desktop metadata is not an object: {url}")
    return value, headers


def _is_not_found_error(error: subprocess.CalledProcessError) -> bool:
    stderr = error.stderr or ""
    return "(HTTP 404)" in stderr or re.search(r'"status"\s*:\s*"?404"?', stderr) is not None


def _repository_tags() -> list[dict]:
    try:
        pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{UPSTREAM}/tags?per_page=100"))
    except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        raise ProvenanceError("Could not list upstream tags for Desktop release mapping") from exc
    if not isinstance(pages, list):
        raise ProvenanceError("Upstream tags response is not paginated JSON")
    rows = [row for page in pages for row in page] if all(isinstance(page, list) for page in pages) else pages
    if not all(isinstance(row, dict) for row in rows):
        raise ProvenanceError("Upstream tags response contains invalid rows")
    return rows


def _desktop_feed(channel: Channel = CHANNELS[DEFAULT_CHANNEL]) -> dict:
    body, headers = _http(channel.feed_url)
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise ProvenanceError("Official Desktop AppInstaller feed is not valid XML") from exc
    main = root.find("{*}MainBundle")
    if main is None:
        raise ProvenanceError("Official Desktop feed has no MainBundle")
    version = root.attrib.get("Version")
    if version != main.attrib.get("Version"):
        raise ProvenanceError("Official Desktop feed has mismatched root and bundle versions")
    if not re.fullmatch(DESKTOP_VERSION_PATTERN, version or ""):
        raise ProvenanceError(f"Official Desktop product version is not a four-component version: {version!r}")
    desktop_version_key(version)
    artifact_url = main.attrib.get("Uri", "")
    layout = _bundle_layout(channel, artifact_url, version)
    if channel.name == "canary":
        if main.attrib.get("Name") != channel.product_identity:
            raise ProvenanceError("Official Light canary feed does not name the Light canary product")
        publisher = main.attrib.get("Publisher", "")
        if not publisher:
            raise ProvenanceError("Official Light canary feed has no package publisher")
        layout["desktopPublisher"] = publisher
    _, artifact_headers = _http(artifact_url, method="HEAD")
    return {
        "desktopVersion": version,
        "desktopFeedUrl": channel.feed_url,
        "desktopFeedPath": channel.feed_path,
        "desktopFeedEtag": headers.get("etag", ""),
        "desktopFeedLastModified": headers.get("last-modified", ""),
        "desktopArtifactUrl": artifact_url,
        "desktopArtifactSize": int(artifact_headers.get("content-length", "0") or 0),
        "desktopArtifactEtag": artifact_headers.get("etag", ""),
        "desktopArtifactLastModified": artifact_headers.get("last-modified", ""),
        **layout,
    }


def _bundle_layout(channel: Channel, artifact_url: str, version: str) -> dict:
    """Validate the feed's bundle location for the channel.

    The canary channel serves official Light bundles from a mutable channel
    directory, so the immutable build tag is recovered from the product version
    (see :func:`_tag_for_product_version`).  The stable channel archives its
    full Desktop bundles under the immutable build tag itself, so the feed URI
    already carries the provenance the canary path has to look up.
    """
    name = f"HermesLight-{version}-win.msixbundle" if channel.name == "canary" else f"HermesBundled-{version}-win.msixbundle"
    parsed = urlsplit(artifact_url)
    if f"{parsed.scheme}://{parsed.netloc}" != DESKTOP_PUBLIC_BASE:
        raise ProvenanceError("Official Desktop feed points outside the published asset host")
    if channel.name == "canary":
        if parsed.path != f"/releases/win32/light/canary/{name}":
            raise ProvenanceError("Official Desktop feed points outside the known canary artifact layout")
        return {}
    match = re.fullmatch(r"/releases/tag/(?P<tag>[A-Za-z0-9][A-Za-z0-9._+-]*)/(?P<name>[^/]+)", parsed.path)
    if match is None or match.group("name") != name:
        raise ProvenanceError("Official Desktop feed points outside the known stable tag archive layout")
    tag = match.group("tag")
    if not STABLE_BUILD_TAG.fullmatch(tag):
        raise ProvenanceError(f"Official Desktop stable archive tag is not an official build tag: {tag!r}")
    return {
        "desktopBuildTag": tag,
        "desktopArchiveBase": f"{DESKTOP_PUBLIC_BASE}/releases/tag/{quote(tag, safe='')}",
    }


def _version_tag(tag: str) -> str:
    """Return the bucket version identity of an upstream canary tag.

    Upstream's canonical claim tag is ``canary.<stamp>-vX.Y.Z``; the release
    version it carries is ``X.Y.Z+canary.<stamp>``.  Keep that retired shape
    for the bucket version so Scoop orders new builds after already published
    canary versions.
    """
    match = CANARY_TAG.fullmatch(tag or "")
    if match is None:
        return tag
    return f"v{match.group('core')}+canary.{match.group('stamp')}"


def _tag_for_product_version(version: str) -> str:
    yy, month_day, hour, minute_second = desktop_version_key(version)
    stamp = f"20{yy:02d}{month_day:04d}T{hour:02d}{minute_second:04d}Z"
    matches = []
    for row in _repository_tags():
        tag = row.get("name", "")
        match = CANARY_TAG.fullmatch(tag) or LEGACY_CANARY_TAG.fullmatch(tag)
        if match and match.group("stamp") == stamp:
            matches.append(tag)
    if len(matches) != 1:
        raise ProvenanceError(
            f"Official Desktop product version {version} maps to {len(matches)} upstream canary tags; refusing to guess"
        )
    return matches[0]


def _annotated_tag_commit(tag: str, label: str) -> tuple[str, str]:
    """Resolve an immutable annotated upstream tag to its commit."""
    encoded_tag = quote(tag, safe="")
    ref = api(f"repos/{UPSTREAM}/git/ref/tags/{encoded_tag}")
    obj = ref.get("object", {}) if isinstance(ref, dict) else {}
    if obj.get("type") != "tag" or not FULL_SHA.fullmatch(obj.get("sha", "")):
        raise ProvenanceError(f"Desktop {label} tag {tag} is not an immutable annotated tag")
    tag_object = api(f"repos/{UPSTREAM}/git/tags/{obj['sha']}")
    peeled = tag_object.get("object", {}) if isinstance(tag_object, dict) else {}
    commit = _commit(peeled.get("sha", "")) if peeled.get("type") == "commit" else ""
    if not commit:
        raise ProvenanceError(f"Desktop {label} tag {tag} did not resolve to a commit")
    return commit, obj["sha"]


def _release_tag_for_build_tag(tag: str) -> str:
    """Return the published release tag a stable build tag was cut from."""
    match = re.fullmatch(r"rc\.[1-9]\d*-(v\d+\.\d+\.\d+)", tag)
    return match.group(1) if match else tag


def _handoff_auxiliary(path: str) -> bool:
    """Return whether an extra receipt row is a known non-feed artifact."""
    # A windows-universal receipt lists every Windows bundle the build
    # produced: the per-architecture sideload bundles and, once the AutoUpdate
    # recorder runs, its digest-bound manifest.  The per-architecture names
    # carry upstream's core version, not the feed's 4-part product version, so
    # match their shape rather than deriving them from the universal name.
    return path == "windows-autoupdate.json" or PER_ARCH_BUNDLE.fullmatch(path) is not None


def _handoff_artifact(files, expected_name: str, channel: Channel) -> dict:
    """Return the sideload bundle row a channel publishes for this version."""
    if not isinstance(files, list) or not files or not all(isinstance(row, dict) for row in files):
        raise ProvenanceError("Desktop handoff receipt has no Windows universal artifact")
    selected = [row for row in files if row.get("path") == expected_name]
    if len(selected) != 1:
        raise ProvenanceError("Desktop handoff receipt does not name the published feed artifact exactly once")
    extra = [row for row in files if row.get("path") != expected_name]
    # The stable channel also stages a Store-submission bundle.  It is never
    # distributed by this bucket and must not be mistaken for the sideload one.
    # The same holds for the per-architecture and AutoUpdate rows above; any
    # other path means the receipt is not one this channel may trust.
    if any(
        not str(row.get("path", "")).startswith("Store-")
        and not _handoff_auxiliary(str(row.get("path", "")))
        for row in extra
    ):
        raise ProvenanceError("Desktop handoff receipt carries artifacts this channel does not publish")
    return selected[0]


def _light_handoff_files(files, label: str) -> dict[str, tuple[str, int]]:
    """Validate the small, closed file receipt of one official Light handoff."""
    if not isinstance(files, list) or not files:
        raise ProvenanceError(f"{label} handoff receipt has no files")
    records: dict[str, tuple[str, int]] = {}
    for row in files:
        if not isinstance(row, dict):
            raise ProvenanceError(f"{label} handoff receipt has an invalid file row")
        path = row.get("path")
        if (
            not isinstance(path, str)
            or not path
            or "/" in path
            or "\\" in path
            or path in records
        ):
            raise ProvenanceError(f"{label} handoff receipt has an invalid or duplicate file path")
        sha = row.get("sha256")
        size = row.get("size")
        if not isinstance(sha, str) or SHA256.fullmatch(sha) is None:
            raise ProvenanceError(f"{label} handoff receipt has an invalid file digest")
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            raise ProvenanceError(f"{label} handoff receipt has an invalid file size")
        records[path] = (sha, size)
    return records


def _light_desktop_provenance(feed: dict, channel: Channel) -> dict:
    """Bind the official Light canary feed to its immutable x64 MSIX handoff."""
    version = feed["desktopVersion"]
    tag = _tag_for_product_version(version)
    match = CANARY_TAG.fullmatch(tag) or LEGACY_CANARY_TAG.fullmatch(tag)
    if match is None:
        raise ProvenanceError("Official Light canary feed did not resolve to an official canary tag")
    core = match.group("core")
    stamp = match.group("stamp")
    commit, tag_object_sha = _annotated_tag_commit(tag, "canary Light build")
    release_tag_name = _release_tag_for_build_tag(tag)
    archive_base = f"{DESKTOP_PUBLIC_BASE}/releases/tag/{quote(tag, safe='')}"

    handoff_url = f"{archive_base}/handoff-light-windows-universal.json"
    handoff, handoff_headers = _json_url(handoff_url)
    if (
        handoff.get("schema") != 1
        or handoff.get("name") != "light-windows-universal"
        or handoff.get("tag") != tag
        or handoff.get("commit") != commit
    ):
        raise ProvenanceError("Official Light handoff receipt does not bind the official tag and source commit")
    bundle_name = f"HermesLight-{version}-win.msixbundle"
    bundle_files = _light_handoff_files(handoff.get("files"), "Official Light universal")
    if set(bundle_files) != {bundle_name}:
        raise ProvenanceError("Official Light universal handoff does not name the feed bundle exactly once")
    bundle_sha, bundle_size = bundle_files[bundle_name]
    if feed.get("desktopArtifactSize") != bundle_size:
        raise ProvenanceError("Official Light feed bundle size differs from its immutable handoff receipt")
    archive_bundle_url = f"{archive_base}/{quote(bundle_name, safe='')}"
    _, archive_bundle_headers = _http(archive_bundle_url, method="HEAD")
    if int(archive_bundle_headers.get("content-length", "0") or 0) != bundle_size:
        raise ProvenanceError("Official Light feed and immutable tag archive bundle sizes differ")
    feed_etag = feed.get("desktopArtifactEtag", "")
    archive_etag = archive_bundle_headers.get("etag", "")
    if feed_etag and archive_etag and feed_etag != archive_etag:
        raise ProvenanceError("Official Light feed and immutable tag archive bundle ETags differ")

    arch_url = f"{archive_base}/handoff-light-win32-x64.json"
    arch_handoff, arch_headers = _json_url(arch_url)
    if (
        arch_handoff.get("schema") != 1
        or arch_handoff.get("name") != "light-win32-x64"
        or arch_handoff.get("tag") != tag
        or arch_handoff.get("commit") != commit
    ):
        raise ProvenanceError("Official Light x64 handoff receipt does not bind the official tag and source commit")
    arch_files = _light_handoff_files(arch_handoff.get("files"), "Official Light x64")
    msix_names = [path for path in arch_files if LIGHT_ARCH_MSIX.fullmatch(path)]
    if len(msix_names) != 1:
        raise ProvenanceError("Official Light x64 handoff does not name one x64 MSIX")
    msix_name = msix_names[0]
    msix_match = LIGHT_ARCH_MSIX.fullmatch(msix_name)
    assert msix_match is not None
    if msix_match.group("core") != core or msix_match.group("stamp") != f"canary.{stamp}":
        raise ProvenanceError("Official Light x64 MSIX name does not match the admitted canary tag")
    if set(arch_files) != {msix_name, LIGHT_METADATA_NAME}:
        raise ProvenanceError("Official Light x64 handoff carries unexpected artifacts")
    msix_sha, msix_size = arch_files[msix_name]
    metadata_sha, metadata_size = arch_files[LIGHT_METADATA_NAME]
    metadata_url = f"{archive_base}/{LIGHT_METADATA_NAME}"
    metadata_raw, metadata_headers = _http(metadata_url)
    if (
        len(metadata_raw) != metadata_size
        or hashlib.sha256(metadata_raw).hexdigest() != metadata_sha
    ):
        raise ProvenanceError("Official Light x64 metadata does not match its immutable handoff receipt")
    try:
        metadata = json.loads(metadata_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProvenanceError("Official Light x64 metadata is not valid JSON") from exc
    expected_metadata = {
        "commit": commit,
        "tag": tag,
        "identity": channel.product_identity,
        "applicationId": "HermesLightCanary",
        "publisher": feed.get("desktopPublisher"),
        "platform": "windows",
        "arch": "x64",
        "version": version,
        "executableVersion": version,
    }
    if not isinstance(metadata, dict) or any(metadata.get(key) != value for key, value in expected_metadata.items()):
        raise ProvenanceError("Official Light x64 metadata does not match the feed, tag, and publisher")
    msix_url = f"{archive_base}/{quote(msix_name, safe='')}"
    _, msix_headers = _http(msix_url, method="HEAD")
    if int(msix_headers.get("content-length", "0") or 0) != msix_size:
        raise ProvenanceError("Official Light x64 MSIX size differs from its immutable handoff receipt")
    return {
        **feed,
        "desktopTag": tag,
        "desktopReleaseTag": release_tag_name,
        "desktopSourceTag": release_tag_name,
        "desktopCommit": commit,
        "desktopTagObject": tag_object_sha,
        "desktopClaimTag": "",
        "desktopClaimObject": "",
        "desktopArtifactUrl": msix_url,
        "desktopArtifactSha256": msix_sha,
        "desktopArtifactSize": msix_size,
        "desktopArtifactArchiveUrl": msix_url,
        "desktopArtifactEtag": msix_headers.get("etag", ""),
        "desktopArtifactLastModified": msix_headers.get("last-modified", ""),
        "desktopBundleUrl": archive_bundle_url,
        "desktopBundleSha256": bundle_sha,
        "desktopBundleSize": bundle_size,
        "desktopBundleEtag": archive_bundle_headers.get("etag", ""),
        "desktopHandoffUrl": handoff_url,
        "desktopHandoffSha256": hashlib.sha256(_canonical_json(handoff)).hexdigest(),
        "desktopHandoffEtag": handoff_headers.get("etag", ""),
        "desktopHandoffLastModified": handoff_headers.get("last-modified", ""),
        "desktopArchHandoffUrl": arch_url,
        "desktopArchHandoffSha256": hashlib.sha256(_canonical_json(arch_handoff)).hexdigest(),
        "desktopArchHandoffEtag": arch_headers.get("etag", ""),
        "desktopArchHandoffLastModified": arch_headers.get("last-modified", ""),
        "desktopMetadataUrl": metadata_url,
        "desktopMetadataSha256": metadata_sha,
        "desktopMetadataEtag": metadata_headers.get("etag", ""),
        "desktopMetadataLastModified": metadata_headers.get("last-modified", ""),
        "desktopSourceUrl": channel.feed_url,
        "upstreamTagUrl": f"https://github.com/{UPSTREAM}/tree/{quote(release_tag_name, safe='')}",
    }


def _desktop_provenance(feed: dict, channel: Channel = CHANNELS[DEFAULT_CHANNEL]) -> dict:
    if channel.name == "canary":
        return _light_desktop_provenance(feed, channel)
    if channel.name == "stable":
        tag = feed.get("desktopBuildTag", "")
        if not STABLE_BUILD_TAG.fullmatch(tag or ""):
            raise ProvenanceError("Official Desktop stable feed did not name an immutable build tag")
    else:
        tag = _tag_for_product_version(feed["desktopVersion"])
    # A stable build is admitted by the release claim ref (``rc.N-vX.Y.Z``):
    # upstream preparation refuses to build it without the claim tag and its
    # immutable annotated tag object.
    if channel.name == "stable" and not re.fullmatch(r"rc\.[1-9]\d*-v\d+\.\d+\.\d+", tag):
        raise ProvenanceError("Official Desktop stable archive tag is not a release claim tag")
    encoded_tag = quote(tag, safe="")
    commit, tag_object_sha = _annotated_tag_commit(tag, f"{channel.name} build")
    release_tag_name = _release_tag_for_build_tag(tag)
    if release_tag_name != tag:
        release_commit, _ = _annotated_tag_commit(release_tag_name, "release")
        if release_commit != commit:
            raise ProvenanceError("Desktop release tag does not point at the stable build commit")

    archive_base = feed.get("desktopArchiveBase") or f"{DESKTOP_PUBLIC_BASE}/releases/tag/{encoded_tag}"
    if archive_base != f"{DESKTOP_PUBLIC_BASE}/releases/tag/{encoded_tag}":
        raise ProvenanceError("Official Desktop feed archive path does not match its build tag")
    handoff_url = f"{archive_base}/handoff-windows-universal.json"
    handoff, handoff_headers = _json_url(handoff_url)
    if (
        handoff.get("schema") != 1
        or handoff.get("tag") != tag
        or handoff.get("commit") != commit
        or handoff.get("name") != "windows-universal"
    ):
        raise ProvenanceError("Desktop handoff receipt does not bind the official tag and source commit")
    expected_name = f"HermesBundled-{feed['desktopVersion']}-win.msixbundle"
    file_row = _handoff_artifact(handoff.get("files"), expected_name, channel)
    artifact_sha = _digest(file_row.get("sha256", ""))
    artifact_size = int(file_row.get("size", 0))
    if artifact_size <= 0 or feed.get("desktopArtifactSize") != artifact_size:
        raise ProvenanceError("Desktop feed artifact size differs from its immutable handoff receipt")
    archive_artifact_url = f"{archive_base}/{quote(expected_name, safe='')}"
    if channel.name == "stable" and archive_artifact_url != feed.get("desktopArtifactUrl"):
        raise ProvenanceError("Official Desktop feed artifact does not match its immutable tag archive")
    _, archive_artifact_headers = _http(archive_artifact_url, method="HEAD")
    archive_size = int(archive_artifact_headers.get("content-length", "0") or 0)
    if archive_size != artifact_size:
        raise ProvenanceError("Official feed and immutable tag archive artifact sizes differ")
    feed_etag = feed.get("desktopArtifactEtag", "")
    archive_etag = archive_artifact_headers.get("etag", "")
    if feed_etag and archive_etag and feed_etag != archive_etag:
        raise ProvenanceError("Official feed and immutable tag archive artifact ETags differ")
    metadata_url = f"{archive_base}/metadata-windows-x64.json"
    metadata, metadata_headers = _json_url(metadata_url)
    expected_metadata = {
        "commit": commit,
        "tag": release_tag_name,
        "identity": channel.product_identity,
        "platform": "windows",
        "arch": "x64",
        "version": feed["desktopVersion"],
        "executableVersion": feed["desktopVersion"],
    }
    if any(metadata.get(key) != value for key, value in expected_metadata.items()):
        raise ProvenanceError("Desktop package metadata does not match the official feed and source tag")
    return {
        **feed,
        "desktopTag": tag,
        "desktopReleaseTag": release_tag_name,
        "desktopSourceTag": release_tag_name,
        "desktopCommit": commit,
        "desktopTagObject": tag_object_sha,
        "desktopClaimTag": tag if channel.name == "stable" else "",
        "desktopClaimObject": tag_object_sha if channel.name == "stable" else "",
        "desktopArtifactSha256": artifact_sha,
        "desktopArtifactSize": artifact_size,
        "desktopArtifactArchiveUrl": archive_artifact_url,
        "desktopHandoffUrl": handoff_url,
        "desktopHandoffSha256": hashlib.sha256(json.dumps(handoff, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "desktopHandoffEtag": handoff_headers.get("etag", ""),
        "desktopHandoffLastModified": handoff_headers.get("last-modified", ""),
        "desktopMetadataUrl": metadata_url,
        "desktopMetadataEtag": metadata_headers.get("etag", ""),
        "desktopMetadataLastModified": metadata_headers.get("last-modified", ""),
        "desktopSourceUrl": channel.feed_url,
        "upstreamTagUrl": f"https://github.com/{UPSTREAM}/tree/{quote(release_tag_name, safe='')}",
    }


def supports_light(commit: str) -> bool:
    """Return whether the exact release source has the managed Light contract."""
    commit = _commit(commit)
    contract = {
        "apps/desktop/product-identity.cjs": (
            "hermes-light",
            "windowsExecutableName",
            "light-canary",
        ),
        "scripts/bundles/desktop.py": (
            'add_argument("--commit"',
            'add_argument("--variant"',
            'choices=["bundled", "store", "light"]',
            "build_prepared",
        ),
    }
    sources = {}
    for path in contract:
        try:
            record = api(f"repos/{UPSTREAM}/contents/{path}?ref={commit}")
        except subprocess.CalledProcessError as exc:
            if _is_not_found_error(exc):
                print(f"::notice::Unsupported Desktop release {commit}: source lacks {path}")
                return False
            raise
        try:
            encoded = "".join(str(record["content"]).split())
            sources[path] = base64.b64decode(encoded, validate=True).decode("utf-8")
        except (KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ProvenanceError(f"Cannot read managed Light contract file: {path}") from exc
    missing = [
        f"{path}:{marker}"
        for path, markers in contract.items()
        for marker in markers
        if marker not in sources[path]
    ]
    if missing:
        print(f"::notice::Unsupported Desktop release {commit}: source lacks Light contract ({', '.join(missing)})")
        return False
    return True


# The exact upstream LICENSE the bucket has reviewed for redistribution: the
# unchanged Hermes MIT grant, followed by upstream's reviewed notice appendices.
# GitHub's license classifier reports NOASSERTION as soon as a notice is
# appended, so admission is decided by these bytes, never by that label.
REVIEWED_MIT_LICENSE = (
    b"MIT License\n"
    b"\n"
    b"Copyright (c) 2025 Nous Research\n"
    b"\n"
    b"Permission is hereby granted, free of charge, to any person obtaining a copy\n"
    b"of this software and associated documentation files (the \"Software\"), to deal\n"
    b"in the Software without restriction, including without limitation the rights\n"
    b"to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
    b"copies of the Software, and to permit persons to whom the Software is\n"
    b"furnished to do so, subject to the following conditions:\n"
    b"\n"
    b"The above copyright notice and this permission notice shall be included in all\n"
    b"copies or substantial portions of the Software.\n"
    b"\n"
    b"THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
    b"IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
    b"FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
    b"AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
    b"LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
    b"OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
    b"SOFTWARE.\n"
)
REVIEWED_LICENSE_APPENDICES = (
    b"\n"
    b"---\n"
    b"\n"
    b"Third-Party Credentials and Fork Notice\n"
    b"\n"
    b"Open-source forks and redistributions of Hermes Agent need their own Google\n"
    b"Cloud OAuth client and must not reuse Nous Research's Google Cloud OAuth Client\n"
    b"ID. A fork's or redistribution's own OAuth client will not get Connect with\n"
    b"Gemini access unless it is approved by Google. The MIT License above applies to\n"
    b"the software source code and does not grant permission to reuse Nous Research's\n"
    b"registered client credentials.\n",
)


def license_sha(commit: str) -> str:
    """Return the digest of the complete LICENSE the release is redistributed under.

    Admission requires the reviewed MIT grant verbatim plus zero or more
    reviewed appendices; anything else fails closed for a maintainer review.
    """
    commit = _commit(commit)
    record = api(f"repos/{UPSTREAM}/license?ref={commit}")
    try:
        content = base64.b64decode("".join(str(record["content"]).split()), validate=True)
    except (KeyError, ValueError) as exc:
        raise ValueError("Upstream exact Desktop release has no readable LICENSE") from exc
    if not content.startswith(REVIEWED_MIT_LICENSE):
        raise ValueError("Upstream exact Desktop release LICENSE is not the reviewed MIT text")
    remainder = content[len(REVIEWED_MIT_LICENSE):]
    while remainder:
        for reviewed in REVIEWED_LICENSE_APPENDICES:
            if remainder.startswith(reviewed):
                remainder = remainder[len(reviewed):]
                break
        else:
            raise ValueError("Upstream exact Desktop release LICENSE has an unreviewed appendix")
    license_record = record.get("license")
    spdx_id = license_record.get("spdx_id") if isinstance(license_record, dict) else None
    if spdx_id != "MIT":
        print(f"::notice::LICENSE is the reviewed text although GitHub classifies it as {spdx_id}")
    return hashlib.sha256(content).hexdigest()


def _canonical_json(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _condition_input_paths(root):
    root = Path(root)
    required = [root / relative for relative in CONDITION_REQUIRED_INPUTS]
    missing = [path.relative_to(root).as_posix() for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError("Required Desktop-release condition inputs are missing: " + ", ".join(missing))
    paths = set((root / "scripts").glob("*hermes-desktop-light*"))
    paths.update((root / relative for relative in CONDITION_REQUIRED_INPUTS[-2:]))
    return sorted((path.relative_to(root).as_posix(), path) for path in paths)


def conditions_descriptor(
    commit: str, desktop_tag: str = "", desktop_version: str = "", root=None, *, channel_name: str = "stable"
) -> dict:
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    files = {relative: hashlib.sha256(path.read_bytes()).hexdigest() for relative, path in _condition_input_paths(root)}
    desktop_version_key(desktop_version)
    bundle_env = os.environ.get("HERMES_BUNDLE_ENV_JSON", "")
    descriptor = {
        "schema": 2,
        "channel": "desktop-release",
        "upstream": UPSTREAM,
        "upstreamRef": desktop_tag,
        "commit": _commit(commit),
        "desktopVersion": desktop_version,
        "variant": "light",
        "target": "win32-x64",
        "buildMode": "tag",
        "runner": "windows-2025",
        "python": "3.13",
        "builderArgs": ["--tag", desktop_tag, "--variant", "light", "--dir"],
        "compression": "Compress-Archive:Optimal",
        "signing": "unsigned",
        "localPayload": False,
        "bundleEnvSha256": hashlib.sha256(bundle_env.encode("utf-8")).hexdigest(),
        "bucketInputs": files,
    }
    if channel_name == "canary":
        # Canary installs the official Light MSIX directly; pre_install
        # normalizes the update owner after Scoop extracts app/.
        descriptor["buildMode"] = "official-light-msix-direct"
        descriptor["builderArgs"] = []
        descriptor["sourceArtifact"] = "HermesLight-<core>_<stamp>-win-x64.msix"
    return descriptor


def conditions_fingerprint(
    commit: str, desktop_tag: str = "", desktop_version: str = "", root=None, *, channel_name: str = "stable"
) -> str:
    return hashlib.sha256(
        _canonical_json(conditions_descriptor(commit, desktop_tag, desktop_version, root, channel_name=channel_name))
    ).hexdigest()


def _read_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unreadable JSON metadata: {path}") from exc


def output(**values) -> None:
    for key, value in values.items():
        print(f"{key}={value}")
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as stream:
            for key, value in values.items():
                stream.write(f"{key}={value}\n")


def _current_version(app: str = APP) -> str | None:
    target = Path(f"bucket/{app}.json")
    if not target.exists():
        return None
    data = _read_json(target)
    value = data.get("version") if isinstance(data, dict) else None
    if not isinstance(value, str):
        raise ValueError("Current Light manifest has no version")
    distribution_version_key(value)
    return value


def _plan_desktop(channel: Channel = CHANNELS[DEFAULT_CHANNEL]) -> None:
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    feed = _desktop_feed(channel)
    provenance = _desktop_provenance(feed, channel)
    desktop_version = provenance["desktopVersion"]
    version = package_version(_version_tag(provenance["desktopTag"]))
    app = app_for(channel)
    current = _current_version(app)
    candidate_key = distribution_version_key(version)
    if current is not None and distribution_version_key(current) > candidate_key:
        print(f"Current manifest {current} is newer than observed Desktop release {version}; no build")
        output(build="false", app=app, channel="desktop-release", upstream_channel=channel.name, status="already-current")
        return

    pointer = _read_json(pointer_path(app))
    same_release = isinstance(pointer, dict) and pointer.get("desktopTag") == provenance["desktopTag"] and pointer.get("commit") == provenance["desktopCommit"]
    fingerprint = conditions_fingerprint(
        provenance["desktopCommit"],
        provenance["desktopSourceTag"],
        desktop_version=desktop_version,
        channel_name=channel.name,
    )
    pointer_version = (
        pointer.get("version")
        if isinstance(pointer, dict) and isinstance(pointer.get("version"), str)
        else ""
    )
    if same_release:
        if pointer_version == version:
            if pointer.get("conditionsFingerprint") == fingerprint:
                print("The same published Desktop build and build conditions are already current")
                output(build="false", app=app, channel="desktop-release", upstream_channel=channel.name, status="idempotent")
                return
            if event in ("schedule", "pull_request"):
                print("Desktop-release build conditions changed; a new upstream Desktop release is required to publish again")
                output(build="false", app=app, channel="desktop-release", upstream_channel=channel.name, status="already-published")
                return
            raise ValueError("The same Desktop release is already published; a new upstream Desktop release is required")
        if pointer_version and distribution_version_key(pointer_version) >= candidate_key:
            print(f"Published version {pointer_version} is newer than observed Desktop release {version}; no build")
            output(build="false", app=app, channel="desktop-release", upstream_channel=channel.name, status="already-current")
            return

    if not supports_light(provenance["desktopCommit"]):
        reason = f"unsupported-source:{provenance['desktopTag']}:{provenance['desktopCommit']}"
        print(f"::notice::Skipping official Desktop release {provenance['desktopTag']}: {reason}")
        output(build="false", app=app, channel="desktop-release", upstream_channel=channel.name, status="unsupported", skip_reason=reason)
        return
    exact_license_sha = license_sha(provenance["desktopCommit"])
    artifact = artifact_name(APP, version)
    output(
        build="true",
        app=app,
        channel="desktop-release",
        upstream_channel=channel.name,
        status="new-desktop-release",
        ref=provenance["desktopCommit"],
        upstream_tag=provenance["desktopTag"],
        upstream_release_tag=provenance["desktopReleaseTag"],
        upstream_source_tag=provenance["desktopSourceTag"],
        upstream_claim_tag=provenance["desktopClaimTag"],
        upstream_claim_object=provenance["desktopClaimObject"],
        version=version,
        release_tag=release_tag(APP, version),
        artifact=artifact,
        short_sha=provenance["desktopCommit"][:7],
        license_sha=exact_license_sha,
        conditions_fingerprint=fingerprint,
        desktop_version=desktop_version,
        desktop_feed_url=provenance["desktopFeedUrl"],
        desktop_feed_etag=provenance["desktopFeedEtag"],
        desktop_feed_last_modified=provenance["desktopFeedLastModified"],
        desktop_artifact_url=provenance["desktopArtifactUrl"],
        desktop_artifact_sha256=provenance["desktopArtifactSha256"],
        desktop_handoff_url=provenance["desktopHandoffUrl"],
    )


def plan(channel: Channel | None = None) -> None:
    # Every trigger uses one official Desktop feed.  In particular, scheduled
    # runs never resolve or build upstream main.
    _plan_desktop(channel or channel_for(os.environ.get("UPSTREAM_CHANNEL")))


def _verify_common_stamp(archive, record: dict) -> None:
    stamp = json.loads(archive.read("resources/install-stamp.json"))
    if any(stamp.get(key) != record[key] for key in ("commit", "payload", "updateMechanism")):
        raise ValueError("Packaged provenance mismatch")


def verify_acceptance_evidence(record: dict, version: str, source_ref: str) -> None:
    path = Path(os.environ.get("ACCEPTANCE_EVIDENCE", "acceptance/acceptance.json"))
    if not path.is_file():
        raise ValueError(f"Acceptance evidence is missing: {path}")
    try:
        evidence = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Acceptance evidence is unreadable") from exc
    if evidence.get("status") != "passed":
        raise ValueError("Acceptance evidence is not passed")
    if evidence.get("sourceRef") != source_ref or evidence.get("commit") != record.get("commit"):
        raise ValueError("Acceptance evidence source identity mismatch")
    if evidence.get("bucketPackageVersion") != version:
        raise ValueError("Acceptance evidence package version mismatch")
    if evidence.get("artifact") != record.get("artifact") or evidence.get("artifactSha256") != record.get("sha256"):
        raise ValueError("Acceptance evidence artifact mismatch")


def verify_artifact(
    root: Path,
    record: dict,
    version: str,
    source_ref: str,
    channel="desktop-release",
    expected_conditions=None,
    upstream: Channel | None = None,
) -> Path:
    import zipfile

    upstream = upstream or channel_for(record.get("upstreamChannel"))
    light_package_version(version)
    source_ref = _commit(source_ref)
    expected_name = artifact_name(APP, version)
    expected = {
        "schema": 2,
        "upstream": UPSTREAM,
        "version": version,
        "sourceRef": source_ref,
        "commit": source_ref,
        "preview": False,
        "development": True,
        "channel": "desktop-release",
        "distribution": "unofficial-light",
        "upstreamChannel": upstream.name,
        "payload": "light",
        "updateMechanism": "external",
        "artifact": expected_name,
        "executable": upstream.executable,
        "smoke": SMOKE_BY_CHANNEL[upstream.name],
    }
    if channel != "desktop-release":
        raise ValueError("Only Desktop-release Light artifacts are publishable")
    if expected_conditions is not None and record.get("conditionsFingerprint") != expected_conditions:
        raise ValueError("Build conditions fingerprint mismatch")
    if any(record.get(key) != value for key, value in expected.items()):
        raise ValueError("Unverified or unsupported Light artifact cannot be published")
    _commit(record.get("commit", ""))
    _digest(record.get("sha256", ""))
    artifact = root / expected_name
    if not artifact.is_file() or hashlib.sha256(artifact.read_bytes()).hexdigest() != record["sha256"]:
        raise ValueError("Artifact digest mismatch")
    with zipfile.ZipFile(artifact) as archive:
        names = set(archive.namelist())
        required = {upstream.executable, "resources/app.asar", "LICENSE.electron.txt", "LICENSES.chromium.html", *NOTICE_PATHS.values()}
        if not required <= names or any(name.startswith("resources/agent-payload/") for name in names):
            raise ValueError("Invalid Light package contents")
        if archive.testzip() is not None:
            raise ValueError("Corrupt ZIP")
        try:
            upstream_license = archive.read("LICENSE").decode("utf-8")
        except (KeyError, UnicodeDecodeError) as exc:
            raise ValueError("Upstream license is not UTF-8") from exc
        if "MIT License" not in upstream_license or "Copyright (c) 2025 Nous Research" not in upstream_license:
            raise ValueError("Upstream MIT license is missing or unexpected")
        notices = record.get("notices")
        if not isinstance(notices, dict):
            raise ValueError("Notice traceability is missing")
        for key, path in NOTICE_PATHS.items():
            entry = notices.get(key)
            if not isinstance(entry, dict) or entry.get("path") != path or not SHA256.fullmatch(entry.get("sha256", "")):
                raise ValueError("Notice traceability is invalid")
            if hashlib.sha256(archive.read(path)).hexdigest() != entry["sha256"]:
                raise ValueError("Notice digest mismatch")
        if not isinstance(notices["thirdParty"].get("packages"), int) or notices["thirdParty"]["packages"] < 1:
            raise ValueError("Third-party notice package count is invalid")
        audit = notices.get("audit")
        if not isinstance(audit, dict) or audit.get("status") not in ("complete", "limited"):
            raise ValueError("Audit evidence is missing")
        limitations = audit.get("limitations")
        unresolved = audit.get("unresolved")
        if not isinstance(limitations, list) or not all(isinstance(item, str) and item for item in limitations):
            raise ValueError("Audit limitation evidence is invalid")
        if not isinstance(unresolved, list) or not all(isinstance(item, str) and item for item in unresolved):
            raise ValueError("Unresolved shipped-item evidence is invalid")
        if unresolved:
            raise ValueError("Unresolved shipped items block publication: " + ", ".join(unresolved))
        _verify_common_stamp(archive, record)
    return artifact


def _trusted_publish_gate() -> None:
    if (
        os.environ.get("RELEASE_ENABLED") != "true"
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
        or os.environ.get("GITHUB_EVENT_NAME") not in ("schedule", "workflow_dispatch")
    ):
        raise ValueError("Publication is disabled or not a trusted main run")


def _release_rows(repository: str) -> list[dict]:
    pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{_repository(repository)}/releases?per_page=100"))
    return [row for page in pages for row in page]


def writeback_message(app: str, version: str) -> str:
    return f"{app}: Update to version {version}"


def _writeback(data: dict, pointer: dict, version: str, repository: str, app: str = APP) -> None:
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
    for _ in range(3):
        subprocess.run(["git", "fetch", "origin", "main"], check=True)
        subprocess.run(["git", "reset", "--hard", "origin/main"], check=True)
        target = Path(f"bucket/{app}.json")
        if target.exists():
            current = _read_json(target)["version"]
            if distribution_version_key(current) > distribution_version_key(version):
                raise ValueError("Refusing manifest downgrade")
        target.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
        pointer_file = pointer_path(app)
        pointer_file.parent.mkdir(parents=True, exist_ok=True)
        pointer_file.write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
        files = [target, pointer_file]
        subprocess.run(["python3", "scripts/update-readme.py"], check=True)
        subprocess.run(["python3", "scripts/update-readme.py", "--check"], check=True)
        files.append(Path("README.md"))
        subprocess.run(["git", "add", *(str(file) for file in files)], check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
            return
        subprocess.run(["git", "commit", "-m", writeback_message(app, version)], check=True)
        if subprocess.run(["git", "push", "origin", "HEAD:main"]).returncode == 0:
            return
    raise RuntimeError("Manifest push failed; published artifact is retained for retry")


def _publish_desktop(channel: Channel = CHANNELS[DEFAULT_CHANNEL]) -> None:
    import tempfile
    import urllib.request

    version = os.environ["PACKAGE_VERSION"]
    source_ref = _commit(os.environ["SOURCE_REF"])
    upstream_tag = os.environ["UPSTREAM_TAG"]
    upstream_source_tag = os.environ["UPSTREAM_SOURCE_TAG"]
    upstream_claim_tag = os.environ.get("UPSTREAM_CLAIM_TAG", "")
    upstream_claim_object = os.environ.get("UPSTREAM_CLAIM_OBJECT", "")
    desktop_version = os.environ["DESKTOP_VERSION"]
    repository = _repository(os.environ["GITHUB_REPOSITORY"])
    expected_conditions = os.environ["CONDITIONS_FINGERPRINT"]
    license_digest = _digest(os.environ["LICENSE_SHA256"])
    if package_version(_version_tag(upstream_tag)) != version:
        raise ValueError("Desktop release package version is malformed")

    # Re-read the mutable feed and immutable handoff immediately before any
    # Release mutation.  A feed advancing during build is a hard failure.
    live = _desktop_provenance(_desktop_feed(channel), channel)
    if any(live.get(key) != expected for key, expected in {
        "desktopVersion": desktop_version,
        "desktopTag": upstream_tag,
        "desktopSourceTag": upstream_source_tag,
        "desktopClaimTag": upstream_claim_tag,
        "desktopClaimObject": upstream_claim_object,
        "desktopCommit": source_ref,
        "desktopFeedUrl": channel.feed_url,
    }.items()):
        raise ProvenanceError("Official Desktop release advanced or changed during the Light build")

    # Canary installs the official upstream MSIX directly.  There is no
    # bucket-built artifact: the manifest records the immutable official URL
    # and SHA256, and pre_install normalizes the update owner at install time.
    if channel.name == "canary":
        app = app_for(channel)
        data = manifest(
            version,
            repository,
            live["desktopArtifactSha256"],
            channel=channel,
            source_url=live["desktopArtifactUrl"],
        )
        pointer = release_pointer(
            version=version,
            digest=live["desktopArtifactSha256"],
            commit=source_ref,
            desktop_version=desktop_version,
            desktop_tag=upstream_tag,
            desktop_feed_url=live["desktopFeedUrl"],
            desktop_feed_etag=live["desktopFeedEtag"],
            desktop_feed_last_modified=live["desktopFeedLastModified"],
            desktop_artifact_url=live["desktopArtifactUrl"],
            desktop_artifact_sha256=live["desktopArtifactSha256"],
            conditions_fingerprint=expected_conditions,
            license_sha256=license_digest,
            release_tag_value="",
            artifact="",
            channel=channel,
        )
        _writeback(data, pointer, version, repository, app=app)
        return

    root = Path("output")
    record = json.loads((root / "provenance.json").read_text(encoding="utf-8-sig"))
    # Stable source builds need the native/gateway acceptance suite before
    # publication. Canary publishes the official MSIX manifest directly; generic
    # Scoop installation and autoupdate validation cover the install path.
    if channel.name == "stable":
        verify_acceptance_evidence(record, version, source_ref)
    if record.get("licenseSha256") != license_digest:
        raise ValueError("Build license digest does not match the admitted Desktop release commit")
    artifact = verify_artifact(root, record, version, source_ref, expected_conditions=expected_conditions, upstream=channel)
    if (
        record.get("desktopTag") != upstream_tag
        or record.get("desktopSourceTag") != upstream_source_tag
        or record.get("desktopClaimTag", "") != upstream_claim_tag
        or record.get("desktopClaimObject", "") != upstream_claim_object
        or record.get("desktopVersion") != desktop_version
    ):
        raise ValueError("Build provenance is not bound to the admitted Desktop release")

    app = app_for(channel)
    tag = release_tag(APP, version)
    rows = _release_rows(repository)
    existing = next((row for row in rows if row.get("tag_name") == tag), None)
    reusing = existing is not None
    if not reusing:
        notes = _release_notes(record, live, upstream_tag, source_ref, desktop_version, channel)
        created = api_write(
            f"repos/{repository}/releases",
            "POST",
            {
                "tag_name": tag,
                "target_commitish": "main",
                "name": f"Unofficial Hermes Desktop Light {version}",
                "body": notes,
                "draft": True,
                "prerelease": True,
                "make_latest": "false",
            },
        )
        if (
            not isinstance(created, dict)
            or created.get("tag_name") != tag
            or created.get("draft") is not True
            or created.get("prerelease") is not True
        ):
            raise ValueError("Created Light draft release response did not match requested release")
        existing = created
    release_id = existing.get("id")
    if not isinstance(release_id, int):
        raise ValueError("Light draft release has no immutable release id")
    if reusing and existing.get("draft") is True:
        notes = _release_notes(record, live, upstream_tag, source_ref, desktop_version, channel)
        api_write(
            f"repos/{repository}/releases/{release_id}",
            "PATCH",
            {"name": f"Unofficial Hermes Desktop Light {version}", "body": notes},
        )
    state = api(f"repos/{repository}/releases/{release_id}")
    history_manifest = root / f"{app}.json"
    history_manifest.write_text(json.dumps(provenance_manifest(record, repository), indent=4) + "\n", encoding="utf-8")
    for file in (artifact, root / "provenance.json", history_manifest):
        prior = next((asset for asset in state.get("assets", []) if asset.get("name") == file.name), None)
        if prior:
            with tempfile.TemporaryDirectory() as scratch:
                gh("release", "download", tag, "--repo", repository, "--pattern", file.name, "--dir", scratch)
                if (Path(scratch) / file.name).read_bytes() != file.read_bytes():
                    raise ValueError(f"Existing Release asset differs; refusing overwrite: {file.name}")
        else:
            gh("release", "upload", tag, str(file), "--repo", repository)
    gh("release", "edit", tag, "--repo", repository, "--draft=false", "--prerelease=true", "--latest=false")
    state = api(f"repos/{repository}/releases/tags/{quote(tag, safe='')}")
    if state.get("draft") or not state.get("prerelease"):
        raise ValueError("Light Release publication did not read back as prerelease")
    url = provenance_manifest(record, repository)["architecture"]["64bit"]["url"]
    with urllib.request.urlopen(url, timeout=120) as response:
        hasher = hashlib.sha256()
        while chunk := response.read(1024 * 1024):
            hasher.update(chunk)
    if hasher.hexdigest() != record["sha256"]:
        raise ValueError("Public Light Release URL has wrong digest; manifest left unchanged")
    data = provenance_manifest(record, repository)
    pointer = release_pointer(
        version=version,
        digest=record["sha256"],
        commit=source_ref,
        desktop_version=desktop_version,
        desktop_tag=upstream_tag,
        desktop_feed_url=live["desktopFeedUrl"],
        desktop_feed_etag=live["desktopFeedEtag"],
        desktop_feed_last_modified=live["desktopFeedLastModified"],
        desktop_artifact_url=live["desktopArtifactUrl"],
        desktop_artifact_sha256=live["desktopArtifactSha256"],
        conditions_fingerprint=expected_conditions,
        license_sha256=license_digest,
        release_tag_value=tag,
        artifact=record["artifact"],
        channel=channel,
        bucket_commit=record.get("bucketCommit", ""),
    )
    _writeback(data, pointer, version, repository, app=app)


def publish(channel: Channel | None = None) -> None:
    _trusted_publish_gate()
    _publish_desktop(channel or channel_for(os.environ.get("UPSTREAM_CHANNEL")))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "publish"))
    parser.add_argument(
        "--channel",
        choices=tuple(CHANNELS),
        default=None,
        help="official Desktop channel to track (default: UPSTREAM_CHANNEL or stable)",
    )
    args = parser.parse_args(argv)
    try:
        command = {"plan": plan, "publish": publish}[args.command]
        command(channel_for(args.channel or os.environ.get("UPSTREAM_CHANNEL")))
    except ProvenanceError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"::error::Command failed: {_command_failure(exc)}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
