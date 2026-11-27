"""Transactional e-mail helpers for account invitations."""
from __future__ import annotations

import html
import logging
import smtplib
import socket
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import quote, urlsplit

from .config import settings

log = logging.getLogger("photoalbum.mail")


class MailNotConfigured(RuntimeError):
    """Raised when SMTP or the public application URL has not been configured."""


class MailDeliveryError(RuntimeError):
    """Raised when an e-mail could not be handed to the SMTP server."""


def _delivery_failure(exc: Exception, stage: str, kind: str = "Invitation") -> str:
    """Return actionable diagnostics without echoing untrusted server responses."""
    code = getattr(exc, "smtp_code", None)
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        reason = "SMTP authentication was rejected. Check SMTP_USERNAME, SMTP_PASSWORD and whether your provider requires an app password or enables SMTP access."
    elif isinstance(exc, smtplib.SMTPSenderRefused):
        reason = "The SMTP server rejected MAIL_FROM. Use a sender address authorized by your mail provider."
    elif isinstance(exc, smtplib.SMTPRecipientsRefused):
        reason = "The SMTP server rejected the recipient. Check the user's e-mail address and the relay's sending permissions."
        # Only use numeric status codes, never recipient addresses or reply text.
        codes = {value[0] for value in exc.recipients.values() if isinstance(value, tuple) and isinstance(value[0], int)}
        code = next(iter(codes)) if len(codes) == 1 else None
    elif isinstance(exc, ssl.SSLCertVerificationError):
        reason = "SMTP TLS certificate verification failed. Check the server hostname, certificate validity and the server's trusted CA certificates."
    elif isinstance(exc, ssl.SSLError):
        reason = "The SMTP TLS handshake failed. Check SMTP_SECURITY and SMTP_PORT: usually starttls on 587 or ssl on 465."
    elif isinstance(exc, socket.gaierror):
        reason = "The SMTP hostname could not be resolved. Check SMTP_HOST and the server's DNS configuration."
    elif isinstance(exc, ConnectionRefusedError):
        reason = "The SMTP connection was refused. Check SMTP_HOST, SMTP_PORT and whether the mail server accepts connections."
    elif isinstance(exc, TimeoutError):
        reason = "The SMTP request timed out. Check the mail server, firewall and whether your hosting provider blocks outbound SMTP ports."
    elif isinstance(exc, smtplib.SMTPNotSupportedError):
        if stage == "authentication":
            reason = "The SMTP server does not support the requested authentication. Check the relay's login and TLS requirements."
        else:
            reason = "The SMTP server does not support STARTTLS. Check its supported security mode and SMTP_SECURITY."
    elif isinstance(exc, smtplib.SMTPDataError):
        reason = "The SMTP server rejected the message. Check sender verification, sending limits and the provider's mail policy."
    elif isinstance(exc, smtplib.SMTPServerDisconnected):
        reason = "The SMTP server disconnected unexpectedly. Check SMTP_SECURITY, SMTP_PORT and the mail server's connection policy."
    elif isinstance(exc, smtplib.SMTPResponseException):
        reason = "The SMTP server rejected the request. Check the mail provider's relay permissions and service status."
    elif isinstance(exc, smtplib.SMTPException):
        reason = "An SMTP protocol error occurred. Check the mail provider's configuration and service status."
    elif isinstance(exc, OSError):
        reason = "The SMTP server could not be reached. Check network routing, firewall rules, SMTP_HOST and SMTP_PORT."
    else:
        reason = "An SMTP protocol error occurred. Check the mail provider's configuration and service status."
    status = f" SMTP status: {code}." if isinstance(code, int) else ""
    return f"{kind} e-mail failed during {stage}. {reason}{status}"


def _public_base_url() -> str:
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
    return settings.public_base_url.rstrip("/")


def activation_url(token: str) -> str:
    # A fragment keeps the secret out of proxy access logs and referrer headers.
    return f"{_public_base_url()}/activate#token={quote(token, safe='')}"


def _build_message(
    subject: str,
    to: str,
    text: str,
    html_body: str | None = None,
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.mail_from
    message["To"] = to
    message["Reply-To"] = settings.mail_reply_to
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=settings.mail_reply_to.rsplit("@", 1)[-1])
    message.set_content(text)
    if html_body:
        message.add_alternative(html_body, subtype="html")
    return message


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
    return _build_message(subject, user.email, text, html_body)


