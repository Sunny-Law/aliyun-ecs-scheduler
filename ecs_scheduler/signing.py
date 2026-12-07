"""阿里云 OpenAPI V3 请求签名。"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

API_VERSION = "2014-05-26"
SIGNATURE_ALGORITHM = "ACS3-HMAC-SHA256"
EMPTY_BODY_SHA256 = hashlib.sha256(b"").hexdigest()


@dataclass(frozen=True)
class SignedRequest:
    method: str
    url: str
    headers: dict[str, str]
    canonical_query: str
    canonical_request: str
    string_to_sign: str
    signature: str


def _rfc3986_encode(value: object) -> str:
    return urllib.parse.quote(str(value), safe="-_.~")


def _canonical_query(parameters: Mapping[str, object]) -> str:
    encoded = [
        (_rfc3986_encode(key), _rfc3986_encode(value))
        for key, value in parameters.items()
    ]
    encoded.sort(key=lambda item: (item[0], item[1]))
    return "&".join(f"{key}={value}" for key, value in encoded)


def sign_v3_request(
    *,
    access_key_id: str,
    access_key_secret: str,
    action: str,
    parameters: Mapping[str, object],
    region_id: str,
    request_time: datetime | None = None,
    nonce: str | None = None,
) -> SignedRequest:
    """构造一个使用空 POST 请求体的 ECS OpenAPI V3 签名请求。"""
    host = f"ecs.{region_id}.aliyuncs.com"
    canonical_query = _canonical_query(parameters)

    if request_time is None:
        request_time = datetime.now(UTC)
    elif request_time.tzinfo is None:
        request_time = request_time.replace(tzinfo=UTC)
    acs_date = request_time.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    signature_nonce = nonce if nonce is not None else secrets.token_hex(16)

    signed_header_values = {
        "host": host,
        "x-acs-action": action,
        "x-acs-content-sha256": EMPTY_BODY_SHA256,
        "x-acs-date": acs_date,
        "x-acs-signature-nonce": signature_nonce,
        "x-acs-version": API_VERSION,
    }
    canonical_headers = "".join(
        f"{key}:{value}\n" for key, value in signed_header_values.items()
    )
    signed_headers = ";".join(signed_header_values)
    canonical_request = (
        f"POST\n/\n{canonical_query}\n"
        f"{canonical_headers}\n"
        f"{signed_headers}\n"
        f"{EMPTY_BODY_SHA256}"
    )
    canonical_request_hash = hashlib.sha256(
        canonical_request.encode("utf-8")
    ).hexdigest()
    string_to_sign = f"{SIGNATURE_ALGORITHM}\n{canonical_request_hash}"
    signature = hmac.new(
        access_key_secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    authorization = (
        f"{SIGNATURE_ALGORITHM} Credential={access_key_id},"
        f"SignedHeaders={signed_headers},Signature={signature}"
    )
    headers = {
        "Host": host,
        "x-acs-action": action,
        "x-acs-content-sha256": EMPTY_BODY_SHA256,
        "x-acs-date": acs_date,
        "x-acs-signature-nonce": signature_nonce,
        "x-acs-version": API_VERSION,
        "Accept": "application/json",
        "Authorization": authorization,
    }
    url = f"https://{host}/"
    if canonical_query:
        url += f"?{canonical_query}"

    return SignedRequest(
        method="POST",
        url=url,
        headers=headers,
        canonical_query=canonical_query,
        canonical_request=canonical_request,
        string_to_sign=string_to_sign,
        signature=signature,
    )
