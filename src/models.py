"""Data structures for webhook events and delivery attempts."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional


class EventStatus(str, Enum):
    PENDING = "PENDING"
    DELIVERED = "DELIVERED"
    FAILED_RETRYING = "FAILED_RETRYING"
    DEAD_LETTER = "DEAD_LETTER"


@dataclass
class WebhookEvent:
    """Represents a webhook event queued for transmission."""
    event_type: str
    target_url: str
    payload: Dict[str, Any]
    secret: str
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    max_retries: int = 4
    base_delay_sec: float = 0.5
    status: EventStatus = EventStatus.PENDING
    attempts_count: int = 0
    last_response_status: Optional[int] = None
    last_error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
