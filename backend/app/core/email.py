"""SMTP email delivery for account verification."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage


class EmailDeliveryError(RuntimeError):
    """Raised when an email provider cannot accept a message."""


class EmailSender:
    def __init__(
        self,
        provider: str,
        sender: str,
        smtp_host: str | None = None,
        smtp_port: int = 587,
        smtp_username: str | None = None,
        smtp_password: str | None = None,
        smtp_starttls: bool = True,
    ) -> None:
        self._provider = provider
        self._sender = sender
        self._smtp_host = smtp_host
        self._smtp_port = smtp_port
        self._smtp_username = smtp_username
        self._smtp_password = smtp_password
        self._smtp_starttls = smtp_starttls

    def send_verification_code(self, recipient: str, code: str) -> None:
        if self._provider == "dev":
            return
        if self._provider != "smtp" or not self._smtp_host:
            raise EmailDeliveryError("Email provider is not configured.")

        message = EmailMessage()
        message["Subject"] = "FindIt email verification"
        message["From"] = self._sender
        message["To"] = recipient
        message.set_content(f"Your FindIt verification code is {code}. It expires in 15 minutes.")
        self._deliver(message)

    def send_password_reset_token(self, recipient: str, token: str) -> None:
        if self._provider == "dev":
            return
        if self._provider != "smtp" or not self._smtp_host:
            raise EmailDeliveryError("Email provider is not configured.")

        message = EmailMessage()
        message["Subject"] = "FindIt password reset"
        message["From"] = self._sender
        message["To"] = recipient
        message.set_content(
            "A password reset was requested for your FindIt account.\n"
            f"Reset token: {token}\n"
            "This token expires in 30 minutes. If you did not request this, ignore this email."
        )
        self._deliver(message)

    def send_guest_found_otp(self, recipient: str, code: str, reference_code: str) -> None:
        if self._provider == "dev":
            return
        if self._provider != "smtp" or not self._smtp_host:
            raise EmailDeliveryError("Email provider is not configured.")

        message = EmailMessage()
        message["Subject"] = f"FindIt guest report verification ({reference_code})"
        message["From"] = self._sender
        message["To"] = recipient
        message.set_content(
            f"Your verification code for guest found report {reference_code} is {code}. "
            "It expires in 15 minutes."
        )
        self._deliver(message)

    def send_event_notice(self, recipient: str, subject: str, body_text: str) -> None:
        """Send a privacy-safe event notification email (no PII, no private proof)."""
        if self._provider == "dev":
            return
        if self._provider != "smtp" or not self._smtp_host:
            raise EmailDeliveryError("Email provider is not configured.")

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self._sender
        message["To"] = recipient
        message.set_content(body_text)
        self._deliver(message)

    def _deliver(self, message: EmailMessage) -> None:
        if not self._smtp_host:
            raise EmailDeliveryError("Email provider is not configured.")
        try:
            with smtplib.SMTP(self._smtp_host, self._smtp_port, timeout=10) as client:
                if self._smtp_starttls:
                    client.starttls(context=ssl.create_default_context())
                if self._smtp_username and self._smtp_password:
                    client.login(self._smtp_username, self._smtp_password)
                client.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError("Email provider could not deliver the message.") from exc
