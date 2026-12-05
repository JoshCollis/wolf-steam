#!/bin/bash
set -euo pipefail
source /etc/os-release
test "$ID:$VERSION_ID:$RELEASE_TYPE:$SUPPORT_END" = fedora:45:stable:2027-12-08
test "$HOME" = /home/retro
test "$(getent passwd "$(id -u)" | cut -d: -f6)" = /home/retro
for arch in x86_64 i686; do
    rpm -q "mesa-vulkan-drivers.$arch" "mesa-dri-drivers.$arch" "vulkan-loader.$arch"
done
test -r /usr/lib/steam/bootstraplinux_ubuntu12_32.tar.xz
test -x /opt/whale-steam/steam-launch
test "$(readlink -f /usr/bin/steam)" = /opt/whale-steam/steam-launch
test "$(readlink -f /usr/games/steam)" = /opt/whale-steam/steam-launch
test "$(readlink -f /usr/bin/steamos-session-select)" = /opt/whale-steam/steamos-session-select
sha256sum -c /usr/share/wolf-steam/gow-bwrap.sha256
test -z "$(getcap /usr/bin/gamescope /usr/bin/bwrap)"
# This must exec under Docker's default capability bounding set (no SYS_NICE).
/usr/bin/gamescope --version
python3 -c 'import dbus, gi; gi.require_version("GLib", "2.0"); from gi.repository import GLib'
python3 - <<'PY'
import json
from pathlib import Path
evidence = json.loads(Path("/usr/share/wolf-steam/packages.json").read_text())
assert evidence["packages"]
assert all(p["installed"] == p["candidate"] for p in evidence["packages"])
assert {"i686", "x86_64"} <= {p["architecture"] for p in evidence["packages"]}
PY
echo FEDORA_LAYOUT_AND_DEFAULT_CAPABILITIES_PASS
