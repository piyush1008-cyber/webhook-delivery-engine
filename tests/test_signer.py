"""Unit tests for HMAC-SHA256 signing and verification."""

from src.signer import (
    sign_payload,
    sign_timestamped_payload,
    verify_signature,
    verify_timestamped_signature,
)


def test_sign_and_verify_payload():
    payload = {"event": "invoice.paid", "amount": 250.0}
    secret = "secret_key_123"

    signature = sign_payload(payload, secret)
    assert signature.startswith("sha256=")

    # Valid signature
    assert verify_signature(payload, signature, secret) is True

    # Tampered payload
    tampered_payload = {"event": "invoice.paid", "amount": 999.0}
    assert verify_signature(tampered_payload, signature, secret) is False

    # Wrong secret
    assert verify_signature(payload, signature, "wrong_secret") is False


def test_verify_malformed_signature():
    assert verify_signature({"a": 1}, "invalid_format", "secret") is False
    assert verify_signature({"a": 1}, "", "secret") is False


def test_timestamped_signature_and_replay_window():
    payload = {"event": "order.shipped", "id": 42}
    secret = "whsec_replay_guard"
    ts = 1_700_000_000

    header = sign_timestamped_payload(payload, secret, timestamp=ts)
    assert header.startswith(f"t={ts},v1=")

    # Valid within tolerance window
    assert verify_timestamped_signature(
        payload, header, secret, tolerance_seconds=300, current_time=ts + 120
    ) is True

    # Expired beyond replay tolerance
    assert verify_timestamped_signature(
        payload, header, secret, tolerance_seconds=300, current_time=ts + 301
    ) is False

    # Clock skew future attack outside tolerance
    assert verify_timestamped_signature(
        payload, header, secret, tolerance_seconds=300, current_time=ts - 301
    ) is False

    # Tampered payload or wrong timestamp prefix fails verification
    assert verify_timestamped_signature(
        {"event": "order.shipped", "id": 99},
        header,
        secret,
        tolerance_seconds=300,
        current_time=ts,
    ) is False
    assert verify_timestamped_signature(
        payload,
        f"t={ts + 1},v1=" + header.split("v1=", 1)[1],
        secret,
        tolerance_seconds=300,
        current_time=ts + 1,
    ) is False
    assert verify_timestamped_signature(payload, "malformed", secret) is False
