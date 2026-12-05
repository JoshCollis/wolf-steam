#!/bin/bash
set -euo pipefail
file=${WOLF_STEAM_CI_APPARMOR_FILE:-}
[ -n "$file" ] || exit 0
[[ ${GITHUB_ACTIONS:-} = true && ${RUNNER_ENVIRONMENT:-} = github-hosted &&
   ${RUNNER_OS:-} = Linux && $file = "${RUNNER_TEMP:?}"/wolf-steam-ci-userns.* ]] || exit 64
test -f "$file"
sudo -n apparmor_parser -R -K "$file"
