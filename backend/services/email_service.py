"""
Secure Email Delivery Service for TraceX Sentinel 2.0.

Dispatches single-use 6-digit OTP codes via authenticated SMTP (STARTTLS).
- Fail-closed: raises EmailDeliveryError if SMTP configuration is missing or delivery fails.
- Never prints OTPs to stdout/console, never writes OTPs to log files, and never logs SMTP credentials.
- Renders a responsive TraceX-branded HTML email with a clean plain-text fallback.
"""

import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Optional

from backend.services.crypto import mask_email

logger = logging.getLogger("tracex.email")

# In-memory test spool populated ONLY during pytest runs after SMTP dispatch succeeds.
# NEVER exposed via any HTTP route, log, or production runtime.
_test_delivered_otps: dict[str, str] = {}


class EmailDeliveryError(Exception):
    """Raised when SMTP configuration is incomplete or email delivery fails."""


class EmailDeliveryService:
    @staticmethod
    def _get_smtp_config() -> dict:
        return {
            "host": (os.getenv("SMTP_HOST") or "").strip(),
            "port": int(os.getenv("SMTP_PORT", "587")),
            "user": (os.getenv("SMTP_USER") or "").strip(),
            "password": (os.getenv("SMTP_PASSWORD") or "").strip(),
            "from_addr": (os.getenv("SMTP_FROM") or "security@tracex.sentinel").strip(),
        }

    @staticmethod
    def _build_otp_email(to_email: str, from_addr: str, otp: str, purpose: str) -> EmailMessage:
        purpose_label = "Password Reset" if purpose.upper() == "PASSWORD_RESET" else "Two-Factor Login"
        subject = f"[TraceX Sentinel] {purpose_label} Verification Code"

        plain_text = (
            f"TraceX Sentinel — Security Verification\n"
            f"========================================\n\n"
            f"A {purpose_label.lower()} request was initiated for your TraceX Sentinel account.\n\n"
            f"Your 6-digit verification code is:\n\n"
            f"    {otp}\n\n"
            f"This code expires in 5 minutes and can only be used once.\n\n"
            f"SECURITY NOTICE: Never share this code with anyone. TraceX Sentinel personnel "
            f"will never ask you for your verification code.\n"
        )

        html_body = f"""\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{subject}</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:520px;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="background-color:#0f766e;padding:20px 28px;">
              <div style="font-size:18px;font-weight:700;color:#ffffff;letter-spacing:0.3px;">TraceX Sentinel</div>
              <div style="font-size:12px;color:#ccfbf1;margin-top:2px;">AML Transaction Monitoring &amp; Investigation Platform</div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;">
              <h1 style="margin:0 0 12px 0;font-size:18px;font-weight:700;color:#0f172a;">{purpose_label} Verification</h1>
              <p style="margin:0 0 20px 0;font-size:14px;line-height:1.5;color:#334155;">
                Use the single-use verification code below to complete your {purpose_label.lower()} request.
              </p>
              <div style="background-color:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:18px;text-align:center;margin:0 0 20px 0;">
                <div style="font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:1px;color:#64748b;margin-bottom:6px;">
                  One-Time Verification Code
                </div>
                <div style="font-family:'Courier New',Courier,monospace;font-size:32px;font-weight:700;letter-spacing:8px;color:#0f766e;">
                  {otp}
                </div>
              </div>
              <p style="margin:0 0 16px 0;font-size:13px;line-height:1.5;color:#475569;">
                This code is valid for <strong>5 minutes</strong> and can only be used once.
              </p>
              <div style="background-color:#fffbeb;border:1px solid #fde68a;border-radius:6px;padding:12px 14px;font-size:12px;line-height:1.5;color:#92400e;">
                <strong>Security Warning:</strong> Do not share this code with anyone. If you did not initiate this request, secure your account immediately.
              </div>
            </td>
          </tr>
          <tr>
            <td style="background-color:#f8fafc;border-top:1px solid #e2e8f0;padding:14px 28px;font-size:11px;color:#64748b;">
              Automated security notification from TraceX Sentinel. Do not reply to this message.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = to_email
        msg.set_content(plain_text)
        msg.add_alternative(html_body, subtype="html")
        return msg

    def send_otp_email(self, to_email: str, otp: str, purpose: str = "LOGIN") -> bool:
        """
        Deliver a 6-digit OTP to the user's registered email via configured SMTP.
        Fails closed (raises EmailDeliveryError) if SMTP is unconfigured or fails.
        """
        cfg = self._get_smtp_config()
        masked = mask_email(to_email)

        if not cfg["host"] or not cfg["user"] or not cfg["password"]:
            logger.error(f"[EmailService] SMTP configuration incomplete; cannot deliver OTP to {masked}.")
            raise EmailDeliveryError("Verification email delivery is unavailable. Please try again later.")

        msg = self._build_otp_email(to_email=to_email, from_addr=cfg["from_addr"], otp=otp, purpose=purpose)

        try:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=10) as server:
                server.starttls()
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        except Exception as e:
            # Log only exception class name — never raw exception text that might contain credentials or OTPs
            logger.error(f"[EmailService] SMTP delivery failed for {masked} ({type(e).__name__}).")
            raise EmailDeliveryError("Unable to deliver verification code. Please try again later.") from e

        logger.info(f"[EmailService] Delivered {purpose} OTP email to {masked} via SMTP.")

        # Populate in-memory test spool ONLY during active pytest execution
        if os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TRACEX_TEST_MODE") == "1":
            _test_delivered_otps[to_email.lower().strip()] = otp

        return True

    @staticmethod
    def get_last_delivered_otp_for_test(email: str) -> Optional[str]:
        """Internal test harness helper ONLY. NEVER call from HTTP routes or client code."""
        return _test_delivered_otps.get(email.lower().strip())

    @staticmethod
    def clear_test_spool():
        """Clear test OTP spool between test suites."""
        _test_delivered_otps.clear()


email_service = EmailDeliveryService()
