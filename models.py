from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SlackImage:
    file_id: str
    file_url: str
    filename: str
    mimetype: str
    filetype: str
    message_ts: str
    posted_date: datetime
    user_name: str
    message_text: str
    thumb_url: str = ""


@dataclass
class MemeMetadata:
    file_id: str
    local_filename: str
    original_filename: str
    posted_date: str
    user_name: str
    message_text: str
    classification_reason: str
