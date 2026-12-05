#!/bin/bash
# Resolve the moving official variant to its *platform manifest*, not the index.
# Fail closed on registry errors/layout changes. Dockerfile is the explicit
# reviewed fallback for local builds; CI must never silently use stale fallback.
set -euo pipefail
source=ghcr.io/games-on-whales/steam:fedora
manifest=$(docker buildx imagetools inspect "$source" --raw)
digest=$(jq -er '
  [.manifests[] | select(.platform.os == "linux" and .platform.architecture == "amd64") | .digest]
  | if length == 1 then .[0] else error("Expected one linux/amd64 manifest") end
  | select(test("^sha256:[0-9a-f]{64}$"))
' <<<"$manifest")
printf '%s@%s\n' "$source" "$digest"
