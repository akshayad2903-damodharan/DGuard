"""Reproduce locally into a fresh, isolated, ignored output directory."""
from datetime import datetime, timezone
from shutil import copyfile

from dguard.evaluation import BASE, REGISTERED, verify, route, fixture, medium_fixture, compute
from dguard.research_reporting import render


def main():
    original = BASE/REGISTERED
    verify(original)
    root = BASE/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root.mkdir()
    for name in ("protocol.json","protocol.sha256"):
        copyfile(original/name, root/name)
    route(root)
    fixture(root)
    medium_fixture(root)
    compute(root)
    render(root)
    print(root/"FINAL_RESEARCH_REPORT.md")


if __name__ == "__main__":
    main()
