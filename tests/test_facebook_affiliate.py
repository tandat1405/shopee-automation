import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from src.facebook_affiliate import PAGE_ID, run_queue, resolve
from src.facebook_affiliate_queue import AffiliateItem, load_queue
from src.facebook_affiliate_reel import prepare_reel
from src.facebook_affiliate_state import AffiliateState


class AffiliateTests(unittest.TestCase):
    def test_actual_queue(self):
        items = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))
        self.assertEqual(len(items), 20)
        self.assertEqual(sum(bool(item.video_url) for item in items), 10)
        self.assertTrue(all(item.caption for item in items))
        self.assertTrue(all(len(item.image_urls) == 4 for item in items if not item.video_url))

    def test_reel_caption_separates_affiliate_link(self):
        item = AffiliateItem("1", "Áo dài", "https://shop.example/item", "https://shop.example/affiliate",
                             "📍Link mua: https://shop.example/affiliate\nÁo dài dáng suông.",
                             "https://shop.example/video", ())
        draft = prepare_reel(item)
        self.assertEqual(draft.caption, "Áo dài dáng suông.")
        self.assertEqual(draft.affiliate_url, item.affiliate_url)

    def test_daily_limit_and_unconfirmed_publish(self):
        items = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))
        with TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            state = AffiliateState(path, PAGE_ID)
            publisher = Mock()
            publisher.publish_reel.return_value = "reel-1"
            publisher.publish_photo_post.side_effect = RuntimeError("unknown result")
            with self.assertRaises(RuntimeError):
                run_queue(items, state, day="2026-12-03", publisher=publisher)
            state = AffiliateState(path, PAGE_ID)
            self.assertEqual(state.slots("2026-12-03"), 0)
            self.assertEqual(state.entries[items[1].item_id]["status"], "needs_review")
            run_queue(items, state, day="2026-12-03", publisher=publisher)
            publisher.publish_photo_post.assert_called_once()
            self.assertEqual(publisher.publish_reel.call_args.args[0].splitlines()[0],
                             f"📍Link mua: {items[0].affiliate_url}")
            resolve(state, items[0].item_id, "reel-1", "2026-12-04")
            self.assertEqual(state.slots("2026-12-04"), 1)

    def test_scheduled_run_submits_one_item(self):
        items = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))
        with TemporaryDirectory() as temp:
            state = AffiliateState(Path(temp) / "state.json", PAGE_ID)
            publisher = Mock()
            publisher.publish_reel.return_value = "reel-1"
            run_queue(items, state, day="2026-12-03", publisher=publisher, limit=1)
            self.assertEqual(len(state.entries), 1)
            publisher.publish_reel.assert_called_once()
            publisher.publish_photo_post.assert_not_called()
