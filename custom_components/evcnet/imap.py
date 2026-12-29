"""Read the EVC-net email verification code from a Google mailbox over IMAP."""
import asyncio
import email
import imaplib
import logging
import re
import ssl
from datetime import datetime, timezone
from email.message import Message
from email.utils import parsedate_to_datetime

from .const import IMAP_HOST

_LOGGER = logging.getLogger(__name__)

POLL_INTERVAL = 5  # seconds between mailbox checks
POLL_TIMEOUT = 480  # seconds to wait for the email to arrive
CLOCK_SKEW = 60  # seconds an email may predate the login request
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_CODE = re.compile(r"(?<![\w#])\d{6}(?!\w)")


def _text(msg: Message) -> str:
    """Subject plus text/plain parts; HTML parts (tags stripped) only when there is no plain text."""
    plain, html = [], []
    for part in msg.walk():
        kind = part.get_content_type()
        if kind not in ("text/plain", "text/html"):
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if kind == "text/html":
            text = re.sub(r"(?is)<(style|script).*?</\1>|<[^>]+>", " ", text)
            html.append(text)
        else:
            plain.append(text)
    return " ".join([str(msg.get("Subject", "")), *(plain or html)])


def _find_code(host: str, username: str, password: str, since: float) -> str | None:
    """Newest six-digit code in an email received at or after `since` (blocking)."""
    context = ssl.create_default_context()
    with imaplib.IMAP4_SSL(host, ssl_context=context, timeout=20) as imap:
        imap.login(username, password)
        imap.select("INBOX", readonly=True)
        day = datetime.fromtimestamp(since - CLOCK_SKEW, timezone.utc)
        _, data = imap.search(None, "SINCE", f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}")
        for number in reversed(data[0].split()[-20:]):
            _, fetched = imap.fetch(number, "(BODY.PEEK[])")
            msg = email.message_from_bytes(fetched[0][1])
            try:
                sent = parsedate_to_datetime(msg["Date"])
            except (TypeError, ValueError):
                continue
            if sent.tzinfo is None:
                sent = sent.replace(tzinfo=timezone.utc)
            if sent.timestamp() < since - CLOCK_SKEW:
                continue
            match = _CODE.search(_text(msg))
            if match:
                return match.group()
    return None


async def fetch_otp(username: str, password: str, since: float, host: str = IMAP_HOST) -> str | None:
    """Wait for the verification email sent after `since` (epoch seconds) and return its code."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + POLL_TIMEOUT
    while True:
        try:
            code = await asyncio.to_thread(_find_code, host, username, password, since)
        except (imaplib.IMAP4.error, OSError, ssl.SSLError) as err:
            # The message never contains the credentials; do not log more than the type.
            _LOGGER.warning("Could not read the verification email over IMAP [%s]", type(err).__name__)
            return None
        if code:
            return code
        if loop.time() + POLL_INTERVAL > deadline:
            _LOGGER.warning("No verification email found within %s seconds", POLL_TIMEOUT)
            return None
        await asyncio.sleep(POLL_INTERVAL)
