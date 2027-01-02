"""Lightweight async load test for FindIt API endpoints."""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time

import httpx


async def _worker(
    client: httpx.AsyncClient,
    paths: list[str],
    requests_per_worker: int,
    latencies_ms: list[float],
    errors: list[str],
) -> None:
    for idx in range(requests_per_worker):
        path = paths[idx % len(paths)]
        start = time.perf_counter()
        try:
            resp = await client.get(path)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            latencies_ms.append(elapsed_ms)
            if resp.status_code >= 400:
                errors.append(f"{path} -> {resp.status_code}")
        except httpx.HTTPError as exc:
            errors.append(f"{path} -> {exc}")


async def run_load_test(base_url: str, concurrency: int, total_requests: int) -> None:
    paths = [
        "/health",
        "/api/v1/locations/states",
        "/api/v1/locations/districts?state=Karnataka",
        "/api/v1/locations/categories",
    ]
    per_worker = max(1, total_requests // concurrency)
    latencies_ms: list[float] = []
    errors: list[str] = []

    t0 = time.perf_counter()
    async with httpx.AsyncClient(base_url=base_url, timeout=10.0) as client:
        await asyncio.gather(
            *[_worker(client, paths, per_worker, latencies_ms, errors) for _ in range(concurrency)]
        )
    total_sec = time.perf_counter() - t0
    latencies_ms.sort()
    p50 = statistics.median(latencies_ms) if latencies_ms else 0.0
    p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1] if latencies_ms else 0.0
    rps = len(latencies_ms) / total_sec if total_sec > 0 else 0.0
    print(f"Target: {base_url}")
    print(f"Requests: {len(latencies_ms)} | Concurrency: {concurrency} | Errors: {len(errors)}")
    print(f"Total time: {total_sec:.2f}s | Throughput: {rps:.1f} req/s")
    print(f"Latency (ms): p50={p50:.1f} | p95={p95:.1f} | max={max(latencies_ms, default=0.0):.1f}")
    if errors:
        print("Sample errors:", errors[:5])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--requests", type=int, default=120)
    args = parser.parse_args()
    asyncio.run(run_load_test(args.base_url, args.concurrency, args.requests))
