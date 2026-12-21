# NOC118: Ubuntu24.04 vendor-maintained Python3.12; candidate requires full acceptance.
FROM ubuntu:24.04@sha256:73b999393d07f2bf65a40373778a44dc9a6d54ad7718d29247d8ff9413c4d6a8 AS dependencies
ENV DEBIAN_FRONTEND=noninteractive
COPY ubuntu-apt.sh /usr/local/sbin/noc-ubuntu-apt
RUN bash /usr/local/sbin/noc-ubuntu-apt upgrade-install python3.12 python3.12-venv ca-certificates && rm -rf /var/lib/apt/lists/*
# Canonical's current Noble disposition fixes CVE-2026-150246 in shadow3.4.
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' login)" ge '1:4.13+dfsg1-4ubuntu3.4' && dpkg --compare-versions "$(dpkg-query -W -f='${Version}' passwd)" ge '1:4.13+dfsg1-4ubuntu3.4'
RUN python3.12 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /build
COPY requirements.lock .
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; \
    pip install --no-cache-dir --no-compile --require-hashes --only-binary=:all: -r requirements.lock && pip uninstall -y pip

FROM ubuntu:24.04@sha256:73b999393d07f2bf65a40373778a44dc9a6d54ad7718d29247d8ff9413c4d6a8
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY ubuntu-apt.sh /usr/local/sbin/noc-ubuntu-apt
RUN bash /usr/local/sbin/noc-ubuntu-apt upgrade-install python3.12 ca-certificates libexpat1 zlib1g && rm -rf /var/lib/apt/lists/*
# Fail closed on stale signed mirrors; never suppress the original scan finding.
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' login)" ge '1:4.13+dfsg1-4ubuntu3.4' && dpkg --compare-versions "$(dpkg-query -W -f='${Version}' passwd)" ge '1:4.13+dfsg1-4ubuntu3.4'
# Canonical USN-9276-1 fixes CVE-2026-137992; retain earlier Expat fixes and reject stale signed mirrors.
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' libexpat1)" ge 2.6.1-2ubuntu0.8
# Canonical2026-12-05 dispositions confirm the Noble SQLite backports; reject stale mirrors.
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' libsqlite3-0)" ge 3.45.1-1ubuntu2.12
COPY --from=dependencies /opt/venv/ /opt/venv/
RUN python -c "import ssl, sqlite3, pyexpat, rasterio, pyproj, psycopg, cryptography, fastapi, redis, alembic; print(ssl.OPENSSL_VERSION, sqlite3.sqlite_version, pyexpat.EXPAT_VERSION, rasterio.__gdal_version__, pyproj.proj_version_str)"
COPY . .
RUN chmod -R a=rX /app && groupadd --gid 10001 noc && useradd --uid 10001 --gid 10001 --home-dir /tmp --no-create-home --shell /usr/sbin/nologin noc && mkdir -p /var/lib/nwo-noc/documents /var/lib/nwo-noc/monitoring /var/lib/nwo-noc/signup /var/lib/nwo-noc/planning && chown 10001:10001 /var/lib/nwo-noc/documents /var/lib/nwo-noc/monitoring /var/lib/nwo-noc/signup /var/lib/nwo-noc/planning && chmod 700 /var/lib/nwo-noc/documents /var/lib/nwo-noc/monitoring /var/lib/nwo-noc/signup /var/lib/nwo-noc/planning
# Compile on the build host, not on each read-only, unprivileged cold start.
# Checked-hash caches remain bound to source; changed source is never trusted.
RUN python -m compileall -q -f --invalidation-mode checked-hash /opt/venv/lib/python3.12/site-packages /app/app && chmod -R a=rX /opt/venv /app
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=5 CMD ["python", "-c", "import urllib.request; urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:8000/health', timeout=3)"]
