"""Integration tests for WebhookDispatcher with mock transport."""

import pytest
import httpx
from src.dispatcher import WebhookDispatcher, compute_backoff
from src.models import EventStatus, WebhookEvent
from src.storage import WebhookStorage


def test_compute_backoff_progression():
    b1 = compute_backoff(1, base_delay=1.0)
    b2 = compute_backoff(2, base_delay=1.0)
    b3 = compute_backoff(3, base_delay=1.0)

    assert 1.0 <= b1 <= 1.2
    assert 2.0 <= b2 <= 2.3
    assert 4.0 <= b3 <= 4.5


def test_dispatcher_immediate_success(tmp_path):
    storage = WebhookStorage(tmp_path / "test.db")

    # Mock handler that always returns 200
    def handler(request: httpx.Request):
        assert "X-Hub-Signature-256" in request.headers
        assert "X-Webhook-ID" in request.headers
        return httpx.Response(200, json={"status": "ok"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    dispatcher = WebhookDispatcher(storage=storage, client=client)

    event = WebhookEvent(
        event_type="test.event",
        target_url="http://mock.endpoint/webhook",
        payload={"msg": "hello"},
        secret="test_secret",
    )

    success = dispatcher.dispatch(event)
    assert success is True
    assert event.status == EventStatus.DELIVERED
    assert event.attempts_count == 1
    assert event.last_response_status == 200


def test_dispatcher_exhaustion_into_dlq(tmp_path):
    storage = WebhookStorage(tmp_path / "test.db")

    # Mock handler that always returns 500
    def handler(request: httpx.Request):
        return httpx.Response(500, json={"error": "server crash"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    dispatcher = WebhookDispatcher(storage=storage, client=client)

    event = WebhookEvent(
        event_type="failing.event",
        target_url="http://mock.endpoint/webhook",
        payload={"msg": "fail"},
        secret="test_secret",
        max_retries=2,
        base_delay_sec=0.01,
    )

    success = dispatcher.dispatch(event)
    assert success is False
    assert event.status == EventStatus.DEAD_LETTER
    assert event.attempts_count == 2

    # Verify DLQ query
    dlq_list = storage.get_dead_letter_events()
    assert len(dlq_list) == 1
    assert dlq_list[0].event_id == event.event_id
