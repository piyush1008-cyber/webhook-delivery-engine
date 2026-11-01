"""Unit tests for HMAC-SHA256 signing and verification."""

from src.signer import sign_payload, verify_signature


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
