import csv
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from openpyxl import load_workbook


@dataclass(frozen=True)
class AffiliateItem:
    item_id: str
    name: str
    product_url: str
    affiliate_url: str
    caption: str
    video_url: str
    image_urls: tuple[str, ...]


def load_queue(path: Path) -> list[AffiliateItem]:
    if path.suffix.lower() == ".csv":
        return _load_shopee_csv(path)
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        return _read_rows(workbook["Facebook Reels"].iter_rows(min_row=8, values_only=True))
    finally:
        workbook.close()


def _load_shopee_csv(path: Path) -> list[AffiliateItem]:
    fields = ("Item Id", "Item Name", "Product Link", "Offer Link")
    items = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if missing := set(fields) - set(rows.fieldnames or ()):
            raise ValueError(f"Thiếu cột CSV: {', '.join(sorted(missing))}")
        for row in rows:
            item_id, name, product, affiliate = ((row[field] or "").strip() for field in fields)
            if not item_id.isascii() or not item_id.isdecimal() or not name:
                raise ValueError(f"Dòng {rows.line_num}: thiếu mã hoặc tên sản phẩm")
            for url in (product, affiliate):
                parts = urlsplit(url)
                if parts.scheme != "https" or not parts.hostname:
                    raise ValueError(f"Dòng {rows.line_num}: URL cần dùng HTTPS")
            items.setdefault(item_id, AffiliateItem(item_id, name, product, affiliate, "", "", ()))
    return list(items.values())


def _read_rows(rows) -> list[AffiliateItem]:
    headers = {name: index for index, name in enumerate(next(rows, ())) if name}
    image_headers = ("Link ảnh 1", "Link ảnh 2", "Link ảnh 3", "Link ảnh 4")
    required = {
        "Mã sản phẩm", "Tên sản phẩm", "Link sản phẩm Shopee", "Link affiliate",
        "Nội dung bài", "Link video", *image_headers,
    }
    if missing := required - headers.keys():
        raise ValueError(f"Thiếu cột Excel: {', '.join(sorted(missing))}")

    items = {}
    for number, row in enumerate(rows, 9):
        def get(name):
            index = headers[name]
            return str(row[index] or "").strip() if index < len(row) else ""

        item_id = get("Mã sản phẩm")
        if not item_id and not any(get(name) for name in ("Tên sản phẩm", "Link affiliate", "Link video", *image_headers)):
            continue
        name = get("Tên sản phẩm")
        product_url = get("Link sản phẩm Shopee")
        affiliate_url = get("Link affiliate")
        video_url = get("Link video")
        images = tuple(url for key in image_headers if (url := get(key)))
        if not item_id.isdecimal() or not name or not product_url or not affiliate_url:
            raise ValueError(f"Dòng {number}: thiếu mã, tên hoặc link sản phẩm/affiliate")
        if item_id in items:
            raise ValueError(f"Dòng {number}: trùng mã sản phẩm {item_id}")
        if not video_url and not (3 <= len(images) == len(set(images)) <= 4):
            raise ValueError(f"Dòng {number}: bài thường cần 3–4 ảnh khác nhau")
        for url in (product_url, affiliate_url, video_url, *images):
            if url and (urlsplit(url).scheme != "https" or not urlsplit(url).hostname):
                raise ValueError(f"Dòng {number}: URL cần dùng HTTPS")
        items[item_id] = AffiliateItem(item_id, name, product_url, affiliate_url, get("Nội dung bài"), video_url, images)
    return list(items.values())
