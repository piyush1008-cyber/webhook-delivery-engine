# Webhook Delivery Engine

[![CI](https://github.com/piyush1008-cyber/webhook-delivery-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/piyush1008-cyber/webhook-delivery-engine/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Tests: Pytest](https://img.shields.io/badge/tests-pytest-brightgreen.svg)](https://docs.pytest.org/)
[![Security: HMAC--SHA256](https://img.shields.io/badge/security-HMAC--SHA256%20Signing-red.svg)](https://github.com/piyush1008-cyber/webhook-delivery-engine)
[![Reliability: Exponential Backoff & DLQ](https://img.shields.io/badge/reliability-Exponential%20Backoff%20%26%20DLQ-blue.svg)](https://github.com/piyush1008-cyber/webhook-delivery-engine)

> **High-reliability asynchronous webhook delivery engine in Python.** Implements cryptographic HMAC-SHA256 payload signing (`X-Hub-Signature-256`), exponential backoff retries with full jitter, idempotency tracking (`X-Webhook-ID`), and Dead Letter Queue (DLQ) containment.

---

## Architectural Workflow

```mermaid
sequenceDiagram
    participant App as Application Event
    participant Engine as Webhook Dispatcher
    participant DB as SQLite Audit Storage
    participant Target as Target Endpoint / Receiver
    participant DLQ as Dead Letter Queue

    App->>Engine: enqueue(event, target_url, secret)
    Engine->>Engine: Generate HMAC-SHA256 & UUID4
    Engine->>DB: Record PENDING Event
    
    loop Attempts <= Max Retries (e.g. 4)
        Engine->>Target: POST with X-Hub-Signature-256 & X-Webhook-ID
        alt 2xx HTTP Response
            Target-->>Engine: 200 OK
            Engine->>DB: Record DELIVERED & Latency
        else 5xx Error or Network Timeout
            Target-->>Engine: 503 Service Unavailable
            Engine->>DB: Log Attempt Failure
            Engine->>Engine: Calculate Exponential Backoff with Jitter
        end
    end

    opt Retries Exhausted
        Engine->>DLQ: Route to Dead Letter Queue
        Engine->>DB: Update Status = DEAD_LETTER
    end
```

---

## Key Features

- **Cryptographic Request Signing:** Signs each JSON payload with HMAC-SHA256 and supplies standard `X-Hub-Signature-256` header to guarantee authenticity.
- **Exponential Backoff with Jitter:** Uses full-jitter exponential backoff ($T = \text{base\_delay} \times 2^{\text{attempt}} + \text{jitter}$) to prevent thundering herd spikes against downstream subscriber endpoints.
- **Dead Letter Queue (DLQ):** Automatically quarantines permanently failed webhooks for operator inspection and re-driving.
- **Audit Logging & Telemetry:** Persists every transmission attempt, latency, HTTP status code, and error trace into SQLite.
- **Idempotency Guarantees:** Emits unique RFC 4122 UUID4 identifiers (`X-Webhook-ID`) enabling at-least-once deduplication on the consumer end.

---

## Quickstart & CLI Commands

### 1. Run Automated Demonstration
```bash
python main.py demo
```
Spins up a local HTTP receiver verifying signatures, sends immediate deliveries, tests automatic retry recovery on 503 errors, and verifies DLQ routing for persistent 500 errors.

### 2. View Delivery Metrics
```bash
python main.py status
```
Output:
```
--- Webhook Delivery Status Overview (webhooks.db) ---
  [DELIVERED]          :   12 events
  [FAILED_RETRYING]    :    1 events
  [DEAD_LETTER]        :    2 events
```

### 3. Inspect Dead Letter Queue (DLQ)
```bash
python main.py dlq
```

---

## Running the Test Suite

```bash
pytest -v
```

Unit and integration tests verify:
- HMAC-SHA256 signature generation and constant-time tampering detection
- Exponential backoff mathematically progressing across retry numbers
- Successful deliveries completing on attempt 1
- Failing endpoints triggering retries and routing to DLQ after max attempts.

---

## Author & License

- **Author:** Piyush Kangle ([@piyush1008-cyber](https://github.com/piyush1008-cyber))
- **Email:** piyushkangle@gmail.com
- **License:** [MIT License](LICENSE)
