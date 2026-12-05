#!/bin/bash
set -euo pipefail
IMAGE=${IMAGE:?Set IMAGE to the image to verify}
fixture=${HOME_FIXTURE:-split}
[[ $fixture = fresh || $fixture = split ]] || exit 64
volume=$(docker volume create whale-steam-test-$(date +%s)-$$)
trap 'docker volume rm "$volume" >/dev/null' EXIT
docker run --rm --cpus 2 --memory 2g --pids-limit 512 -e HOME_FIXTURE="$fixture" -v "$volume:/home/retro" "$IMAGE" --probe bash -c '
    set -euo pipefail
    mkdir -p "$HOME/.config"
    if [ "$HOME_FIXTURE" = split ]; then
    # Representative used Ubuntu HOME: old install stays where it is. Use the
    # inherited Valve bootstrap, never credentials or a real user library.
    mkdir -p "$HOME/.steam/debian-installation" "$HOME/.config"
    tar xJf /usr/lib/steam/bootstraplinux_ubuntu12_32.tar.xz -C "$HOME/.steam"
    ln -s "$HOME/.steam" "$HOME/.steam/root"
    mkdir -p "$HOME/.steam/steam/steamapps/compatdata/3240220/pfx" "$HOME/.steam/steam/config" "$HOME/.steam/steam/userdata"
    printf prefix-sentinel >"$HOME/.steam/steam/steamapps/compatdata/3240220/pfx/sentinel"
    printf "\"libraryfolders\"\n{\n\"0\"\n{\n\"path\" \"%s/.steam/steam\"\n}\n}\n" "$HOME" >"$HOME/.steam/steam/steamapps/libraryfolders.vdf"
    printf "\"AppState\"\n{\n\"appid\" \"3240220\"\n\"name\" \"Migration fixture\"\n}\n" >"$HOME/.steam/steam/steamapps/appmanifest_3240220.acf"
    printf user-config >"$HOME/.steam/steam/config/config.vdf"
        prefix="$HOME/.steam/steam/steamapps/compatdata/3240220/pfx"
    else
        # Official fresh install: no Steam runtime/client or aliases pre-seeded.
        test ! -e "$HOME/.steam"
        test ! -e "$HOME/.local/share/Steam"
        prefix="$HOME/test-library/steamapps/compatdata/3240220/pfx"
        mkdir -p "$prefix"
        printf prefix-sentinel >"$prefix/sentinel"
    fi
    printf "%s" "$prefix" >"$HOME/.config/prefix-path"
    stat -c %i "$prefix/sentinel" >"$HOME/.config/prefix-inode"
    printf user-preference >"$HOME/.config/whale-test-preference"
'
docker run --rm --cpus 2 --memory 2g --pids-limit 512 --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
    -v "$volume:/home/retro" "$IMAGE" --probe /opt/whale-steam/smoke.sh
docker run --rm --cpus 2 --memory 2g --pids-limit 512 -e HOME_FIXTURE="$fixture" -v "$volume:/home/retro" "$IMAGE" --probe bash -c '
    set -euo pipefail
    prefix=$(cat "$HOME/.config/prefix-path")
    test "$(cat "$prefix/sentinel")" = prefix-sentinel
    test "$(stat -c %i "$prefix/sentinel")" = "$(cat "$HOME/.config/prefix-inode")"
    test "$(cat "$HOME/.config/whale-test-preference")" = user-preference
    test -x "$HOME/.steam/root/ubuntu12_32/steam"
    find "$HOME/.steam/root/" -type f -name steamwebhelper -executable -print -quit | grep -q .
    if [ "$HOME_FIXTURE" = split ]; then
    test -d "$HOME/.steam/steam"
    test ! -L "$HOME/.steam/steam"
    test -d "$HOME/.steam/debian-installation"
    test ! -L "$HOME/.steam/debian-installation"
    test "$(readlink -f "$HOME/.steam/root")" = "$HOME/.steam"
    test "$(cat "$HOME/.steam/steam/config/config.vdf")" = user-config
    test -s "$HOME/.steam/steam/steamapps/appmanifest_3240220.acf"
    grep -q /home/retro/.steam/steam "$HOME/.steam/steam/steamapps/libraryfolders.vdf"
    test ! -e "$HOME/.local/share/Steam/steam.sh"
    else
        test "$(readlink -f "$HOME/.steam/root")" = "$HOME/.local/share/Steam"
        test "$(readlink -f "$HOME/.steam/steam")" = "$HOME/.local/share/Steam"
    fi
    echo "PERSISTENCE_RECREATION_PASS=$HOME_FIXTURE"
'
docker run --rm --cpus 2 --memory 2g --pids-limit 512 -e PUID=1234 -e PGID=1234 -v "$volume:/home/retro" "$IMAGE" --probe bash -c '
    test "$(id -u)" = 1234
    test "$(stat -c %u "$HOME")" = 1234
    test "$(stat -c %u "$HOME/.config/whale-test-preference")" = 1000
    echo UID_REMAP_WITHOUT_RECURSIVE_HOME_CHOWN_PASS
'
