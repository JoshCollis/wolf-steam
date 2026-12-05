#!/bin/bash
set -euo pipefail
IMAGE=${IMAGE:?Set IMAGE to the image to verify}
root=$(cd "$(dirname "$0")/.." && pwd)
fixture=${HOME_FIXTURE:-split}
[[ $fixture = fresh || $fixture = split ]] || exit 64
profile=${WOLF_STEAM_TEST_APPARMOR_PROFILE:-unconfined}
[[ $profile =~ ^[a-zA-Z0-9_.-]+$ ]] || exit 64
volume=$(docker volume create whale-steam-test-$(date +%s)-$$)
trap 'docker volume rm "$volume" >/dev/null' EXIT
docker run --rm --cpus 2 --memory 2g --pids-limit 512 -v "$volume:/home/retro" \
    -v "$root/tests/persistence_fixture.py:/fixture.py:ro" \
    "$IMAGE" --probe python3 /fixture.py seed "$fixture"
docker run --rm --cpus 2 --memory 2g --pids-limit 512 --security-opt seccomp=unconfined \
    --security-opt "apparmor=$profile" -v "$volume:/home/retro" "$IMAGE" --probe /opt/whale-steam/smoke.sh
docker run --rm --cpus 2 --memory 2g --pids-limit 512 -v "$volume:/home/retro" \
    -v "$root/tests/persistence_fixture.py:/fixture.py:ro" \
    "$IMAGE" --probe python3 /fixture.py verify "$fixture"
echo "PERSISTENCE_RECREATION_PASS=$fixture"
docker run --rm --cpus 2 --memory 2g --pids-limit 512 -e PUID=1234 -e PGID=1234 -v "$volume:/home/retro" "$IMAGE" --probe bash -c '
    test "$(id -u)" = 1234
    test "$(stat -c %u "$HOME")" = 1234
    test "$(stat -c %u "$HOME/.config/whale-test-preference")" = 1000
    echo UID_REMAP_WITHOUT_RECURSIVE_HOME_CHOWN_PASS
'
