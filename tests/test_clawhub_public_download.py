"""Exercise the anonymous release check without contacting a registry."""

import json
import unittest
from io import BytesIO
from unittest.mock import Mock, patch
from zipfile import ZipFile

from scripts import verify_clawhub_release as public


class PublicDownloadTests(unittest.TestCase):
    def setUp(self):
        self.files = {"SKILL.md": b"release"}
        self.entry = {"owner": "owner", "slug": "example", "version": "1.2.3", "path": "example"}
        self.listing = {"owner": {"handle": "owner"}, "latestVersion": {"version": "1.2.3"},
                        "skill": {"slug": "example", "tags": {"latest": "1.2.3"}}}

    def archive(self, version="1.2.3", content=b"release"):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("SKILL.md", content)
            archive.writestr("_meta.json", json.dumps({"slug": "example", "version": version}))
        return stream.getvalue()

    def test_public_listing_and_unpinned_download_must_agree(self):
        with patch.object(public, "fetch", side_effect=[json.dumps(self.listing), self.archive()]) as fetch:
            public.verify(self.entry, self.files)
        url = fetch.call_args.args[0]
        self.assertIn("ownerHandle=owner", url)
        self.assertNotIn("version=", url)

    def test_stale_listing_and_wrong_owner_fail_before_download(self):
        for field, detail in [("latestVersion", {"version": "1.2.2"}), ("owner", {"handle": "other"}),
                              ("skill", {"slug": "example", "tags": {"latest": "1.2.2"}})]:
            with self.subTest(field=field), patch.object(public, "fetch",
                    return_value=json.dumps({**self.listing, field: detail})) as fetch:
                with self.assertRaises(ValueError):
                    public.verify(self.entry, self.files)
                fetch.assert_called_once()

    def test_stale_listing_is_retried_with_a_bounded_wait(self):
        wait = Mock()
        with patch.object(
            public,
            "verify",
            side_effect=[public.PublicationNotVisible("stale"), None],
        ) as verify:
            public.verify_with_retry(
                self.entry,
                self.files,
                wait=wait,
                attempts=2,
            )
        self.assertEqual(2, verify.call_count)
        wait.assert_called_once_with(public.PUBLICATION_RETRY_DELAY_SECONDS)

    def test_stale_metadata_and_changed_bytes_fail_even_on_a_current_listing(self):
        for archive in [self.archive(version="1.2.2"), self.archive(content=b"changed")]:
            with patch.object(
                public, "fetch", side_effect=[json.dumps(self.listing), archive]
            ), self.assertRaises(ValueError):
                public.verify(self.entry, self.files)
