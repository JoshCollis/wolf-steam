#!/bin/bash
# Host-side, test-only. Exercise the same scout checker as steam.sh, offline,
# before spending ten minutes waiting for a UI that cannot create its sandbox.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
: "${IMAGE:?Set IMAGE to the candidate image}"
profile=${WOLF_STEAM_TEST_APPARMOR_PROFILE:-unconfined}
[[ $profile =~ ^[a-zA-Z0-9_.-]+$ ]] || exit 64
docker run --rm --cpus 2 --memory 2g --pids-limit 512 \
    --security-opt seccomp=unconfined --security-opt "apparmor=$profile" \
    -v "$root/tests/scout-preflight-container.sh:/scout-preflight.sh:ro" \
    "$IMAGE" --probe bash /scout-preflight.sh
