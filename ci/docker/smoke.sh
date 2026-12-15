#!/usr/bin/env bash
# Build the FindSee offline demo image NATIVELY for this Linux runner's architecture and smoke-test it.
#
# Usage: bash ci/docker/smoke.sh amd64|arm64 [quick|standard]   (run from the repository root)
# Outputs in the current directory: image-info.txt (image id, size, user, platform) and container-mode2.json
# (synthetic Mode 2 CPU timing inside the container, tier E0). No host directories, credentials, devices or
# cameras are mounted; every container runs with networking disabled. Nothing is pushed anywhere.
set -euo pipefail

# Refuse emulation: the requested target must match the runner's own CPU (QEMU timings would be meaningless).
arch="${1:?Expected amd64 or arm64}"
case "$arch/$(uname -m)" in
    amd64/x86_64|arm64/aarch64|arm64/arm64) ;;
    *) echo "Native runner does not match requested target $arch" >&2; exit 1 ;;
esac
# Timing profile for ci/cpu.py: quick (10 frames) or standard (100 frames) per preset.
profile="${2:-quick}"
case "$profile" in quick|standard) ;; *) echo "Unknown profile $profile" >&2; exit 2 ;; esac
# Runner-local tag; never a registry name, so a stray push could not target the team's registry.
tag="findsee-demo:local-$arch"

# Stage a minimal build context from tracked source files only (see ci/docker/context.py), then build.
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
python3 ci/docker/context.py "$context"
build_start=$(date +%s)
docker build --platform "linux/$arch" --file "$context/ci/docker/Dockerfile" --tag "$tag" "$context"
build_seconds=$(( $(date +%s) - build_start ))
rm -rf "$context"
trap - EXIT

# Inspect what was built: the right OS/architecture and the unprivileged user.
test "$(docker image inspect -f '{{.Os}}/{{.Architecture}}' "$tag")" = "linux/$arch"
test "$(docker image inspect -f '{{.Config.User}}' "$tag")" = "10001:10001"
{
    docker image inspect -f 'id={{.Id}} size_bytes={{.Size}} user={{.Config.User}} platform={{.Os}}/{{.Architecture}}' "$tag"
    echo "build_seconds=$build_seconds"
} > image-info.txt

# 1) UI construction offline: the Gradio Blocks build without network, weights or OCR engine.
docker run --rm --network none "$tag" --no-launch

# 2) Running server, hardened: no network, no Linux capabilities, no privilege escalation.
container=$(docker run -d --network none --cap-drop ALL --security-opt no-new-privileges "$tag")
cleanup() {
    docker rm -f "$container" >/dev/null 2>&1 || true
}
trap cleanup EXIT
# Wait up to 120 s (60 x 2 s) for the image's HEALTHCHECK (GET / on the container's loopback).
state=unknown
for _ in {1..60}; do
    state=$(docker inspect -f '{{.State.Status}}/{{.State.Health.Status}}' "$container")
    case "$state" in
        running/healthy) break ;;
        running/starting) sleep 2 ;;
        *) echo "Unexpected server state: $state" >&2; docker logs --tail 40 "$container" >&2 || true; exit 1 ;;
    esac
done
if [ "$state" != running/healthy ]; then
    echo "Server not healthy in time: $state" >&2
    docker logs --tail 40 "$container" >&2 || true
    exit 1
fi
# Gradio's /config route must list UI components (proves the app, not just a port, is serving).
docker exec "$container" python -c 'import json,urllib.request as u; assert json.load(u.urlopen("http://127.0.0.1:7860/config", timeout=5))["components"]'
echo "startup: healthy, /config has components" >> image-info.txt
# Free the server's CPU before timing; the measurement reuses the same image.
cleanup
trap - EXIT

# 3) Synthetic Mode 2 CPU timing inside the container (stdout is the JSON report).
docker run --rm --network none -e FINDSEE_REVISION -e FINDSEE_RUNNER \
    --entrypoint python "$tag" ci/cpu.py --execution container --profile "$profile" > container-mode2.json
# Job summary (GitHub Actions only); ci/cpu.py --summarize needs only the standard library.
python3 ci/cpu.py --summarize container-mode2.json
cat image-info.txt
