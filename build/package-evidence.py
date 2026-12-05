"""Compare every installed RPM (including i686) to refreshed DNF candidates.

Run immediately after refresh/upgrade/install, before cleaning metadata. RPM
versions describe packages, not GoW's patched bwrap or our session hooks.
"""
import datetime
import json
import os
import pathlib
import subprocess
import sys

FORMAT = "%{name}\t%{epoch}:%{version}-%{release}\t%{arch}\n"


def command(*args):
    return subprocess.check_output(args, text=True, env={**os.environ, "LC_ALL": "C"})


def collect():
    command("dnf", "check")
    installed = command("dnf", "repoquery", "--installed", "--queryformat", FORMAT)
    rows = [line.split("\t") for line in installed.splitlines()]
    if not rows:
        raise RuntimeError("No installed package evidence")
    policies = command("dnf", "--cacheonly", "repoquery", "--available",
                       "--latest-limit=1", "--queryformat", FORMAT)
    candidates = {}
    for line in policies.splitlines():
        name, version, architecture = line.split("\t")
        candidates.setdefault((name, architecture), set()).add(version)
    packages = []
    for name, version, architecture in rows:
        available = candidates.get((name, architecture), set())
        if available != {version}:
            raise RuntimeError(f"{name}.{architecture}: installed {version}, candidates {sorted(available)}; refresh required")
        packages.append(dict(package=name, architecture=architecture, installed=version, candidate=version))
    return packages, policies


def main():
    output = pathlib.Path(sys.argv[1])
    packages, policies = collect()
    evidence = dict(checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    policy="Fedora 45 / RPM Fusion enabled repositories; support through 2027-12-08",
                    packages=packages)
    (output / "packages.json").write_text(json.dumps(evidence, indent=2) + "\n")
    (output / "dnf-candidates.txt").write_text(policies)
    (output / "dnf-repositories.txt").write_text(command("dnf", "repolist", "--enabled"))


if __name__ == "__main__":
    main()
