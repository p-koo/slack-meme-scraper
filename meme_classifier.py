import base64
import json

import requests
from openai import OpenAI

from models import SlackImage

CLASSIFICATION_PROMPT = """Classify this image as either a "meme" or "not_meme".

A MEME is: image macros, funny screenshots, funny tweets, comics, humorous photos with captions, satirical images, shitposts, absurdist humor images.

NOT A MEME is: reaction GIFs, animated emoji, code screenshots, technical diagrams, flowcharts, regular photos (selfies, food, pets without humor), UI screenshots, logos, icons.

Respond with ONLY valid JSON, no other text:
{"classification": "meme" or "not_meme", "confidence": 0.0-1.0, "reason": "brief explanation"}"""


class MemeClassifier:
    def __init__(self, api_key: str, slack_token: str = "", confidence_threshold: float = 0.6):
        self.client = OpenAI(api_key=api_key)
        self.slack_token = slack_token
        self.confidence_threshold = confidence_threshold

    def _download_thumbnail(self, image: SlackImage) -> tuple[bytes, str] | None:
        url = image.thumb_url or image.file_url
        if not url:
            return None

        headers = {}
        if self.slack_token and "slack" in url.lower():
            headers["Authorization"] = f"Bearer {self.slack_token}"

        try:
            resp = requests.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", image.mimetype)
            media_type = content_type.split(";")[0].strip()
            if media_type not in {"image/png", "image/jpeg", "image/gif", "image/webp"}:
                media_type = image.mimetype
            return resp.content, media_type
        except requests.RequestException as e:
            print(f"  Failed to download thumbnail for {image.filename}: {e}")
            return None

    def classify(self, image: SlackImage) -> dict | None:
        result = self._download_thumbnail(image)
        if not result:
            return None

        image_data, media_type = result
        b64 = base64.b64encode(image_data).decode("utf-8")
        data_url = f"data:{media_type};base64,{b64}"

        try:
            resp = self.client.chat.completions.create(
                model="gpt-4o-mini",
                max_tokens=256,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": data_url, "detail": "low"},
                        },
                        {
                            "type": "text",
                            "text": CLASSIFICATION_PROMPT,
                        },
                    ],
                }],
            )

            text = resp.choices[0].message.content.strip()
            # Handle potential markdown code blocks
            if text.startswith("```"):
                text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

            return json.loads(text)
        except (json.JSONDecodeError, IndexError, KeyError) as e:
            print(f"  Failed to parse classification for {image.filename}: {e}")
            return None
        except Exception as e:
            print(f"  Classification API error for {image.filename}: {e}")
            return None

    def classify_batch(self, images: list[SlackImage]) -> list[tuple[SlackImage, dict]]:
        results = []
        total = len(images)

        for i, image in enumerate(images, 1):
            print(f"  [{i}/{total}] Classifying {image.filename}...", end=" ")
            classification = self.classify(image)

            if classification is None:
                print("skipped (error)")
                continue

            label = classification.get("classification", "not_meme")
            confidence = classification.get("confidence", 0)
            reason = classification.get("reason", "")

            if label == "meme" and confidence >= self.confidence_threshold:
                print(f"MEME ({confidence:.0%}) - {reason}")
                results.append((image, classification))
            else:
                print(f"not meme ({confidence:.0%}) - {reason}")

        return results
