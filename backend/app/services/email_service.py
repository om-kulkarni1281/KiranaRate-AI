"""Transactional email delivery abstraction using environment-configured SMTP."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmailConfigurationError(RuntimeError):
    """Raised when SMTP settings are incomplete or missing."""


class EmailDeliveryError(RuntimeError):
    """Raised when an email cannot be delivered by the configured provider."""


class EmailProvider(Protocol):
    """Protocol for transactional email delivery providers."""

    def is_configured(self) -> bool:
        ...

    def send_password_reset_otp(
        self,
        *,
        to_email: str,
        recipient_name: str,
        otp_code: str,
        ttl_minutes: int,
    ) -> None:
        ...


class SmtpEmailProvider:
    """SMTP email provider supporting STARTTLS (587) and implicit SSL (465)."""

    def __init__(self, cfg: Settings) -> None:
        self._host = cfg.smtp_host.strip().strip('"').strip("'")
        self._port = int(cfg.smtp_port)
        self._username = cfg.smtp_username.strip().strip('"').strip("'")
        raw_pw = (cfg.smtp_password or "").strip().strip('"').strip("'")
        if "gmail" in self._host.lower():
            # Google App Passwords are often copied with 4-char space groupings
            raw_pw = "".join(raw_pw.split())
        self._password = raw_pw
        raw_from = cfg.smtp_from_email.strip().strip('"').strip("'")
        if not raw_from and "@" in self._username:
            raw_from = self._username
        self._from_email = raw_from
        self._use_tls = bool(cfg.smtp_use_tls)

    def is_configured(self) -> bool:
        return bool(self._host and self._from_email and self._port > 0)

    def diagnostic_summary(self) -> dict[str, object]:
        return {
            "configured": self.is_configured(),
            "host_set": bool(self._host),
            "port": self._port,
            "from_set": bool(self._from_email),
            "username_set": bool(self._username),
            "password_set": bool(self._password),
            "use_tls": self._use_tls,
        }

    def send_password_reset_otp(
        self,
        *,
        to_email: str,
        recipient_name: str,
        otp_code: str,
        ttl_minutes: int,
    ) -> None:
        if not self.is_configured():
            logger.error(
                "SMTP configuration incomplete (host_set=%s, from_set=%s, port=%s)",
                bool(self._host),
                bool(self._from_email),
                self._port,
            )
            raise EmailConfigurationError(
                "SMTP email delivery is not configured (SMTP_HOST and SMTP_FROM_EMAIL are required)."
            )

        safe_name = escape(recipient_name.strip() or "Store Owner")
        safe_otp = escape(otp_code)
        msg = EmailMessage()
        msg["Subject"] = "KiranaIQ Password Reset Verification Code"
        msg["From"] = f"KiranaIQ Security <{self._from_email}>"
        msg["To"] = to_email

        msg.set_content(
            "\n".join(
                [
                    f"Hello {recipient_name.strip() or 'Store Owner'},",
                    "",
                    "We received a request to reset your KiranaIQ V2 password.",
                    f"Your 6-digit verification code is: {otp_code}",
                    "",
                    f"This code expires in {ttl_minutes} minutes and can only be used once.",
                    "If you did not request a password reset, you can safely ignore this email.",
                    "",
                    "— KiranaIQ Security",
                ]
            )
        )

        msg.add_alternative(
            f"""<!DOCTYPE html>
<html lang="en">
  <body style="margin:0;padding:24px;background:#f8fafc;font-family:Inter,Arial,sans-serif;color:#0f172a;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;">
      <tr>
        <td style="background:#14532d;padding:20px 24px;color:#ffffff;">
          <div style="font-size:18px;font-weight:700;letter-spacing:-0.01em;">KiranaIQ</div>
          <div style="font-size:12px;color:#bbf7d0;margin-top:2px;">Account Security Verification</div>
        </td>
      </tr>
      <tr>
        <td style="padding:24px;">
          <p style="margin:0 0 12px;font-size:14px;line-height:1.5;">Hello {safe_name},</p>
          <p style="margin:0 0 16px;font-size:14px;line-height:1.5;color:#334155;">
            Use the verification code below to reset your KiranaIQ V2 password:
          </p>
          <div style="margin:20px 0;padding:16px;background:#f1f5f9;border:1px solid #cbd5e1;border-radius:8px;text-align:center;">
            <span style="font-family:monospace;font-size:28px;font-weight:700;letter-spacing:6px;color:#0f172a;">{safe_otp}</span>
          </div>
          <p style="margin:0 0 8px;font-size:13px;color:#475569;">
            This code expires in <strong>{ttl_minutes} minutes</strong> and can be used only once.
          </p>
          <p style="margin:0;font-size:12px;color:#64748b;">
            If you did not request this reset, ignore this email and your password will remain unchanged.
          </p>
        </td>
      </tr>
    </table>
  </body>
