import html
import re
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from flask import current_app


def _build_html_email(subject: str, body: str) -> str:
    lowered = subject.lower()

    if "verify" in lowered:
        heading = "Verify your email address"
        intro = "Welcome aboard! Please use the verification code below to activate your SkyReserve account."
        label = "YOUR VERIFICATION CODE"
        security_note = "If you did not create this account, you can safely ignore this email."
        pattern = r"verification code is\s+([A-Za-z0-9_-]+)"
    elif "reset" in lowered:
        heading = "Reset your password"
        intro = "We received a request to reset your SkyReserve account password. Use the one-time token below in the password reset form."
        label = "YOUR PASSWORD RESET TOKEN"
        security_note = "If you did not request a password reset, you can safely ignore this email. Your password will not change unless the reset process is completed."
        pattern = r"form:\s*([A-Za-z0-9._~-]+)"
    else:
        heading = "A message from SkyReserve"
        intro = "Here is your account notification."
        label = "MESSAGE"
        security_note = "If you did not expect this email, you can safely ignore it."
        pattern = None

    match = re.search(pattern, body, re.IGNORECASE) if pattern else None
    value = match.group(1) if match else None

    expiry_match = re.search(r"expires in\s+([^.]+)", body, re.IGNORECASE)
    expiry = expiry_match.group(1).strip() if expiry_match else None

    if value:
        detail = (
            f"This code expires in {html.escape(expiry)}."
            if expiry else "Use this value to continue."
        )
        content = (
            f'<div style="font-size:11px;font-weight:700;letter-spacing:1.5px;color:#697589;margin-bottom:12px;">{label}</div>'
            f'<div style="font-size:30px;font-weight:800;letter-spacing:3px;line-height:1.5;color:#101827;overflow-wrap:anywhere;">{html.escape(value)}</div>'
            f'<p style="margin:12px 0 0;font-size:13px;color:#697589;">{detail}</p>'
        )
    else:
        content = (
            f'<div class="message">{html.escape(body)}</div>'
        )

    return f"""\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(heading)}</title>
</head>
<body style="margin:0;padding:24px 12px;background-color:#f1f3f7;font-family:Arial,Helvetica,sans-serif;color:#172033;">
  <div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #e5e8ef;">
    <div style="background:#101827;padding:30px 24px;text-align:center;">
      <div style="font-size:27px;font-weight:800;letter-spacing:0.5px;color:#f5c542;">✈ SkyReserve</div>
      <div style="margin-top:8px;font-size:11px;letter-spacing:2px;color:#d5dbea;">YOUR JOURNEY STARTS HERE</div>
    </div>
    <div style="padding:34px 28px 30px;">
      <h1 style="margin:0 0 14px;text-align:center;font-size:25px;line-height:1.3;color:#172033;">{html.escape(heading)}</h1>
      <p style="margin:0 0 27px;text-align:center;font-size:15px;line-height:1.7;color:#596579;">{html.escape(intro)}</p>
      <div style="padding:23px 15px;background:#f5f7fa;border:1px solid #e7eaf0;border-radius:12px;text-align:center;">
        {content}
      </div>
      <div style="margin-top:25px;padding:15px 16px;background:#fff9e8;border-left:4px solid #f5c542;border-radius:5px;">
        <p style="margin:0;font-size:13px;line-height:1.7;color:#65552c;">{html.escape(security_note)}</p>
      </div>
    </div>
    <div style="padding:19px 20px;background:#101827;text-align:center;">
      <div style="font-size:13px;font-weight:700;color:#f5c542;">SkyReserve</div>
      <div style="margin-top:6px;font-size:11px;color:#c1cada;">Your flights, your journey.</div>
      <div style="margin-top:12px;font-size:10px;color:#8995a8;">This is an automated account email. Please do not reply.</div>
    </div>
  </div>
</body>
</html>
"""



def _mask_email(address: str) -> str:
    """Return a masked email address safe for application logs."""
    if "@" not in address:
        return "***"

    local, domain = address.rsplit("@", 1)
    visible = local[:1] if local else ""
    return f"{visible}***@{domain}"


def _email_log_label(subject: str) -> str:
    lowered = subject.lower()
    if "verify" in lowered:
        return "verification"
    if "reset" in lowered:
        return "password reset"
    return "account notification"


def send_email(to_address: str, subject: str, body: str) -> None:
    mode = current_app.config["MAIL_MODE"]
    label = _email_log_label(subject)
    recipient = _mask_email(to_address)

    if mode == "console":
        if current_app.config["APP_ENV"] == "production":
            raise RuntimeError("Console email mode is forbidden in production")

        current_app.logger.info(
            "SkyReserve %s email prepared for %s (console mode).",
            label, recipient
        )
        current_app.logger.warning(
            "DEVELOPMENT ONLY - Email content for %s:\n%s",
            recipient,
            body
        )
        return

    if mode != "smtp":
        raise RuntimeError("MAIL_MODE must be 'console' or 'smtp'")

    host = current_app.config["SMTP_HOST"]
    if not host:
        raise RuntimeError("SMTP_HOST is required when MAIL_MODE=smtp")

    message = EmailMessage()
    message["From"] = formataddr(
        ("SkyReserve", current_app.config["MAIL_FROM"])
    )
    message["To"] = to_address
    message["Subject"] = subject

    message.set_content(body)
    message.add_alternative(
        _build_html_email(subject, body),
        subtype="html",
    )

    try:
        with smtplib.SMTP(
            host, current_app.config["SMTP_PORT"], timeout=15
        ) as server:
            server.ehlo()
            if current_app.config["SMTP_STARTTLS"]:
                server.starttls()
                server.ehlo()

            username = current_app.config["SMTP_USERNAME"]
            if username:
                server.login(username, current_app.config["SMTP_PASSWORD"])

            server.send_message(message)

        current_app.logger.info(
            "SkyReserve %s email sent successfully.", label.capitalize()
        )
        current_app.logger.info("Recipient: %s", recipient)
        current_app.logger.info(
            "OTP generated successfully."
            if label == "verification"
            else "Password reset token generated successfully."
            if label == "password reset"
            else "Account notification sent successfully."
        )

    except Exception as exc:
        current_app.logger.error(
            "SkyReserve %s email delivery failed for %s (%s).",
            label, recipient, type(exc).__name__
        )
        raise
