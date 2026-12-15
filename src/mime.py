"""Two shared Facebook/Threads slots per Vietnam calendar day for Mí Mè."""
import json
import logging
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from src.content_generator import ContentGenerator
from src.facebook_client import FacebookAPIRejected, FacebookClient
from src.threads_client import ThreadsClient
from src.token_checker import TokenChecker

VN = ZoneInfo("Asia/Ho_Chi_Minh")
DATA = Path(__file__).resolve().parents[1] / "data"
CATALOG = DATA / "mime.json"
STATE = DATA / "posted.json"


def load_catalog():
    items = json.loads(CATALOG.read_text(encoding="utf-8"))
    for item in items:
        item["item_url"] = f"https://shopee.vn/product/288217441/{item['item_id']}"
    return items


def select_item(items, history, now):
    local = now.astimezone(VN)
    if local.hour < 12:
        return None
    kind = "photo" if local.hour < 19 else "reel"
    today = [r for r in history if datetime.fromisoformat(r["posted_at"]).astimezone(VN).date() == local.date()]
    if len(today) >= 2 or any(r.get("kind", "photo") == kind for r in today):
        return None
    used = {r["item_id"] for r in today}
    last = {r["item_id"]: n for n, r in enumerate(history)}
    available = [i for i in items if i["item_id"] not in used]
    videos = [i for i in available if i["video"]]
    if kind == "reel":
        available = videos
    elif len(videos) == 1:
        available = [i for i in available if not i["video"]]
    if not available:
        raise ValueError(f"No distinct Mí Mè product for {kind}")
    item = min(available, key=lambda i: (last.get(i["item_id"], -1), bool(i["video"])))
    return kind, item


def run_slot(now, path, threads, facebook, generate, sync):
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("pending_facebook"):
        raise RuntimeError("Resolve the previous Facebook post before switching to Mí Mè slots")

    def checkpoint():
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(path)
        sync(path)

    items = load_catalog()
    local = now.astimezone(VN)
    slot = "reel" if local.hour >= 19 else "photo"
    retry = next((r for r in state["posted"] if r.get("status") == "facebook_rejected"
                  and r["kind"] == slot and local.hour >= 12
                  and datetime.fromisoformat(r["posted_at"]).astimezone(VN).date() == local.date()), None)
    threads_error = None
    if retry:
        entry = retry
        kind, caption = entry["kind"], entry["content"]
        item = next(i for i in items if i["item_id"] == entry["item_id"])
    else:
        choice = select_item(items, state["posted"], now)
        if not choice:
            print("Outside posting hours or slot already reserved")
            return
        kind, item = choice
        caption = generate(item)
        entry = dict(item_id=item["item_id"], kind=kind, posted_at=now.isoformat(),
                     status="threads_needs_review", content=caption)
        state["posted"].append(entry)
        # Persist before each external write. Never replay a timed-out publication.
        checkpoint()
        try:
            if kind == "photo":
                entry["threads_post_id"] = threads.publish_gallery(caption, item["images"])
            else:
                entry["threads_post_id"] = threads.publish_video(caption, item["video"])
        except Exception as error:
            entry["threads_status"] = "needs_review"
            threads_error = error
    entry["status"] = "facebook_needs_review"
    checkpoint()
    try:
        if kind == "photo":
            entry["facebook_post_id"] = facebook.publish_photo_post(caption, item["images"])
            entry["status"] = "published"
        else:
            entry["facebook_post_id"] = facebook.publish_reel(caption, item["video"])
            entry["status"] = "submitted"
    except FacebookAPIRejected:
        entry["status"] = "facebook_rejected"
        checkpoint()
        raise
    checkpoint()
    if threads_error is not None:
        raise threads_error
    print(kind, entry["item_id"], entry["status"])


def sync_git(path):
    subprocess.run(["git", "commit", "-m", "Save Mí Mè posting state [skip ci]", "--", str(path)], check=True)
    subprocess.run(["git", "push", "origin", "HEAD:refs/heads/main"], check=True)


def main():
    page_id = os.environ["FACEBOOK_PAGE_ID"].strip()
    if page_id != "1198145666725325":
        raise ValueError("Unexpected Mí Mè Facebook page")
    try:
        TokenChecker().check_and_alert()
    except Exception:
        logging.warning("Token expiry alert unavailable")
    facebook = FacebookClient(page_id, os.environ["FACEBOOK_PAGE_ACCESS_TOKEN"].strip())
    run_slot(datetime.now(timezone.utc), STATE, ThreadsClient(), facebook,
             ContentGenerator().generate, sync_git)


if __name__ == "__main__":
    main()
