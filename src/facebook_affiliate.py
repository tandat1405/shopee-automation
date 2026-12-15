import argparse
import fcntl
import json
import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.facebook_affiliate_queue import load_queue
from src.facebook_affiliate_reel import caption_for
from src.facebook_affiliate_state import DAILY_POST_LIMIT, AffiliateState
from src.facebook_client import FacebookAPIError, FacebookAPIRejected, FacebookClient, FacebookReelUploadRejected
from src.shopee_media import Media, ShopeeMediaDownloader


PAGE_ID = "807288362468302"
TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_QUEUE = Path("outputs/facebook-reels/facebook-reels.xlsx")
DEFAULT_STATE = Path("data/facebook-affiliate-posted.json")
logger = logging.getLogger(__name__)


def current_day() -> str:
    return datetime.now(TIMEZONE).date().isoformat()


def run_queue(items, state: AffiliateState, *, day: str, publisher=None, preview=False, limit=2, downloader=None) -> None:
    available = min(limit, state.slots(day))
    pending = [i for i in items if i.item_id not in state.entries]
    last = next((e for e in reversed(state.entries.values()) if e["status"] != "needs_review"), {})
    previous = last.get("kind")
    if last and not previous:
        previous = "photo" if last["status"] == "published" else "reel"
    cache = {}
    while available and pending:
        # Prefer photo-only products so mixed media stays available for Reel slots.
        if previous:
            pending.sort(key=lambda i: bool(i.video_url) == (previous == "reel"))
        for item in pending:
            if item.item_id not in cache:
                cache[item.item_id] = (downloader(item) if downloader and not
                                       (item.video_url or item.image_urls) else Media())
            downloaded = cache[item.item_id]
            video = item.video_url or next(iter(downloaded.videos), None)
            images = list(downloaded.images[:4] or item.image_urls)
            if previous == "reel":
                video = None
            if video or (images and previous != "photo"):
                break
        else:
            logger.warning("Không có media phù hợp cho lượt tiếp theo sau %s", previous)
            break
        pending.remove(item)
        kind = "reel" if video else "photo"
        text = f"📍Link mua: {item.affiliate_url}\n{caption_for(item)}"
        if preview:
            media = {"video_url": str(video)} if video else {"images": list(map(str, images))}
            print(json.dumps({"item_id": item.item_id, "type": kind, "caption": text, **media}, ensure_ascii=False))
        else:
            # Persist before publishing so an interrupted request cannot silently repeat.
            state.record(item.item_id, day, "needs_review", kind=kind)
            try:
                post_id, status = publish_media(publisher, text, video, images if previous != "photo" else [])
            except FacebookAPIRejected:
                state.release(item.item_id)
                raise
            kind = "reel" if status == "submitted" else "photo"
            state.record(item.item_id, day, status, post_id, kind=kind)
            print(f"{item.item_id}: {status} {post_id}")
        previous = kind
        available -= 1


def publish_media(publisher, text, video, images):
    if video:
        try:
            return publisher.publish_reel(text, video), "submitted"
        except FacebookReelUploadRejected as error:
            if not images:
                raise
            logger.warning("Meta từ chối tải video, chuyển sang ảnh | %s", error)
    return publisher.publish_photo_post(text, images), "published"


def resolve(state: AffiliateState, item_id: str, post_id: str, day: str) -> None:
    entry = state.entries.get(item_id)
    if entry is None or entry["status"] not in {"pending_reel", "needs_review", "submitted"}:
        raise ValueError("Mã sản phẩm chưa có bài chờ xác nhận")
    if not post_id.strip() or any(key != item_id and e["post_id"] == post_id for key, e in state.entries.items()):
        raise ValueError("ID bài Facebook trống hoặc đã được ghi")
    if entry["day"] != day and not state.slots(day):
        raise ValueError(f"Ngày xác nhận đã đủ {DAILY_POST_LIMIT} bài")
    state.record(item_id, day, "published", post_id)


def sync_git_state(path: Path) -> None:
    subprocess.run(["git", "add", "--", str(path)], check=True)
    subprocess.run(
        ["git", "-c", "user.name=github-actions[bot]",
         "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
         "commit", "--only", "-m", "Save Facebook Affiliate state [skip ci]", "--", str(path)],
        check=True,
    )
    subprocess.run(["git", "push", "origin", "HEAD:refs/heads/main"], check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Hàng đợi Facebook Affiliate")
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--limit", type=int, choices=range(1, DAILY_POST_LIMIT + 1), default=2)
    parser.add_argument("--sync-git-state", action="store_true", help="Push each state change to origin/main")
    parser.add_argument("--download-media", action="store_true", help="Tìm media trên Shopee cho mục chưa có video và ảnh")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="Xem trước hai mục")
    action.add_argument("--publish", action="store_true", help="Đăng Reel hoặc bài ảnh qua Graph API")
    action.add_argument("--confirm", nargs=2, metavar=("ITEM_ID", "POST_ID"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    downloader = ShopeeMediaDownloader() if args.download_media or args.queue.suffix.lower() == ".csv" else None
    if args.sync_git_state and not args.publish:
        parser.error("--sync-git-state requires --publish")
    try:
        page_id = os.environ.get("FACEBOOK_AFFILIATE_ID", PAGE_ID).strip()
        if not page_id.isascii() or not page_id.isdecimal():
            raise ValueError("FACEBOOK_AFFILIATE_ID phải là Page ID dạng số")
        if not (args.publish or args.confirm):
            run_queue(load_queue(args.queue), AffiliateState(args.state, page_id), day=current_day(),
                      preview=True, limit=args.limit, downloader=downloader)
            return 0

        args.state.parent.mkdir(parents=True, exist_ok=True)
        lock_path = args.state.with_suffix(args.state.suffix + ".lock")
        with lock_path.open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = AffiliateState(args.state, page_id, sync=sync_git_state if args.sync_git_state else None)
            day = current_day()
            if args.confirm:
                resolve(state, *args.confirm, day)
            else:
                token = os.environ.get("FACEBOOK_AFFILIATE_PAGE_ACCESS_TOKEN", "").strip()
                if not token:
                    raise ValueError(f"Cần FACEBOOK_AFFILIATE_PAGE_ACCESS_TOKEN cho Page {page_id}")
                client = FacebookClient(page_id, token)
                try:
                    run_queue(load_queue(args.queue), state, day=day, publisher=client,
                              limit=args.limit, downloader=downloader)
                except FacebookAPIRejected as error:
                    raise ValueError(f"{error}. Mục được giữ lại để thử lại.") from error
                except FacebookAPIError as error:
                    raise ValueError(f"{error}. Kiểm tra mục needs_review trước khi xử lý lại.") from error
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
