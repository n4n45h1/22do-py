from __future__ import annotations

import json
import time
from typing import Any

import pytest

from mail22do import APIError, Mail22Do, MailboxType, MessageSummary


class FakeResponse:
    def __init__(
        self,
        payload: dict[str, Any] | None = None,
        *,
        status_code: int = 200,
        text: str = "",
        content: bytes = b"",
        content_type: str = "application/json; charset=utf-8",
    ) -> None:
        self.payload = payload
        self.status_code = status_code
        self.text = (
            text if text else (json.dumps(payload) if payload is not None else "")
        )
        self.content = content or self.text.encode()
        self.headers = {"content-type": content_type}
        self.url = "https://22.do/"

    def json(self) -> dict[str, Any]:
        if self.payload is None:
            raise ValueError("no json")
        return self.payload


class FakeSession:
    def __init__(self) -> None:
        self.posts: list[dict[str, Any]] = []
        self.gets: list[dict[str, Any]] = []
        self.post_handler = None
        self.get_handler = None

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.posts.append({"url": url, **kwargs})
        if self.post_handler:
            return self.post_handler(url, **kwargs)
        return FakeResponse({"status": True, "msg": "success", "data": {}})

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.gets.append({"url": url, **kwargs})
        if self.get_handler:
            return self.get_handler(url, **kwargs)
        return FakeResponse(
            status_code=200, text="<html></html>", content_type="text/html"
        )


def test_generate_uses_internal_endpoint() -> None:
    session = FakeSession()

    def post_handler(url: str, **kwargs: Any) -> FakeResponse:
        assert url == "https://22.do/action/mailbox/gmail"
        assert kwargs["json"] == {"type": "random"}
        return FakeResponse(
            {
                "status": True,
                "msg": "success",
                "data": {
                    "email": "user@gmail.com",
                    "account": "user",
                    "domain": "gmail.com",
                    "type": "gmail",
                },
            }
        )

    session.post_handler = post_handler
    client = Mail22Do(session=session, warmup=False)
    info = client.generate(MailboxType.GMAIL)
    assert info.email == "user@gmail.com"
    assert info.type == "gmail"


def test_post_action_accepts_mailbox_prefix() -> None:
    session = FakeSession()
    client = Mail22Do(session=session, warmup=False)
    client.post_action("mailbox/login", {"email": "me@example.com"})
    assert session.posts[0]["url"] == "https://22.do/action/mailbox/login"


def test_apply_token_and_list_messages() -> None:
    session = FakeSession()
    calls: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def post_handler(url: str, **kwargs: Any) -> FakeResponse:
        calls.append((url, kwargs["json"], kwargs["headers"]))
        if url.endswith("/applyToken"):
            return FakeResponse(
                {
                    "status": True,
                    "data": {"token": "jwt-token", "expireTime": 4102444800},
                }
            )
        if url.endswith("/message"):
            return FakeResponse(
                {
                    "status": True,
                    "data": [
                        {
                            "messageId": "m1",
                            "subject": "Hello",
                            "from": "sender@example.com",
                            "time": 123,
                            "to": "me@example.com",
                        }
                    ],
                }
            )
        raise AssertionError(url)

    session.post_handler = post_handler
    client = Mail22Do(session=session, warmup=False)
    messages = client.list_messages("me@example.com", lastime=10)
    assert messages == [
        MessageSummary(
            message_id="m1",
            subject="Hello",
            sender="sender@example.com",
            timestamp=123,
            recipient="me@example.com",
        )
    ]
    assert calls[1][1] == {"email": "me@example.com", "lastime": 10}
    assert calls[1][2]["Authorization"] == "Bearer jwt-token"


def test_action_error_raises_api_error() -> None:
    session = FakeSession()
    session.post_handler = lambda *_args, **_kwargs: FakeResponse(
        {"status": False, "msg": "Invalid uuid"}
    )
    client = Mail22Do(session=session, warmup=False)
    with pytest.raises(APIError, match="Invalid uuid"):
        client.apply_token("me@example.com", uuid="bad")


def test_download_eml_posts_view_id() -> None:
    session = FakeSession()

    def post_handler(url: str, **kwargs: Any) -> FakeResponse:
        assert url == "https://22.do/action/mailbox/download"
        assert kwargs["json"] == {"viewId": "view-token"}
        return FakeResponse(
            content=b"Subject: x\r\n\r\nbody", content_type="message/rfc822"
        )

    session.post_handler = post_handler
    client = Mail22Do(session=session, warmup=False)
    assert (
        client.download_eml("https://22.do/view/view-token")
        == b"Subject: x\r\n\r\nbody"
    )


def test_wait_for_messages_includes_same_second_arrival() -> None:
    client = Mail22Do(session=FakeSession(), warmup=False)
    batches = [
        [MessageSummary("initial", "noise", "other", 100)],
        [
            MessageSummary("initial", "noise", "other", 100),
            MessageSummary("new", "verify", "a@example.com", 100),
        ],
    ]

    def list_messages(
        _email: str, *, lastime: int = 0, token: object = None
    ) -> list[MessageSummary]:
        if not batches:
            return []
        if lastime == 0:
            return batches.pop(0)
        assert lastime == 99
        return batches.pop(0)

    client.list_messages = list_messages  # type: ignore[method-assign]
    found = client.wait_for_messages("me@example.com", interval=0.01, timeout=1)
    assert [item.message_id for item in found] == ["new"]


def test_wait_for_messages_does_not_oversleep_timeout() -> None:
    client = Mail22Do(session=FakeSession(), warmup=False)
    client.list_messages = lambda *_args, **_kwargs: []  # type: ignore[method-assign]
    started = time.perf_counter()
    found = client.wait_for_messages(
        "me@example.com", since=0, interval=10, timeout=0.05
    )
    elapsed = time.perf_counter() - started
    assert found == []
    assert elapsed < 1


def test_wait_for_messages_filters_and_collects() -> None:
    client = Mail22Do(session=FakeSession(), warmup=False)
    batches = [
        [],
        [
            MessageSummary("old", "noise", "other", 100),
            MessageSummary("m1", "verify", "a@example.com", 101),
        ],
        [MessageSummary("m2", "verify", "b@example.com", 102)],
    ]

    def list_messages(
        _email: str, *, lastime: int = 0, token: object = None
    ) -> list[MessageSummary]:
        return batches.pop(0) if batches else []

    client.list_messages = list_messages  # type: ignore[method-assign]
    found = client.wait_for_messages(
        "me@example.com",
        since=99,
        limit=2,
        interval=0.01,
        timeout=1,
        subject_contains="verify",
    )
    assert [item.message_id for item in found] == ["m1", "m2"]
