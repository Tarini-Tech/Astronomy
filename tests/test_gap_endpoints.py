"""The angle-crossing, observance-day and retrograde endpoints."""
from fastapi.testclient import TestClient

from server.app import app

JD = 2461000.0
client = TestClient(app)


def test_angle_crossing_is_after_jd_from():
    r = client.post("/v1/transitions/angle", json={
        "lat": 28.6, "lon": 77.2,
        "items": [{"angle": "moon_sun_elongation", "degree": 12.0, "jd_from": JD}]})
    assert r.status_code == 200
    assert JD < r.json()["jds"][0] < JD + 30


def test_observance_day_holds_a_sunrise_inside_the_span():
    r = client.post("/v1/transitions/observance-day", json={
        "lat": 28.6, "lon": 77.2, "timezone": "Asia/Kolkata",
        "spans": [{"start_jd": JD, "end_jd": JD + 1.5}]})
    day = r.json()["days"][0]
    assert day["sunrise_jd"] is None or JD <= day["sunrise_jd"] < JD + 1.5
    assert len(day["date"]) == 10


def test_retrograde_intervals_are_ordered_and_inside_the_range():
    r = client.post("/v1/retrograde/intervals", json={
        "lat": 28.6, "lon": 77.2, "timezone": "Asia/Kolkata",
        "start_jd": JD, "end_jd": JD + 400, "grahas": ["Mercury"]})
    ivs = r.json()["intervals"]["Mercury"]
    assert ivs and all(JD <= i["start_jd_utc"] < i["end_jd_utc"] <= JD + 400 for i in ivs)


def test_months_are_found_for_every_instant():
    jds = [JD + i * 0.9 for i in range(20)]
    r = client.post("/v1/months", json={"lat": 28.6, "lon": 77.2, "timezone": "Asia/Kolkata",
                                         "jds": jds})
    months = r.json()["months"]
    assert len(months) == 20 and all(m is not None for m in months)


def test_positions_do_not_depend_on_neighbouring_requests():
    """No ±1-minute reuse: a position a few seconds from another is its own."""
    from astronomy.astrology import ephemeris
    a = ephemeris.get_planet_position(JD, 28.6, 77.2, "Moon")
    b = ephemeris.get_planet_position(JD + 20 / 86400, 28.6, 77.2, "Moon")
    assert a != b


def test_kundali_batch_equals_single_casts():
    jds = [JD + i * 0.37 for i in range(5)]
    body = {"lat": 28.6, "lon": 77.2, "timezone": "Asia/Kolkata"}
    got = client.post("/v1/kundali/batch", json={**body, "jds": jds}).json()["charts"]
    assert len(got) == 5
    for jd, chart in zip(jds, got):
        assert chart == client.post("/v1/kundali", json={**body, "jd": jd}).json()


def test_kundali_batch_is_bounded():
    r = client.post("/v1/kundali/batch", json={"lat": 28.6, "lon": 77.2, "timezone": "Asia/Kolkata",
                                                "jds": [JD] * 201})
    assert r.status_code == 422
