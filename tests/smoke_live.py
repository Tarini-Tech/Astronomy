"""Smoke and security checks against a deployed instance (stdlib only).

    ENGINE_URL=https://candidate---panchang-engine-xxxx.a.run.app \
    ENGINE_TOKEN=$(gcloud auth print-identity-token ...) \
    EXPECT_COMMIT=<sha> python tests/smoke_live.py

LOCAL=1 skips the IAM checks (for a container on this machine).
Optional: WRONG_AUD_TOKEN (an identity token for another audience) and
NON_INVOKER_TOKEN (a valid token of an account without run.invoker); each
check runs only when its token is given. Exits non-zero on any failure and
never prints a token.

    python tests/smoke_live.py --write-golden   # regenerate tests/golden.json

Regenerate golden.json on linux/amd64, the platform Cloud Run and CI run on:
pyswisseph is compiled from source, and arm64 (Apple silicon) rounds some
steps differently, by up to ~1e-9 deg in positions and ~1e-7 deg/day in
speeds. Bit-equality holds per architecture, not across them:

    docker run --rm --platform linux/amd64 -v "$PWD":/app -w /app python:3.12-slim sh -c \
      "apt-get update -qq && apt-get install -y -qq gcc g++ libc6-dev >/dev/null && \
       pip install -q --require-hashes -r requirements.txt -r requirements-test.txt && \
       python -m tests.smoke_live --write-golden"
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

GOLDEN = Path(__file__).with_name("golden.json")
DELHI = {"lat": 28.6139, "lon": 77.2090}
JD = 2461054.75                                   # 2026-01-14 06:00 UT
REQUESTS = {
    "/v1/positions": {"jds": [JD]},
    "/v1/lagna": {"points": [{"jd": JD, **DELHI}]},
    "/v1/chart": {"points": [{"jd": JD, **DELHI}]},
    "/v1/days": {"jds": [JD - 0.5 - 5.5 / 24], **DELHI},
}


def write_golden() -> None:
    from fastapi.testclient import TestClient
    from server.app import app
    with TestClient(app) as c:
        golden = {path: c.post(path, json=body).json() for path, body in REQUESTS.items()}
    GOLDEN.write_text(json.dumps(golden, indent=1, sort_keys=True) + "\n")


def call(url, path, token=None, body=None, raw=None, method=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url + path, data=data, method=method or ("POST" if data else "GET"))
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except (urllib.error.URLError, ConnectionError) as e:
        return -1, f"connection closed: {type(e).__name__}"   # refused mid-upload


def main() -> int:
    url = os.environ["ENGINE_URL"].rstrip("/")
    tok = os.environ["ENGINE_TOKEN"]
    golden = json.loads(GOLDEN.read_text())
    failures = []

    def check(name, ok, detail=""):
        print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else '  ' + detail[:200]}")
        if not ok:
            failures.append(name)

    status, _ = call(url, "/health", tok)
    check("health 200", status == 200, str(status))
    for path, body in REQUESTS.items():
        status, text = call(url, path, tok, body)
        check(f"{path} bit-equal to golden", status == 200 and json.loads(text) == golden[path],
              f"{status} {text}")
    status, text = call(url, "/v1/version", tok)
    want = os.environ.get("EXPECT_COMMIT")
    check("version commit", status == 200 and (not want or json.loads(text)["engine_commit"] == want), text)

    local = os.environ.get("LOCAL") == "1"      # a container on this machine: no IAM in front
    # Auth checks use a real endpoint: on Cloud Run, a reserved or unknown
    # path could answer 404 before IAM is consulted.
    status, _ = call(url, "/v1/version") if not local else (401, "")
    check("no token -> 401/403", status in (401, 403), str(status))
    status, _ = call(url, "/v1/version", "not-a-token") if not local else (401, "")
    check("garbage token -> 401/403", status in (401, 403), str(status))
    if os.environ.get("WRONG_AUD_TOKEN"):
        status, _ = call(url, "/v1/version", os.environ["WRONG_AUD_TOKEN"])
        check("wrong audience -> 401/403", status in (401, 403), str(status))
    if os.environ.get("NON_INVOKER_TOKEN"):
        status, _ = call(url, "/v1/version", os.environ["NON_INVOKER_TOKEN"])
        check("non-invoker -> 403", status == 403, str(status))

    status, text = call(url, "/v1/positions", tok, {"jds": [JD] * 5001})
    check("5001 instants -> 413/422", status in (413, 422), str(status))
    status, _ = call(url, "/v1/lagna", tok, {"points": [{"jd": JD, "lat": 91, "lon": 0}]})
    check("lat 91 -> 422", status == 422, str(status))
    status, _ = call(url, "/v1/positions", tok, {"jds": [JD], "grahas": ["Pluto"]})
    check("unknown graha -> 422", status == 422, str(status))
    status, _ = call(url, "/v1/positions", tok, {"jds": [JD], "debug": True})
    check("extra field -> 422", status == 422, str(status))
    status, _ = call(url, "/v1/positions", tok, raw=b" " * (2 << 20))
    check("2 MiB body -> 413 or refused", status in (413, -1), str(status))
    status, text = call(url, "/v1/positions", tok, raw=b'{"jds": [')
    check("malformed JSON -> 422, no trace", status == 422 and "Traceback" not in text, f"{status} {text}")
    status, _ = call(url, "/docs", tok)
    check("/docs off", status == 404, str(status))

    print(f"\n{len(failures)} failed" if failures else "\nall checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--write-golden"]:
        write_golden()
        sys.exit(0)
    sys.exit(main())
