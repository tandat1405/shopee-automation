import os
import time

import requests


class ThreadsAPIError(Exception):
    pass


class ThreadsClient:
    BASE_URL = "https://graph.threads.net/v1.0"
    MAX_POLL_ATTEMPTS = 10
    POLL_INTERVAL = 3
    RETRY_DELAY = 5

    def __init__(self):
        self._access_token = os.environ["THREADS_ACCESS_TOKEN"]
        self._user_id = os.environ["THREADS_USER_ID"]

    def publish_post(self, text: str, image_url: str) -> str:
        try:
            return self._do_publish(text, image_url)
        except ThreadsAPIError:
            time.sleep(self.RETRY_DELAY)
            return self._do_publish(text, image_url)

    def _do_publish(self, text: str, image_url: str) -> str:
        container_id = self._create_container(text, image_url)
        self._poll_container(container_id)
        return self._publish(container_id)

    def _create_container(self, text: str, image_url: str) -> str:
        params = {"text": text}
        if image_url and image_url.strip():
            params["media_type"] = "IMAGE"
            params["image_url"] = image_url
        else:
            params["media_type"] = "TEXT"
        response = self._post(f"/{self._user_id}/threads", params)
        if "error" in response or "id" not in response:
            raise ThreadsAPIError(f"Container creation failed: {response}")
        return response["id"]

    def _media_container(self, **params) -> str:
        result = self._post(f"/{self._user_id}/threads", params)
        if not result.get("id"):
            raise ThreadsAPIError("Media container creation failed")
        self._poll_container(result["id"], attempts=60)
        return result["id"]

    def publish_gallery(self, text: str, images: list[str]) -> str:
        children = [
            self._media_container(media_type="IMAGE", image_url=url, is_carousel_item="true")
            for url in images
        ]
        parent = self._media_container(media_type="CAROUSEL", children=",".join(children), text=text)
        return self._publish(parent)

    def publish_video(self, text: str, url: str) -> str:
        container = self._media_container(media_type="VIDEO", video_url=url, text=text)
        return self._publish(container)

    def _poll_container(self, container_id: str, *, attempts=None) -> None:
        for _ in range(attempts or self.MAX_POLL_ATTEMPTS):
            response = self._get(
                f"/{container_id}",
                {"fields": "status,error_message"},
            )
            status = response.get("status")
            if status == "FINISHED":
                return
            if status == "ERROR":
                raise ThreadsAPIError(f"Container error: {response.get('error_message')}")
            time.sleep(self.POLL_INTERVAL)
        raise ThreadsAPIError("Container polling timed out")

    def _publish(self, container_id: str) -> str:
        response = self._post(
            f"/{self._user_id}/threads_publish",
            {"creation_id": container_id},
        )
        if "error" in response or "id" not in response:
            raise ThreadsAPIError(f"Publish failed: {response}")
        return response["id"]

    def _post(self, path: str, params: dict) -> dict:
        merged = {**params, "access_token": self._access_token}
        try:
            resp = requests.post(f"{self.BASE_URL}{path}", params=merged, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            raise ThreadsAPIError(f"Threads POST failed: {type(e).__name__}") from None

    def _get(self, path: str, params: dict) -> dict:
        merged = {**params, "access_token": self._access_token}
        try:
            resp = requests.get(f"{self.BASE_URL}{path}", params=merged, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            raise ThreadsAPIError(f"Threads GET failed: {type(e).__name__}") from None
