
import os
from decimal import Decimal

import requests
from django.conf import settings


SANDBOX = getattr(settings, "SSLCOMMERZ_IS_SANDBOX", True)
BASE = (
    "https://sandbox.sslcommerz.com"
    if SANDBOX
    else "https://securepay.sslcommerz.com"
)


def credentials():
    store_id = os.getenv("SSLCOMMERZ_STORE_ID", "")
    store_password = os.getenv("SSLCOMMERZ_STORE_PASSWORD", "")

    if not store_id or not store_password:
        raise RuntimeError(
            "SSLCOMMERZ credentials are missing from the environment."
        )

    return store_id, store_password


def initiate_session(donation, request):
    store_id, store_password = credentials()

    data = {
        "store_id": store_id,
        "store_passwd": store_password,
        "total_amount": str(
            Decimal(donation.amount).quantize(Decimal("0.01"))
        ),
        "currency": "BDT",
        "tran_id": donation.tran_id,
        "success_url": request.build_absolute_uri(
            f"/payments/{donation.pk}/success/"
        ),
        "fail_url": request.build_absolute_uri(
            f"/payments/{donation.pk}/fail/"
        ),
        "cancel_url": request.build_absolute_uri(
            f"/payments/{donation.pk}/cancel/"
        ),
        "ipn_url": request.build_absolute_uri("/payments/ipn/"),
        "cus_name": (
            donation.donor.get_full_name() or donation.donor.username
        )[:50],
        "cus_email": donation.donor.email or "donor@example.com",
        "cus_add1": "Bangladesh",
        "cus_city": donation.donor.profile.district or "Dhaka",
        "cus_country": "Bangladesh",
        "cus_phone": donation.donor.profile.phone or "01700000000",
        "shipping_method": "NO",
        "product_name": f"Donation for {donation.need.title}"[:250],
        "product_category": "Donation",
        "product_profile": "non-physical-goods",
        "value_a": str(donation.pk),
    }

    try:
        response = requests.post(
            f"{BASE}/gwprocess/v4/api.php",
            data=data,
            timeout=(5, 12),
        )
        response.raise_for_status()
        payload = response.json()

    except requests.exceptions.Timeout as exc:
        raise RuntimeError(
            "The payment gateway did not respond in time. "
            "Please try again later."
        ) from exc

    except requests.exceptions.RequestException as exc:
        raise RuntimeError(
            "The payment gateway is temporarily unreachable. "
            "Please try again later."
        ) from exc

    except ValueError as exc:
        raise RuntimeError(
            "The payment gateway returned an invalid response."
        ) from exc

    if (
        payload.get("status") != "SUCCESS"
        or not payload.get("GatewayPageURL")
    ):
        raise RuntimeError(
            payload.get(
                "failedreason",
                "Could not create the payment session."
            )
        )

    return payload


def validate_transaction(val_id):
    store_id, store_password = credentials()

    try:
        response = requests.get(
            f"{BASE}/validator/api/validationserverAPI.php",
            params={
                "val_id": val_id,
                "store_id": store_id,
                "store_passwd": store_password,
                "format": "json",
            },
            timeout=(5, 12),
        )
        response.raise_for_status()
        return response.json()

    except requests.exceptions.Timeout as exc:
        raise RuntimeError(
            "Payment verification timed out."
        ) from exc

    except requests.exceptions.RequestException as exc:
        raise RuntimeError(
            "The payment verification service is unavailable."
        ) from exc

    except ValueError as exc:
        raise RuntimeError(
            "The payment verification service returned an invalid response."
        ) from exc