def _test_message(
    email: str,
    *,
    include_links: bool = True,
    plain_text: bool = False,
    custom_text: str | None = None,
) -> EmailMessage:
    if custom_text is not None:
        return _build_message(f"{settings.app_name} test e-mail", email, custom_text)
    base_url = _public_base_url()
    sent_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    smtp_server = f"{settings.smtp_host}:{settings.smtp_port} ({settings.smtp_security})"
    subject = f"{settings.app_name} test e-mail"

    details = [
        f"SMTP server: {smtp_server}",
        f"From: {settings.mail_from}",
        f"Reply-To: {settings.mail_reply_to}",
        f"Sent: {sent_at}",
    ]
    if include_links:
        details.insert(0, f"Application URL: {base_url}")
    text = (
        f"This is a test message from {settings.app_name}.\n\n"
        "If you received it, outgoing e-mail works and account invitations can be delivered.\n\n"
        + "\n".join(details)
        + "\n"
    )

    html_body = None
    if not plain_text:
        rows = []
        if include_links:
            rows.append(("Application URL", base_url))
        rows.extend([
            ("SMTP server", smtp_server),
            ("From", settings.mail_from),
            ("Reply-To", settings.mail_reply_to),
            ("Sent", sent_at),
        ])
        table = "".join(
            "<tr>"
            f'<td style="padding:3px 12px 3px 0">{html.escape(label)}</td>'
            f'<td style="padding:3px 0">{html.escape(value)}</td>'
            "</tr>"
            for label, value in rows
        )
        safe_app = html.escape(settings.app_name)
        html_body = f"""\
<!doctype html>
<html>
  <body style="margin:0;background:#fff8e7;color:#1b1b1f;font-family:Arial,sans-serif">
    <div style="max-width:560px;margin:0 auto;padding:32px 20px">
      <div style="background:#fffdf7;border:3px solid #1b1b1f;border-radius:20px;padding:28px;box-shadow:6px 6px 0 #1b1b1f">
        <p style="margin:0 0 8px;font-size:12px;font-weight:bold;letter-spacing:.12em;text-transform:uppercase;color:#ff4d6d">{safe_app}</p>
        <h1 style="margin:0 0 14px;font-size:24px">Test e-mail</h1>
        <p style="margin:0 0 12px">This is a test message from {safe_app}.</p>
        <p style="margin:0 0 18px">If you received it, outgoing e-mail works and account invitations can be delivered.</p>
        <table style="border-collapse:collapse;font-size:13px;color:#5f5b66">{table}</table>
      </div>
    </div>
  </body>
</html>
"""
    return _build_message(subject, email, text, html_body)


def _require_mail_configuration() -> None:
    if not settings.smtp_host:
        raise MailNotConfigured(
            "E-mail is not configured on the server. Set SMTP_HOST and PUBLIC_BASE_URL in backend/.env."
        )
    if not settings.public_base_url:
        raise MailNotConfigured(
            "The public app URL is not configured. Set PUBLIC_BASE_URL in backend/.env."
        )


def _send(message: EmailMessage, kind: str, context: str) -> None:
    security = settings.smtp_security
    if security not in ("starttls", "ssl", "none"):
        raise MailNotConfigured("SMTP_SECURITY must be starttls, ssl or none.")
    context_ssl = ssl.create_default_context()
    stage = "connection"
    try:
        if security == "ssl":
            smtp = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
                context=context_ssl,
            )
        else:
            smtp = smtplib.SMTP(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
            )
        with smtp:
            stage = "server greeting"
            smtp.ehlo()
            if security == "starttls":
                stage = "TLS negotiation"
                smtp.starttls(context=context_ssl)
                smtp.ehlo()
            if settings.smtp_username:
                stage = "authentication"
                smtp.login(settings.smtp_username, settings.smtp_password)
            stage = "message delivery"
            refused = smtp.send_message(message)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
            stage = "connection shutdown"
    except MailNotConfigured:
        raise
    except (OSError, smtplib.SMTPException, ssl.SSLError) as exc:
        # SMTP server responses are untrusted and could echo message contents.
        detail = _delivery_failure(exc, stage, kind)
        log.warning("Could not send %s e-mail (%s): %s", kind.lower(), type(exc).__name__, detail)
        raise MailDeliveryError(detail) from exc
    log.info("Sent %s e-mail (%s)", kind.lower(), context)


def send_activation_email(user, token: str) -> None:
    if not user.email:
        raise MailNotConfigured("The account has no e-mail address.")
    _require_mail_configuration()
    _send(_message(user, token), "Invitation", f"user {user.id}")


def send_test_email(
    email: str,
    *,
    include_links: bool = True,
    plain_text: bool = False,
    custom_text: str | None = None,
) -> None:
    _require_mail_configuration()
    message = _test_message(
        email, include_links=include_links, plain_text=plain_text, custom_text=custom_text,
    )
    _send(message, "Test", "test message")
