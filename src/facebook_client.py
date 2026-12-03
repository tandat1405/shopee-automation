import json
from urllib.parse import urlsplit

import requests


class FacebookAPIError(Exception):
    pass


class FacebookClient:
    BASE_URL = "https://graph.facebook.com/v27.0"

    def __init__(self, page_id: str, access_token: str):
        self._page_id = page_id
        self._access_token = access_token

    def publish_post(self, text: str, image_url: str) -> str:
        if image_url.strip():
            edge = "photos"
            data = {"url": image_url, "caption": text}
        else:
            edge = "feed"
            data = {"message": text}

        return self._post(edge, data)

    def publish_photo_post(self, text: str, image_urls: list[str]) -> str:
        if len(image_urls) != 4 or len(set(image_urls)) != 4 or not all(image_urls):
            raise ValueError("Facebook affiliate posts require four distinct images")
        photo_ids = [
            self._post("photos", {"url": url, "published": "false", "temporary": "true"})
            for url in image_urls
        ]
        data = {"message": text}
        for index, photo_id in enumerate(photo_ids):
            data[f"attached_media[{index}]"] = json.dumps({"media_fbid": photo_id})
        return self._post("feed", data)

    def _post(self, edge: str, data: dict) -> str:
        payload = self._graph_post(edge, data)
        post_id = payload.get("post_id") or payload.get("id")
        if not post_id:
            raise FacebookAPIError("Facebook response did not include a post or photo ID")
        return post_id

    def publish_reel(self, text: str, video_url: str) -> str:
        session = self._graph_post("video_reels", {"upload_phase": "start"})
        upload_url = session.get("upload_url", "")
        video_id = session.get("video_id")
        host = urlsplit(upload_url)
        if not video_id or host.scheme != "https" or host.netloc != "rupload.facebook.com":
            raise FacebookAPIError("Facebook returned an invalid Reel upload session")
        uploaded = self._request(upload_url, None, {
            "Authorization": f"OAuth {self._access_token}", "file_url": video_url,
        })
        if not uploaded.get("success"):
            raise FacebookAPIError(f"Facebook did not accept Reel upload {video_id}")
        finished = self._graph_post("video_reels", {
            "upload_phase": "finish", "video_id": video_id,
            "video_state": "PUBLISHED", "description": text,
        })
        if not finished.get("success"):
            raise FacebookAPIError(f"Facebook did not accept Reel publication {video_id}")
        return finished.get("post_id") or str(video_id)

    def _graph_post(self, edge: str, data: dict) -> dict:
        return self._request(
            f"{self.BASE_URL}/{self._page_id}/{edge}", data,
            {"Authorization": f"Bearer {self._access_token}"},
        )

    def _request(self, url: str, data: dict | None, headers: dict) -> dict:
        try:
            response = requests.post(
                url,
                data=data,
                headers=headers,
                timeout=30,
                allow_redirects=False,
            )
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise FacebookAPIError(f"Facebook request failed ({type(error).__name__})") from None

        if not isinstance(payload, dict):
            raise FacebookAPIError(f"Unexpected Facebook response (HTTP {response.status_code})")
        if not 200 <= response.status_code < 300 or "error" in payload:
            error_code = (payload.get("error") or {}).get("code")
            raise FacebookAPIError(f"Facebook rejected the post (HTTP {response.status_code}, code {error_code})")
        return payload
