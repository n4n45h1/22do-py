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

__all__ = [
    "APIError",
    "AuthenticationError",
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
    "SiteConfig",
    "TokenInfo",
    "decode_cf_email",
    "parse_eml",
    "validate_custom_account",
]

__version__ = "0.1.0"
