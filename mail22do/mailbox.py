from __future__ import annotations

from typing import TYPE_CHECKING

from .models import (
    InboxSnapshot,
    MailboxInfo,
    MessageContent,
    MessageSummary,
    TokenInfo,
)

if TYPE_CHECKING:
    from .client import Mail22Do


class MailboxSession:
    """Stateful convenience wrapper for one temporary mailbox."""

    def __init__(
        self, client: Mail22Do, info: MailboxInfo, *, redirect: str = ""
    ) -> None:
        self.client = client
        self.info = info
        self.redirect = redirect

    def __repr__(self) -> str:
        return f"MailboxSession(email={self.email!r}, type={self.info.type!r})"

    @property
    def email(self) -> str:
        return self.info.email

    @property
    def account(self) -> str:
        return self.info.account

    @property
    def domain(self) -> str:
        return self.info.domain

    @property
    def type(self) -> str:
        return self.info.type

    @property
    def time_left(self) -> int | None:
        return self.info.time_left

    def login(self) -> str:
        self.redirect = self.client.login(self.email)
        return self.redirect

    def refresh(self) -> MailboxInfo:
        self.info = self.client.account(self.email)
        return self.info

    def change(self) -> MailboxInfo:
        """Rotate to a new random address of the same mailbox type."""
        self.info = self.client.change(self.email)
        self.redirect = ""
        return self.info

    def delay(self) -> int:
        time_left = self.client.delay(self.email)
        self.info = MailboxInfo(
            email=self.info.email,
            account=self.info.account,
            domain=self.info.domain,
            type=self.info.type,
            time_left=time_left,
        )
        return time_left

    def delete(self) -> str:
        return self.client.delete(self.email)

    def token(self, *, refresh: bool = False) -> TokenInfo:
        return self.client.token_for(self.email, refresh=refresh)

    def messages(self, *, lastime: int = 0) -> list[MessageSummary]:
        return self.client.list_messages(self.email, lastime=lastime)

    def wait_messages(
        self,
        *,
        timeout: float = 180,
        interval: float = 5,
        limit: int = 1,
        since: int | None = None,
        subject_contains: str | None = None,
        sender_contains: str | None = None,
    ) -> list[MessageSummary]:
        return self.client.wait_for_messages(
            self.email,
            timeout=timeout,
            interval=interval,
            limit=limit,
            since=since,
            subject_contains=subject_contains,
            sender_contains=sender_contains,
        )

    def inbox_snapshot(self) -> InboxSnapshot:
        return self.client.inbox_snapshot(self.email)

    def message_content(
        self,
        message_id: str,
        *,
        include_html: bool = False,
        include_eml: bool = True,
        parse: bool = True,
    ) -> MessageContent:
        return self.client.get_message(
            message_id,
            include_html=include_html,
            include_eml=include_eml,
            parse=parse,
        )

    def download_message(self, message_id: str) -> bytes:
        content = self.client.content(message_id)
        return self.client.download_eml(content.view_id, referer=content.content_url)

    def delete_message(self, message_id: str) -> bool:
        return self.client.delete_message(message_id)
