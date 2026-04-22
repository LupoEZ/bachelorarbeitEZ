# LCP R oracle (Docker)

This folder provides a reproducible Docker image that installs the upstream R package in [LCP-main](../../LCP-main) and exposes a minimal Rscript entry point to compute `band_V` for `type = "distance"`.

## Build

Run from the repository root (`Coding/`):

- `docker build -f BachelorarbeitEZ/lcp_oracle/Dockerfile -t bachelorarbeit-ez-lcp-oracle:1 .`

## Run (manual)

The container expects key-value args and reads/writes CSV files:

- `docker run --rm -v /abs/host/dir:/io bachelorarbeit-ez-lcp-oracle:1 --v /io/V.csv --d /io/D.csv --dnew /io/Dnew.csv --alpha 0.2 --h 0.7 --out /io/band_V.csv`

## Python tests

The golden test in `BachelorarbeitEZ/code/tests/test_lcp_guan.py` will automatically skip unless the image exists locally.

You can override the tag via:

- `LCP_ORACLE_DOCKER_IMAGE=bachelorarbeit-ez-lcp-oracle:1`
