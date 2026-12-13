from .anysolver import AnySolver, CaptchaSolution
from .client import BASE_URL, Mail22Do
from .exceptions import (
    APIError,
    AuthenticationError,
    HTTPError,
    Mail22DoError,
    NotFoundError,
    ParseError,
)
from .mailbox import MailboxSession
from .models import (
    EmailAttachment,
    InboxSnapshot,
    MailboxInfo,
    MailboxType,
    MessageContent,
    MessageSummary,
    ParsedEmail,
    SiteConfig,
    TokenInfo,
)
from .parsing import decode_cf_email, parse_eml, validate_custom_account
from .roamless import (
    ROAMLESS_API_URL,
    ROAMLESS_MOBILE_SITE_KEY,
    ROAMLESS_WEB_SITE_KEY,
    RoamlessAccountResult,
    RoamlessClient,
    RoamlessDevice,
    RoamlessTokens,
    captcha_task_for,
    create_roamless_account,
    generate_password,
    verification_code_from_text,
)

__all__ = [
    "APIError",
    "AnySolver",
    "AuthenticationError",
    "CaptchaSolution",
    "BASE_URL",
    "Mail22Do",
    "Mail22DoError",
    "EmailAttachment",
    "HTTPError",
    "InboxSnapshot",
    "MailboxInfo",
    "MailboxSession",
    "MailboxType",
    "MessageContent",
    "MessageSummary",
    "NotFoundError",
    "ParseError",
    "ParsedEmail",
    "ROAMLESS_API_URL",
    "ROAMLESS_MOBILE_SITE_KEY",
    "ROAMLESS_WEB_SITE_KEY",
    "RoamlessAccountResult",
    "RoamlessClient",
    "RoamlessDevice",
    "RoamlessTokens",
    "SiteConfig",
    "TokenInfo",
    "captcha_task_for",
    "create_roamless_account",
    "decode_cf_email",
    "generate_password",
    "parse_eml",
    "validate_custom_account",
    "verification_code_from_text",
]

__version__ = "0.1.0"
