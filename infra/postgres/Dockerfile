# PostgreSQL 18 + PostGIS 3 built on the official multi-arch postgres image.
# (postgis/postgis publishes amd64 images only; this runs natively on Apple Silicon too.)
#
# Reproducibility (Phase 1.1 audit, 2026-12-01):
# - Base image pinned by multi-arch index digest (tag kept for readability only).
# - PostGIS and its main geospatial libraries pinned to exact PGDG package versions.
#   PGDG may drop superseded versions from apt.postgresql.org; the build then FAILS LOUDLY
#   rather than silently drifting. To update: change the digest/versions deliberately, rebuild,
#   run `make test-db`, and record the change in docs/PROGRESS.md.
# - Packages come from the Debian and PGDG apt repositories configured by the official image,
#   which apt verifies with their signing keys (signed-by keyring in the base image).
FROM postgres:18-trixie@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328

ARG POSTGIS_VERSION=3.7.0+dfsg-2.pgdg13+1
ARG GEOS_VERSION=3.15.1-1.pgdg13+1
ARG PROJ_VERSION=9.9.0-1.pgdg13+1
ARG GDAL_VERSION=3.13.3+dfsg-2.pgdg13+1

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
      "postgresql-18-postgis-3=${POSTGIS_VERSION}" \
      "postgresql-18-postgis-3-scripts=${POSTGIS_VERSION}" \
      "libgeos-c1t64=${GEOS_VERSION}" \
      "libproj25=${PROJ_VERSION}" \
      "libgdal39=${GDAL_VERSION}"; \
    rm -rf /var/lib/apt/lists/*
