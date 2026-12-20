"""Application-scoped Desktop Light version identity and ordering."""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import distribution


class DistributionTests(unittest.TestCase):
    def test_current_channel_versions_carry_no_bucket_revision(self):
        canary = "v0.21.6+canary.20261009T070410Z"
        self.assertEqual(distribution.package_version(canary), canary)
        self.assertEqual(
            distribution.release_tag("hermes-desktop-light", canary),
            f"hermes-desktop-light/{canary}",
        )
        self.assertNotEqual(
            distribution.release_tag("other-app", canary),
            distribution.release_tag("hermes-desktop-light", canary),
        )
        self.assertEqual(
            distribution.artifact_name("hermes-desktop-light", canary),
            f"hermes-desktop-light-{canary}-windows-x64.zip",
        )

    def test_stable_version_orders_semantic_version_before_attempt_number(self):
        stable = distribution.package_version("rc.3-v0.22.0")
        self.assertEqual(stable, "v0.22.0-rc.3")
        self.assertEqual(
            distribution.release_tag("hermes-desktop-light", stable),
            f"hermes-desktop-light/{stable}",
        )
        self.assertEqual(
            distribution.artifact_name("hermes-desktop-light", stable),
            f"hermes-desktop-light-{stable}-windows-x64.zip",
        )
        # Regression: upstream's rc.5-v1.0.4 attempt ref sorted above rc.1-v1.0.7
        # under Scoop's Compare-Version.  The package version puts SemVer first.
        self.assertLess(
            distribution.distribution_version_key("v1.0.4-rc.5"),
            distribution.distribution_version_key("v1.0.7-rc.1"),
        )
        self.assertLess(
            distribution.distribution_version_key("v0.22.0-rc.3"),
            distribution.distribution_version_key("v0.22.0-rc.4"),
        )
        self.assertLess(
            distribution.distribution_version_key("v0.22.0-rc.3"),
            distribution.distribution_version_key("v0.22.1-rc.1"),
        )

    def test_canary_versions_order_by_semver_then_build_stamp(self):
        self.assertLess(
            distribution.distribution_version_key("v0.22.4+canary.20261022T070155Z"),
            distribution.distribution_version_key("v0.22.5+canary.20261023T070057Z"),
        )
        self.assertLess(
            distribution.distribution_version_key("v0.22.5+canary.20261023T070057Z"),
            distribution.distribution_version_key("v0.22.5+canary.20261024T065630Z"),
        )
        self.assertLess(
            distribution.distribution_version_key("v0.22.5+canary.20261023T070057Z"),
            distribution.distribution_version_key("v1.0.0+canary.20261210T065530Z"),
        )

    def test_revisioned_official_versions_remain_parseable_and_sort_below_current(self):
        for old, new in (
            ("rc.3-v0.22.0-r1", "v0.22.0-rc.3"),
            ("rc.5-v1.0.4-r1", "v1.0.7-rc.1"),
            ("v0.21.6+canary.20261009T070410Z-r1", "v0.21.6+canary.20261009T070410Z"),
            ("2026.6864.2132.0-r1", "v0.22.0-rc.3"),
            ("0.0.0-alpha.dev.1-r1", "v0.21.6+canary.20261009T070410Z"),
            ("26.1023.7.57-alpha.dev.1-r1", "v0.21.6+canary.20261009T070410Z"),
        ):
            with self.subTest(old=old, new=new):
                self.assertLess(
                    distribution.distribution_version_key(old),
                    distribution.distribution_version_key(new),
                )
        # Published revisioned official-tag versions keep their existing tags.
        self.assertEqual(
            distribution.release_tag("hermes-desktop-light", "rc.3-v0.22.0-r1"),
            "hermes-desktop-light/rc.3-v0.22.0-r1",
        )
        self.assertEqual(
            distribution.release_tag("hermes-desktop-light", "v0.21.6+canary.20261009T070410Z-r1"),
            "hermes-desktop-light/v0.21.6+canary.20261009T070410Z-r1",
        )
        # Product-version Releases keep their historical /v<version> tag.
        self.assertEqual(
            distribution.release_tag("hermes-desktop-light", "0.0.0-alpha.dev.1-r1"),
            "hermes-desktop-light/v0.0.0-alpha.dev.1-r1",
        )

    def test_old_published_version_upgrades_to_desktop_release_format(self):
        old = "0.0.0-alpha.dev.1-r1"
        new = "v0.22.5+canary.20261023T070057Z"
        self.assertLess(distribution.distribution_version_key(old), distribution.distribution_version_key(new))
        self.assertLess(distribution.distribution_version_key("26.1023.7.57-alpha.dev.1-r1"), distribution.distribution_version_key(new))
        self.assertLess(distribution.distribution_version_key("2026.6864.2132.0-r1"), distribution.distribution_version_key("v0.22.0-rc.3"))

    def test_stable_product_order_is_after_unofficial_alpha_build(self):
        # Already published versions keep their historical ordering so the
        # official-tag migration never reorders an installed machine.
        light = "26.1009.7.410-alpha.dev.1-r2"
        stable = "26.1009.7.410-r1"
        future = "26.1010.1.100-r1"
        self.assertLess(distribution.distribution_version_key(light), distribution.distribution_version_key(stable))
        self.assertLess(distribution.distribution_version_key(stable), distribution.distribution_version_key(future))

    def test_unknown_channel_or_stable_identity_fails_closed(self):
        # A Light package version is exactly one official Desktop build identity
        # without a bucket revision; a bare product version or upstream tag never
        # becomes a publishable identity.
        for tag in ("2026.6864.2132.0", "rc.0-v0.22.0", "v0.22.5", "canary.20261023T070057Z"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                distribution.package_version(tag)
        for version in (
            "rc.3-v0.22.0",
            "v0.22.5",
            "v0.22.5+canary.20261023T070057Z-r0",
            "v0.22.5-rc.0",
            "0.0.0-alpha.dev.1-r0",
        ):
            with self.subTest(version=version), self.assertRaises(ValueError):
                distribution.light_package_version(version)

    def test_invalid_identities_fail_closed(self):
        for version in (
            "v0.22.5",
            "rc.3-v0.22.0",
            "v0.22.0-rc.0",
            "v0.22.0-rc.01",
            "v0.22.5+canary.20261023T070057Z-r0",
            "v0.22.5+canary.20261023T070057Z-r01",
            "rc.3-v0.22.0-r01",
            "v0.22.5+canary.20261023T070057Z-r1-extra",
            "../v0.22.5+canary.20261023T070057Z",
        ):
            with self.subTest(version=version), self.assertRaises(ValueError):
                distribution.light_version_key(version)
        for app in ("../escape", "app/name", "UPPER"):
            with self.assertRaises(ValueError):
                distribution.release_tag(app, "v0.22.5+canary.20261023T070057Z")


if __name__ == "__main__":
    unittest.main()
