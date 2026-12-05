#!/usr/bin/env python3
"""Test-only Steam/webhelper liveness gate; never accept pgrep's zombie matches."""
import argparse
import json
import os
from pathlib import Path
import time

TOKEN_ENV = "WOLF_STEAM_SMOKE_TOKEN"


def process(proc, pid):
    directory = proc / str(pid)
    fields = (directory / "stat").read_text().rsplit(")", 1)[1].split()
    if fields[0] in ("Z", "X", "x"):
        return None
    return dict(pid=pid, state=fields[0], started=int(fields[19]),
                exe=(directory / "exe").resolve(strict=True))


def live_helper(home, token, proc=Path("/proc")):
    try:
        pid = int((home / ".steam/steam.pid").read_text().strip())
        steam = process(proc, pid)
        if not steam or steam["exe"].name != "steam" or not steam["exe"].is_relative_to(home.resolve()):
            return None
        environment = (proc / str(pid) / "environ").read_bytes().split(b"\0")
        if os.fsencode(f"{TOKEN_ENV}={token}") not in environment:
            return None
        for directory in sorted(proc.glob("[0-9]*"), key=lambda path: int(path.name)):
            try:
                helper = process(proc, int(directory.name))
                if (not helper or helper["exe"].name != "steamwebhelper"
                        or not helper["exe"].is_relative_to(home.resolve())
                        or helper["started"] < steam["started"]):
                    continue
                arguments = (directory / "cmdline").read_bytes().split(b"\0")
                if os.fsencode(f"-steampid={pid}") not in arguments[1:]:
                    continue
                # Recheck identities/state after reading exe/cmdline to reject
                # exits/PID reuse during a sample, not just between samples.
                current = (process(proc, pid), process(proc, helper["pid"]))
                if any(not after or any(after[key] != before[key] for key in ("pid", "started", "exe"))
                       for before, after in zip((steam, helper), current)):
                    continue
                return dict(steam_pid=pid, steam_started=steam["started"],
                            helper_pid=helper["pid"], helper_started=helper["started"],
                            helper_exe=str(helper["exe"]), helper_state=current[1]["state"])
            except (OSError, ValueError, IndexError):
                continue
    except (OSError, ValueError, IndexError):
        pass
    return None


def wait_for_live(home, token, timeout=600, stable_seconds=5):
    deadline = time.monotonic() + timeout
    previous = None
    since = None
    samples = 0
    while time.monotonic() < deadline:
        proof = live_helper(home, token)
        now = time.monotonic()
        identity = None if proof is None else tuple(proof[name] for name in
            ("steam_pid", "steam_started", "helper_pid", "helper_started"))
        if identity is None:
            previous, since, samples = None, None, 0
        else:
            if identity != previous:
                previous, since, samples = identity, now, 0
            samples += 1
            if samples >= 2 and now - since >= stable_seconds:
                return dict(proof, stable_seconds=round(now - since, 3), samples=samples)
        time.sleep(min(1, max(0, deadline - now)))
    raise RuntimeError(f"No fixture Steam/webhelper stayed live for {stable_seconds}s within {timeout}s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--token", required=True)
    args = parser.parse_args()
    proof = wait_for_live(args.home, args.token)
    print("STEAM_WEBHELPER_LIVE=" + json.dumps(proof, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
