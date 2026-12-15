"""Check the reviewed v0.1 payload without storing translation text in Git."""
import argparse
import hashlib
import json
from pathlib import Path

import nvsd_install

MANIFEST = Path(__file__).with_name("gmst-v0.1-manifest.json")


def verify(raw, manifest=None):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if manifest is None else manifest
    if hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
        raise ValueError("GMST payload SHA-256 mismatch")
    ref = nvsd_install.validate_payload(raw)
    if len(ref) != manifest["count"]:
        raise ValueError("GMST payload count mismatch")
    excluded = {row["EDID"].casefold() for row in manifest["excluded"]}
    excluded_ids = {int(row["FORMID"], 16) for row in manifest["excluded"]}
    if excluded.intersection(ref) or any(form in excluded_ids for _, form in ref.values()):
        raise ValueError("Excluded GMST was restored")
    return len(ref)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("payload", type=Path)
    a = p.parse_args()
    raw = a.payload.read_bytes()
    print(f"Verified {verify(raw)} GMST entries; SHA-256 {hashlib.sha256(raw).hexdigest()}")


if __name__ == "__main__":
    main()
