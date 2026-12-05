# wolf-steam

Steam Big Picture container for [Games-on-Whales Wolf](https://github.com/games-on-whales/wolf).
Official Games-on-Whales Fedora Steam lineage, Gamescope, and x86_64/i686 Mesa.
AMD/Intel graphics only;
proprietary NVIDIA driver injection is not included.

```sh
docker pull ghcr.io/joshcollis/wolf-steam:latest
```

Pushes to `main` test and publish `latest`, `main`, and `sha-<commit>` to GHCR.
Use a digest to pin a deployment.

## Scheduled dependency refresh

The refresh contract is Monday at **05:43 UTC**, plus push/manual runs.
`bash build/resolve-base.sh` resolves the official moving
`ghcr.io/games-on-whales/steam:fedora` tag to exactly one `linux/amd64` platform
manifest. Pass its output as `BASE_IMAGE` and its `sha256:…` suffix as
`BASE_DIGEST` to `docker build --platform linux/amd64 --pull --no-cache`.
Registry errors fail closed, never silently fall back. The Dockerfile has a
reviewed immutable fallback for explicit local builds; digest pinning does not
freeze RPM repositories or Steam self-updates.

The workflow resolves Fedora on every run with this helper. The Monday schedule
and main-only publication gates are unchanged. A manual run on a separate
preflight ref tests the image but does not log in or publish.

Both stages refresh DNF metadata with unavailable repositories fatal, upgrade,
and install Fedora/RPM Fusion dependencies. Steam is already installed upstream:
we do not add another installer or package source. Fedora **45 stable** is
reviewed through **2027-12-08**, matching its `/etc/os-release` `SUPPORT_END`.
The guard rejects EOL, Rawhide, other distros, or an unreviewed major release;
when GoW moves Fedora versions, review the guard/label/tests together. This is
not Ubuntu LTS support and does not guarantee every third-party package's fixes.

Each image contains `/usr/share/wolf-steam/{base-image.txt,base-os-release,packages.json,dnf-candidates.txt,dnf-repositories.txt,gow-bwrap.sha256}`;
CI retains these as a run-specific package-evidence artifact. The build compares
every installed package version (including both architectures) with its freshly
indexed DNF candidate and fails on a mismatch. This is timestamped repository
snapshot evidence, not proof from a moving container tag or a perpetual security
guarantee. Only after software acceptance does `main` publish that exact image
as `latest`, `main`, `sha-<commit>` and unique `run-<id>-<attempt>`; scheduled
same-commit builds can change packages, so use the run tag or digest for identity.
PRs and non-main manual runs never publish.

Steam self-updates inside persisted HOME; the container tag is **not** the Steam
client version. Refreshes preserve HOME, libraries and existing game/Proton
prefixes: no mass prefix migration or forced Proton updates. Publishing/pulling
does not adopt an image in a live session. There is no Watchtower or automatic
restart; choose a maintenance window to recreate the app after saving games.

### Existing Ubuntu HOME

Keep the **same actual `/home/retro` mount**, external-library mounts, UID and
GID. Do not copy a fresh image HOME over it. The launcher reuses
`~/.steam/debian-installation`, `~/Steam`, or `~/.local/share/Steam` in place,
honouring existing `~/.steam/{steam,root}` aliases. Missing aliases are created;
conflicting aliases or multiple installations fail safely for manual review.
The deployed split layout is also retained: `~/.steam/steam.sh` and binaries
remain in `~/.steam`, `~/.steam/root` keeps pointing there, and the real data
directory `~/.steam/steam` keeps its manifests, config, userdata and library path.
That data directory is not replaced with an install symlink.
No prefixes, library manifests, login files or shader caches are moved/deleted.
Valve's `ubuntu12_32`/`ubuntu12_64` runtime directory names remain correct on
Fedora; they are Steam runtime names, not an Ubuntu base dependency.

GoW's `/usr/bin/steam` assumes the XDG layout and retries all nonzero exits.
Our `/opt/whale-steam/steam-launch` instead uses the same packaged Valve bootstrap
and launches the existing client's `steam.sh` once; our Python session controller
continues to own restarts, shutdown and update handoff. Upstream s6/cont-init,
Decky and automatic HOME migration scripts are not invoked.
`STEAMSCRIPT` points back to our launcher for client re-exec; `/usr/bin/steam`
and the old `/usr/games/steam` path also dispatch there, including persisted
desktop/URL handlers. The Ubuntu wrapper's `-nominidumps -nobreakpad` flags remain.

## Configuration

Start with [`examples/wolf.config.toml`](examples/wolf.config.toml) in a separate
profile. Review its unconfined seccomp/AppArmor settings before deployment.

- Persist `/home/retro` per profile/app. Steam, login state, Proton prefixes,
  and shader caches live there. External libraries also need persistent mounts.
- `PUID`/`PGID` default to `1000`. Existing files must have matching ownership;
  startup does not recursively change it.
- Pass GPU/input devices and Wolf's audio socket. Device groups are detected
  from the mounted devices. No host D-Bus socket is needed.
- Wolf must supply `WAYLAND_DISPLAY`, `GAMESCOPE_WIDTH`, `GAMESCOPE_HEIGHT`, and
  `GAMESCOPE_REFRESH` (integer Hz, 1–1000). Ultrawide modes such as 3440×1440 at
  100 Hz and 5120×1440 are passed through without changing their aspect ratio.
- Keep `RUN_SWAY=false` and `RUN_GAMESCOPE=true`. A mismatched parent mode fails
  startup. A changed mode exits with code 75; recreate the lobby with the same home.

Gamescope's upstream `cap_sys_nice=ep` file capability is removed after RPM
updates so it can execute under Docker's default bounding set without `EPERM`.
No extra capabilities, privileged mode, scheduler policy, limiter, or global
performance defaults are added. GoW's patched bubblewrap is retained and hashed
across RPM upgrades. The existing scoped sandbox policy still needs Proton
acceptance on the target host; it is not replaced with `--no-sandbox`.

Steam downloads from Valve on first launch and updates in the persistent home.
NetworkManager provides container-local connectivity status without controlling
Docker's interfaces or DNS. Offline status does not block startup.

## Session controls

Desktop and Power Off end this app. Restart restarts Steam. These actions never
control host power. Suspend/hibernate are unavailable; Steam decides whether to
hide their menu items. Save games before ending a session.

Steam runs with `-steamos3` for session hooks. This may select its SteamOS client
channel and expose unsupported OS settings. Set `STEAM_OS_SESSION_HOOKS=0` to
disable it if an overlay/client regression occurs; Desktop switching may then
stop working. This image does not provide SteamOS updates or a desktop environment.

Allow at least 55 seconds for container shutdown so Steam can save state.
IBus supports text entry; Steam volume controls use Wolf's PulseAudio server.
`/opt/whale-steam/audio-check` reports the current sink; it also accepts
`volume 50%`, `mute`, and `unmute`.

## Verification

CI runs software tests against the built image. On a GPU test host, run
`IMAGE=<candidate-tag> bash tests/run-gpu.sh` for native Vulkan, focus, and Steam
restart/exit checks. Tests use disposable containers, not Wolf profiles.

CI first runs the inherited Valve Scout namespace check, without downloads.
If Ubuntu's AppArmor userns restriction blocks it, only a GitHub-hosted Linux
runner may load a temporary test-container profile that explicitly permits
user namespaces. The exact check and all smoke/fixture gates must still pass;
the profile is removed before publication. No host sysctls, Steam sandbox
settings, runtime launch behavior, or production runner policy are changed. This CI-only
profile has no bearing on GPU/encoder acceptance on a deployment host.

Before rollout, check controller keyboard entry, in-game overlays, audio, menu
actions, and reconnects in a separate Wolf profile. Headless tests do not verify
Moonlight playback or end-to-end frame cadence.

## License

MIT. See [`NOTICE.md`](NOTICE.md) for third-party attribution and licensing.
Not an official Valve, Fedora, Wolf, or GoW product.
