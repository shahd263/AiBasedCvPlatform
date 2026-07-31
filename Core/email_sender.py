"""SMTP email sender for password reset."""
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from Core.config import settings


def send_reset_email(to_email: str, otp: str) -> None:
    """Send a password reset OTP via SMTP."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Password Reset OTP – CVIQ"
    msg["From"] = settings.SMTP_USER
    msg["To"] = to_email

    plain = f"Your password reset OTP is: {otp}\n\nThis OTP expires in 10 minutes."
    html = f"""
    <html><body style="font-family:sans-serif;padding:24px;">
      <h2>Password Reset</h2>
      <p>Your One-Time Password (OTP) to reset your CVIQ password is:</p>
      <h1 style="color:#4F46E5;letter-spacing:4px;font-size:32px;margin:24px 0;">{otp}</h1>
      <p style="color:#888;font-size:12px;margin-top:24px;">
        OTP expires in 10 minutes. If you didn't request this, ignore this email.
      </p>
    </body></html>
    """

    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
        server.starttls()
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.SMTP_USER, to_email, msg.as_string())
