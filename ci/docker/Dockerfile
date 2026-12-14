# FindSee OFFLINE demo image (Linux amd64 or arm64, built natively on a matching runner by ci/docker/smoke.sh).
#
# Contents: the findsee package and eval/ sources, the offline demo launcher and the synthetic CPU benchmark
# helper. NOT included: model weights, the Part A ML stack (Mode 1 runs as its offline demo stub), PaddleOCR,
# test fixtures, data/, work/, credentials. The build context is staged by ci/docker/context.py from tracked
# files only, and Dockerfile.dockerignore below is a second allow-list.
#
# Base: official Python 3.11 slim (Debian bookworm), pinned to the multi-arch index digest looked up on
# 2026-12-14 (tag last updated 2026-11-24) so rebuilds are reproducible; update the digest deliberately.
FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1

# No .pyc writes into the image layer, unbuffered logs, UTF-8 I/O, Gradio telemetry off, Hugging Face offline,
# a home directory for the unprivileged user, and src/ plus the app root on the import path (no install step).
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    GRADIO_ANALYTICS_ENABLED=False HF_HUB_OFFLINE=1 \
    HOME=/home/findsee PYTHONPATH=/app/src:/app
WORKDIR /app

# System libraries: opencv-contrib-python (the non-headless wheel the team pins) dynamically links libGL,
# GLib, SM/Xext/Xrender and OpenMP even when no window is opened; ffmpeg lets Gradio convert uploaded videos.
# Then create the unprivileged user (UID/GID 10001) and the only writable app folder, data/runtime.
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 libgomp1 ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 findsee \
    && useradd --create-home --uid 10001 --gid 10001 findsee \
    && install -d -o findsee -g findsee /app/data/runtime

# Python packages first (better layer caching): exactly the four offline-demo packages at the team's pins
# (ci/runtime.txt applies requirements.txt as constraints); `pip check` fails the build on broken metadata.
COPY requirements.txt ./
COPY ci/runtime.txt ci/
RUN python -m pip install --no-cache-dir -r ci/runtime.txt && python -m pip check

# Application code last, so code edits do not invalidate the dependency layer.
COPY src/ src/
COPY eval/ eval/
COPY ci/launch_demo.py ci/cpu.py ci/

# Run as the unprivileged user; the app writes only below /app/data/runtime (FINDSEE data root default).
USER 10001:10001
# Gradio's port inside the container. Publish it on the host's loopback only (see ci/README.md).
EXPOSE 7860
# Health = the web server answers on its own loopback; works with `--network none` (loopback still exists).
HEALTHCHECK --interval=5s --timeout=4s --start-period=40s --retries=6 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:7860/',timeout=3).close()"]
# Default command: the offline demo bound to 0.0.0.0 inside the container (`--no-launch` builds the UI only).
ENTRYPOINT ["python", "ci/launch_demo.py", "--container"]
