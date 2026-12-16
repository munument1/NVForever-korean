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


def remap(data, raw, log=print):
    """Use the target's EDIDs, never the localized reference's object IDs."""
    validate_payload(raw)
    data = Path(data)
    master = child(data, "FalloutNV.esm")
    if not master.is_file():
        raise ValueError("FalloutNV.esm is missing")
    master_raw = master.read_bytes()
    occupied, existing = set(), {}
    for tag, flags, form, payload in nvsd_gmst.plugin_records(master_raw):
        if tag == b"TES4":
            continue
        if form >> 24 or form in occupied:
            raise ValueError("Expected unique standalone FalloutNV master IDs")
        occupied.add(form)
        if tag == b"GMST" and not flags & 0x20:
            fields = nvsd_gmst.gmst_fields(flags, payload)
            name = fields.get(b"EDID", b"").rstrip(b"\0").decode("ascii")
            key = name.lower()
            if key in existing:
                raise ValueError(f"Duplicate master EDID: {name}")
            existing[key] = form, name
    # Reserve IDs used in locally visible plugins, including master overrides.
    for plugin in data.iterdir():
        if plugin.suffix.lower() not in {".esm", ".esp", ".esl"} or plugin == master:
            continue
        for tag, _, form, _ in nvsd_gmst.plugin_records(plugin.read_bytes()):
            if tag != b"TES4" and (form & 0xffffff) >= 0xf00000:
                occupied.add(form & 0xffffff)
    rows = json.loads(raw)["GMST"]
    candidate = 0xfeffff
    generated = 0
    for row in sorted(rows, key=lambda row: row["EDID"].lower()):
        key = row["EDID"].lower()
        if key in existing:
            form, row["EDID"] = existing[key]
        else:
            while candidate in occupied and candidate >= 0xf00000:
                candidate -= 1
            if candidate < 0xf00000:
                raise ValueError("No free NVSD GMST object IDs")
            form = candidate
            candidate -= 1
            generated += 1
        row["FORMID"] = f"{form:06X}"
    result = nvsd_gmst.json_bytes({"GMST": rows})
    nvsd_gmst.verify_master(master_raw, validate_payload(result))
    log(f"GMST: {len(rows) - generated} existing EDIDs, {generated} new IDs")
    return result


def prepare(data, raw, log=print):
    raw = remap(data, raw, log)
    target = target_path(data)
    if target.exists():
        if target.read_bytes() != raw:
            raise ValueError(f"Existing GMST translation differs: {target}; move it aside first")
        log(f"GMST JSON already present; left untouched: {target}")
        return None, raw
    return target, raw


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
