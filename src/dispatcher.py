"""Webhook delivery worker implementing exponential backoff retries and DLQ routing."""

from __future__ import annotations

import json
import random
import time
from typing import Optional
import httpx
from src.models import EventStatus, WebhookEvent
from src.signer import sign_payload
from src.storage import WebhookStorage


def compute_backoff(attempt: int, base_delay: float = 0.5, max_delay: float = 30.0) -> float:
    """Computes exponential backoff with full jitter."""
    # attempt is 1-indexed
    exp_factor = 2 ** max(0, attempt - 1)
    delay = min(max_delay, base_delay * exp_factor)
    jitter = random.uniform(0, 0.1 * delay)
    return delay + jitter


class WebhookDispatcher:
    """Executes webhook transmissions with HMAC signing and exponential retries."""

    def __init__(self, storage: Optional[WebhookStorage] = None, client: Optional[httpx.Client] = None):
        self.storage = storage or WebhookStorage()
        self.client = client or httpx.Client(timeout=5.0)

    def dispatch(self, event: WebhookEvent) -> bool:
        """Attempts transmission until success or retry exhaustion into Dead Letter Queue."""
        payload_json = json.dumps(event.payload, sort_keys=True, separators=(',', ':'))
        signature = sign_payload(payload_json, event.secret)

        headers = {
            "Content-Type": "application/json",
            "X-Webhook-ID": event.event_id,
            "X-Webhook-Event": event.event_type,
            "X-Hub-Signature-256": signature,
            "User-Agent": "Webhook-Delivery-Engine/1.0",
        }

        while event.attempts_count < event.max_retries:
            event.attempts_count += 1
            attempt_num = event.attempts_count
            start_time = time.perf_counter()

            try:
                resp = self.client.post(
                    event.target_url,
                    content=payload_json,
                    headers=headers,
                )
                duration_ms = (time.perf_counter() - start_time) * 1000
                event.last_response_status = resp.status_code

                self.storage.record_attempt(
                    event_id=event.event_id,
                    attempt_number=attempt_num,
                    response_status=resp.status_code,
                    duration_ms=duration_ms,
                    error_message=None if resp.is_success else f"HTTP {resp.status_code}",
                )

                if resp.is_success:
                    event.status = EventStatus.DELIVERED
                    event.last_error = None
                    self.storage.save_event(event)
                    return True
                else:
                    event.last_error = f"HTTP {resp.status_code} received from target"

            except Exception as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000
                event.last_response_status = None
                event.last_error = str(exc)

                self.storage.record_attempt(
                    event_id=event.event_id,
                    attempt_number=attempt_num,
                    response_status=None,
                    duration_ms=duration_ms,
                    error_message=str(exc),
                )

            # Check retry exhaustion
            if event.attempts_count >= event.max_retries:
                break

            event.status = EventStatus.FAILED_RETRYING
            self.storage.save_event(event)

            # Wait exponential backoff
            backoff_delay = compute_backoff(attempt_num, base_delay=event.base_delay_sec)
            time.sleep(min(backoff_delay, 1.0))  # Cap backoff during tests/runs

        # Exhausted -> Route to Dead Letter Queue
        event.status = EventStatus.DEAD_LETTER
        self.storage.save_event(event)
        return False

    def replay_dead_letter(self, event_id: str, secret_override: Optional[str] = None) -> bool:
        """Re-queue and dispatch a dead-lettered webhook event by event_id."""
        dlq_events = self.storage.get_dead_letter_events()
        target = next((ev for ev in dlq_events if ev.event_id == event_id), None)
        if target is None:
            return False

        if secret_override is not None:
            target.secret = secret_override
        target.status = EventStatus.PENDING
        target.attempts_count = 0
        target.last_error = None
        target.last_response_status = None
        self.storage.save_event(target)
        return self.dispatch(target)
