import asyncio
from argparse import ArgumentParser
from collections import Counter
from datetime import UTC, datetime
from math import ceil
from os import environ
from time import perf_counter
from uuid import uuid4

from httpx2 import AsyncClient, HTTPError

URL = "http://127.0.0.1:8001/v1/collect"


async def benchmark(requests: int, concurrency: int) -> None:
    semaphore = asyncio.Semaphore(concurrency)
    latencies: list[float] = []
    statuses: Counter[int | str] = Counter()

    headers = {
        "X-API-Key": environ["DISPATCHGATE_COLLECTION_API_KEY"],
    }

    async with AsyncClient(
        headers=headers,
        timeout=30,
        trust_env=False,
    ) as client:

        async def send_event() -> None:
            event = {
                "event_id": str(uuid4()),
                "event_type": "benchmark",
                "occurred_at": datetime.now(UTC).isoformat(),
                "payload": {"amount": 100},
            }

            async with semaphore:
                started = perf_counter()

                try:
                    response = await client.post(URL, json=event)
                    statuses[response.status_code] += 1
                except HTTPError:
                    statuses["error"] += 1
                finally:
                    latencies.append((perf_counter() - started) * 1000)

        started = perf_counter()

        await asyncio.gather(*(send_event() for _ in range(requests)))

        duration = perf_counter() - started

    latencies.sort()

    print(f"Requests: {requests}")
    print(f"Concurrency: {concurrency}")
    print(f"Duration: {duration:.2f} s")
    print(f"Throughput: {requests / duration:.2f} req/s")
    print(f"Successful throughput: {statuses[204] / duration:.2f} req/s")

    for percentile in (50, 95, 99):
        index = ceil(len(latencies) * percentile / 100) - 1
        print(f"p{percentile}: {latencies[index]:.2f} ms")

    print(f"Statuses: {dict(statuses)}")
    print(f"Error rate: {(requests - statuses[204]) / requests:.2%}")


def main() -> None:
    parser = ArgumentParser(description="Benchmark event collection.")
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=10)
    args = parser.parse_args()

    if args.requests < 1 or args.concurrency < 1:
        parser.error("Requests and concurrency must be positive.")

    asyncio.run(benchmark(args.requests, args.concurrency))


if __name__ == "__main__":
    main()
