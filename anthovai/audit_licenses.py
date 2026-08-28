"""License audit over the WHOLE venv — every installed distribution, transitive
dependencies included (the P1 gap: only pyproject.toml's direct layer was checked).

    python anthovai/audit_licenses.py            # human report, exit 1 on findings
    python anthovai/audit_licenses.py --json     # machine-readable

A finding is a distribution whose license is copyleft (GPL/LGPL/AGPL/MPL/EPL…)
or undeterminable from its metadata. Permissive (MIT/BSD/Apache/ISC/PSF/Unlicense/
Zlib/CC0/CMU) passes silently. This reads installed metadata only — run it inside
the venv that ships, after `pip install -e .[extras you ship]`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from importlib import metadata

PERMISSIVE = re.compile(
    r"\b(mit|bsd|apache|isc|psf|python software foundation|unlicense|zlib|"
    r"cc0|public domain|cmu|hpnd|blue oak)\b",
    re.IGNORECASE,
)
COPYLEFT = re.compile(
    r"\b(agpl|affero|lgpl|gpl|gnu (lesser |affero )?general public|mpl|mozilla public|"
    r"epl|eclipse public|eupl|cecill|osl|sspl|cpal)\b",
    re.IGNORECASE,
)

# Copyleft names appear inside permissive expressions like "MIT AND GPL-2.0" too —
# COPYLEFT is checked first, so a dual/AND expression containing copyleft is flagged
# for a human call rather than passed on its permissive half.


def _license_of(dist: metadata.Distribution) -> str:
    md = dist.metadata
    # Order: SPDX License-Expression (newest), classifiers (most reliable in
    # practice), then the free-text License field (often the full text or "UNKNOWN").
    expr = md.get("License-Expression")
    if expr:
        return str(expr)
    classifiers = [
        c.split("::")[-1].strip()
        for c in md.get_all("Classifier") or []
        if c.startswith("License ::")
    ]
    classifiers = [c for c in classifiers if c and c != "OSI Approved"]
    if classifiers:
        return "; ".join(sorted(set(classifiers)))
    lic = (md.get("License") or "").strip()
    if lic and len(lic) < 120 and lic.upper() != "UNKNOWN":
        return lic
    return ""


def classify(license_text: str) -> str:
    if not license_text:
        return "unknown"
    if COPYLEFT.search(license_text):
        return "copyleft"
    if PERMISSIVE.search(license_text):
        return "permissive"
    return "unknown"


def audit() -> list[dict[str, str]]:
    rows = []
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").strip()
        if not name:
            continue
        lic = _license_of(dist)
        rows.append(
            {
                "name": name,
                "version": dist.version or "",
                "license": lic or "(no license metadata)",
                "verdict": classify(lic),
            }
        )
    # One row per name (a venv can expose duplicate .dist-info after upgrades).
    unique: dict[str, dict[str, str]] = {}
    for row in sorted(rows, key=lambda r: (r["name"].lower(), r["version"])):
        unique[row["name"].lower()] = row
    return list(unique.values())


def main() -> int:
    parser = argparse.ArgumentParser(description="License audit over every installed distribution.")
    parser.add_argument("--json", action="store_true", help="emit the full table as JSON")
    args = parser.parse_args()

    rows = audit()
    findings = [r for r in rows if r["verdict"] != "permissive"]

    if args.json:
        print(json.dumps({"total": len(rows), "findings": findings, "all": rows}, indent=2))
        return 1 if findings else 0

    print(f"{len(rows)} distributions installed; {len(findings)} need a human call\n", file=sys.stderr)
    for r in findings:
        print(f"{r['verdict']:>9}  {r['name']}=={r['version']}  [{r['license']}]")
    if not findings:
        print("all permissive")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
