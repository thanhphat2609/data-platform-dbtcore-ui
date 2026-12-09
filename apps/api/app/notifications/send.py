"""Deliver a run summary to one channel. Errors are raised as NotifyError with a message safe to show:
never the channel's URL, which carries its credential."""

from __future__ import annotations

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

import httpx

from ..config import Settings
from . import message
from .message import RunSummary

TIMEOUT = 10.0


class NotifyError(Exception):
    pass


class Sender:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._settings = settings
        self._transport = transport  # tests replace the network

    async def send(self, kind: str, url: str, recipients: list[str], summary: RunSummary) -> None:
        if kind == "slack":
            await self._post(url, message.slack(summary))
        elif kind == "webhook":
            await self._post(url, message.webhook(summary))
        elif kind == "email":
            await asyncio.to_thread(self._email, recipients, summary)
        else:
            raise NotifyError(f"Unknown channel kind '{kind}'")

    async def _post(self, url: str, body: dict) -> None:
        async with httpx.AsyncClient(transport=self._transport, timeout=TIMEOUT, follow_redirects=False) as client:
            try:
                response = await client.post(url, json=body)
            except httpx.HTTPError as exc:
                raise NotifyError(f"Could not reach the webhook ({type(exc).__name__})") from None
        if response.status_code >= 300:
            raise NotifyError(f"The webhook answered HTTP {response.status_code}")

    def _email(self, recipients: list[str], summary: RunSummary) -> None:
        st = self._settings
        if not st.smtp_host or not st.smtp_from:
            raise NotifyError("Email is not set up: DBTUI_SMTP_HOST and DBTUI_SMTP_FROM")
        mail = EmailMessage()
        mail["Subject"] = f"[dbtui] {summary.title}"
        mail["From"] = st.smtp_from
        mail["To"] = ", ".join(recipients)
        mail.set_content(message.text(summary))
        try:
            if st.smtp_security == "tls":
                server = smtplib.SMTP_SSL(
                    st.smtp_host, st.smtp_port, timeout=TIMEOUT, context=ssl.create_default_context()
                )
            else:
                server = smtplib.SMTP(st.smtp_host, st.smtp_port, timeout=TIMEOUT)
            with server:
                if st.smtp_security == "starttls":
                    server.starttls(context=ssl.create_default_context())
                if st.smtp_user:
                    server.login(st.smtp_user, st.smtp_password)
                server.send_message(mail)
        except (OSError, smtplib.SMTPException) as exc:
            raise NotifyError(f"Email failed: {type(exc).__name__}: {str(exc)[:200]}") from None
