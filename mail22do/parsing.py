from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from typing import Any

from bs4 import BeautifulSoup

from .exceptions import ParseError
from .models import (
    EmailAttachment,
    InboxSnapshot,
    MailboxType,
    MessageContent,
    MessageSummary,
    ParsedEmail,
    SiteConfig,
)

_CF_PROTECTED_RE = re.compile(
    r"<(?P<tag>a|span)\b[^>]*data-cfemail=[\"'](?P<encoded>[0-9a-fA-F]+)[\"'][^>]*>[\s\S]*?</(?P=tag)>",
    re.IGNORECASE,
)
_MESSAGE_ID_RE = re.compile(r"\bviewEml\(['\"]([^'\"]+)['\"]\)")
_VIEW_ID_RE = re.compile(r"\bviewId\s*:\s*['\"]([^'\"]+)['\"]")
_CONTENT_ID_RE = re.compile(r"/(?:[a-z]{2}/)?content/([0-9a-f]{24,64})", re.IGNORECASE)


def decode_cf_email(encoded: str) -> str:
    if len(encoded) < 2 or len(encoded) % 2:
        return ""
    key = int(encoded[:2], 16)
    raw = bytes(int(encoded[i : i + 2], 16) ^ key for i in range(2, len(encoded), 2))
    return raw.decode("utf-8", errors="replace")


def replace_cloudflare_emails(html: str) -> str:
    return _CF_PROTECTED_RE.sub(
        lambda match: decode_cf_email(match.group("encoded")), html
    )


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(replace_cloudflare_emails(html), "html.parser")


def _text(node: Any) -> str:
    if node is None:
        return ""
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def parse_inbox_html(html: str) -> InboxSnapshot:
    soup = _soup(html)
    email_node = soup.select_one(".text-email")
    messages: list[MessageSummary] = []

    tbody = soup.select_one("#email-list-wrap")
    rows = tbody.select(".tr") if tbody else []
    for row in rows:
        subject_node = row.select_one(".item.subject")
        if subject_node is None:
            continue
        onclick = subject_node.get("onclick", "")
        match = _MESSAGE_ID_RE.search(str(onclick))
        if not match:
            continue
        sender_node = row.select_one(".item.from")
        time_node = row.select_one(".item.time")
        timestamp = int(time_node.get("data-bs-time", 0)) if time_node else 0
        messages.append(
            MessageSummary(
                message_id=match.group(1),
                subject=_text(subject_node),
                sender=_text(sender_node),
                timestamp=timestamp,
                recipient=_text(email_node),
            )
        )

    return InboxSnapshot(email=_text(email_node), messages=messages)


def _parse_datetime(value: str) -> datetime | None:
    value = value.strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_content_html(
    html: str, *, language: str = "en", base_url: str = "https://22.do"
) -> MessageContent:
    soup = _soup(html)
    canonical = soup.select_one('link[rel="canonical"]')
    canonical_url = str(canonical.get("href", "")) if canonical else ""
    message_id_match = _CONTENT_ID_RE.search(canonical_url) or _CONTENT_ID_RE.search(
        html
    )
    if not message_id_match:
        raise ParseError("message id was not found in the content page")
    message_id = message_id_match.group(1)

    values = [
        item.select_one(".con") for item in soup.select(".email-detail .item.text")
    ]
    subject = _text(values[0]) if len(values) > 0 else ""
    sender = _text(values[1]) if len(values) > 1 else ""
    sent_node = values[2] if len(values) > 2 else None
    sent_at_raw = str(sent_node.get("data-bs-time", "")) if sent_node else ""
    if not sent_at_raw and sent_node:
        sent_at_raw = _text(sent_node)

    iframe = soup.select_one(".email-detail iframe[src]")
    view_url = str(iframe.get("src", "")) if iframe else ""
    view_id_match = _VIEW_ID_RE.search(html)
    view_id = view_id_match.group(1) if view_id_match else ""
    if not view_id and "/view/" in view_url:
        view_id = view_url.split("/view/", 1)[1].split("?", 1)[0].strip("/")
    if not view_id:
        raise ParseError("viewId was not found in the content page")

    return MessageContent(
        message_id=message_id,
        subject=subject,
        sender=sender,
        sent_at=_parse_datetime(sent_at_raw),
        sent_at_raw=sent_at_raw,
        view_id=view_id,
        view_url=view_url,
        content_url=f"{base_url}/{language}/content/{message_id}",
    )


