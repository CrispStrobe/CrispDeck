"""Review details must never reach Apple with unexpanded secrets."""
import json
import pathlib
import unittest

import review

META = json.loads((pathlib.Path(__file__).resolve().parent / "metadata.json").read_text())
ENV = {"ASC_DEMO_BSKY_HANDLE": "demo.bsky.social", "ASC_DEMO_BSKY_APP_PASSWORD": "aaaa-bbbb",
       "ASC_DEMO_MASTODON_EMAIL": "review@example.org", "ASC_DEMO_MASTODON_PASSWORD": "pw"}


class ReviewDetailTests(unittest.TestCase):
    def test_committed_metadata_holds_no_literal_secrets(self):
        r = META["review"]
        self.assertTrue(r["demoAccountRequired"])
        self.assertEqual(review.placeholders(r), set(ENV))
        self.assertEqual(r["demoAccountPassword"], "${ASC_DEMO_BSKY_APP_PASSWORD}")

    def test_expands_every_placeholder(self):
        attrs = review.attributes(META["review"], ENV)
        self.assertEqual(attrs["demoAccountName"], "demo.bsky.social")
        self.assertEqual(attrs["demoAccountPassword"], "aaaa-bbbb")
        self.assertIn("review@example.org", attrs["notes"])
        self.assertNotIn("${", json.dumps(attrs))
        self.assertLessEqual(len(attrs["notes"]), 4000)  # App Store Connect limit

    def test_ios_notes_and_listing_do_not_offer_threads(self):
        # The iOS app has no Threads sign-in; its notes and copy must not promise it.
        ios = review.attributes(META["review"], ENV, "IOS")
        mac = review.attributes(META["review"], ENV, "MAC_OS")
        self.assertIn("review@example.org", ios["notes"])
        self.assertIn("does not offer Threads", ios["notes"])
        self.assertNotIn("2.4.5", ios["notes"])
        self.assertIn("2.4.5", mac["notes"])
        copy = {**META["app"], **META["app"]["platforms"].get("IOS", {})}
        for key in ("subtitle", "description", "keywords", "promotionalText", "whatsNew"):
            self.assertNotIn("threads", copy[key].replace("into a properly numbered thread", "").lower(), key)

    def test_mac_listing_states_threads_limits(self):
        mac = META["app"]["platforms"]["MAC_OS"]["description"]
        self.assertIn("no home timeline", mac)
        self.assertLessEqual(len(mac), 4000)  # App Store Connect limit

    def test_missing_secret_fails_closed(self):
        env = {k: v for k, v in ENV.items() if k != "ASC_DEMO_MASTODON_PASSWORD"}
        with self.assertRaises(review.MissingSecret):
            review.attributes(META["review"], env)

    def test_env_file_is_parsed_not_executed(self):
        path = pathlib.Path(self.id().replace(".", "_") + ".env")
        try:
            path.write_text('# c\nexport A="x y"\nB=$(touch pwned)\n')
            self.assertEqual(review.read_env_file(path), {"A": "x y", "B": "$(touch pwned)"})
        finally:
            path.unlink()


if __name__ == "__main__":
    unittest.main()
