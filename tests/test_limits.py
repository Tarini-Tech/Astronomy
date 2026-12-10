"""Hostile and malformed requests are refused cheaply, with no detail leaked."""
from server.limits import JD_MAX, MAX_BODY_BYTES, MAX_INSTANTS

from .conftest import DELHI, JD_FIXTURE


def _no_leak(r):
    text = r.text
    assert "Traceback" not in text and "File \"" not in text
    assert set(r.json()) <= {"error", "fields"}


def test_too_many_instants(client):
    r = client.post("/v1/positions", json={"jds": [JD_FIXTURE] * (MAX_INSTANTS + 1)})
    assert r.status_code in (413, 422)
    _no_leak(r)


def test_latitude_out_of_range(client):
    r = client.post("/v1/lagna", json={"points": [{"jd": JD_FIXTURE, "lat": 91, "lon": 0}]})
    assert r.status_code == 422
    _no_leak(r)


def test_values_are_not_echoed(client):
    r = client.post("/v1/lagna", json={"points": [{"jd": JD_FIXTURE, "lat": 91.123456, "lon": 0}]})
    assert "91.123456" not in r.text


def test_unknown_graha(client):
    r = client.post("/v1/positions", json={"jds": [JD_FIXTURE], "grahas": ["Pluto"]})
    assert r.status_code == 422


def test_extra_field(client):
    r = client.post("/v1/positions", json={"jds": [JD_FIXTURE], "debug": True})
    assert r.status_code == 422


def test_jd_out_of_range_and_nan(client):
    assert client.post("/v1/positions", json={"jds": [JD_MAX + 1]}).status_code == 422
    r = client.post("/v1/positions", content=b'{"jds": [NaN]}',
                    headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_body_too_large(client):
    big = b'{"jds": [' + b"2461054.75," * (2 * MAX_BODY_BYTES // 11) + b"2461054.75]}"
    r = client.post("/v1/positions", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert r.json() == {"error": "body_too_large"}


def test_chunked_body_too_large(client):
    def chunks():
        yield b'{"jds": ['
        for _ in range(2 * MAX_BODY_BYTES // 11 // 1000):
            yield b"2461054.75," * 1000
        yield b"2461054.75]}"
    r = client.post("/v1/positions", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_malformed_json(client):
    r = client.post("/v1/positions", content=b'{"jds": [', headers={"content-type": "application/json"})
    assert r.status_code == 422
    _no_leak(r)


def test_unknown_timezone(client):
    r = client.post("/v1/eclipses", json={"start": "2026-01-01T00:00:00", "end": "2026-02-01T00:00:00",
                                          "timezone": "Mars/Olympus", **DELHI})
    assert r.status_code == 422


def test_eclipse_range_too_long(client):
    r = client.post("/v1/eclipses", json={"start": "2026-01-01T00:00:00", "end": "2028-01-01T00:00:00",
                                          "timezone": "Asia/Kolkata", **DELHI})
    assert r.status_code == 413


def test_eclipse_range_reversed_or_zoned(client):
    base = {"timezone": "Asia/Kolkata", **DELHI}
    assert client.post("/v1/eclipses", json={**base, "start": "2026-02-01T00:00:00",
                                               "end": "2026-01-01T00:00:00"}).status_code == 422
    assert client.post("/v1/eclipses", json={**base, "start": "2026-01-01T00:00:00+05:30",
                                               "end": "2026-02-01T00:00:00"}).status_code == 422


def test_unknown_route_and_method(client):
    assert client.get("/v1/nope").json() == {"error": "not_found"}
    assert client.get("/v1/positions").status_code == 405
