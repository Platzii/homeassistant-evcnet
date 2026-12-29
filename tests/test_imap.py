"""Verification code extraction from an IMAP mailbox, without a real mailbox."""
import imaplib
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from unittest.mock import MagicMock

import pytest

from custom_components.evcnet import imap


def _mail(body, subject="Your code", sent=None, html=False):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["Date"] = format_datetime(sent or datetime.now(timezone.utc))
    msg.set_content(body, subtype="html" if html else "plain")
    return msg.as_bytes()


def _mailbox(monkeypatch, *messages):
    box = MagicMock()
    box.search.return_value = ("OK", [b" ".join(str(i).encode() for i in range(len(messages)))])
    box.fetch.side_effect = lambda number, _: ("OK", [(b"", messages[int(number)])])
    class_ = MagicMock()
    class_.return_value.__enter__.return_value = box
    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", class_)
    return box


def test_newest_recent_code_is_returned(monkeypatch):
    old = datetime.fromtimestamp(time.time() - 3600, timezone.utc)
    box = _mailbox(monkeypatch, _mail("code 111111", sent=old), _mail("Use 012345 to log in"))
    assert imap._find_code("h", "user@gmail.com", "pw", time.time()) == "012345"
    box.login.assert_called_once_with("user@gmail.com", "pw")


def test_old_mail_and_non_codes_are_ignored(monkeypatch):
    old = datetime.fromtimestamp(time.time() - 3600, timezone.utc)
    _mailbox(monkeypatch, _mail("code 111111", sent=old), _mail("order 1234567 or 12345"))
    assert imap._find_code("h", "u", "p", time.time()) is None


def test_html_colours_are_not_codes(monkeypatch):
    _mailbox(monkeypatch, _mail('<style>a{color:#333333}</style><p style="x">Code <b>654321</b></p>', html=True))
    assert imap._find_code("h", "u", "p", time.time()) == "654321"


@pytest.mark.asyncio
async def test_fetch_otp_polls_until_code_arrives(monkeypatch):
    results = iter([None, "012345"])
    monkeypatch.setattr(imap, "_find_code", lambda *args: next(results))
    monkeypatch.setattr(imap, "POLL_INTERVAL", 0)
    assert await imap.fetch_otp("u", "p", time.time()) == "012345"


@pytest.mark.asyncio
async def test_fetch_otp_returns_none_on_imap_error(monkeypatch, caplog):
    def fail(*args):
        raise imaplib.IMAP4.error("LOGIN failed for secret-password")
    monkeypatch.setattr(imap, "_find_code", fail)
    assert await imap.fetch_otp("u", "secret-password", time.time()) is None
    assert "secret-password" not in caplog.text


@pytest.mark.asyncio
async def test_fetch_otp_gives_up(monkeypatch):
    monkeypatch.setattr(imap, "_find_code", lambda *args: None)
    monkeypatch.setattr(imap, "POLL_INTERVAL", 0)
    monkeypatch.setattr(imap, "POLL_TIMEOUT", 0)
    assert await imap.fetch_otp("u", "p", time.time()) is None
