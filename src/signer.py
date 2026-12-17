"""Cryptographic HMAC-SHA256 signature generation and verification."""

from __future__ import annotations

import hmac
import hashlib
import json
from typing import Any, Dict


def sign_payload(payload: Dict[str, Any] | str, secret: str) -> str:
    """Computes HMAC-SHA256 signature for a payload using the secret key."""
    if isinstance(payload, dict):
        # Sort keys for deterministic JSON serialization
        serialized = json.dumps(payload, sort_keys=True, separators=(',', ':'))
    else:
        serialized = payload

    secret_bytes = secret.encode("utf-8")
    payload_bytes = serialized.encode("utf-8")

    digest = hmac.new(secret_bytes, payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(payload: Dict[str, Any] | str, header_signature: str, secret: str) -> bool:
    """Verifies HMAC-SHA256 signature using constant-time comparison."""
    if not header_signature or not header_signature.startswith("sha256="):
        return False

    expected_signature = sign_payload(payload, secret)
    return hmac.compare_digest(expected_signature, header_signature)


def sign_timestamped_payload(
    payload: Dict[str, Any] | str,
    secret: str,
    timestamp: int | None = None,
) -> str:
    """Generates a timestamp-bound HMAC signature header (`t=<epoch>,v1=<hex>`)."""
    import time

    ts = int(time.time()) if timestamp is None else int(timestamp)
    payload_sig = sign_payload(payload, secret)
    v1_digest = sign_payload(f"{ts}.{payload_sig}", secret).split("=", 1)[1]
    return f"t={ts},v1={v1_digest}"


def verify_timestamped_signature(
    payload: Dict[str, Any] | str,
    header_signature: str,
    secret: str,
    tolerance_seconds: int = 300,
    current_time: int | None = None,
) -> bool:
    """Verifies timestamped HMAC signature and rejects stale/replayed requests."""
    import time

    if not header_signature or tolerance_seconds < 0:
        return False

    parts: Dict[str, str] = {}
    for segment in header_signature.split(","):
        if "=" not in segment:
            continue
        key, value = segment.split("=", 1)
        parts[key.strip()] = value.strip()

    if "t" not in parts or "v1" not in parts:
        return False

    try:
        ts = int(parts["t"])
    except ValueError:
        return False

    now = int(time.time()) if current_time is None else int(current_time)
    if abs(now - ts) > tolerance_seconds:
        return False

    expected_header = sign_timestamped_payload(payload, secret, timestamp=ts)
    expected_v1 = expected_header.split("v1=", 1)[1]
    return hmac.compare_digest(expected_v1, parts["v1"])
