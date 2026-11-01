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
