from email.message import EmailMessage

import aiosmtplib

from app.config import settings


async def send_email(
    recipient: str,
    subject: str,
    body: str
) -> None:
    message=EmailMessage()

    message["From"]=settings.email_from
    message["To"]=recipient
    message["Subject"]=subject

    message.set_content(body)

    await aiosmtplib.send(
        message,
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=settings.smtp_password.get_secret_value(),
        start_tls=True,   # Upgrades the SMTP connection to an encrypted connection before authentication.
        timeout=15
    )


async def send_verification_email(recipient: str,token: str) -> None:
    verification_link = (
        f"{settings.app_origin}/auth/verify-email#token={token}"
    )

    subject = "Verify your slotify account"

    body=(
        "Welcome to Slotify!\n\n"
        "Please verify your email using the link below.\n\n"
        f"{verification_link}\n\n"
        f"This link expires in {settings.email_verification_expire_hours} hours.\n\n"
        "If you did not create this account, please ignore this email."
    )

    await send_email(
        recipient=recipient,
        subject=subject,
        body=body,
    )


async def send_password_reset_email(
    recipient: str,
    token: str
)->None :
    reset_link = (
        f"{settings.app_origin}/auth/reset-password#token={token}"
    )

    subject="Reset your slotify Password"

    body=(
        "Hello,\n\n"
        "We received a request to reset your Slotify password.\n\n"
        "Click the link below to reset your password.\n\n"
        f"{reset_link}\n\n"
        f"This link expires in {settings.password_reset_expire_minutes} minutes.\n\n"
        "If you did not request a password reset, "
        "you can safely ignore this email."
    )

    await send_email(
        recipient=recipient,
        subject=subject,
        body=body,
    )

    