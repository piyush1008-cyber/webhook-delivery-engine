"""Command-line interface and demonstration runner for Webhook Delivery Engine."""

import argparse
import http.server
import json
import threading
import time
from pathlib import Path
from src.dispatcher import WebhookDispatcher
from src.models import EventStatus, WebhookEvent
from src.signer import verify_signature
from src.storage import WebhookStorage


def print_banner():
    banner = """
===================================================================
   WEBHOOK DELIVERY ENGINE - Event Dispatcher, HMAC & Retries      
===================================================================
    """
    print(banner)


def cmd_status(args):
    storage = WebhookStorage(db_path=args.db)
    summary = storage.get_summary()

    print(f"\n--- Webhook Delivery Status Overview ({args.db}) ---")
    if not summary:
        print("  No webhook events recorded.")
    else:
        for status, count in summary.items():
            badge = f"[{status}]"
            print(f"  {badge:<20} : {count:>4} events")
    print("-" * 50 + "\n")


def cmd_dlq(args):
    storage = WebhookStorage(db_path=args.db)
    dlq_events = storage.get_dead_letter_events()

    print(f"\n--- Dead Letter Queue ({len(dlq_events)} events) ---")
    if not dlq_events:
        print("  DLQ is clean. Zero failed events.")
    else:
        for e in dlq_events:
            print(f"  ID: {e.event_id}")
            print(f"    Type:     {e.event_type}")
            print(f"    Target:   {e.target_url}")
            print(f"    Attempts: {e.attempts_count}/{e.max_retries}")
            print(f"    Error:    {e.last_error}")
            print()
    print("-" * 50 + "\n")


def cmd_demo(args):
    print("[*] Starting local HTTP receiver with HMAC signature verification...")
    server_port = 8999
    shared_secret = "whsec_PiyushSecretKey2026!"
    received_events = []
    attempt_counters = {}

    class ReceiverHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            sig = self.headers.get("X-Hub-Signature-256", "")
            event_id = self.headers.get("X-Webhook-ID", "unknown")

            # Verify HMAC-SHA256
            is_valid = verify_signature(body, sig, shared_secret)
            if not is_valid:
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b'{"error": "invalid signature"}')
                return

            attempt_counters[event_id] = attempt_counters.get(event_id, 0) + 1
            curr_attempt = attempt_counters[event_id]

            # Simulate behavior based on path
            if self.path == "/fail-then-succeed" and curr_attempt < 2:
                self.send_response(503)
                self.end_headers()
                self.wfile.write(b'{"error": "transient database lock"}')
                return

            if self.path == "/always-fail":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b'{"error": "permanent internal error"}')
                return

            received_events.append(json.loads(body))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status": "received"}')

        def log_message(self, format, *args):
            pass  # Quiet logs during demo

    server = http.server.HTTPServer(("127.0.0.1", server_port), ReceiverHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    time.sleep(0.1)
    storage = WebhookStorage("demo_webhooks.db")
    dispatcher = WebhookDispatcher(storage=storage)

    print("\n--- TEST 1: Dispatching Immediate Success Webhook ---")
    ev1 = WebhookEvent(
        event_type="order.completed",
        target_url=f"http://127.0.0.1:{server_port}/success",
        payload={"order_id": 1042, "amount": 199.99, "currency": "USD"},
        secret=shared_secret,
    )
    ok1 = dispatcher.dispatch(ev1)
    print(f"  Result: Status={ev1.status.value}, Attempts={ev1.attempts_count}, Success={ok1}")

    print("\n--- TEST 2: Dispatching Transient Failure (Retries & Recovers) ---")
    ev2 = WebhookEvent(
        event_type="payment.processed",
        target_url=f"http://127.0.0.1:{server_port}/fail-then-succeed",
        payload={"payment_id": "pay_987", "status": "captured"},
        secret=shared_secret,
        base_delay_sec=0.1,
    )
    ok2 = dispatcher.dispatch(ev2)
    print(f"  Result: Status={ev2.status.value}, Attempts={ev2.attempts_count}, Success={ok2}")

    print("\n--- TEST 3: Dispatching Permanent Failure (Exhausts into DLQ) ---")
    ev3 = WebhookEvent(
        event_type="user.deleted",
        target_url=f"http://127.0.0.1:{server_port}/always-fail",
        payload={"user_id": 999},
        secret=shared_secret,
        max_retries=3,
        base_delay_sec=0.1,
    )
    ok3 = dispatcher.dispatch(ev3)
    print(f"  Result: Status={ev3.status.value}, Attempts={ev3.attempts_count}, Success={ok3}")

    print("\n--- Final Delivery Summary ---")
    print(storage.get_summary())
    server.shutdown()
    print("\n[+] Webhook Delivery Engine demonstration complete!")


def main():
    print_banner()
    parser = argparse.ArgumentParser(description="Webhook Delivery Engine - HMAC & Exponential Retries")
    parser.add_argument("--db", default="webhooks.db", help="Path to database (default: webhooks.db)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # status
    p_status = subparsers.add_parser("status", help="Show delivery status metrics")
    p_status.set_defaults(func=cmd_status)

    # dlq
    p_dlq = subparsers.add_parser("dlq", help="List dead letter queue events")
    p_dlq.set_defaults(func=cmd_dlq)

    # demo
    p_demo = subparsers.add_parser("demo", help="Run automated end-to-end demonstration")
    p_demo.set_defaults(func=cmd_demo)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
