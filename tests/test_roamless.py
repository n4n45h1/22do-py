from __future__ import annotations

from typing import Any

import pytest

from mail22do import (
    APIError,
    CaptchaSolution,
    MessageContent,
    MessageSummary,
    ParsedEmail,
    RoamlessClient,
    RoamlessDevice,
    RoamlessTokens,
    captcha_task_for,
    create_roamless_account,
    verification_code_from_text,
)
from mail22do.roamless import ROAMLESS_MOBILE_SITE_KEY, ROAMLESS_WEB_SITE_KEY


class Response:
    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self) -> dict[str, Any]:
        return self.payload


class RoamlessSession:
    def __init__(self, responses: dict[str, Response] | None = None) -> None:
        self.responses = responses or {}
        self.requests: list[dict[str, Any]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> Response:
        self.requests.append({"method": method, "url": url, **kwargs})
        return self.responses.get(url, Response({"status": 0, "payload": {}}))


def test_web_register_payload_matches_app_contract() -> None:
    session = RoamlessSession()
    client = RoamlessClient(device=RoamlessDevice.web(), session=session)
    client.register("user@gmail.com", "Password#!1", "token")
    call = session.requests[0]
    assert call["method"] == "POST"
    assert call["url"].endswith("/account/v1/sign-up/register")
    assert call["json"] == {
        "identifierType": "EMAIL",
        "identifierValue": "user@gmail.com",
        "password": "Password#!1",
        "captchaAction": "register",
        "captchaToken": "token",
        "deviceType": "WEB",
        "deviceLocale": "en",
    }


def test_web_login_payload_and_token_extraction() -> None:
    login_url = "https://api.roamless.com/account/v2/sign-in/login"
    session = RoamlessSession(
        {
            login_url: Response(
                {
                    "status": 0,
                    "payload": {
                        "accessToken": "access",
                        "refreshToken": "refresh",
                        "expiresIn": 3600,
                        "guest": False,
                    },
                }
            )
        }
    )
    client = RoamlessClient(device=RoamlessDevice.web(), session=session)
    tokens = client.login("user@gmail.com", "Password#!1", "token")
    body = session.requests[0]["json"]
    assert tokens == RoamlessTokens("access", "refresh", 3600)
    assert body["captchaAction"] == "login"
    assert body["deviceType"] == "WEB"
    assert body["irClickId"] == ""
    assert body["appVersion"] == "1.0.0"
    assert client.access_token == "access"


def test_authorized_update_uses_web_endpoint() -> None:
    session = RoamlessSession()
    client = RoamlessClient(device=RoamlessDevice.web(), session=session)
    client.access_token = "access"
    client.update_user(first_name="A", last_name="B", country_code="JP")
    call = session.requests[0]
    assert call["method"] == "POST"
    assert call["url"].endswith("/account/v1/user")
    assert call["json"] == {
        "firstName": "A",
        "lastName": "B",
        "countryCode": "JP",
    }
    assert call["headers"]["authorization"] == "Bearer access"


def test_roamless_api_error_uses_response_message() -> None:
    url = "https://api.roamless.com/account/v1/sign-up/check-email"
    session = RoamlessSession(
        {url: Response({"status": 54, "error": "Captcha token isn't valid!"})}
    )
    client = RoamlessClient(session=session)
    with pytest.raises(APIError, match="Captcha token"):
        client.check_email("user@gmail.com")


def test_captcha_tasks_for_web_and_ios() -> None:
    web = captcha_task_for("web", "register")
    assert web["type"] == "ReCaptchaV3EnterpriseTokenProxyLess"
    assert web["websiteKey"] == ROAMLESS_WEB_SITE_KEY
    assert web["pageAction"] == "LOGIN"
    ios = captcha_task_for("ios", "login")
    assert ios["type"] == "ReCaptchaMobileTokenProxyLess"
    assert ios["websiteKey"] == ROAMLESS_MOBILE_SITE_KEY
    assert ios["pageAction"] == "authenticateWithPassword"


def test_verification_code_extracts_from_html() -> None:
    assert (
        verification_code_from_text(
            "<html><body>Your code is <b>123456</b>. It expires soon.</body></html>"
        )
        == "123456"
    )


class FakeMailbox:
    email = "generated@gmail.com"

    def wait_messages(self, **_kwargs: Any) -> list[MessageSummary]:
        return [
            MessageSummary(
                "m1",
                "Roamless Account Verification Code",
                "noreply@roamless.com",
                100,
            )
        ]

    def message_content(self, *_args: Any, **_kwargs: Any) -> MessageContent:
        return MessageContent(
            message_id="m1",
            subject="Roamless Account Verification Code",
            sender="noreply@roamless.com",
            sent_at=None,
            sent_at_raw="",
            view_id="",
            view_url="",
            content_url="",
            html="<b>654321</b>",
            parsed_eml=ParsedEmail(),
        )


class FakeMail:
    def __init__(self) -> None:
        self.created = False

    def create_mailbox(self, _mailbox_type: Any) -> FakeMailbox:
        self.created = True
        return FakeMailbox()

    def open_mailbox(self, email: str) -> FakeMailbox:
        mailbox = FakeMailbox()
        mailbox.email = email
        return mailbox


class FakeSolver:
    def __init__(self) -> None:
        self.tasks: list[dict[str, Any]] = []

    def solve(self, task: dict[str, Any], **_kwargs: Any) -> CaptchaSolution:
        self.tasks.append(task)
        return CaptchaSolution(
            token=f"token-{len(self.tasks)}", task_id=f"task-{len(self.tasks)}"
        )


class FakeRoamless:
    def __init__(self) -> None:
        self.device = RoamlessDevice.web()
        self.calls: list[str] = []

    def check_email(self, _email: str) -> None:
        self.calls.append("check")

    def register(self, *_args: Any) -> dict[str, Any]:
        self.calls.append("register")
        return {"payload": {}}

    def request_verification_code(self, _email: str) -> dict[str, Any]:
        self.calls.append("send")
        return {"payload": {}}

    def verify_email(self, *_args: Any) -> dict[str, Any]:
        self.calls.append("verify")
        return {"payload": {}}

    def login(self, *_args: Any) -> RoamlessTokens:
        self.calls.append("login")
        return RoamlessTokens("access", "refresh", 3600)

    def update_user(self, **_kwargs: Any) -> dict[str, Any]:
        self.calls.append("update")
        return {"payload": {"firstName": "User"}}

    def assign_sim(self) -> dict[str, Any]:
        self.calls.append("assign")
        return {"iccid": "sim"}

    def sip_credentials(self) -> dict[str, Any]:
        self.calls.append("sip")
        return {"username": "sip"}


def test_create_roamless_account_orchestrates_expected_steps() -> None:
    mail = FakeMail()
    solver = FakeSolver()
    roamless = FakeRoamless()
    result = create_roamless_account(
        mail_client=mail,  # type: ignore[arg-type]
        solver=solver,  # type: ignore[arg-type]
        roamless=roamless,  # type: ignore[arg-type]
        password="Password#!1",
    )
    assert result.email == "generated@gmail.com"
    assert result.verification_code == "654321"
    assert result.tokens.access_token == "access"
    assert result.esim == {"iccid": "sim"}
    assert result.sip_credentials == {"username": "sip"}
    assert roamless.calls == [
        "check",
        "register",
        "send",
        "verify",
        "login",
        "update",
        "assign",
        "sip",
    ]
    assert mail.created is True
    assert [task["pageAction"] for task in solver.tasks] == [
        "LOGIN",
        "authenticateWithPassword",
    ]
