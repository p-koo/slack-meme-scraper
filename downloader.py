import json
import os
from dataclasses import asdict
from pathlib import Path

import requests

from models import MemeMetadata, SlackImage

MEMES_DIR = Path("memes")
METADATA_FILE = MEMES_DIR / "metadata.json"


class MemeDownloader:
    def __init__(self, slack_token: str):
        self.slack_token = slack_token
        MEMES_DIR.mkdir(exist_ok=True)
        self.existing = self._load_metadata()

    def _load_metadata(self) -> dict[str, MemeMetadata]:
        if not METADATA_FILE.exists():
            return {}
        try:
            with open(METADATA_FILE) as f:
                items = json.load(f)
            return {
                m["file_id"]: MemeMetadata(**m)
                for m in items
            }
        except (json.JSONDecodeError, KeyError):
            return {}

    def _save_metadata(self) -> None:
        items = [asdict(m) for m in self.existing.values()]
        with open(METADATA_FILE, "w") as f:
            json.dump(items, f, indent=2)

    def download_memes(
        self, classified: list[tuple[SlackImage, dict]]
    ) -> list[MemeMetadata]:
        downloaded = []
        total = len(classified)

        for i, (image, classification) in enumerate(classified, 1):
            if image.file_id in self.existing:
                print(f"  [{i}/{total}] Skipping {image.filename} (already downloaded)")
                downloaded.append(self.existing[image.file_id])
                continue

            print(f"  [{i}/{total}] Downloading {image.filename}...", end=" ")

            ext = image.filetype or image.mimetype.split("/")[-1]
            local_filename = f"{image.file_id}.{ext}"
            local_path = MEMES_DIR / local_filename

            headers = {}
            url = image.file_url
            if self.slack_token and "slack" in url.lower():
                headers["Authorization"] = f"Bearer {self.slack_token}"

            try:
                resp = requests.get(url, headers=headers, timeout=60)
                resp.raise_for_status()
                with open(local_path, "wb") as f:
                    f.write(resp.content)
            except requests.RequestException as e:
                print(f"failed ({e})")
                continue

            meta = MemeMetadata(
                file_id=image.file_id,
                local_filename=local_filename,
                original_filename=image.filename,
                posted_date=image.posted_date.strftime("%Y-%m-%d %H:%M"),
                user_name=image.user_name,
                message_text=image.message_text,
                classification_reason=classification.get("reason", ""),
            )
            self.existing[image.file_id] = meta
            downloaded.append(meta)
            print("done")

        self._save_metadata()
        print(f"  Saved metadata for {len(self.existing)} memes")
        return downloaded
