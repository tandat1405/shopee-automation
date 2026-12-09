from pathlib import Path
from unittest.mock import Mock

from src.facebook_affiliate import PAGE_ID, run_queue
from src.facebook_affiliate_queue import AffiliateItem, load_queue
from src.facebook_affiliate_state import AffiliateState
from src.shopee_media import Media


def test_csv_preserves_product_and_offer_links(tmp_path):
    source = tmp_path / "products.csv"
    source.write_text(
        "\ufeffItem Id,Item Name,Product Link,Offer Link\n"
        '123,"Tai nghe, Bluetooth",https://shopee.vn/product/456/123,https://s.shopee.vn/example\n',
        encoding="utf-8",
    )
    item, = load_queue(source)
    assert (item.item_id, item.name, item.affiliate_url) == (
        "123", "Tai nghe, Bluetooth", "https://s.shopee.vn/example",
    )


def test_queue_uses_downloaded_video_then_images(tmp_path):
    video = tmp_path / "video.mp4"
    image = tmp_path / "cover.jpg"
    items = [
        AffiliateItem(str(i), "Tai nghe", f"https://shopee.vn/product/456/{i}",
                      "https://s.shopee.vn/example", "", "", ())
        for i in (1, 2, 3)
    ]
    downloader = Mock(side_effect=[Media((video,), (image,)), Media((), (image,)), Media()])
    publisher = Mock()
    publisher.publish_reel.return_value = "reel-id"
    publisher.publish_photo_post.return_value = "photo-id"
    state = AffiliateState(Path(tmp_path / "state.json"), PAGE_ID)
    run_queue(items, state, day="2026-12-09", publisher=publisher, limit=3, downloader=downloader)

    assert publisher.publish_reel.call_args.args[1] == video
    assert publisher.publish_photo_post.call_args.args[1] == [image]
    assert [entry["status"] for entry in state.entries.values()] == ["submitted", "published"]


def test_downloader_retries_failed_video_and_deduplicates_images(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    import requests

    from src import shopee_media

    item = AffiliateItem("123", "Tai nghe", "https://shopee.vn/product/456/123",
                         "https://s.shopee.vn/example", "", "", ())
    video = "https://down-vn.vod.susercontent.com/example.mp4"
    image = "https://down-vn.img.susercontent.com/file/image"
    mirror = "https://down-vn.img.susercontent.com/file/mirror"
    monkeypatch.setattr(shopee_media, "_discover", lambda *args: {
        "videos": [video], "images": [image, image, mirror],
    })

    def response(url, **kwargs):
        if url == video:
            raise requests.ConnectionError("unavailable")
        result = MagicMock(status_code=200, headers={"Content-Type": "image/jpeg"})
        result.__enter__.return_value = result
        result.iter_content.return_value = iter([b"same image bytes"])
        return result

    get = Mock(side_effect=response)
    monkeypatch.setattr(shopee_media.requests, "get", get)
    media = shopee_media.ShopeeMediaDownloader(tmp_path)(item)

    assert not media.videos
    cover, = media.images
    assert cover.read_bytes() == b"same image bytes"
    assert list((tmp_path / "123").iterdir()) == [cover]
    assert [call.args[0] for call in get.call_args_list] == [video, video, image, mirror]
    monkeypatch.setattr(shopee_media, "_discover", lambda *args: {})
    assert shopee_media.ShopeeMediaDownloader(tmp_path)(item) == media


def test_queue_falls_back_after_explicit_reel_upload_rejection(tmp_path):
    from src.facebook_client import FacebookReelUploadRejected

    item = AffiliateItem("123", "Tai nghe", "https://shopee.vn/product/456/123",
                         "https://s.shopee.vn/example", "", "", ())
    video = tmp_path / "media.mp4"
    photo = tmp_path / "product.jpg"
    publisher = Mock()
    publisher.publish_reel.side_effect = FacebookReelUploadRejected("upload rejected")
    publisher.publish_photo_post.return_value = "photo-id"
    state = AffiliateState(tmp_path / "state.json", PAGE_ID)

    run_queue([item], state, day="2026-12-09", publisher=publisher,
              downloader=lambda _: Media((video,), (photo,)))

    assert publisher.publish_photo_post.call_args.args[1] == [photo]
    assert state.entries["123"]["status"] == "published"


def test_downloaded_files_are_sent_to_meta_as_binary(tmp_path, monkeypatch):
    from src import facebook_client

    calls = []

    def post(url, *, data, headers, files=None, **kwargs):
        if url.startswith("https://rupload.facebook.com/"):
            calls.append((data.read(), headers["offset"], headers["file_size"]))
            payload = {"success": True}
        elif url.endswith("/photos"):
            calls.append(files["source"].read())
            payload = {"id": "image-id"}
        elif url.endswith("/feed"):
            payload = {"id": "photo-post-id"}
        elif data["upload_phase"] == "start":
            payload = {"video_id": "123", "upload_url": "https://rupload.facebook.com/video/123"}
        else:
            payload = {"success": True, "post_id": "reel-id"}
        return Mock(status_code=200, json=Mock(return_value=payload))

    monkeypatch.setattr(facebook_client.requests, "post", post)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"video")
    image = tmp_path / "image.jpg"
    image.write_bytes(b"image")
    client = facebook_client.FacebookClient(PAGE_ID, "test-token")

    assert client.publish_reel("caption", video) == "reel-id"
    assert client.publish_photo_post("caption", [image]) == "photo-post-id"
    assert calls == [(b"video", "0", "5"), b"image"]
