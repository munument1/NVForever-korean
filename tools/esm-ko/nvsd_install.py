"""Install only verified New Vegas GMST JSON alongside the ESM patch."""
import json
import os
from pathlib import Path

import nvsd_gmst

KIND = "nvsd-gmst"
PACKAGE_PATH = Path("nvsd") / nvsd_gmst.FILENAME


def validate_payload(raw):
    root = json.loads(raw.decode("utf-8"))
    if not isinstance(root, dict) or set(root) != {"GMST"} or not isinstance(root["GMST"], list):
        raise ValueError("Expected a GMST-only JSON payload")
    for row in root["GMST"]:
        if not isinstance(row, dict) or set(row) != {"FORMID", "EDID", "DATA"}:
            raise ValueError("Unexpected GMST fields")
        if not all(isinstance(row[k], str) for k in row):
            raise ValueError("Invalid GMST field type")
        if not nvsd_gmst.EDID.fullmatch(row["EDID"]) or not row["DATA"].strip() or "\0" in row["DATA"]:
            raise ValueError("Invalid string GMST")
        if not nvsd_gmst.HANGUL.search(row["DATA"]):
            raise ValueError("Non-Korean GMST payload")
        row["DATA"].encode("utf-8")
    ref = nvsd_gmst.identities(raw)
    if len(ref) != len(root["GMST"]):
        raise ValueError("Invalid GMST identities")
    return ref


def child(folder, name):
    matches = [p for p in folder.iterdir() if p.name.casefold() == name.casefold()] if folder.exists() else []
    if len(matches) > 1:
        raise ValueError(f"Ambiguous path: {name}")
    path = matches[0] if matches else folder / name
    if path.is_symlink():
        raise ValueError(f"Symbolic link refused: {path}")
    return path


def target_path(data):
    data = Path(data)
    folder = child(data, "Strings")
    if folder.exists() and not folder.is_dir():
        raise ValueError(f"Not a directory: {folder}")
    target = child(folder, nvsd_gmst.FILENAME)
    if target.exists() and not target.is_file():
        raise ValueError(f"Not a file: {target}")
    return target


def prepare(data, raw, log=print):
    ref = validate_payload(raw)
    target = target_path(data)
    if target.exists() and target.read_bytes() != raw:
        raise ValueError(f"Existing GMST translation differs: {target}; move it aside first")
    master = child(Path(data), "FalloutNV.esm")
    if not master.is_file():
        raise ValueError("FalloutNV.esm is missing")
    nvsd_gmst.verify_master(master.read_bytes(), ref)
    if target.exists():
        log(f"GMST JSON already present; left untouched: {target}")
        return None
    return target


def write_new(target, raw):
    target.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with target.open("xb") as handle:
            created = True
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        if created:
            target.unlink(missing_ok=True)
        raise


def restore_target(data, entry):
    target = target_path(data)
    expected = Path(entry["plugin"])
    actual = target.relative_to(data)
    if entry.get("original") is not None or expected.as_posix().casefold() != actual.as_posix().casefold():
        raise ValueError("Invalid GMST backup entry")
    if target.exists() and (actual != expected or nvsd_gmst.sha(target.read_bytes()) != entry["patched"]):
        raise ValueError(f"GMST JSON changed after patching: {target}; not removed")
    return target