</html>""",
            subtype="html",
        )

        context = ssl.create_default_context()
        mode = "SSL" if self._port == 465 else ("STARTTLS" if self._use_tls else "PLAIN")
        logger.info(
            "SMTP stage=connecting host=%s port=%s mode=%s auth_configured=%s",
            self._host,
            self._port,
            mode,
            bool(self._username and self._password),
        )
        try:
            if self._port == 465:
                with smtplib.SMTP_SSL(self._host, self._port, timeout=15, context=context) as server:
                    logger.info("SMTP stage=connected host=%s port=%s mode=%s", self._host, self._port, mode)
                    server.ehlo()
                    if self._username and self._password:
                        server.login(self._username, self._password)
                        logger.info("SMTP stage=auth_ok host=%s port=%s mode=%s", self._host, self._port, mode)
                    refused = server.send_message(msg)
            else:
                with smtplib.SMTP(self._host, self._port, timeout=15) as server:
                    logger.info("SMTP stage=connected host=%s port=%s mode=%s", self._host, self._port, mode)
                    server.ehlo()
                    if self._use_tls:
                        server.starttls(context=context)
                        server.ehlo()
                        logger.info("SMTP stage=starttls_ok host=%s port=%s", self._host, self._port)
                    if self._username and self._password:
                        server.login(self._username, self._password)
                        logger.info("SMTP stage=auth_ok host=%s port=%s mode=%s", self._host, self._port, mode)
                    refused = server.send_message(msg)
            if refused:
                logger.error(
                    "SMTP stage=send_refused host=%s port=%s refused_count=%d",
                    self._host,
                    self._port,
                    len(refused),
                )
                raise EmailDeliveryError("Recipient was rejected by the SMTP server.")
            logger.info("SMTP stage=send_accepted host=%s port=%s mode=%s refused_count=0", self._host, self._port, mode)
        except EmailDeliveryError:
            raise
        except smtplib.SMTPAuthenticationError as exc:
            logger.error(
                "SMTP stage=auth_failed host=%s port=%s mode=%s code=%s",
                self._host,
                self._port,
                mode,
                getattr(exc, "smtp_code", None),
            )
            raise EmailDeliveryError("SMTP authentication failed. Check SMTP_USERNAME and SMTP_PASSWORD.") from exc
        except smtplib.SMTPConnectError as exc:
            logger.error(
                "SMTP stage=connect_failed host=%s port=%s mode=%s code=%s",
                self._host,
                self._port,
                mode,
                getattr(exc, "smtp_code", None),
            )
            raise EmailDeliveryError("Unable to connect to SMTP server.") from exc
        except smtplib.SMTPResponseException as exc:
            logger.error(
                "SMTP stage=server_rejected host=%s port=%s type=%s code=%s",
                self._host,
                self._port,
                type(exc).__name__,
                getattr(exc, "smtp_code", None),
            )
            raise EmailDeliveryError("Unable to send verification email at this time.") from exc
        except OSError as exc:
            logger.error(
                "SMTP stage=network_error host=%s port=%s type=%s errno=%s",
                self._host,
                self._port,
                type(exc).__name__,
                getattr(exc, "errno", None),
            )
            raise EmailDeliveryError("Unable to send verification email at this time.") from exc
        except Exception as exc:
            logger.error(
                "SMTP stage=delivery_error host=%s port=%s type=%s",
                self._host,
                self._port,
                type(exc).__name__,
            )
            raise EmailDeliveryError("Unable to send verification email at this time.") from exc


def build_email_provider(cfg: Settings) -> EmailProvider:
    return SmtpEmailProvider(cfg)
