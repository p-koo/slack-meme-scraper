import time
from datetime import datetime, timedelta, timezone

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from models import SlackImage

IMAGE_MIMETYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


class SlackScraper:
    def __init__(self, token: str):
        self.client = WebClient(token=token)
        self._user_cache: dict[str, str] = {}

    def _resolve_user(self, user_id: str) -> str:
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        try:
            resp = self.client.users_info(user=user_id)
            profile = resp["user"]["profile"]
            name = profile.get("display_name") or profile.get("real_name") or user_id
            self._user_cache[user_id] = name
            return name
        except SlackApiError:
            self._user_cache[user_id] = user_id
            return user_id

    def find_channel_id(self, channel_name: str) -> str | None:
        cursor = None
        while True:
            kwargs = {"types": "public_channel", "limit": 200}
            if cursor:
                kwargs["cursor"] = cursor
            try:
                resp = self.client.conversations_list(**kwargs)
            except SlackApiError as e:
                if e.response.status_code == 429:
                    retry_after = int(e.response.headers.get("Retry-After", 5))
                    print(f"  Rate limited, waiting {retry_after}s...")
                    time.sleep(retry_after)
                    continue
                raise

            for ch in resp["channels"]:
                if ch["name"] == channel_name:
                    return ch["id"]

            cursor = resp.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
            time.sleep(0.5)

        return None

    def fetch_images(self, channel_name: str, days: int) -> list[SlackImage]:
        print(f"[Scraper] Looking up channel #{channel_name}...")
        channel_id = self.find_channel_id(channel_name)
        if not channel_id:
            print(f"[Scraper] Channel #{channel_name} not found!")
            return []

        print(f"[Scraper] Found channel {channel_id}, fetching last {days} days...")

        now = datetime.now(timezone.utc)
        oldest = max(0, (now - timedelta(days=days)).timestamp())
        latest = now.timestamp()

        messages = self._fetch_all_messages(channel_id, oldest, latest)
        print(f"[Scraper] Fetched {len(messages)} messages")

        images = []
        for msg in messages:
            images.extend(self._extract_images(msg))

        print(f"[Scraper] Found {len(images)} images")
        return images

    def _fetch_all_messages(self, channel_id: str, oldest: float, latest: float) -> list[dict]:
        messages = []
        cursor = None

        while True:
            kwargs = {
                "channel": channel_id,
                "oldest": str(oldest),
                "latest": str(latest),
                "limit": 200,
            }
            if cursor:
                kwargs["cursor"] = cursor

            try:
                resp = self.client.conversations_history(**kwargs)
            except SlackApiError as e:
                if e.response.status_code == 429:
                    retry_after = int(e.response.headers.get("Retry-After", 5))
                    print(f"  Rate limited, waiting {retry_after}s...")
                    time.sleep(retry_after)
                    continue
                raise

            messages.extend(resp.get("messages", []))

            if not resp.get("has_more"):
                break

            cursor = resp.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break

            time.sleep(0.5)

        return messages

    def _extract_images(self, msg: dict) -> list[SlackImage]:
        images = []
        ts = msg.get("ts", "")
        posted = datetime.fromtimestamp(float(ts), tz=timezone.utc) if ts else datetime.now(timezone.utc)
        user_id = msg.get("user", "unknown")
        user_name = self._resolve_user(user_id) if user_id != "unknown" else "unknown"
        text = msg.get("text", "")

        # Extract from files[] (direct uploads)
        for f in msg.get("files", []):
            mime = f.get("mimetype", "")
            if mime not in IMAGE_MIMETYPES:
                continue

            thumb = (
                f.get("thumb_480")
                or f.get("thumb_360")
                or f.get("thumb_160")
                or f.get("url_private")
            )

            images.append(SlackImage(
                file_id=f.get("id", ""),
                file_url=f.get("url_private", ""),
                filename=f.get("name", "unknown"),
                mimetype=mime,
                filetype=f.get("filetype", ""),
                message_ts=ts,
                posted_date=posted,
                user_name=user_name,
                message_text=text,
                thumb_url=thumb or "",
            ))

        # Extract from attachments[] (unfurled links)
        for att in msg.get("attachments", []):
            image_url = att.get("image_url", "")
            if not image_url:
                continue

            # Guess mimetype from URL
            lower = image_url.lower()
            if lower.endswith(".png"):
                mime = "image/png"
            elif lower.endswith(".gif"):
                mime = "image/gif"
            elif lower.endswith(".webp"):
                mime = "image/webp"
            else:
                mime = "image/jpeg"

            ext = mime.split("/")[-1]
            att_id = f"att_{ts}_{hash(image_url) % 100000}"

            thumb = att.get("thumb_url") or image_url

            images.append(SlackImage(
                file_id=att_id,
                file_url=image_url,
                filename=f"attachment.{ext}",
                mimetype=mime,
                filetype=ext,
                message_ts=ts,
                posted_date=posted,
                user_name=user_name,
                message_text=text,
                thumb_url=thumb,
            ))

        return images
