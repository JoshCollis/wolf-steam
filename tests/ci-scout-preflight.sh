#!/bin/bash
# Only CI may load the temporary test-container profile. Never change host
# sysctls, production flags, Steam's sandbox, or an existing AppArmor profile.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
uname -sr
docker info --format '{{json .SecurityOptions}}'
for key in kernel.apparmor_restrict_unprivileged_userns \
           kernel.apparmor_restrict_unprivileged_unconfined \
           kernel.unprivileged_userns_clone user.max_user_namespaces; do
    sysctl "$key" 2>&1 || true
done
export WOLF_STEAM_TEST_APPARMOR_PROFILE=unconfined
if bash "$root/tests/scout-preflight.sh"; then
    echo CI_SCOUT_BASELINE_PASS
    exit 0
fi
# Collect the otherwise missing runner-side evidence before changing one label.
sudo -n journalctl -k --since '-2 minutes' -n 100 --no-pager 2>&1 |
    grep -Ei 'apparmor|userns|uid_map' || true
if [[ ${GITHUB_ACTIONS:-} != true || ${RUNNER_ENVIRONMENT:-} != github-hosted ||
      ${RUNNER_OS:-} != Linux ||
      ! ${GITHUB_RUN_ID:-} =~ ^[0-9]+$ || ! ${GITHUB_RUN_ATTEMPT:-} =~ ^[0-9]+$ ]]; then
    echo 'Refusing namespace-policy changes outside ephemeral GitHub-hosted Linux CI' >&2
    exit 1
fi
if [[ $(sysctl -n kernel.apparmor_restrict_unprivileged_userns 2>/dev/null) != 1 ]]; then
    echo 'Scout failed without the known AppArmor userns restriction; no automatic policy change' >&2
    exit 1
fi
test -d "${RUNNER_TEMP:?}"
test -f "${GITHUB_ENV:?}"
profile="wolf-steam-ci-userns-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
file=$(mktemp "$RUNNER_TEMP/wolf-steam-ci-userns.XXXXXX")
cat >"$file" <<EOF
abi <abi/4.0>,
# Like the existing test-only unconfined policy, but explicitly allow the
# sandbox to create user namespaces under Ubuntu's unprivileged-userns LSM.
profile $profile flags=(default_allow) {
    userns,
}
EOF
# Record cleanup before load so even a failed preflight runs the always step.
printf 'WOLF_STEAM_CI_APPARMOR_FILE=%s\n' "$file" >>"$GITHUB_ENV"
sudo -n apparmor_parser -r -K "$file"
export WOLF_STEAM_TEST_APPARMOR_PROFILE=$profile
printf 'WOLF_STEAM_TEST_APPARMOR_PROFILE=%s\n' "$profile" >>"$GITHUB_ENV"
# Same UID, image, seccomp and scout path; only the container's AppArmor label
# differs. Remain red if this does not solve the exact sandbox requirement.
bash "$root/tests/scout-preflight.sh"
echo CI_SCOUT_SCOPED_PROFILE_PASS
