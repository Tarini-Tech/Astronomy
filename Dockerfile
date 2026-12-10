# syntax=docker/dockerfile:1
# The astronomy HTTP service. Base images pinned by digest; dependencies
# installed only from requirements.txt with hashes; runs as a non-root user.
ARG PYTHON=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${PYTHON} AS build
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ libc6-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY requirements.txt .
# Hashes are checked here, where files come from PyPI. Later stages install
# only from this wheelhouse (--no-index), so nothing unverified gets in. A
# package without a wheel for the platform is compiled here from its
# hash-checked sdist, which is why the install steps cannot re-check hashes.
RUN pip wheel --no-cache-dir --require-hashes --wheel-dir /wheels -r requirements.txt

FROM ${PYTHON} AS test
COPY --from=build /wheels /wheels
WORKDIR /app
COPY requirements-test.txt ./
RUN pip install --no-cache-dir --no-index /wheels/*.whl \
    && pip install --no-cache-dir --require-hashes -r requirements-test.txt
COPY pyproject.toml LICENSE NOTICE ./
COPY astronomy ./astronomy
COPY server ./server
COPY tests ./tests
RUN python -m pytest -q tests --ignore=tests/smoke_live.py

FROM ${PYTHON} AS runtime
ARG ENGINE_COMMIT=unknown
ENV ENGINE_COMMIT=${ENGINE_COMMIT} PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index /wheels/*.whl \
    && (pip uninstall -y pip setuptools wheel >/dev/null 2>&1 || true)
WORKDIR /app
# The package runs from source next to the server: no build step, so nothing
# is fetched outside requirements.txt.
COPY pyproject.toml LICENSE NOTICE ./
COPY astronomy ./astronomy
COPY server ./server
USER 10001:10001
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn server.app:app --host 0.0.0.0 --port ${PORT} --no-access-log --no-server-header --proxy-headers --forwarded-allow-ips='*' --timeout-graceful-shutdown 10"]
