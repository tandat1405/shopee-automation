from unittest.mock import Mock, patch

from src.facebook_client import FacebookClient


def test_reel_upload_uses_meta_cdn_endpoint_and_caption():
    responses = []
    for payload in (
        {"video_id": "123", "upload_url": "https://rupload.facebook.com/video-upload/v27.0/123"},
        {"success": True},
        {"success": True, "post_id": "456"},
    ):
        responses.append(Mock(status_code=200, json=Mock(return_value=payload)))

    with patch("src.facebook_client.requests.post", side_effect=responses) as post:
        caption = "📍Link mua: https://s.shopee.vn/example\nÁo dài dáng suông."
        source = "https://video.example/product.mp4"
        assert FacebookClient("789", "test-token").publish_reel(caption, source) == "456"

    start, upload, finish = post.call_args_list
    assert start.kwargs["data"]["upload_phase"] == "start"
    assert upload.args[0].startswith("https://rupload.facebook.com/")
    assert upload.kwargs["headers"]["file_url"] == source
    assert finish.kwargs["data"] == {
        "upload_phase": "finish", "video_id": "123",
        "video_state": "PUBLISHED", "description": caption,
    }
