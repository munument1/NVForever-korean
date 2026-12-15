"""Recover only already-distributed translation files from a hash-verified PyInstaller EXE.

The old executable is parsed as data, not executed. The new installer is checked
against the recovered translation bytes; no old engine or launcher is reused.
"""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
from PyInstaller.archive.readers import CArchiveReader

SOURCE_SHA256 = "905fa646072ccef74fc4965119a6ae9dddd08de1befd7923aac9694fee2e0d5f"


def archive_data(executable):
    archive = CArchiveReader(str(executable))
    result = {}
    for name in archive.toc:
        parts = PurePosixPath(name.replace("\\", "/")).parts
        if not parts or parts[0] != "package":
            continue
        if len(parts) == 4 and parts[1] == "tables" and parts[2] in ("FalloutNV", "Fallout3") and parts[3].endswith(".json"):
            pass
        elif len(parts) == 3 and parts[1] == "sst" and parts[2].endswith(".sst"):
            pass
        elif parts == ("package", "nvsd", "FalloutNV.esm.GMST.json"):
            pass
        elif parts == ("package", "extra", "ttw_extra_ko.json"):
            pass
        else:
            continue
        if any(p in (".", "..") or ":" in p for p in parts):
            raise ValueError(f"Unexpected path: {name}")
        rel = "/".join(parts[1:])
        if rel in result:
            raise ValueError(f"Duplicate payload: {name}")
        result[rel] = archive.extract(name)
    for game in ("FalloutNV", "Fallout3"):
        if not any(n.startswith(f"tables/{game}/") for n in result):
            raise ValueError(f"Missing {game} translation tables")
    if not any(n.startswith("sst/") for n in result) or "extra/ttw_extra_ko.json" not in result:
        raise ValueError("Missing TTW dictionaries or supplement")
    return result


def extract(source, output):
    if hashlib.file_digest(source.open("rb"), "sha256").hexdigest() != SOURCE_SHA256:
        raise ValueError("Previous release installer SHA-256 mismatch")
    output.mkdir(parents=True, exist_ok=False)
    for name, data in archive_data(source).items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def verify(executable, package):
    expected = {p.relative_to(package).as_posix(): p.read_bytes() for p in package.rglob("*") if p.is_file()}
    actual = archive_data(executable)
    if actual != expected:
        raise ValueError("Built translation payload does not match source data")
    archive = CArchiveReader(str(executable))
    bundled = {name.replace("\\", "/") for name in archive.toc if name.replace("\\", "/").startswith("package/")}
    if bundled != {"package/" + name for name in expected}:
        raise ValueError("Unexpected bundled package content")
    print(f"Verified {len(actual)} translation files byte-for-byte")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["extract", "verify"])
    p.add_argument("executable", type=Path)
    p.add_argument("package", type=Path)
    a = p.parse_args()
    (extract if a.mode == "extract" else verify)(a.executable, a.package)
