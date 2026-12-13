from __future__ import annotations

import base64
from typing import Any

import httpx

from app.config import settings


def paypal_configured() -> bool:
    return bool(settings.paypal_client_id and settings.paypal_client_secret)


def _paypal_headers() -> dict[str, str]:
    credentials = f"{settings.paypal_client_id}:{settings.paypal_client_secret}"
    token = base64.b64encode(credentials.encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/x-www-form-urlencoded"}


def create_paypal_order(amount: str, bill_id: int) -> dict[str, Any]:
    if not paypal_configured():
        raise RuntimeError("PayPal sandbox credentials are not configured")

    with httpx.Client(timeout=20) as client:
        token_response = client.post(
            f"{settings.paypal_base_url.rstrip('/')}/v1/oauth2/token",
            headers=_paypal_headers(),
            data={"grant_type": "client_credentials"},
        )
        token_response.raise_for_status()
        access_token = token_response.json()["access_token"]

        order_response = client.post(
            f"{settings.paypal_base_url.rstrip('/')}/v2/checkout/orders",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={
                "intent": "CAPTURE",
                "purchase_units": [{
                    "reference_id": str(bill_id),
                    "description": f"SmartCare bill #{bill_id}",
                    "amount": {
                        "currency_code": settings.paypal_currency,
                        "value": amount,
                    },
                }],
            },
        )
        order_response.raise_for_status()
        data = order_response.json()
        approval_url = next(
            (link["href"] for link in data.get("links", []) if link.get("rel") == "approve"),
            None,
        )
        return {"order_id": data["id"], "approval_url": approval_url, "status": data["status"]}


def capture_paypal_order(order_id: str) -> dict[str, Any]:
    if not paypal_configured():
        raise RuntimeError("PayPal sandbox credentials are not configured")

    with httpx.Client(timeout=20) as client:
        token_response = client.post(
            f"{settings.paypal_base_url.rstrip('/')}/v1/oauth2/token",
            headers=_paypal_headers(),
            data={"grant_type": "client_credentials"},
        )
        token_response.raise_for_status()
        access_token = token_response.json()["access_token"]
        capture_response = client.post(
            f"{settings.paypal_base_url.rstrip('/')}/v2/checkout/orders/{order_id}/capture",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
        )
        capture_response.raise_for_status()
        data = capture_response.json()
        captures = [
            capture
            for purchase in data.get("purchase_units", [])
            for capture in purchase.get("payments", {}).get("captures", [])
        ]
        captured = next((capture for capture in captures if capture.get("status") == "COMPLETED"), None)
        return {
            "order_id": data["id"],
            "status": data["status"],
            "capture_id": captured.get("id") if captured else None,
            "amount": captured.get("amount", {}).get("value") if captured else None,
            "currency": captured.get("amount", {}).get("currency_code") if captured else None,
        }


def payer_configured() -> bool:
    return bool(
        settings.payer_api_base_url
        and settings.payer_oauth_token_url
        and settings.payer_client_id
        and settings.payer_client_secret
    )


def submit_approved_payer_claim(payload: dict[str, Any]) -> dict[str, Any]:
    if not payer_configured():
        raise RuntimeError("Approved payer API credentials are not configured")

    with httpx.Client(timeout=30) as client:
        token_response = client.post(
            settings.payer_oauth_token_url,
            data={"grant_type": "client_credentials"},
            auth=(settings.payer_client_id, settings.payer_client_secret),
        )
        token_response.raise_for_status()
        access_token = token_response.json()["access_token"]
        response = client.post(
            f"{settings.payer_api_base_url.rstrip('/')}/claims",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        return response.json()
