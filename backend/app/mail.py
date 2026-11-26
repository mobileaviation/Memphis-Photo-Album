"""Transactional e-mail helpers for account invitations."""
from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import quote, urlsplit

from .config import settings

log = logging.getLogger("photoalbum.mail")


class MailNotConfigured(RuntimeError):
    """Raised when SMTP or the public application URL has not been configured."""


class MailDeliveryError(RuntimeError):
    """Raised when an e-mail could not be handed to the SMTP server."""


def activation_url(token: str) -> str:
    try:
        parsed = urlsplit(settings.public_base_url)
    except ValueError as exc:
        raise MailNotConfigured(
            "Set PUBLIC_BASE_URL to the full public app URL, including its subfolder."
        ) from exc
    if (parsed.scheme not in ("http", "https") or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise MailNotConfigured(
            "Set PUBLIC_BASE_URL to the full public app URL, including its subfolder."
        )
    # A fragment keeps the secret out of proxy access logs and referrer headers.
    return f"{settings.public_base_url.rstrip('/')}/activate#token={quote(token, safe='')}"


def _message(user, token: str) -> EmailMessage:
    url = activation_url(token)
    display_name = user.display_name or user.username
    subject = f"Activate your {settings.app_name} account"
    text = (
        f"Hello {display_name},\n\n"
        f"An administrator created a {settings.app_name} account for you.\n\n"
        f"Set your password and activate the account here:\n{url}\n\n"
        "The link stays valid for 5 days. If it has expired, ask an administrator "
        "to resend the invitation.\n\n"
        "If you were not expecting this message, you can ignore it.\n"
    )
    safe_name = html.escape(display_name)
    safe_url = html.escape(url, quote=True)
    safe_app = html.escape(settings.app_name)
    html_body = f"""\
<!doctype html>
<html>
  <body style="margin:0;background:#fff8e7;color:#1b1b1f;font-family:Arial,sans-serif">
    <div style="max-width:560px;margin:0 auto;padding:32px 20px">
      <div style="background:#fffdf7;border:3px solid #1b1b1f;border-radius:20px;padding:28px;box-shadow:6px 6px 0 #1b1b1f">
        <p style="margin:0 0 8px;font-size:12px;font-weight:bold;letter-spacing:.12em;text-transform:uppercase;color:#ff4d6d">{safe_app}</p>
        <h1 style="margin:0 0 14px;font-size:24px">Activate your account</h1>
        <p style="margin:0 0 12px">Hello {safe_name},</p>
        <p style="margin:0 0 22px">An administrator created a {safe_app} account for you. Choose a password to finish setting it up.</p>
        <p style="margin:0 0 24px">
          <a href="{safe_url}" style="display:inline-block;padding:12px 20px;background:#ff4d6d;color:#fff;text-decoration:none;font-weight:bold;border:2px solid #1b1b1f;border-radius:12px">Activate my account</a>
        </p>
        <p style="margin:0 0 8px;font-size:13px;color:#5f5b66">This link stays valid for 5 days. If it has expired, ask an administrator to resend the invitation.</p>
        <p style="margin:0;font-size:13px;color:#5f5b66">If you were not expecting this message, you can ignore it.</p>
      </div>
    </div>
  </body>
</html>
"""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.mail_from
    message["To"] = user.email
    message["Reply-To"] = settings.mail_reply_to
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=settings.mail_reply_to.rsplit("@", 1)[-1])
    message.set_content(text)
    message.add_alternative(html_body, subtype="html")
    return message


def send_activation_email(user, token: str) -> None:
    if not user.email:
        raise MailNotConfigured("The account has no e-mail address.")
    if not settings.smtp_host:
        raise MailNotConfigured(
            "E-mail is not configured on the server. Set SMTP_HOST and PUBLIC_BASE_URL in backend/.env."
        )
    if not settings.public_base_url:
        raise MailNotConfigured(
            "The public app URL is not configured. Set PUBLIC_BASE_URL in backend/.env."
        )

    message = _message(user, token)
    security = settings.smtp_security
    if security not in ("starttls", "ssl", "none"):
        raise MailNotConfigured("SMTP_SECURITY must be starttls, ssl or none.")
    context = ssl.create_default_context()
    try:
        if security == "ssl":
            smtp = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
                context=context,
            )
        else:
            smtp = smtplib.SMTP(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
            )
        with smtp:
            smtp.ehlo()
            if security == "starttls":
                smtp.starttls(context=context)
                smtp.ehlo()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            refused = smtp.send_message(message)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
    except MailNotConfigured:
        raise
    except (OSError, smtplib.SMTPException, ssl.SSLError) as exc:
        # SMTP server responses are untrusted and could echo message contents.
        log.warning("Could not send invitation e-mail to user %s (%s)", user.id, type(exc).__name__)
        raise MailDeliveryError(
            "The invitation e-mail could not be sent. Try resending it."
        ) from exc
    log.info("Sent account invitation to user %s", user.id)
