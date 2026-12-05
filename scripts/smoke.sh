#!/bin/bash
set -euo pipefail
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
export GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1
export SWAYSOCK=$XDG_RUNTIME_DIR/smoke.sock
printf 'xwayland force
output * mode 1280x720@60Hz
' >"$XDG_RUNTIME_DIR/smoke.conf"
dbus-run-session -- sway --unsupported-gpu -c "$XDG_RUNTIME_DIR/smoke.conf" >"$XDG_RUNTIME_DIR/sway.log" 2>&1 &
p=$!
cleanup() {
    status=$?
    if [ "$status" -ne 0 ]; then
        ps -eo pid,ppid,args
        tail -n 80 "$XDG_RUNTIME_DIR/steam.log" 2>/dev/null || true
        # Newer Valve bootstraps log through srt-logger, not launcher stdout.
        # Both runtime/data roots are relevant for legacy split installations.
        for directory in "$HOME/.steam/root/logs" "$HOME/.steam/steam/logs"; do
            for name in bootstrap_log.txt console-linux.txt updateui_child.txt; do
                log="$directory/$name"
                if [ -f "$log" ]; then
                    printf '\nSTEAM_DIAGNOSTIC_LOG=%s\n' "$log"
                    tail -n 80 "$log"
                fi
            done
        done
    fi
    kill "$p" 2>/dev/null || true
}
trap cleanup EXIT
for _ in $(seq 1 100); do [ -S "$SWAYSOCK" ] && break; sleep .1; done
for rate in 60 90 120 144; do
    swaymsg output '*' mode "1280x720@${rate}Hz" >/dev/null
    swaymsg -t get_outputs -r | jq -e ".[0].current_mode.refresh == $((rate*1000))" >/dev/null
    echo "HEADLESS_CONTROL_MODE_PASS=$rate (not a nested cadence certification)"
done
swaymsg exec /opt/whale-steam/render-probe.sh >/dev/null
sleep 8
cat "$XDG_RUNTIME_DIR/glx.log"
grep -q 'OpenGL renderer string:' "$XDG_RUNTIME_DIR/glx.log"
for _ in $(seq 1 30); do
    swaymsg -t get_tree -r | jq -e '[.. | objects | select(.name? == "glxgears")] | length > 0' >/dev/null && break
    sleep 1
done
swaymsg -t get_tree -r | jq -e '[.. | objects | select(.name? == "glxgears")] | length > 0' >/dev/null
cat "$XDG_RUNTIME_DIR/gears.log"
grep -q 'frames in' "$XDG_RUNTIME_DIR/gears.log"
token=$(cat /proc/sys/kernel/random/uuid)
swaymsg exec "env WOLF_STEAM_SMOKE_TOKEN=$token /opt/whale-steam/bootstrap-probe.sh" >/dev/null
# Fedora's packaged bootstrap can perform both scout and SteamRT64 client
# downloads/extractions on a fresh HOME. Keep this bounded, but allow ten minutes
# rather than killing a healthy updater after the old four-minute budget.
python3 /opt/whale-steam/tests/steam_liveness.py --home "$HOME" --token "$token"
cat "$XDG_RUNTIME_DIR/steam.log"
printf 'STEAM_DOWNLOADED_AND_WEBHELPER_RUNNING
'
