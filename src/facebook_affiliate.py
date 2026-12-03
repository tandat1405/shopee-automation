import argparse
import fcntl
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.facebook_affiliate_queue import load_queue
from src.facebook_affiliate_reel import caption_for
from src.facebook_affiliate_state import AffiliateState


PAGE_ID = "807288362468302"
TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_QUEUE = Path("outputs/facebook-reels/facebook-reels.xlsx")
DEFAULT_STATE = Path("data/facebook-affiliate-posted.json")


def current_day() -> str:
    return datetime.now(TIMEZONE).date().isoformat()


def run_queue(items, state: AffiliateState, *, day: str, publisher=None, preview=False, limit=2) -> None:
    available = min(limit, state.slots(day))
    for item in (item for item in items if item.item_id not in state.entries):
        if not available:
            break
        text = f"📍Link mua: {item.affiliate_url}\n{caption_for(item)}"
        if preview:
            media = {"video_url": item.video_url} if item.video_url else {"images": item.image_urls}
            kind = "reel" if item.video_url else "photo"
            print(json.dumps({"item_id": item.item_id, "type": kind, "caption": text, **media}, ensure_ascii=False))
        else:
            # Persist before publishing so an interrupted request cannot silently repeat.
            state.record(item.item_id, day, "needs_review")
            if item.video_url:
                post_id = publisher.publish_reel(text, item.video_url)
                status = "submitted"
            else:
                post_id = publisher.publish_photo_post(text, list(item.image_urls))
                status = "published"
            state.record(item.item_id, day, status, post_id)
            print(f"{item.item_id}: {status} {post_id}")
        available -= 1


def resolve(state: AffiliateState, item_id: str, post_id: str, day: str) -> None:
    entry = state.entries.get(item_id)
    if entry is None or entry["status"] not in {"pending_reel", "needs_review", "submitted"}:
        raise ValueError("Mã sản phẩm chưa có bài chờ xác nhận")
    if not post_id.strip() or any(key != item_id and e["post_id"] == post_id for key, e in state.entries.items()):
        raise ValueError("ID bài Facebook trống hoặc đã được ghi")
    if entry["day"] != day and not state.slots(day):
        raise ValueError("Ngày xác nhận đã đủ 2 bài")
    state.record(item_id, day, "published", post_id)


def main() -> int:
    parser = argparse.ArgumentParser(description="Hàng đợi Facebook Affiliate")
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--limit", type=int, choices=(1, 2), default=2)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="Xem trước hai mục")
    action.add_argument("--publish", action="store_true", help="Đăng Reel hoặc bài ảnh qua Graph API")
    action.add_argument("--confirm", nargs=2, metavar=("ITEM_ID", "POST_ID"))
    args = parser.parse_args()
    try:
        page_id = os.environ.get("FACEBOOK_AFFILIATE_ID", PAGE_ID).strip()
        if not page_id.isascii() or not page_id.isdecimal():
            raise ValueError("FACEBOOK_AFFILIATE_ID phải là Page ID dạng số")
        if not (args.publish or args.confirm):
            run_queue(load_queue(args.queue), AffiliateState(args.state, page_id), day=current_day(), preview=True, limit=args.limit)
            return 0

        args.state.parent.mkdir(parents=True, exist_ok=True)
        lock_path = args.state.with_suffix(args.state.suffix + ".lock")
        with lock_path.open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = AffiliateState(args.state, page_id)
            day = current_day()
            if args.confirm:
                resolve(state, *args.confirm, day)
            else:
                token = os.environ.get("FACEBOOK_AFFILIATE_PAGE_ACCESS_TOKEN", "").strip()
                if not token:
                    raise ValueError(f"Cần FACEBOOK_AFFILIATE_PAGE_ACCESS_TOKEN cho Page {page_id}")
                from src.facebook_client import FacebookAPIError, FacebookClient

                client = FacebookClient(page_id, token)
                try:
                    run_queue(load_queue(args.queue), state, day=day, publisher=client, limit=args.limit)
                except FacebookAPIError as error:
                    raise ValueError(f"{error}. Kiểm tra mục needs_review trước khi xử lý lại.") from error
    except (KeyError, ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
