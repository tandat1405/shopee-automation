import logging
import os

from src.content_generator import ContentGenerator
from src.facebook_client import FacebookAPIError, FacebookClient
from src.product_tracker import ProductTracker
from src.sheets_client import SheetsClient, SheetsError
from src.threads_client import ThreadsAPIError, ThreadsClient
from src.token_checker import TokenChecker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "posted.json")


def publish_pending_facebook(tracker: ProductTracker, facebook: FacebookClient) -> int | None:
    pending = tracker.pending_facebook
    try:
        post_id = facebook.publish_post(pending["content"], pending["image_url"])
    except FacebookAPIError as error:
        logger.error("Facebook post failed for item %s: %s", pending["item_id"], error)
        return 1
    tracker.mark_facebook_posted(post_id)
    logger.info("Posted item %s to Facebook as %s", pending["item_id"], post_id)


def main():
    try:
        TokenChecker().check_and_alert()
    except Exception as e:
        logger.error("TokenChecker failed: %s", e)

    facebook = None
    if "FACEBOOK_PAGE_ID" in os.environ or "FACEBOOK_PAGE_ACCESS_TOKEN" in os.environ:
        page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
        access_token = os.environ.get("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
        if not page_id.isdecimal() or not access_token:
            logger.error("Facebook publishing requires a numeric Page ID and a Page access token")
            return 1
        facebook = FacebookClient(page_id, access_token)
        tracker = ProductTracker(DATA_PATH)
        if tracker.pending_facebook:
            return publish_pending_facebook(tracker, facebook)

    try:
        items = SheetsClient().get_items()
    except SheetsError as e:
        logger.error("Google Sheet error, skipping today: %s", e)
        return

    if facebook is None:
        tracker = ProductTracker(DATA_PATH)
    item = tracker.select_next(items)
    if item is None:
        logger.info("No items available, skipping today")
        return

    try:
        content = ContentGenerator().generate(item)
    except ValueError as e:
        logger.error("Content generation failed: %s", e)
        return

    try:
        post_id = ThreadsClient().publish_post(content, item["image_url"])
    except ThreadsAPIError as e:
        logger.error("Threads post failed: %s", e)
        return

    if facebook is None:
        tracker.mark_posted(item["item_id"], post_id)
    else:
        tracker.mark_posted(
            item["item_id"],
            post_id,
            pending_facebook={"item_id": item["item_id"], "content": content, "image_url": item["image_url"]},
        )
    logger.info("Posted item %s as Threads post %s", item["item_id"], post_id)
    if facebook is not None:
        return publish_pending_facebook(tracker, facebook)


if __name__ == "__main__":
    raise SystemExit(main())
