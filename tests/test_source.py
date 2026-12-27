import copy
from datetime import UTC, datetime

import pytest

from app import source
from tests.conftest import FETCHED_AT


def test_reads_the_real_format(payload):
    readings, rejected = source.parse(payload, FETCHED_AT)
    assert rejected == []
    assert len(readings) == 14
    first = readings[0]
    assert (first.station_id, first.number, first.name) == (85, 100, "Pza. del Carmen")
    assert (first.bikes, first.docks, first.in_service) == (16, 2, True)
    assert first.lat == pytest.approx(41.65095)
    assert first.observed_at == datetime(2026, 12, 26, 18, 41, 4, tzinfo=UTC)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("193- Pza. La Ermita", (193, "Pza. La Ermita")),
        ("160 - Jardines Montemolín", (160, "Jardines Montemolín")),
        ("228- Wagner: Beethoven ", (228, "Wagner: Beethoven")),
        ("Sin número", (None, "Sin número")),
    ],
)
def test_split_title(title, expected):
    assert source.split_title(title) == expected


@pytest.mark.parametrize(
    ("text", "fetched_at", "expected"),
    [
        # Verano: dos horas de diferencia con UTC. Invierno: una.
        ("2026-07-01T12:00:00", datetime(2026, 7, 1, 10, 1, tzinfo=UTC), (10, 0)),
        ("2026-12-01T12:00:00", datetime(2026, 12, 1, 11, 1, tzinfo=UTC), (11, 0)),
        # El 25 de octubre de 2026 las 2:30 ocurren dos veces.
        ("2026-10-25T02:30:00", datetime(2026, 10, 25, 0, 31, tzinfo=UTC), (0, 30)),
        ("2026-10-25T02:30:00", datetime(2026, 10, 25, 1, 31, tzinfo=UTC), (1, 30)),
    ],
)
def test_local_time(text, fetched_at, expected):
    result = source.parse_time(text, fetched_at).astimezone(UTC)
    assert (result.hour, result.minute) == expected


@pytest.mark.parametrize(
    "change",
    [
        {"bicisDisponibles": -1},
        {"bicisDisponibles": None},
        {"anclajesDisponibles": 9999},
        {"geometry": {"coordinates": [0, 0]}},
        {"geometry": None},
        {"title": ""},
        {"lastUpdated": "2026-12-26T23:00:00"},
        {"lastUpdated": "ayer"},
    ],
)
def test_one_bad_station_does_not_lose_the_rest(payload, change):
    payload["result"][3].update(change)
    readings, rejected = source.parse(payload, FETCHED_AT)
    assert len(readings) == 13
    assert len(rejected) == 1
    assert "estación 82" in rejected[0]


def test_a_missing_field_is_rejected(payload):
    del payload["result"][0]["bicisDisponibles"]
    readings, rejected = source.parse(payload, FETCHED_AT)
    assert (len(readings), len(rejected)) == (13, 1)


def test_unusable_responses(payload):
    too_many_bad = copy.deepcopy(payload)
    for item in too_many_bad["result"][:5]:
        item["bicisDisponibles"] = -1
    incomplete = payload | {"totalCount": 276}
    for bad in ({}, [], {"totalCount": 0, "result": []}, too_many_bad, incomplete):
        with pytest.raises(source.SourceError):
            source.parse(bad, FETCHED_AT)


def test_other_states_are_out_of_service(payload):
    payload["result"][0]["estado"] = "MAINTENANCE"
    readings, _ = source.parse(payload, FETCHED_AT)
    assert readings[0].in_service is False
