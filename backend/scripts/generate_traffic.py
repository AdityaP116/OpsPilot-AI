"""Traffic generator for synthetic payment_api load and fault testing."""

from __future__ import annotations

import argparse
import statistics
import time

import httpx


def percentile(sorted_values: list[float], pct: float) -> float:
    """Compute nearest-rank percentile from a sorted list of values."""
    if not sorted_values:
        return 0.0
    idx = max(0, min(len(sorted_values) - 1, int(round((pct / 100.0) * (len(sorted_values) - 1)))))
    return sorted_values[idx]


def run_traffic(
    *,
    base_url: str = "http://127.0.0.1:8001",
    rate: float = 5.0,
    duration: float = 120.0,
    fault: str | None = None,
    reset: bool = False,
) -> dict[str, object]:
    """Send steady POST /payments traffic and return status counts and p50/p95 latency."""
    counts = {"2xx": 0, "4xx": 0, "5xx": 0, "errors": 0}
    latencies_ms: list[float] = []
    interval = 1.0 / max(rate, 0.1)

    with httpx.Client(base_url=base_url, timeout=10.0, trust_env=False) as client:
        if reset:
            client.post("/admin/reset").raise_for_status()
        if fault:
            client.post(
                "/admin/inject-fault",
                json={"fault_name": fault, "duration_seconds": max(1, int(duration) + 30)},
            ).raise_for_status()

        deadline = time.monotonic() + duration
        i = 0
        while time.monotonic() < deadline:
            t0 = time.perf_counter()
            try:
                resp = client.post(
                    "/payments",
                    json={
                        "amount": "25.00",
                        "currency": "USD",
                        "customer_id": f"cust_{i % 50}",
                    },
                )
                elapsed = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(elapsed)
                if 200 <= resp.status_code < 300:
                    counts["2xx"] += 1
                elif 400 <= resp.status_code < 500:
                    counts["4xx"] += 1
                elif resp.status_code >= 500:
                    counts["5xx"] += 1
            except Exception:
                counts["errors"] += 1
            i += 1
            sleep_for = interval - (time.perf_counter() - t0)
            if sleep_for > 0:
                time.sleep(sleep_for)

    latencies_ms.sort()
    p50 = round(statistics.median(latencies_ms), 2) if latencies_ms else 0.0
    p95 = round(percentile(latencies_ms, 95.0), 2)
    return {
        "2xx": counts["2xx"],
        "4xx": counts["4xx"],
        "5xx": counts["5xx"],
        "errors": counts["errors"],
        "p50_ms": p50,
        "p95_ms": p95,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate steady POST /payments traffic.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--rate", type=float, default=5.0)
    parser.add_argument("--duration", type=float, default=120.0)
    parser.add_argument("--fault", default=None)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    summary = run_traffic(
        base_url=args.base_url,
        rate=args.rate,
        duration=args.duration,
        fault=args.fault,
        reset=args.reset,
    )
    print(
        f"2xx={summary['2xx']} 4xx={summary['4xx']} 5xx={summary['5xx']} "
        f"errors={summary['errors']} p50_ms={summary['p50_ms']} p95_ms={summary['p95_ms']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
