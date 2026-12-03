import re
from dataclasses import dataclass

from src.facebook_affiliate_queue import AffiliateItem


@dataclass(frozen=True)
class ReelDraft:
    video_url: str
    caption: str
    affiliate_url: str


def caption_for(item: AffiliateItem) -> str:
    lines = [
        re.sub(r"https?://\S+", "", line, flags=re.IGNORECASE).strip()
        for line in item.caption.splitlines()
        if not re.match(r"^\s*📍?\s*link mua\b", line, flags=re.IGNORECASE)
    ]
    return " ".join(filter(None, lines)) or f"{item.name.rstrip('.!?')}."


def prepare_reel(item: AffiliateItem) -> ReelDraft:
    if not item.video_url:
        raise ValueError("Sản phẩm chưa có URL video")
    return ReelDraft(item.video_url, caption_for(item), item.affiliate_url)
