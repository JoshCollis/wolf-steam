# Third-party notices

Integration references under `vendor/gow/` come from
[Games-on-Whales GoW](https://github.com/games-on-whales/gow/tree/bc4bb677e3376e17265317f23d887ecf42de8972)
at commit `bc4bb677e3376e17265317f23d887ecf42de8972`.
Their original MIT copyright and license are preserved in `vendor/gow/LICENSE`.

The image inherits the official Games-on-Whales `steam:fedora` image. The reviewed
Fedora recipe is at GoW commit `c6f3f3df9b89ddce5d283e9c73f5d4e6c95b3dfe`;
it installs Steam from RPM Fusion and patches bubblewrap for container use.
Fedora/RPM Fusion packages retain their own licenses in `/usr/share/licenses/`
and RPM metadata. The project's MIT license and OCI license
label apply to project source, not every component in the image.

The inherited Steam RPM includes Valve's bootstrap archive; the full proprietary
Steam client downloads and updates from Valve inside persistent HOME at runtime.
Steam binaries are not included in this source repository. Steam use is subject to the
[Steam Subscriber Agreement](https://store.steampowered.com/subscriber_agreement/).

The base image digest is pinned; RPM packages receive updates during builds and
Steam updates itself at runtime, so package versions may vary between builds.
