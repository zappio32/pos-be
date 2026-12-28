import smtplib
import ssl
from email.message import EmailMessage

from pos_api.config import Settings


class EmailDeliveryUnavailable(RuntimeError):
    pass


def send_identity_link(
    settings: Settings,
    address: str,
    *,
    subject: str,
    url: str,
    one_time_code: str,
) -> None:
    if not all(
        (
            settings.smtp_host,
            settings.smtp_username,
            settings.smtp_password,
            settings.smtp_from_email,
            settings.app_public_url,
        )
    ):
        raise EmailDeliveryUnavailable("Identity email delivery is not configured")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = address
    message.set_content(
        f"Open this secure page and enter the one-time code below:\n{url}\n\n"
        f"One-time code: {one_time_code}\n"
    )

    context = ssl.create_default_context()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(message)
