import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from templates.portable import ASSET_PREFIX, build_bundle, unpack_bundle


class PortableTemplateTests(unittest.TestCase):
    def test_round_trip_embeds_and_rebases_local_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "picture.png"
            image.write_bytes(b"example image")
            template = {
                "name": "Example",
                "layouts": {"layouts": [{"image": "/app_data/images/picture.png"}]},
                "assets": {"thumbnail": "/app_data/images/picture.png",
                           "source": "https://example.org/image.png"},
            }
            original = copy.deepcopy(template)
            bundle = build_bundle(template, lambda _: str(image))
            self.assertEqual(template, original)
            self.assertEqual(len(bundle["files"]), 1)
            self.assertTrue(bundle["template"]["assets"]["thumbnail"].startswith(ASSET_PREFIX))
            fields, files = unpack_bundle(bundle, lambda name: "/app_data/new/" + name)
            name = next(iter(files))
            self.assertEqual(files[name], b"example image")
            self.assertEqual(fields["assets"]["thumbnail"], "/app_data/new/" + name)
            self.assertEqual(fields["layouts"]["layouts"][0]["image"], "/app_data/new/" + name)
            self.assertEqual(fields["assets"]["source"], "https://example.org/image.png")

    def test_only_configured_origins_are_embedded(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "picture.png"
            image.write_bytes(b"image")
            template = {"name": "Example", "assets": {
                "local": "https://presenton.example/static/picture.png",
                "remote": "https://other.example/static/picture.png",
            }}
            bundle = build_bundle(template, lambda _: str(image), ("https://presenton.example",))
            self.assertTrue(bundle["template"]["assets"]["local"].startswith(ASSET_PREFIX))
            self.assertEqual(bundle["template"]["assets"]["remote"], template["assets"]["remote"])

    def test_missing_local_asset_fails_export(self):
        with self.assertRaisesRegex(ValueError, "could not be found"):
            build_bundle({"name": "Example", "assets": {"thumbnail": "/app_data/missing.png"}}, lambda _: None)

    def test_invalid_or_missing_asset_fails_import(self):
        bundle = build_bundle({"name": "Example", "layouts": {"layouts": [{"image": ASSET_PREFIX + "missing"}]}}, lambda _: None)
        with self.assertRaisesRegex(ValueError, "missing asset"):
            unpack_bundle(bundle, lambda name: name)
        bundle["files"] = {"../bad.png": "YWJj"}
        with self.assertRaisesRegex(ValueError, "asset name"):
            unpack_bundle(bundle, lambda name: name)

    def test_rejects_unknown_versions_and_oversized_assets(self):
        with self.assertRaisesRegex(ValueError, "format or version"):
            unpack_bundle({"format": "presenton-template", "version": 2}, lambda name: name)
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "picture.png"
            image.write_bytes(b"12345")
            with patch("templates.portable.MAX_ASSET_BYTES", 4):
                with self.assertRaisesRegex(ValueError, "64 MB limit"):
                    build_bundle({"assets": {"image": "/app_data/picture.png"}}, lambda _: str(image))


if __name__ == "__main__":
    unittest.main()
