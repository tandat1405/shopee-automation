from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

import requests


class FacebookAPIError(Exception):
    pass


class FacebookAPIRejected(FacebookAPIError):
    pass


class FacebookReelUploadRejected(FacebookAPIRejected):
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

    def publish_photo_post(self, text: str, image_urls: list[str | Path]) -> str:
        if not 1 <= len(image_urls) <= 4 or len(set(image_urls)) != len(image_urls) or not all(image_urls):
            raise ValueError("Facebook affiliate posts require one to four distinct images")
        photo_ids = []
        for image in image_urls:
            data = {"published": "false", "temporary": "true"}
            if isinstance(image, Path):
                with image.open("rb") as source:
                    photo_ids.append(self._post("photos", data, files={"source": source}))
            else:
                photo_ids.append(self._post("photos", {**data, "url": image}))
        data = {"message": text}
        for index, photo_id in enumerate(photo_ids):
            data[f"attached_media[{index}]"] = json.dumps({"media_fbid": photo_id})
        return self._post("feed", data)

    def _post(self, edge: str, data: dict, **kwargs) -> str:
        payload = self._graph_post(edge, data, **kwargs)
        post_id = payload.get("post_id") or payload.get("id")
        if not post_id:
            raise FacebookAPIError("Facebook response did not include a post or photo ID")
        return post_id

    def publish_reel(self, text: str, video_url: str | Path) -> str:
        session = self._graph_post("video_reels", {"upload_phase": "start"})
        upload_url = session.get("upload_url", "")
        video_id = session.get("video_id")
        host = urlsplit(upload_url)
        if not video_id or host.scheme != "https" or host.netloc != "rupload.facebook.com":
            raise FacebookAPIError("Facebook returned an invalid Reel upload session")
        headers = {"Authorization": f"OAuth {self._access_token}"}
        try:
            if isinstance(video_url, Path):
                with video_url.open("rb") as source:
                    uploaded = self._request(upload_url, source, {
                        **headers,
                        "offset": "0",
                        "file_size": str(video_url.stat().st_size),
                        "Content-Type": "application/octet-stream",
                    })
            else:
                uploaded = self._request(upload_url, None, {**headers, "file_url": video_url})
        except FacebookAPIRejected as error:
            raise FacebookReelUploadRejected(str(error)) from error
        if not uploaded.get("success"):
            raise FacebookAPIError(f"Facebook did not accept Reel upload {video_id}")
        finished = self._graph_post("video_reels", {
            "upload_phase": "finish", "video_id": video_id,
            "video_state": "PUBLISHED", "description": text,
        })
        if not finished.get("success"):
            raise FacebookAPIError(f"Facebook did not accept Reel publication {video_id}")
        return finished.get("post_id") or str(video_id)

    def _graph_post(self, edge: str, data: dict, **kwargs) -> dict:
        return self._request(
            f"{self.BASE_URL}/{self._page_id}/{edge}", data,
            {"Authorization": f"Bearer {self._access_token}"},
            **kwargs,
        )

    def _request(self, url: str, data, headers: dict, **kwargs) -> dict:
        try:
            response = requests.post(
                url,
                data=data,
                headers=headers,
                timeout=30,
                allow_redirects=False,
                **kwargs,
            )
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise FacebookAPIError(f"Facebook request failed ({type(error).__name__})") from None

        if not isinstance(payload, dict):
            raise FacebookAPIError(f"Unexpected Facebook response (HTTP {response.status_code})")
        if not 200 <= response.status_code < 300 or "error" in payload:
            error = payload.get("error")
            error_code = error.get("code") if isinstance(error, dict) else None
            message = f"Facebook request failed (HTTP {response.status_code}, code {error_code})"
            if response.status_code in {400, 401, 403, 404} and error_code is not None and not error.get("is_transient"):
                raise FacebookAPIRejected(message)
            raise FacebookAPIError(message)
        return payload
