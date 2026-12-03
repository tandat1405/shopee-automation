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

        try:
            response = requests.post(
                f"{self.BASE_URL}/{self._page_id}/{edge}",
                data=data,
                headers={"Authorization": f"Bearer {self._access_token}"},
                timeout=30,
            )
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise FacebookAPIError(f"Facebook request failed ({type(error).__name__})") from None

        if not isinstance(payload, dict):
            raise FacebookAPIError(f"Unexpected Facebook response (HTTP {response.status_code})")
        if not 200 <= response.status_code < 300 or "error" in payload:
            error_code = (payload.get("error") or {}).get("code")
            raise FacebookAPIError(f"Facebook rejected the post (HTTP {response.status_code}, code {error_code})")
        post_id = payload.get("post_id") or payload.get("id")
        if not post_id:
            raise FacebookAPIError("Facebook response did not include a post or photo ID")
        return post_id
