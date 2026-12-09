"""Download original Shopee product media into one directory per product."""

import argparse
import hashlib
import json
import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import requests

from src.facebook_affiliate_queue import load_queue


logger = logging.getLogger(__name__)
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "shopee_product_media.cjs"
MEDIA_ROOT = Path("outputs/shopee-media")
PRODUCT_PATH = re.compile(r"(?:/product/|.*-i\.)([0-9]+)[/.]([0-9]+)/?")
MEDIA_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
}


@dataclass(frozen=True)
class Media:
    videos: tuple[Path, ...] = ()
    images: tuple[Path, ...] = ()


def product_ids(url):
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.netloc == "shopee.vn":
        return PRODUCT_PATH.fullmatch(parts.path)
    return None


def _cdn_url(url):
    parts = urlsplit(url)
    domain = parts.hostname or ""
    return parts.scheme == "https" and any(
        domain == suffix or domain.endswith("." + suffix)
        for suffix in ("susercontent.com", "shopeemobile.com", "shopee.vn")
    )


def _discover(url, shop_id, item_id):
    for attempt in range(1, 3):
        try:
            result = subprocess.run(
                ["node", str(SCRIPT), url, shop_id, item_id],
                capture_output=True, text=True, check=True, timeout=35,
            )
            return json.loads(result.stdout)
        except (subprocess.SubprocessError, ValueError, OSError) as error:
            detail = getattr(error, "stderr", "") or str(error)
            logger.warning("%s | đọc Shopee %d/2 | %s", item_id, attempt, detail.strip())
            if isinstance(error, OSError):
                break
    return {}


def _download(url, folder, kind):
    if not _cdn_url(url):
        return None
    limit = (100 if kind == "video" else 10) * 1024 * 1024
    for attempt in range(1, 3):
        temporary = None
        try:
            with requests.get(url, stream=True, timeout=(5, 15), allow_redirects=False) as response:
                response.raise_for_status()
                mime = response.headers.get("Content-Type", "").split(";")[0].lower()
                suffix = MEDIA_TYPES.get(mime)
                if response.status_code != 200 or not suffix or not mime.startswith(f"{kind}/"):
                    raise ValueError(f"HTTP {response.status_code}, Content-Type {mime or 'trống'}")
                digest = hashlib.sha256()
                size = 0
                with NamedTemporaryFile(dir=folder, delete=False) as output:
                    temporary = Path(output.name)
                    for chunk in response.iter_content(128 * 1024):
                        size += len(chunk)
                        if size > limit:
                            raise ValueError("Vượt giới hạn dung lượng")
                        digest.update(chunk)
                        output.write(chunk)
                if not size:
                    raise ValueError("File rỗng")
                destination = folder / f"{kind}_{digest.hexdigest()}{suffix}"
                temporary.replace(destination)
                return destination
        except (requests.RequestException, ValueError, OSError) as error:
            logger.warning("%s | tải %s %d/2 | %s", folder.name, kind, attempt, error)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return None


class ShopeeMediaDownloader:
    def __init__(self, directory=MEDIA_ROOT):
        self.directory = directory

    def __call__(self, item):
        match = product_ids(item.product_url)
        if not match or match[2] != item.item_id:
            logger.warning("%s | link Shopee không khớp mã sản phẩm", item.item_id)
            return Media()
        shop_id, item_id = match.groups()
        urls = _discover(f"https://shopee.vn/product/{shop_id}/{item_id}", shop_id, item_id)
        folder = self.directory / item_id
        if any(urls.values()):
            folder.mkdir(parents=True, exist_ok=True)
        downloaded = {}
        for group, kind in (("videos", "video"), ("images", "image")):
            files = {}
            for url in dict.fromkeys(urls.get(group, [])):
                if path := _download(url, folder, kind):
                    files[path] = None
            downloaded[group] = tuple(files)
        if not any(downloaded.values()):
            for group, kind in (("videos", "video"), ("images", "image")):
                downloaded[group] = tuple(
                    path for path in sorted(folder.glob(f"{kind}_*"))
                    if path.is_file()
                    and re.fullmatch(
                        rf"{kind}_[0-9a-f]{{64}}\.(mp4|jpg|png|webp)", path.name,
                    )
                    and path.stat().st_size
                )
            if any(downloaded.values()):
                logger.info("%s | dùng lại media đã tải", item_id)
        return Media(**downloaded)


def main():
    parser = argparse.ArgumentParser(description="Tải ảnh và video từ CSV Shopee Affiliate")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--output", type=Path, default=MEDIA_ROOT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        items = load_queue(args.csv)
        downloader = ShopeeMediaDownloader(args.output)
        missing = 0
        for item in items:
            media = downloader(item)
            missing += not (media.videos or media.images)
            print(json.dumps({
                "item_id": item.item_id,
                "videos": [str(path) for path in media.videos],
                "images": [str(path) for path in media.images],
            }), flush=True)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(items) - missing}/{len(items)} sản phẩm có media", flush=True)
    return int(bool(missing or not items))


if __name__ == "__main__":
    raise SystemExit(main())
