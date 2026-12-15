"""Build NVForever GMST JSON using reference identities, never donor FormIDs.
Only FalloutNV.esm is supported in this first stage. No plugin is written.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

FILENAME = "FalloutNV.esm.GMST.json"
MARKER = ".nvf-ko-gmst.json"
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
EDID = re.compile(r"s[A-Za-z0-9_]+", re.ASCII)
HEX = re.compile(r"[0-9A-Fa-f]{1,8}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def records(data, depth=0):
    if depth > 64:
        raise ValueError("Group nesting too deep")
    pos = 0
    while pos < len(data):
        if pos + 24 > len(data):
            raise ValueError("Truncated record header")
        tag, size, flags, form = struct.unpack_from("<4sIII", data, pos)
        end = pos + (size if tag == b"GRUP" else 24 + size)
        if end < pos + 24 or end > len(data):
            raise ValueError("Invalid record size")
        payload = data[pos + 24:end]
        if tag == b"GRUP":
            yield from records(payload, depth + 1)
        else:
            yield tag, flags, form, payload
        pos = end


def gmst_fields(flags, payload):
    if flags & 0x40000:
        if len(payload) < 4:
            raise ValueError("Truncated compressed record")
        size = struct.unpack_from("<I", payload)[0]
        if size > 64 * 1024 * 1024:
            raise ValueError("Oversize GMST")
        dec = zlib.decompressobj()
        payload = dec.decompress(payload[4:], size + 1)
        if len(payload) != size or not dec.eof or dec.unused_data or dec.unconsumed_tail:
            raise ValueError("Invalid compressed GMST")
    pos, fields = 0, {}
    while pos < len(payload):
        if pos + 6 > len(payload):
            raise ValueError("Truncated subrecord")
        tag, size = struct.unpack_from("<4sH", payload, pos)
        pos += 6
        if tag == b"XXXX":
            if size != 4 or pos + 10 > len(payload):
                raise ValueError("Invalid extended subrecord")
            size = struct.unpack_from("<I", payload, pos)[0]
            tag = payload[pos + 4:pos + 8]
            pos += 10
        if pos + size > len(payload):
            raise ValueError("Truncated field")
        if tag in (b"EDID", b"DATA"):
            if tag in fields:
                raise ValueError("Duplicate GMST field")
            fields[tag] = payload[pos:pos + size]
        pos += size
    return fields


def plugin_records(data):
    if data[:4] != b"TES4":
        raise ValueError("Not a TES4 plugin")
    return records(data)


def korean_strings(data, cp949=False):
    result, non_korean, legacy = {}, 0, 0
    seen = set()
    for tag, flags, _, payload in plugin_records(data):
        if tag != b"GMST" or flags & 0x20:
            continue
        fields = gmst_fields(flags, payload)
        name = fields.get(b"EDID", b"").removesuffix(b"\0").decode("ascii")
        if not EDID.fullmatch(name):
            continue
        key = name.lower()
        if key in seen:
            raise ValueError(f"Duplicate Korean GMST: {name}")
        seen.add(key)
        raw = fields[b"DATA"].removesuffix(b"\0")
        try:
            value = raw.decode("utf-8")
        except UnicodeDecodeError:
            if not cp949:
                raise
            value = raw.decode("cp949")
            legacy += 1
        if "\0" in value:
            raise ValueError(f"Embedded NUL: {name}")
        if not HANGUL.search(value):
            non_korean += 1
            continue
        result[key] = value
    return result, {"korean": len(result), "non_korean": non_korean, "cp949": legacy}


def identities(data):
    by_name, by_id = {}, {}
    for row in json.loads(data.decode("utf-8-sig"))["GMST"]:
        name = row.get("EDID", "")
        if not EDID.fullmatch(name):
            continue
        raw_id = row["FORMID"]
        if not HEX.fullmatch(raw_id):
            raise ValueError(f"Bad FormID: {name}")
        form = int(raw_id, 16)
        if not 0 < form <= 0xffffff:
            raise ValueError(f"Not a FalloutNV object ID: {name}")
        if "FORM" in row:
            owner, sep, fid = row["FORM"].partition(":")
            if owner.lower() != "@falloutnv.esm" or not sep or not HEX.fullmatch(fid) or int(fid, 16) != form:
                raise ValueError(f"Conflicting FORM: {name}")
        key = name.lower()
        if key in by_name or form in by_id:
            raise ValueError(f"Duplicate reference identity: {name}")
        by_name[key] = (name, form)
        by_id[form] = key
    if not by_name:
        raise ValueError("No string GMST identities")
    return by_name


def verify_master(data, ref):
    """Reject collisions with any existing non-GMST or different EDID in the master."""
    by_id, by_name = {}, {}
    for tag, flags, form, payload in plugin_records(data):
        if tag == b"TES4":
            continue
        if form >> 24 or form in by_id:
            raise ValueError("Expected unmodified standalone FalloutNV master IDs")
        name = None
        if tag == b"GMST" and not flags & 0x20:
            name = gmst_fields(flags, payload).get(b"EDID", b"").removesuffix(b"\0").decode("ascii").lower()
            if name in by_name:
                raise ValueError(f"Duplicate master EDID: {name}")
            by_name[name] = form
        by_id[form] = name
    for key, (name, form) in ref.items():
        if (form in by_id and by_id[form] != key) or (key in by_name and by_name[key] != form):
            raise ValueError(f"Master collision: {name} ({form:06X})")


def convert(reference, donor, master=None, cp949=False):
    ref = identities(reference)
    ko, stats = korean_strings(donor, cp949)
    if master is not None:
        verify_master(master, ref)
    rows = [{"FORMID": f"{form:06X}", "EDID": name, "DATA": ko[key]}
            for key, (name, form) in sorted(ref.items(), key=lambda x: x[1][1]) if key in ko]
    report = {**stats, "reference": len(ref), "matched": len(rows),
              "unmatched_reference": sorted(ref.keys() - ko.keys()),
              "unmatched_korean": sorted(ko.keys() - ref.keys()),
              "reference_sha256": sha(reference), "donor_sha256": sha(donor),
              "master_sha256": sha(master) if master is not None else None,
              "english_placeholder_check": False}
    if not rows:
        raise ValueError("No matching Korean GMSTs")
    return {"GMST": rows}, report


def build(reference, donor, out, master=None, cp949=False):
    reference, donor, out = map(Path, (reference, donor, out))
    if reference.name.lower() != FILENAME.lower():
        raise ValueError(f"Expected {FILENAME}")
    if master is not None and Path(master).name.lower() != "falloutnv.esm":
        raise ValueError("Expected FalloutNV.esm")
    data, report = convert(reference.read_bytes(), donor.read_bytes(),
                           Path(master).read_bytes() if master else None, cp949)
    out.mkdir(parents=True, exist_ok=False)
    (out / "Strings").mkdir()
    (out / "Strings" / FILENAME).write_bytes(json_bytes(data))
    (out / "gmst-audit.json").write_bytes(json_bytes(report))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", required=True)
    p.add_argument("--korean-plugin", required=True)
    p.add_argument("--english-master")
    p.add_argument("--out", required=True)
    p.add_argument("--cp949-fallback", action="store_true")
    a = p.parse_args()
    report = build(a.reference, a.korean_plugin, a.out, a.english_master, a.cp949_fallback)
    print(f"Matched {report['matched']}/{report['reference']} reference GMSTs; see gmst-audit.json")


if __name__ == "__main__":
    main()
