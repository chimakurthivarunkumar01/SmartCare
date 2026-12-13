from sqlalchemy.orm import Session
import httpx
import time

from app.config import settings
from app.models import Notification


def add_in_app_notification(
    db: Session,
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        channel="in_app",
        notification_type=notification_type,
        title=title,
        message=message,
        delivery_status="sent",
    )
    db.add(notification)
    return notification


def send_external_notification(
    channel: str,
    recipient: str,
    title: str,
    message: str,
) -> tuple[str, str | None]:
    if channel == "email":
        provider_url = settings.email_api_url
    elif channel == "sms":
        provider_url = settings.sms_api_url
    else:
        return "queued", "Unsupported external channel"
    if not provider_url:
        return "queued", f"{channel} provider is not configured"
    headers = {}
    provider_key = settings.email_api_key if channel == "email" else settings.sms_api_key
    if provider_key:
        headers["Authorization"] = f"Bearer {provider_key}"
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = httpx.post(
                provider_url,
                headers=headers,
                json={"recipient": recipient, "title": title, "message": message, "channel": channel},
                timeout=15,
            )
            response.raise_for_status()
            return "sent", None
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(0.25 * (attempt + 1))
    return "failed", f"{channel} provider delivery failed after retries: {last_error.__class__.__name__ if last_error else 'unknown'}"
