from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class MailboxType(str, Enum):
    RANDOM = "random"
    GMAIL = "gmail"
    MICROSOFT = "microsoft"
    DOMAIN = "domain"


@dataclass(slots=True, frozen=True)
class MailboxInfo:
    email: str
    account: str
    domain: str
    type: str
    time_left: int | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> MailboxInfo:
        return cls(
            email=str(data.get("email", "")),
            account=str(data.get("account", "")),
            domain=str(data.get("domain", "")),
            type=str(data.get("type", "")),
            time_left=data.get("timeLeft"),
        )


@dataclass(slots=True, frozen=True)
class TokenInfo:
    token: str
    expire_time: int

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> TokenInfo:
        return cls(token=str(data["token"]), expire_time=int(data["expireTime"]))

    @property
    def expires_at(self) -> datetime:
        return datetime.fromtimestamp(self.expire_time, tz=timezone.utc)

    def is_expired(self, *, now: float | None = None, leeway: int = 30) -> bool:
        current = datetime.now(tz=timezone.utc).timestamp() if now is None else now
        return current >= self.expire_time - leeway


@dataclass(slots=True, frozen=True)
class MessageSummary:
    message_id: str
    subject: str
    sender: str
    timestamp: int
    recipient: str = ""

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> MessageSummary:
        return cls(
            message_id=str(data.get("messageId", "")),
            subject=str(data.get("subject", "")),
            sender=str(data.get("from", "")),
            timestamp=int(data.get("time", 0)),
            recipient=str(data.get("to", "")),
        )

    @property
    def received_at(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp, tz=timezone.utc)


@dataclass(slots=True, frozen=True)
class InboxSnapshot:
    email: str
    messages: list[MessageSummary]


@dataclass(slots=True, frozen=True)
class SiteConfig:
    domains: list[str]
    gmail_domains: list[str]
    microsoft_domains: list[str]
    reserved_accounts: list[str]
    min_account_length: int
    max_account_length: int


@dataclass(slots=True, frozen=True)
class EmailAttachment:
    filename: str
    content_type: str
    payload: bytes


@dataclass(slots=True, frozen=True)
class ParsedEmail:
    subject: str = ""
    sender: str = ""
    recipient: str = ""
    date: str = ""
    text: str = ""
    html: str = ""
    attachments: list[EmailAttachment] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class MessageContent:
    message_id: str
    subject: str
    sender: str
    sent_at: datetime | None
    sent_at_raw: str
    view_id: str
    view_url: str
    content_url: str
    html: str | None = None
    raw_eml: bytes | None = None
    parsed_eml: ParsedEmail | None = None
