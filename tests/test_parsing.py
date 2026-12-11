from mail22do.models import MailboxType
from mail22do.parsing import (
    decode_cf_email,
    normalize_view_id,
    parse_content_html,
    parse_eml,
    parse_inbox_html,
    parse_site_config,
    validate_custom_account,
)


def encode_cf_email(value: str, key: int = 0x42) -> str:
    raw = value.encode()
    return f"{key:02x}" + "".join(f"{byte ^ key:02x}" for byte in raw)


def test_decode_cloudflare_email() -> None:
    assert decode_cf_email(encode_cf_email("user@example.com")) == "user@example.com"
    assert (
        decode_cf_email(encode_cf_email("ユーザー@example.com"))
        == "ユーザー@example.com"
    )


def test_parse_inbox_html() -> None:
    encoded = encode_cf_email("sender@example.com")
    html = f"""
    <p class="mb-0 text text-email">me@example.com</p>
    <div class="tbody" id="email-list-wrap">
      <div class="tr">
        <div class="item subject" onclick="viewEml('abc123')">Hello</div>
        <div class="item from">Sender &lt;<a href="/cdn-cgi/l/email-protection" class="__cf_email__" data-cfemail="{encoded}">[email&#160;protected]</a>&gt;</div>
        <div class="item time receive-time" data-bs-time="1234567890"></div>
      </div>
    </div>
    """
    inbox = parse_inbox_html(html)
    assert inbox.email == "me@example.com"
    assert len(inbox.messages) == 1
    message = inbox.messages[0]
    assert message.message_id == "abc123"
    assert message.subject == "Hello"
    assert message.sender == "Sender <sender@example.com>"
    assert message.timestamp == 1234567890


def test_parse_content_html() -> None:
    encoded = encode_cf_email("sender@example.com")
    html = f"""
    <link rel="canonical" href="https://22.do/en/content/0123456789abcdef01234567" />
    <div class="email-detail">
      <div class="item text"><span class="label">Subject：</span><span class="con">Verify</span></div>
      <div class="item text"><span class="label">From：</span><span class="con">Sender &lt;<a class="__cf_email__" data-cfemail="{encoded}">x</a>&gt;</span></div>
      <div class="item text"><span class="label">Sent Time：</span><span class="con localTime" data-bs-time="2026-01-02T03:04:05Z">x</span></div>
      <iframe src="https://22.do/view/view-token"></iframe>
    </div>
    <script>const data = {{viewId: 'view-token'}};</script>
    """
    content = parse_content_html(html)
    assert content.message_id == "0123456789abcdef01234567"
    assert content.subject == "Verify"
    assert content.sender == "Sender <sender@example.com>"
    assert content.sent_at is not None
    assert content.sent_at.year == 2026
    assert content.view_id == "view-token"
    assert content.view_url == "https://22.do/view/view-token"


def test_parse_multipart_eml() -> None:
    raw = (
        b"From: Sender <sender@example.com>\r\n"
        b"To: me@example.com\r\n"
        b"Subject: Test\r\n"
        b"Date: Fri, 02 Jan 2026 03:04:05 +0000\r\n"
        b"MIME-Version: 1.0\r\n"
        b"Content-Type: multipart/mixed; boundary=x\r\n\r\n"
        b"--x\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nhello\r\n"
        b"--x\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<b>hello</b>\r\n"
        b"--x\r\nContent-Type: application/octet-stream\r\n"
        b"Content-Disposition: attachment; filename=file.bin\r\n"
        b"Content-Transfer-Encoding: base64\r\n\r\nAAE=\r\n"
        b"--x--\r\n"
    )
    parsed = parse_eml(raw)
    assert parsed.subject == "Test"
    assert parsed.sender == "Sender <sender@example.com>"
    assert parsed.text == "hello"
    assert parsed.html == "<b>hello</b>"
    assert len(parsed.attachments) == 1
    assert parsed.attachments[0].filename == "file.bin"
    assert parsed.attachments[0].payload == b"\x00\x01"


def test_parse_forwarded_email_as_attachment() -> None:
    raw = (
        b"Content-Type: multipart/mixed; boundary=x\r\n\r\n"
        b"--x\r\nContent-Type: text/plain\r\n\r\nouter body\r\n"
        b"--x\r\nContent-Type: message/rfc822\r\n"
        b"Content-Disposition: attachment; filename=forwarded.eml\r\n\r\n"
        b"Subject: inner\r\nContent-Type: text/plain\r\n\r\ninner body\r\n"
        b"--x--\r\n"
    )
    parsed = parse_eml(raw)
    assert parsed.text == "outer body"
    assert "inner body" not in parsed.text
    assert len(parsed.attachments) == 1
    assert parsed.attachments[0].filename == "forwarded.eml"
    assert parsed.attachments[0].content_type == "message/rfc822"
    assert b"inner body" in parsed.attachments[0].payload


def test_parse_eml_with_unknown_charset() -> None:
    raw = (
        b"Subject: Unknown charset\r\n"
        b"Content-Type: text/plain; charset=x-unknown-charset\r\n"
        b"Content-Transfer-Encoding: 8bit\r\n\r\n" + "こんにちは".encode()
    )
    parsed = parse_eml(raw)
    assert parsed.text == "こんにちは"


def test_parse_site_config_and_validate_custom_account() -> None:
    html = """
    <script>
    const domains = ["linshiyou.com","tnbeta.com"];
    const gmail = ["gmail.com","googlemail.com"];
    const microsoft = ["hotmail.com","outlook.com"];
    const reserved = ["admin","root"];
    const min = 3;
    const max = 28;
    </script>
    """
    config = parse_site_config(html)
    assert config.domains == ["linshiyou.com", "tnbeta.com"]
    assert config.gmail_domains == ["gmail.com", "googlemail.com"]
    assert validate_custom_account("abc123", config)
    assert not validate_custom_account("ad", config)
    assert not validate_custom_account("admin", config)
    assert not validate_custom_account("bad-name", config)
    assert validate_custom_account("anything", config, domain_type=MailboxType.GMAIL)


def test_normalize_view_id() -> None:
    assert normalize_view_id("abc=") == "abc="
    assert normalize_view_id("https://22.do/view/abc=?x=1") == "abc="
