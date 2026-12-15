import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from src.facebook_affiliate import PAGE_ID, run_queue, resolve
from src.facebook_affiliate_queue import AffiliateItem, load_queue
from src.facebook_affiliate_reel import prepare_reel
from src.facebook_affiliate_state import AffiliateState
from src.facebook_client import FacebookClient, FacebookAPIError


class AffiliateTests(unittest.TestCase):
    def test_failed_remote_reservation_prevents_publishing(self):
        item = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))[0]
        with TemporaryDirectory() as temp:
            sync = Mock(side_effect=OSError("push failed"))
            state = AffiliateState(Path(temp) / "state.json", PAGE_ID, sync=sync)
            publisher = Mock()
            with self.assertRaisesRegex(OSError, "push failed"):
                run_queue([item], state, day="2026-12-04", publisher=publisher)
            sync.assert_called_once_with(state.path)
            publisher.publish_reel.assert_not_called()

    def test_explicit_meta_rejection_releases_reservation_and_allows_retry(self):
        item = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))[0]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            state = AffiliateState(path, PAGE_ID)
            rejected = Mock(status_code=400, json=Mock(return_value={"error": {"code": 190}}))
            with patch("src.facebook_client.requests.post", return_value=rejected):
                with self.assertRaises(FacebookAPIError):
                    run_queue([item], state, day="2026-12-04", publisher=FacebookClient(PAGE_ID, "test"))
            state = AffiliateState(path, PAGE_ID)
            self.assertEqual(state.slots("2026-12-04"), 3)
            publisher = Mock()
            publisher.publish_reel.return_value = "reel-1"
            run_queue([item], state, day="2026-12-04", publisher=publisher)
            publisher.publish_reel.assert_called_once()

    def test_actual_queue(self):
        items = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))
        self.assertTrue(any(item.video_url for item in items))
        self.assertTrue(any(not item.video_url for item in items))
        self.assertTrue(all(item.caption for item in items))
        self.assertTrue(all(3 <= len(set(item.image_urls)) <= 4 for item in items if not item.video_url))

    def test_curated_photos_and_reel_use_single_link_and_caption(self):
        from src.facebook_affiliate_queue import _read_rows
        headers = ["Mã sản phẩm", "Tên sản phẩm", "Link sản phẩm Shopee", "Link affiliate",
                   "Nội dung bài", "Link video", *[f"Link ảnh {n}" for n in range(1, 5)]]
        photos = [f"https://shop.example/{n}" for n in range(3)]
        row = ["1", "Cốc", "https://shopee.vn/product/2/1", "https://s.shopee.vn/a",
               "📍Link mua: https://old.example/a\nCốc sứ in hình.", "", *photos]
        for invalid in (row[:-1], row + [photos[0]]):
            with self.assertRaises(ValueError):
                _read_rows(iter([headers, invalid]))
        reel = ["2", "Ly", "https://shopee.vn/product/2/2", "https://s.shopee.vn/b",
                "Ly giữ nhiệt.", "https://shop.example/video.mp4", *photos]
        items = _read_rows(iter([headers, row, reel]))
        with TemporaryDirectory() as temp:
            publisher, downloader = Mock(), Mock()
            publisher.publish_photo_post.return_value = "photo"
            publisher.publish_reel.return_value = "video"
            run_queue(items, AffiliateState(Path(temp) / "state.json", PAGE_ID),
                      day="2026-12-13", publisher=publisher, downloader=downloader)
            downloader.assert_not_called()
            publisher.publish_photo_post.assert_called_once_with(
                "📍Link mua: https://s.shopee.vn/a\nCốc sứ in hình.", photos)
            publisher.publish_reel.assert_called_once_with(
                "📍Link mua: https://s.shopee.vn/b\nLy giữ nhiệt.", reel[5])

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
            self.assertEqual(state.slots("2026-12-03"), 1)
            self.assertEqual(state.entries[items[1].item_id]["status"], "needs_review")
            publisher.publish_photo_post.side_effect = None
            publisher.publish_photo_post.return_value = "photo-3"
            publisher.publish_reel.return_value = "reel-3"
            run_queue(items, state, day="2026-12-03", publisher=publisher, limit=1)
            self.assertEqual(len(state.entries), 3)
            self.assertEqual(state.slots("2026-12-03"), 0)
            calls = publisher.mock_calls.copy()
            run_queue(items, state, day="2026-12-03", publisher=publisher, limit=1)
            self.assertEqual(publisher.mock_calls, calls)
            self.assertEqual(publisher.publish_reel.call_args_list[0].args[0].splitlines()[0],
                             f"📍Link mua: {items[0].affiliate_url}")
            resolve(state, items[0].item_id, "reel-1", "2026-12-04")
            self.assertEqual(state.slots("2026-12-04"), 2)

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

    def test_alternates_across_runs_and_confirmation(self):
        items = load_queue(Path("outputs/facebook-reels/facebook-reels.xlsx"))
        videos = [i for i in items if i.video_url][:2]
        photos = [i for i in items if not i.video_url][:3]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            state = AffiliateState(path, PAGE_ID)
            state.record("old", "2026-12-14", "submitted", "old-video")
            publisher = Mock()
            publisher.publish_reel.side_effect = ["v1", "v2"]
            publisher.publish_photo_post.side_effect = ["p1", "p2", "p3"]
            for n in range(5):
                day = "2026-12-15" if n < 3 else "2026-12-16"
                state = AffiliateState(path, PAGE_ID)
                run_queue(videos + photos, state, day=day, publisher=publisher, limit=1)
                if n == 1:
                    resolve(state, videos[0].item_id, "confirmed", day)
            self.assertEqual([call[0] for call in publisher.mock_calls],
                             ["publish_photo_post", "publish_reel"] * 2 + ["publish_photo_post"])