def _join_content(parts: list[str]) -> str:
    return "\n".join(part for part in (part.strip() for part in parts) if part)


def _is_attachment_part(part: Any) -> bool:
    content_type = part.get_content_type()
    filename = part.get_filename() or ""
    return (
        part.get_content_disposition() == "attachment"
        or content_type == "message/rfc822"
        or bool(filename and content_type not in {"text/plain", "text/html"})
    )


def _iter_content_parts(message: Any):
    if not message.is_multipart() or _is_attachment_part(message):
        yield message
        return
    for part in message.iter_parts():
        yield from _iter_content_parts(part)


def parse_eml(raw: bytes, *, include_attachments: bool = True) -> ParsedEmail:
    message = BytesParser(policy=policy.default).parsebytes(raw)
    text_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[EmailAttachment] = []

    for part in _iter_content_parts(message):
        content_type = part.get_content_type()
        filename = part.get_filename() or ""
        is_attachment = _is_attachment_part(part)

        if is_attachment:
            if include_attachments:
                payload = part.get_payload(decode=True)
                if payload is None:
                    try:
                        content = part.get_content()
                        if hasattr(content, "as_bytes"):
                            payload = content.as_bytes(policy=policy.default)
                    except Exception:
                        payload = None
                attachments.append(
                    EmailAttachment(
                        filename=filename,
                        content_type=content_type,
                        payload=payload or b"",
                    )
                )
            continue

        if part.is_multipart():
            continue

        if content_type not in {"text/plain", "text/html"}:
            continue
        try:
            content = part.get_content()
        except Exception:
            payload = part.get_payload(decode=True)
            if payload is None:
                content = str(part.get_payload())
            else:
                charset = part.get_content_charset() or "utf-8"
                try:
                    content = payload.decode(charset, errors="replace")
                except LookupError:
                    content = payload.decode("utf-8", errors="replace")
        if content_type == "text/plain":
            text_parts.append(str(content))
        else:
            html_parts.append(str(content))

    headers = {key: str(value) for key, value in message.items()}
    date_value = str(message.get("Date", ""))
    if date_value:
        try:
            parsed_date = parsedate_to_datetime(date_value)
            if parsed_date.tzinfo is None:
                parsed_date = parsed_date.replace(tzinfo=timezone.utc)
            date_value = parsed_date.isoformat()
        except (TypeError, ValueError):
            pass

    return ParsedEmail(
        subject=str(message.get("Subject", "")),
        sender=str(message.get("From", "")),
        recipient=str(message.get("To", "")),
        date=date_value,
        text=_join_content(text_parts),
        html=_join_content(html_parts),
        attachments=attachments,
        headers=headers,
    )


def _json_array_const(html: str, name: str) -> list[str]:
    match = re.search(rf"\bconst\s+{re.escape(name)}\s*=\s*(\[[^\]]*\])", html)
    if not match:
        return []
    value = json.loads(match.group(1))
    return [str(item) for item in value]


def _int_const(html: str, name: str, default: int) -> int:
    match = re.search(rf"\bconst\s+{re.escape(name)}\s*=\s*(\d+)", html)
    return int(match.group(1)) if match else default


def parse_site_config(html: str) -> SiteConfig:
    return SiteConfig(
        domains=_json_array_const(html, "domains"),
        gmail_domains=_json_array_const(html, "gmail"),
        microsoft_domains=_json_array_const(html, "microsoft"),
        reserved_accounts=_json_array_const(html, "reserved"),
        min_account_length=_int_const(html, "min", 3),
        max_account_length=_int_const(html, "max", 28),
    )


def normalize_view_id(value: str) -> str:
    value = value.strip()
    if "/view/" in value:
        value = value.split("/view/", 1)[1]
    return value.split("?", 1)[0].strip("/")


def validate_custom_account(
    account: str, config: SiteConfig, *, domain_type: MailboxType = MailboxType.DOMAIN
) -> bool:
    normalized = account.strip().lower()
    if domain_type in {MailboxType.GMAIL, MailboxType.MICROSOFT}:
        return bool(normalized)
    return (
        config.min_account_length <= len(normalized) <= config.max_account_length
        and normalized.isalnum()
        and normalized not in config.reserved_accounts
    )
