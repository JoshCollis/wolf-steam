#!/bin/bash
set -euo pipefail
printf 'SCOUT_PREFLIGHT_UID=%s\n' "$(id -u)"
test "$(id -u)" != 0
cat /proc/self/attr/current
grep -E '^(Cap(Inh|Prm|Eff|Bnd|Amb)|NoNewPrivs|Seccomp)' /proc/self/status
for key in kernel.apparmor_restrict_unprivileged_userns \
           kernel.apparmor_restrict_unprivileged_unconfined \
           kernel.unprivileged_userns_clone user.max_user_namespaces; do
    sysctl "$key" 2>&1 || true
done
# Fresh, container-private HOME; this is the official inherited Valve archive,
# not a stand-in system bubblewrap. No network download or Steam login.
python3 - <<'PY'
import os
from pathlib import Path
import runpy
runpy.run_path("/opt/whale-steam/steam-launch")["prepare_home"](Path(os.environ["HOME"]))
PY
scout="$HOME/.steam/root/ubuntu12_32/steam-runtime"
checker="$scout/amd64/usr/bin/steam-runtime-check-requirements"
bundled="$scout/amd64/usr/libexec/steam-runtime-tools-0/srt-bwrap"
test -x "$checker"
test -x "$bundled"
sha256sum "$checker" "$bundled" /usr/bin/bwrap
# Diagnostic only: a raw unshare or bundled bwrap denial need not be fatal if
# scout legitimately selects its working system-bwrap fallback. Never force it.
if ! timeout 5 unshare --user --map-current-user \
    sh -c 'cat /proc/self/uid_map /proc/self/gid_map'; then
    echo RAW_UID_MAP_DENIED
fi
for bwrap in "$bundled" /usr/bin/bwrap; do
    printf 'UID_MAP_BWRAP=%s\n' "$bwrap"
    if ! timeout 5 "$bwrap" --bind / / sh -c \
        'cat /proc/self/attr/current /proc/self/uid_map /proc/self/gid_map'; then
        echo BWRAP_UID_MAP_DENIED
    fi
done
# This is the actual fatal startup requirement. Preserve its exit status;
# no skip, fallback override, setuid helper, or --no-sandbox escape hatch.
G_MESSAGES_DEBUG=all timeout 20 "$scout/run.sh" "$checker"
echo STEAM_SCOUT_REQUIREMENTS_PASS
