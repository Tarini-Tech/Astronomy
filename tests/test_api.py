"""Every endpoint answers exactly what the library returns in process.

Floats cross JSON as repr(), which round-trips, so equality here is bit
equality: the HTTP service cannot drift from the package it wraps.
"""
import datetime as dt
import json

from astronomy.eclipse import Eclipse
from astronomy.ephemeris import (calculate_lagna, get_moonrise, get_moonset, get_planet_position,
                                  get_sunrise, get_sunset)

from .conftest import DELHI, JD_FIXTURE

GRAHAS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]


def _lon(jd, g):
    if g == "Ketu":
        return (get_planet_position(jd, 0.0, 0.0, "Rahu") + 180.0) % 360.0
    return get_planet_position(jd, 0.0, 0.0, g) % 360.0


def test_positions_bit_equal(client):
    jds = [JD_FIXTURE + i * 0.37 for i in range(50)]
    r = client.post("/v1/positions", json={"jds": jds, "grahas": GRAHAS})
    assert r.status_code == 200
    got = r.json()["positions"]
    assert got == [{g: _lon(jd, g) for g in GRAHAS} for jd in jds]


def test_positions_default_grahas(client):
    r = client.post("/v1/positions", json={"jds": [JD_FIXTURE]})
    assert list(r.json()["positions"][0]) == GRAHAS


def test_lagna_bit_equal(client):
    pts = [{"jd": JD_FIXTURE + i / 24, **DELHI} for i in range(24)]
    r = client.post("/v1/lagna", json={"points": pts})
    assert r.json()["lagnas"] == [calculate_lagna(p["jd"], p["lon"], p["lat"]) for p in pts]


def test_chart_bit_equal(client):
    r = client.post("/v1/chart", json={"points": [{"jd": JD_FIXTURE, **DELHI}]})
    c = r.json()["charts"][0]
    assert c["positions"]["Asc"] == calculate_lagna(JD_FIXTURE, DELHI["lon"], DELHI["lat"])
    for body in ("Sun", "Moon", "Mars", "Mercury", "Venus", "Jupiter", "Saturn", "Rahu"):
        lon, lat, speed = get_planet_position(JD_FIXTURE, DELHI["lat"], DELHI["lon"], body, "full")
        assert (c["positions"][body], c["latitudes"][body], c["speeds"][body]) == (lon, lat, speed)
    assert c["positions"]["Ketu"] == (c["positions"]["Rahu"] + 180) % 360


def test_days_bit_equal(client):
    jds = [2461054.5 - 5.5 / 24 + d for d in range(30)]   # local midnights, IST
    r = client.post("/v1/days", json={"jds": jds, **DELHI})
    assert r.json()["days"] == [{"sunrise": get_sunrise(j, DELHI["lat"], DELHI["lon"]),
                                 "sunset": get_sunset(j, DELHI["lat"], DELHI["lon"]),
                                 "moonrise": get_moonrise(j, DELHI["lat"], DELHI["lon"]),
                                 "moonset": get_moonset(j, DELHI["lat"], DELHI["lon"])} for j in jds]


def test_days_moon_fields(client):
    jds = [2461054.5 - 5.5 / 24 + d for d in range(3)]
    days = client.post("/v1/days", json={"jds": jds, **DELHI}).json()["days"]
    for j, d in zip(jds, days):
        assert list(d) == ["sunrise", "sunset", "moonrise", "moonset"]
        assert d["sunrise"] == get_sunrise(j, DELHI["lat"], DELHI["lon"])
        assert d["moonrise"] == get_moonrise(j, DELHI["lat"], DELHI["lon"])
        assert d["moonset"] == get_moonset(j, DELHI["lat"], DELHI["lon"])
        assert isinstance(d["moonrise"], float) and isinstance(d["moonset"], float)


def test_eclipses_match_library(client):
    body = {"start": "2026-01-01T00:00:00", "end": "2026-12-31T00:00:00",
            "timezone": "Asia/Kolkata", **DELHI}
    r = client.post("/v1/eclipses", json=body)
    assert r.status_code == 200
    got = r.json()["eclipses"]

    class P:
        def ret_lat_long(self): return DELHI["lat"], DELHI["lon"]
        def ret_timezone(self): return "Asia/Kolkata"
    want = Eclipse(dt.datetime(2026, 1, 1), dt.datetime(2026, 12, 31), P()).get_eclipses()
    assert len(got) == len(want) > 0
    for g, w in zip(got, want):
        assert "_max_jd" not in g
        assert g["type"] == w["type"] and g["subtype"] == w["subtype"]
        assert g["eclipse_start"] == (w["eclipse_start"].isoformat() if w["eclipse_start"] else None)
        assert g["magnitude"] == w["magnitude"]


def test_version_and_source(client):
    v = client.get("/v1/version").json()
    assert v["ayanamsa"] == "Lahiri" and v["swisseph"]
    s = client.get("/source").json()
    assert s["license"] == "AGPL-3.0-or-later" and s["repository"].endswith("Tarini-Tech/Astronomy")
    assert client.get("/health").json() == {"ok": True}


def test_docs_are_off_and_openapi_is_versioned(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/v1/openapi.json").status_code == 200


def test_floats_round_trip_through_json():
    x = get_planet_position(JD_FIXTURE, 0.0, 0.0, "Moon")
    assert json.loads(json.dumps(x)) == x


def test_golden_matches_library(client):
    """tests/golden.json is what the live smoke test expects from a deployed
    instance. It must be what this code computes: a change that moves it is a
    change that moves results (bump the backend's CALC_VERSION with it)."""
    from .smoke_live import GOLDEN, REQUESTS
    golden = json.loads(GOLDEN.read_text())
    for path, body in REQUESTS.items():
        assert client.post(path, json=body).json() == golden[path], path
