#!/usr/bin/env python3
"""Disposable HOME fixtures. Compare VDF values, not Steam's mutable formatting."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

CONFIG = '''"InstallConfigStore"
{
    "Software" { "Valve" { "Steam" {
        "AutoUpdateWindowEnabled" "1"
        "AutoUpdateWindowStart" "3"
        "AutoUpdateWindowEnd" "4"
        "WolfSteamFixturePreference" "keep-existing-preference"
    } } }
}
'''
MANIFEST = '''"AppState"
{
    "appid" "3240220"
    "name" "Wolf Steam persistence fixture"
    "installdir" "wolf-steam-fixture"
    "StateFlags" "4"
    "UserConfig" { "language" "english" }
}
'''


def vdf(text):
    lexer = shlex.shlex(text, posix=True)
    lexer.commenters = "/"
    tokens = iter(lexer)

    def object_(nested=False):
        result = {}
        for key in tokens:
            if key == "}":
                if not nested:
                    raise ValueError("Unexpected closing brace")
                return result
            value = next(tokens, None)
            if key == "{" or value in (None, "}"):
                raise ValueError("Missing VDF value")
            result[key] = object_(True) if value == "{" else value
        if nested:
            raise ValueError("Unclosed VDF object")
        return result

    return object_()


def data_root(home, fixture):
    return home / (".steam/steam" if fixture == "split" else "test-library")


def seed(home, fixture):
    (home / ".config").mkdir(exist_ok=True)
    if fixture == "split":
        runtime = home / ".steam"
        (runtime / "debian-installation").mkdir(parents=True)
        subprocess.run(["tar", "xJf", "/usr/lib/steam/bootstraplinux_ubuntu12_32.tar.xz",
                        "-C", str(runtime)], check=True)
        (runtime / "root").symlink_to(runtime)
    else:
        assert not (home / ".steam").exists(), "Fresh fixture already contains Steam"
        assert not (home / ".local/share/Steam").exists()
    data = data_root(home, fixture)
    prefix = data / "steamapps/compatdata/3240220/pfx"
    files = {
        prefix / "sentinel": b"prefix-sentinel",
        prefix / "drive_c/users/steamuser/Documents/proton-sentinel.txt": b"existing-Proton-user-data",
        data / "steamapps/common/wolf-steam-fixture/data-sentinel.bin": b"existing-game-data",
        data / "userdata/0/wolf-steam-fixture/settings.vdf": b'"UserSettings" { "sentinel" "keep-user-data" }\n',
        home / ".config/whale-test-preference": b"user-preference",
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    manifest = data / "steamapps/appmanifest_3240220.acf"
    manifest.write_text(MANIFEST)
    (data / "steamapps/libraryfolders.vdf").write_text(
        '"libraryfolders" { "0" { "path" ' + json.dumps(str(data)) + ' } }\n')
    if fixture == "split":
        (data / "config").mkdir()
        (data / "config/config.vdf").write_text(CONFIG)
    state = {str(path.relative_to(home)): dict(
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(), inode=path.stat().st_ino)
        for path in files}
    (home / ".config/wolf-fixture-state.json").write_text(json.dumps(state))


def verify(home, fixture):
    data = data_root(home, fixture)
    state = json.loads((home / ".config/wolf-fixture-state.json").read_text())
    for relative, expected in state.items():
        path = home / relative
        assert path.stat().st_ino == expected["inode"], f"Moved/replaced sentinel: {relative}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected["sha256"], f"Changed sentinel: {relative}"
    manifest = vdf((data / "steamapps/appmanifest_3240220.acf").read_text())["AppState"]
    assert manifest["appid"] == "3240220", "Changed manifest appid"
    assert manifest["installdir"] == "wolf-steam-fixture", "Changed manifest install path"
    assert manifest["UserConfig"]["language"] == "english", "Lost manifest user language"
    libraries = vdf((data / "steamapps/libraryfolders.vdf").read_text())["libraryfolders"]
    assert any(item.get("path") == str(data) for item in libraries.values() if isinstance(item, dict)), "Lost library path"
    runtime = (home / ".steam/root").resolve(strict=True)
    assert (runtime / "steam.sh").is_file()
    assert any(path.is_file() and os.access(path, os.X_OK) for path in runtime.rglob("steamwebhelper"))
    if fixture == "split":
        assert runtime == home / ".steam"
        for path in (data, home / ".steam/debian-installation"):
            assert path.is_dir() and not path.is_symlink(), f"Replaced real directory: {path}"
        assert not (home / ".local/share/Steam/steam.sh").exists(), "Created a second client"
        actual = vdf((data / "config/config.vdf").read_text())["InstallConfigStore"]["Software"]["Valve"]["Steam"]
        expected = vdf(CONFIG)["InstallConfigStore"]["Software"]["Valve"]["Steam"]
        for key, value in expected.items():
            assert actual.get(key) == value, f"Lost Steam preference {key}"
    else:
        assert runtime == home / ".local/share/Steam"
        assert (home / ".steam/steam").resolve() == runtime
    print(f"PERSISTENCE_STATE_PASS={fixture} immutable_sentinels={len(state)} manifest=preserved preferences=preserved")


if __name__ == "__main__":
    action, fixture = sys.argv[1:]
    assert action in ("seed", "verify") and fixture in ("fresh", "split")
    globals()[action](Path(os.environ["HOME"]), fixture)
