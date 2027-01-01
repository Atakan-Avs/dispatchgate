import asyncio
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import AsyncClient, MockTransport, Request, Response
from sqlalchemy import Engine, text

from app.database import create_database_engine
from app.webhook_worker import deliver_one

MANAGEMENT_HEADERS = {"X-API-Key": "m" * 43}


def create_destination(client: TestClient, name: str) -> None:
    response = client.post(
        "/v1/destinations",
        json={"name": name, "url": f"https://{name}.test/events"},
        headers=MANAGEMENT_HEADERS,
    )
    assert response.status_code == 201


def set_active(client: TestClient, name: str, is_active: bool) -> None:
    response = client.patch(
        f"/v1/destinations/{name}",
        json={"is_active": is_active},
        headers=MANAGEMENT_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is is_active


def create_event(client: TestClient) -> str:
    event_id = str(uuid4())
    response = client.post(
        "/v1/collect",
        json={
            "event_id": event_id,
            "event_type": "purchase",
            "occurred_at": "2026-12-12T12:00:00Z",
            "payload": {},
        },
        headers={"X-API-Key": "c" * 43},
    )
    assert response.status_code == 204
    return event_id


def deliver_all(statuses: dict[str, int]) -> list[str]:
    """Deliver everything that is due and return the hosts that were called."""
    hosts: list[str] = []

    def handler(request: Request) -> Response:
        hosts.append(request.url.host)
        return Response(statuses[request.url.host])

    async def run() -> None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                while await deliver_one(engine, http_client) is not None:
                    pass
        finally:
            await engine.dispose()

    asyncio.run(run())
    return hosts


def get_statuses(client: TestClient, event_id: str) -> dict[str, str]:
    event = client.get(f"/v1/events/{event_id}", headers=MANAGEMENT_HEADERS).json()
    return {item["destination"]: item["status"] for item in event["deliveries"]}


@pytest.fixture
def two_destinations(client: TestClient) -> None:
    set_active(client, "webhook", False)
    create_destination(client, "accounting")
    create_destination(client, "shipping")


def test_manage_destinations(client: TestClient) -> None:
    create_destination(client, "accounting")

    duplicate = client.post(
        "/v1/destinations",
        json={"name": "accounting", "url": "https://other.test"},
        headers=MANAGEMENT_HEADERS,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "WHK1004"

    updated = client.patch(
        "/v1/destinations/accounting",
        json={"url": "https://new.test/events"},
        headers=MANAGEMENT_HEADERS,
    ).json()
    assert updated["url"] == "https://new.test/events"
    assert updated["is_active"] is True

    missing = client.patch(
        "/v1/destinations/missing",
        json={"is_active": False},
        headers=MANAGEMENT_HEADERS,
    )
    assert missing.status_code == 404

    rows = client.get("/v1/destinations", headers=MANAGEMENT_HEADERS).json()
    assert [row["name"] for row in rows] == ["accounting", "webhook"]


@pytest.mark.usefixtures("two_destinations")
def test_failed_destination_does_not_affect_the_other(client: TestClient) -> None:
    event_id = create_event(client)

    hosts = deliver_all({"accounting.test": 200, "shipping.test": 400})

    assert sorted(hosts) == ["accounting.test", "shipping.test"]
    assert get_statuses(client, event_id) == {
        "accounting": "delivered",
        "shipping": "failed",
    }

    attempts = client.get(
        f"/v1/events/{event_id}/attempts", headers=MANAGEMENT_HEADERS
    ).json()
    assert [(row["destination"], row["http_status"]) for row in attempts] == [
        ("accounting", 200),
        ("shipping", 400),
    ]


@pytest.mark.usefixtures("two_destinations")
def test_replay_sends_only_to_the_failed_destination(client: TestClient) -> None:
    event_id = create_event(client)
    deliver_all({"accounting.test": 200, "shipping.test": 400})

    response = client.post(f"/v1/events/{event_id}/replay", headers=MANAGEMENT_HEADERS)
    assert response.status_code == 204

    assert deliver_all({"shipping.test": 200}) == ["shipping.test"]
    assert get_statuses(client, event_id) == {
        "accounting": "delivered",
        "shipping": "delivered",
    }


@pytest.mark.usefixtures("two_destinations")
def test_list_shows_each_event_once_with_its_worst_status(client: TestClient) -> None:
    event_id = create_event(client)

    def list_events(delivery_status: str) -> list[tuple[str, str]]:
        rows = client.get(
            "/v1/events",
            params={"delivery_status": delivery_status},
            headers=MANAGEMENT_HEADERS,
        ).json()
        return [(row["event_id"], row["delivery_status"]) for row in rows]

    assert list_events("all") == [(event_id, "pending")]

    deliver_all({"accounting.test": 200, "shipping.test": 400})

    assert list_events("all") == [(event_id, "failed")]
    assert list_events("failed") == [(event_id, "failed")]
    assert list_events("delivered") == []


@pytest.mark.usefixtures("two_destinations")
def test_source_stats_count_each_event_once(
    client: TestClient, database: Engine
) -> None:
    source_id = client.post(
        "/v1/sources", json={"name": "shop"}, headers=MANAGEMENT_HEADERS
    ).json()["source_id"]
    create_event(client)

    with database.begin() as connection:
        connection.execute(
            text("UPDATE events SET source_id = :source_id"), {"source_id": source_id}
        )

    stats = client.get(
        f"/v1/sources/{source_id}/stats", headers=MANAGEMENT_HEADERS
    ).json()
    assert stats["total_events"] == 1
    assert stats["pending_events"] == 1


@pytest.mark.usefixtures("two_destinations")
def test_inactive_destination_gets_no_new_events(client: TestClient) -> None:
    queued = create_event(client)
    set_active(client, "shipping", False)
    later = create_event(client)

    hosts = deliver_all({"accounting.test": 200, "shipping.test": 200})

    assert sorted(hosts) == ["accounting.test", "accounting.test", "shipping.test"]
    assert get_statuses(client, queued)["shipping"] == "delivered"
    assert get_statuses(client, later) == {"accounting": "delivered"}


def test_event_is_saved_without_destinations(client: TestClient) -> None:
    set_active(client, "webhook", False)
    event_id = create_event(client)

    event = client.get(f"/v1/events/{event_id}", headers=MANAGEMENT_HEADERS).json()
    assert event["deliveries"] == []
    assert event["delivery_status"] is None
