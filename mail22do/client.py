from __future__ import annotations

import secrets
import time
from dataclasses import replace
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from curl_cffi import requests

from .exceptions import APIError, AuthenticationError, HTTPError, NotFoundError
from .models import (
    InboxSnapshot,
    MailboxInfo,
    MailboxType,
    MessageContent,
    MessageSummary,
    SiteConfig,
    TokenInfo,
)
from .parsing import (
    normalize_view_id,
    parse_content_html,
    parse_eml,
    parse_inbox_html,
    parse_site_config,
)

if TYPE_CHECKING:
    from .mailbox import MailboxSession

BASE_URL = "https://22.do"

_GENERATOR_ENDPOINTS = {
    MailboxType.RANDOM: "/action/mailbox/create",
    MailboxType.GMAIL: "/action/mailbox/gmail",
    MailboxType.MICROSOFT: "/action/mailbox/microsoft",
    MailboxType.DOMAIN: "/action/mailbox/domain",
}

_GENERATOR_PAGES = {
    MailboxType.RANDOM: "/",
    MailboxType.GMAIL: "/fake-gmail-generator",
    MailboxType.MICROSOFT: "/temporary-outlook",
    MailboxType.DOMAIN: "/temp-mail-generator",
}


class Mail22Do:
    """Client for the internal, browser-facing 22.do API.

    The client intentionally does not use 22.do's documented official API
    (`/api/v2`). It uses the same `/action/mailbox/*` endpoints and HTML pages
    as the web frontend.
    """

    def __init__(
        self,
        *,
        language: str = "en",
        base_url: str = BASE_URL,
        impersonate: str = "chrome136",
        timeout: float = 30,
        session: Any | None = None,
        device_id: str | None = None,
        warmup: bool = True,
    ) -> None:
        self.language = language.strip("/") or "en"
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.impersonate = impersonate
        self.session = session or requests.Session(impersonate=impersonate)
        self.device_id = device_id or secrets.token_hex(16)
        self.warmup = warmup
        self._warmed_pages: set[MailboxType] = set()
        self._tokens: dict[str, TokenInfo] = {}

    def close(self) -> None:
        close = getattr(self.session, "close", None)
        if close is not None:
            close()

    def __enter__(self) -> Mail22Do:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _url(self, path: str) -> str:
        return f"{self.base_url}/{path.lstrip('/')}"

    def _language_url(self, path: str = "") -> str:
        suffix = path if path.startswith("/") else f"/{path}"
        if suffix == "/":
            suffix = ""
        return f"{self.base_url}/{self.language}{suffix or '/'}"

    def _headers(
        self, *, referer: str | None = None, token: str | None = None
    ) -> dict[str, str]:
        headers = {"origin": self.base_url}
        if referer:
            headers["referer"] = referer
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _check_http(self, response: Any) -> None:
        if response.status_code == 404:
            raise NotFoundError(404, "not found", body=response.text[:1000])
        if response.status_code in {401, 403}:
            raise AuthenticationError(
                "authentication required or rejected",
                status_code=response.status_code,
                payload={"body": response.text[:1000]},
            )
        if response.status_code >= 400:
            raise HTTPError(
                response.status_code, "request failed", body=response.text[:1000]
            )

    def post_action(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        token: str | None = None,
        referer: str | None = None,
    ) -> dict[str, Any]:
        """POST a raw internal action and return its JSON object.

        `action` may be either `mailbox/login` or `/action/mailbox/login`.
        This escape hatch is useful when 22.do adds another internal action.
        """
        action = action.strip("/")
        if action.startswith("action/"):
            path = action
        elif action.startswith("mailbox/"):
            path = f"action/{action}"
        else:
            path = f"action/mailbox/{action}"
        response = self.session.post(
            self._url(path),
            json=payload,
            headers=self._headers(referer=referer, token=token),
            timeout=self.timeout,
        )
        self._check_http(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise APIError(
                "internal action did not return JSON", status_code=response.status_code
            ) from exc
        if not isinstance(data, dict):
            raise APIError(
                "internal action returned an unexpected JSON shape",
                status_code=response.status_code,
            )
        if not data.get("status"):
            message = str(
                data.get("msg") or data.get("Msg") or "internal action failed"
            )
            error_cls = (
                AuthenticationError if response.status_code in {401, 403} else APIError
            )
            raise error_cls(message, status_code=response.status_code, payload=data)
        return data

    def get_page(self, path: str, *, referer: str | None = None) -> str:
        response = self.session.get(
            self._url(path),
            headers=self._headers(referer=referer),
            timeout=self.timeout,
        )
        self._check_http(response)
        return response.text

    def get_site_config(self) -> SiteConfig:
        """Fetch domain lists and account constraints embedded in the homepage."""
        return parse_site_config(self.get_page(f"/{self.language}/"))

    def _warm_generation_page(self, mailbox_type: MailboxType) -> None:
        if not self.warmup or mailbox_type in self._warmed_pages:
            return
        path = _GENERATOR_PAGES[mailbox_type]
        self.get_page(f"/{self.language}{path}")
        self._warmed_pages.add(mailbox_type)

    def generate(
        self, mailbox_type: MailboxType | str = MailboxType.RANDOM
    ) -> MailboxInfo:
        """Generate a random mailbox without opening it."""
        mailbox_type = MailboxType(mailbox_type)
        self._warm_generation_page(mailbox_type)
        referer = self._language_url(_GENERATOR_PAGES[mailbox_type])
        data = self.post_action(
            _GENERATOR_ENDPOINTS[mailbox_type],
            {"type": "random"},
            referer=referer,
        )
        return MailboxInfo.from_api(data["data"])

    def generate_random(self) -> MailboxInfo:
        return self.generate(MailboxType.RANDOM)

    def generate_gmail(self) -> MailboxInfo:
        return self.generate(MailboxType.GMAIL)

    def generate_microsoft(self) -> MailboxInfo:
        return self.generate(MailboxType.MICROSOFT)

    def generate_domain(self) -> MailboxInfo:
        return self.generate(MailboxType.DOMAIN)

    def login(self, email: str, *, language: str | None = None) -> str:
        """Open a mailbox and return the frontend inbox redirect URL.

        This endpoint also sets the `email` and `expireTime` cookies used by
        the server-rendered inbox page.
        """
        data = self.post_action(
            "login",
            {"email": email.strip(), "language": language or self.language},
            referer=self._language_url("/"),
        )
        return str(data["redirect"])

    def account(self, email: str) -> MailboxInfo:
        """Open/refresh an account and return its mailbox metadata."""
        data = self.post_action(
            "account", {"email": email.strip()}, referer=self._language_url("/inbox/")
        )
        return MailboxInfo.from_api(data["data"])

    def change(self, email: str) -> MailboxInfo:
        """Discard the current address and generate another mailbox of the same type."""
        data = self.post_action(
            "change", {"email": email.strip()}, referer=self._language_url("/inbox/")
        )
        return MailboxInfo.from_api(data["data"])

    def delay(self, email: str) -> int:
        """Extend mailbox lifetime and return the server-provided seconds remaining."""
        data = self.post_action(
            "delay", {"email": email.strip()}, referer=self._language_url("/inbox/")
        )
        return int(data["data"]["timeLeft"])

    def delete(self, email: str, *, language: str | None = None) -> str:
        """Delete a mailbox and return the redirect URL supplied by 22.do."""
        data = self.post_action(
            "delete",
            {"email": email.strip(), "language": language or self.language},
            referer=self._language_url("/inbox/"),
        )
        return str(data["redirect"])

    def apply_token(self, email: str, *, uuid: str | None = None) -> TokenInfo:
        """Create the JWT used by the browser polling endpoint."""
        data = self.post_action(
            "applyToken",
            {"email": email.strip(), "uuid": uuid or self.device_id},
            referer=self._language_url("/inbox/"),
        )
        token = TokenInfo.from_api(data["data"])
        self._tokens[email.strip().lower()] = token
        return token

    def token_for(self, email: str, *, refresh: bool = False) -> TokenInfo:
        key = email.strip().lower()
        cached = self._tokens.get(key)
        if refresh or cached is None or cached.is_expired():
            return self.apply_token(email)
        return cached

    def list_messages(
        self,
        email: str,
        *,
        lastime: int = 0,
        token: str | TokenInfo | None = None,
    ) -> list[MessageSummary]:
        """List messages newer than the internal `lastime` timestamp.

        Pass `lastime=0` to list all currently stored messages. The endpoint
        uses a strict greater-than comparison.
        """
        if token is None:
            bearer = self.token_for(email).token
        elif isinstance(token, TokenInfo):
            bearer = token.token
        else:
            bearer = token
        data = self.post_action(
            "message",
            {"email": email.strip(), "lastime": int(lastime)},
            token=bearer,
            referer=self._language_url("/inbox/"),
        )
        return [MessageSummary.from_api(item) for item in data.get("data") or []]

    def delete_message(self, message_id: str) -> bool:
        """Delete one message by internal message id.

        The current frontend calls this endpoint without an Authorization
        header; 22.do returns success even for some nonexistent ids, so the
        boolean only means that the action itself was accepted.
        """
        self.post_action(
            "deleteMessage",
            {"messageId": message_id.strip()},
            referer=self._language_url("/inbox/"),
        )
        return True

    def inbox_snapshot(self, email: str | None = None) -> InboxSnapshot:
        """Fetch and parse the server-rendered inbox HTML.

        When `email` is given, `login()` is called first because the fragment
        after `#` is never sent to the server; the cookie set by login selects
        the mailbox rendered server-side.
        """
        referer = self._language_url("/")
        if email:
            redirect = self.login(email)
            inbox_url = redirect.split("#", 1)[0]
        else:
            inbox_url = self._language_url("/inbox/")
        response = self.session.get(
            inbox_url, headers=self._headers(referer=referer), timeout=self.timeout
        )
        self._check_http(response)
        return parse_inbox_html(response.text)

    def content(self, message_id: str) -> MessageContent:
        """Fetch and parse a message detail HTML page."""
        path = f"/{self.language}/content/{message_id.strip()}"
        html = self.get_page(path, referer=self._language_url("/inbox/"))
        return parse_content_html(html, language=self.language, base_url=self.base_url)

    def view_html(self, view_id_or_url: str, *, referer: str | None = None) -> str:
        """Fetch the sanitized message HTML document behind `/view/{viewId}`."""
        view_id = normalize_view_id(view_id_or_url)
        path = f"/view/{quote(view_id, safe='-_.=')}"
        return self.get_page(path, referer=referer or self._language_url("/inbox/"))

    def download_eml(self, view_id_or_url: str, *, referer: str | None = None) -> bytes:
        """Download the original RFC822 message for a `viewId`."""
        view_id = normalize_view_id(view_id_or_url)
        response = self.session.post(
            self._url("/action/mailbox/download"),
            json={"viewId": view_id},
            headers=self._headers(referer=referer or self._language_url("/inbox/")),
            timeout=self.timeout,
        )
        self._check_http(response)
        content_type = response.headers.get("content-type", "")
        if "json" in content_type.lower():
            try:
                payload = response.json()
            except ValueError as exc:
                raise APIError(
                    "download returned invalid JSON", status_code=response.status_code
                ) from exc
            raise APIError(
                str(payload.get("msg", "download failed")),
                status_code=response.status_code,
                payload=payload,
            )
        return response.content

    def get_message(
        self,
        message_id: str,
        *,
        include_html: bool = False,
        include_eml: bool = True,
        parse: bool = True,
    ) -> MessageContent:
        """Fetch detail metadata and optionally the rendered HTML and raw EML."""
        content = self.content(message_id)
        content_url = content.content_url
        html = (
            self.view_html(content.view_id, referer=content_url)
            if include_html
            else None
        )
        raw_eml = (
            self.download_eml(content.view_id, referer=content_url)
            if include_eml
            else None
        )
        parsed = parse_eml(raw_eml) if parse and raw_eml is not None else None
        return replace(content, html=html, raw_eml=raw_eml, parsed_eml=parsed)

    def open_mailbox(self, email: str) -> MailboxSession:
        """Open an existing or custom address as a stateful MailboxSession."""
        from .mailbox import MailboxSession

        redirect = self.login(email)
        info = self.account(email)
        return MailboxSession(self, info, redirect=redirect)

    def open_custom(self, account: str, domain: str) -> MailboxSession:
        """Open a custom own-domain address such as `name@linshiyou.com`."""
        return self.open_mailbox(f"{account.strip()}@{domain.strip().lstrip('@')}")

    def create_mailbox(
        self, mailbox_type: MailboxType | str = MailboxType.RANDOM
    ) -> MailboxSession:
        """Generate, log in to, and return a stateful MailboxSession."""
        from .mailbox import MailboxSession

        info = self.generate(mailbox_type)
        redirect = self.login(info.email)
        return MailboxSession(self, info, redirect=redirect)

    def create_random(self) -> MailboxSession:
        return self.create_mailbox(MailboxType.RANDOM)

    def create_gmail(self) -> MailboxSession:
        return self.create_mailbox(MailboxType.GMAIL)

    def create_microsoft(self) -> MailboxSession:
        return self.create_mailbox(MailboxType.MICROSOFT)

    def create_domain(self) -> MailboxSession:
        return self.create_mailbox(MailboxType.DOMAIN)

    def wait_for_messages(
        self,
        email: str,
        *,
        timeout: float = 180,
        interval: float = 5,
        limit: int = 1,
        since: int | None = None,
        subject_contains: str | None = None,
        sender_contains: str | None = None,
    ) -> list[MessageSummary]:
        """Poll the internal message endpoint until matching mail arrives."""
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if interval <= 0:
            raise ValueError("interval must be positive")

        initial = self.list_messages(email, lastime=0)
        if since is None:
            baseline = (
                max((item.timestamp for item in initial), default=int(time.time())) - 1
            )
            seen = {item.message_id for item in initial}
        else:
            baseline = int(since)
            seen = set()

        subject_filter = subject_contains.casefold() if subject_contains else None
        sender_filter = sender_contains.casefold() if sender_contains else None
        deadline = time.monotonic() + timeout
        matches: list[MessageSummary] = []

        while True:
            if time.monotonic() >= deadline:
                return []
            for item in self.list_messages(email, lastime=baseline):
                if item.message_id in seen:
                    continue
                seen.add(item.message_id)
                if subject_filter and subject_filter not in item.subject.casefold():
                    continue
                if sender_filter and sender_filter not in item.sender.casefold():
                    continue
                matches.append(item)
                if len(matches) >= limit:
                    return matches
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return []
            time.sleep(min(interval, remaining))
