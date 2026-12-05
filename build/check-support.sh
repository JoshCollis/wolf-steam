#!/bin/bash
# Review major releases deliberately even though GoW's Fedora tag moves.
# Fedora 45's own os-release supplies SUPPORT_END (checked 2026-12-05).
set -euo pipefail
# shellcheck disable=SC1090
source "${1:-/etc/os-release}"
today=${2-$(date -u +%F)}
if [[ ${ID:-} != fedora || ${VERSION_ID:-} != 45 || ${RELEASE_TYPE:-} != stable ||
      ${SUPPORT_END:-} != 2027-12-08 ||
      ! $today =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ || $today > "$SUPPORT_END" ]]; then
    echo 'Unsupported base/date: require reviewed stable Fedora 45 through 2027-12-08; review release policy.' >&2
    exit 1
fi
