import smtplib
from email.message import EmailMessage

from flask import current_app


def send_email(to_address: str, subject: str, body: str) -> None:
    mode = current_app.config["MAIL_MODE"]
    if mode == "console":
        if current_app.config["APP_ENV"] == "production":
            raise RuntimeError("Console email mode is forbidden in production")
        # This is intentionally visible only in the local API server terminal.
        current_app.logger.warning(
            "DEVELOPMENT EMAIL to=%s subject=%s\n%s", to_address, subject, body
        )
        return

    if mode != "smtp":
        raise RuntimeError("MAIL_MODE must be 'console' or 'smtp'")
    host = current_app.config["SMTP_HOST"]
    if not host:
        raise RuntimeError("SMTP_HOST is required when MAIL_MODE=smtp")

    message = EmailMessage()
    message["From"] = current_app.config["MAIL_FROM"]
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(host, current_app.config["SMTP_PORT"], timeout=15) as server:
        server.ehlo()
        if current_app.config["SMTP_STARTTLS"]:
            server.starttls()
            server.ehlo()
        username = current_app.config["SMTP_USERNAME"]
        if username:
            server.login(username, current_app.config["SMTP_PASSWORD"])
        server.send_message(message)
