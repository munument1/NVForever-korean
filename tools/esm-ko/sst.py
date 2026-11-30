"""xTranslator user dictionaries (.sst, header "SSU9"), read only.

Layout as observed in xTranslator's FalloutNV dictionaries (little endian):
  "SSU9", u8 0, u32 master count, masters (u32 byte length + UTF-16LE name each), u32 0,
  then entries to the end of the file:
  u32 flags, u8, u32 FormID (high byte: master index), 4-byte record, 4-byte field,
  u16 index, u16 index count, u32 hash, u16 0,
  u32 byte length + UTF-16LE English, u32 byte length + UTF-16LE translation.
"""
import struct
from pathlib import Path


def _string(data, pos):
    size = struct.unpack_from("<I", data, pos)[0]
    if size % 2 or pos + 4 + size > len(data):
        raise ValueError(f"잘못된 SST 문자열 길이 {size} (위치 {pos:#x})")
    return data[pos + 4:pos + 4 + size].decode("utf-16-le"), pos + 4 + size


def read(data):
    """(masters, entries): each entry a dict of plugin, form (low 24 bits), record,
    field, index, en, ko, flags."""
    if data[:4] != b"SSU9":
        raise ValueError("xTranslator SSU9 사전이 아닙니다")
    count = struct.unpack_from("<I", data, 5)[0]
    pos = 9
    masters = []
    for _ in range(count):
        name, pos = _string(data, pos)
        masters.append(name)
    pos += 4
    entries = []
    while pos < len(data):
        flags = struct.unpack_from("<I", data, pos)[0]
        raw = struct.unpack_from("<I", data, pos + 5)[0]
        record, field = data[pos + 9:pos + 13], data[pos + 13:pos + 17]
        index = struct.unpack_from("<H", data, pos + 17)[0]
        pos += 27
        en, pos = _string(data, pos)
        ko_at = pos
        ko, pos = _string(data, pos)
        master = raw >> 24
        # A FormID past the list (seen: one "Test" line in zeta's) belongs to no file.
        if master >= len(masters):
            continue
        entries.append({"plugin": masters[master], "form": raw & 0xFFFFFF, "record": record.decode("ascii"),
                        "field": field.decode("ascii"), "index": index, "en": en, "ko": ko, "flags": flags,
                        "ko_at": ko_at})
    return masters, entries


def with_translations(data, changes):
    """The dictionary with the translation of some existing lines replaced: `changes` is
    {entry["ko_at"]: new translation}. Everything else, hashes and flags included, is kept
    byte for byte; xTranslator's own way of adding lines is not reproduced here."""
    out = bytearray()
    pos = 0
    for at in sorted(changes):
        size = struct.unpack_from("<I", data, at)[0]
        raw = changes[at].encode("utf-16-le")
        out += data[pos:at] + struct.pack("<I", len(raw)) + raw
        pos = at + 4 + size
    out += data[pos:]
    return bytes(out)


def by_text(paths):
    """{(record, file, low 24 bits): {(field, English key): translation}} from the
    dictionaries, for translate_by_text; English as esm_text.english_key evens it out.
    A line that is not translated is left out."""
    from esm_text import english_key
    out = {}
    for path in paths:
        _, entries = read(Path(path).read_bytes())
        for e in entries:
            if not e["ko"] or e["ko"] == e["en"]:
                continue
            en = english_key(e["en"].encode("utf-8"))
            out.setdefault((e["record"], e["plugin"].lower(), e["form"]), {})[(e["field"].encode("ascii"), en)] = e["ko"]
    return out
