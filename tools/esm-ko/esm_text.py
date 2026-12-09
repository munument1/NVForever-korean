"""Local ESM text transfer. Container format follows NVForever's raw.rs/esm.md."""
import hashlib
import re
import struct
import warnings
import zlib
from collections import defaultdict

MAX_RECORD = 64 << 20
_HANGUL = re.compile("[가-힣]")
TEXT = {
    b"FACT": {b"MNAM", b"FNAM"}, b"MESG": {b"ITXT"},
    b"QUST": {b"CNAM", b"NNAM"}, b"DIAL": {b"TDUM"},
    b"INFO": {b"NAM1", b"RNAM"}, b"PERK": {b"EPF2"},
    b"WEAP": {b"VANM"}, b"AMMO": {b"ONAM", b"QNAM"},
    b"TERM": {b"ITXT", b"RNAM"}, b"REGN": {b"RDMP"},
    # Body part names (VATS), actor value abbreviations, activation prompts.
    b"BPTD": {b"BPTN"}, b"AVIF": {b"ANAM"},
    b"ACTI": {b"XATO"}, b"REFR": {b"XATO"}, b"ACHR": {b"XATO"}, b"ACRE": {b"XATO"},
}
# Caches an editor rebuilds on save; they say nothing about the record's content.
IGNORED = {b"WRLD": {b"OFST"}}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def is_text(record, field, fields=()):
    if record == b"NOTE" and field == b"TNAM":
        return any(tag == b"DATA" and value == b"\x01" for tag, value, _, _ in fields)
    if record == b"GMST" and field == b"DATA":
        return any(tag == b"EDID" and value.startswith(b"s") for tag, value, _, _ in fields)
    return field in {b"FULL", b"DESC"} or field in TEXT.get(record, ())


def subrecords(data):
    result = []
    pos = 0
    while pos < len(data):
        start = pos
        if pos + 6 > len(data):
            raise ValueError("문자열 필드 헤더가 잘렸습니다")
        tag, size = struct.unpack_from("<4sH", data, pos)
        pos += 6
        extended = tag == b"XXXX"
        if extended:
            if size != 4 or pos + 10 > len(data):
                raise ValueError("잘못된 XXXX 필드입니다")
            size = struct.unpack_from("<I", data, pos)[0]
            tag = data[pos + 4:pos + 8]
            pos += 10
            if tag == b"XXXX":
                raise ValueError("중첩 XXXX 필드입니다")
        if pos + size > len(data):
            raise ValueError("문자열 필드가 레코드 범위를 벗어났습니다")
        result.append((tag, data[pos:pos + size], data[start:pos + size], extended))
        pos += size
    return result


def unpack_payload(header, payload):
    if not struct.unpack_from("<I", header, 8)[0] & 0x40000:
        return payload
    if len(payload) < 4:
        raise ValueError("압축 레코드 헤더가 잘렸습니다")
    size = struct.unpack_from("<I", payload)[0]
    if size > MAX_RECORD:
        raise ValueError("압축 해제 크기 제한을 초과했습니다")
    stream = payload[4:]
    if len(stream) < 3 or stream[0] & 15 != 8 or stream[0] >> 4 > 7 or int.from_bytes(stream[:2], "big") % 31 or stream[1] & 32:
        raise ValueError("잘못된 zlib 헤더입니다")
    decoder = zlib.decompressobj(-15)
    raw = decoder.decompress(stream[2:], size + 1)
    if len(raw) != size or not decoder.eof:
        raise ValueError("압축 레코드 크기 또는 데이터가 올바르지 않습니다")
    trailer = decoder.unused_data
    if 0 < len(trailer) < 4:
        raise ValueError("zlib 체크섬이 잘렸습니다")
    # Match fnv-inflate: shipped records can have a missing/wrong Adler trailer.
    if not trailer or int.from_bytes(trailer[:4], "big") != zlib.adler32(raw):
        warnings.warn(f"레코드 {struct.unpack_from('<I', header, 12)[0]:08X}의 zlib 체크섬 이상을 NVForever 정책에 따라 허용했습니다")
    return raw


def transform(data, callback, depth=0):
    if depth > 64:
        raise ValueError("그룹 중첩 제한을 초과했습니다")
    output = bytearray()
    pos = 0
    while pos < len(data):
        if pos + 24 > len(data):
            raise ValueError("ESM 헤더가 잘렸습니다")
        header = data[pos:pos + 24]
        tag, size = struct.unpack_from("<4sI", header)
        total = size if tag == b"GRUP" else size + 24
        if total < 24 or pos + total > len(data):
            raise ValueError("ESM 레코드 크기가 올바르지 않습니다")
        payload = data[pos + 24:pos + total]
        if tag == b"GRUP":
            changed = transform(payload, callback, depth + 1)
            if changed != payload:
                header = header[:4] + struct.pack("<I", len(changed) + 24) + header[8:]
                payload = changed
        else:
            raw = unpack_payload(header, payload)
            changed = callback(header, subrecords(raw))
            if changed is not None and changed != raw:
                payload = changed
                if struct.unpack_from("<I", header, 8)[0] & 0x40000:
                    payload = struct.pack("<I", len(changed)) + zlib.compress(changed)
                header = header[:4] + struct.pack("<I", len(payload)) + header[8:]
        output.extend(header)
        output.extend(payload)
        pos += total
    return bytes(output)


def identity(header, fields):
    tag = header[:4]
    form = struct.unpack_from("<I", header, 12)[0]
    # Text lengths may change. All other field bytes and field order must agree.
    flags = struct.unpack_from("<I", header, 8)[0] & ~0x40000
    canonical = bytearray(tag + struct.pack("<II", flags, form) + header[20:22])
    for field, value, _, _ in fields:
        if field in IGNORED.get(tag, ()):
            continue
        canonical.extend(field)
        if not is_text(tag, field, fields):
            canonical.extend(struct.pack("<I", len(value)))
            canonical.extend(value)
    return f"{tag.decode('ascii')}:{form:08X}", digest(canonical)


def extract(data):
    records = {}
    stats = {"fields": 0, "invalid_utf8": 0}
    seen = set()

    def collect(header, fields):
        key, fingerprint = identity(header, fields)
        if key in seen:
            raise ValueError(f"중복 레코드 {key}")
        seen.add(key)
        counts = defaultdict(int)
        values = {}
        for tag, value, _, _ in fields:
            index = counts[tag]
            counts[tag] += 1
            if not is_text(header[:4], tag, fields):
                continue
            try:
                text = value.removesuffix(b"\0").decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                stats["invalid_utf8"] += 1
                continue
            if not text or "\0" in text:
                continue
            values[f"{tag.decode('ascii')}:{index}"] = {"text": text, "nul": value.endswith(b"\0")}
            stats["fields"] += 1
        if values:
            records[key] = {"structure": fingerprint, "values": values}
        return None

    if data[:4] != b"TES4":
        raise ValueError("TES4 ESM/ESP 파일이 아닙니다")
    transform(data, collect)
    return {"records": records, "stats": stats, "sha256": digest(data)}


def _text_fields(header, fields):
    """The text fields of one record as {"TAG:index": raw bytes}."""
    counts = defaultdict(int)
    out = {}
    for tag, value, _, _ in fields:
        index = counts[tag]
        counts[tag] += 1
        if is_text(header[:4], tag, fields):
            out[f"{tag.decode('ascii')}:{index}"] = value
    return out


def extract_changes(korean, english):
    """The strings of `korean` that differ from the same record and field of `english`.

    Only records whose non-text structure matches the English one are kept, so the
    table applies to the English master. Untranslated (identical) strings are left out.
    """
    if korean[:4] != b"TES4" or english[:4] != b"TES4":
        raise ValueError("TES4 ESM/ESP 파일이 아닙니다")
    base = {}

    def collect_english(header, fields):
        key, fingerprint = identity(header, fields)
        if key in base:
            raise ValueError(f"중복 레코드 {key}")
        texts = _text_fields(header, fields)
        if texts:
            base[key] = (fingerprint, texts)

    transform(english, collect_english)
    records = {}
    stats = {"fields": 0, "same": 0, "invalid_utf8": 0, "new_record": 0, "structure": 0}
    seen = set()

    def collect(header, fields):
        key, fingerprint = identity(header, fields)
        if key in seen:
            raise ValueError(f"중복 레코드 {key}")
        seen.add(key)
        texts = _text_fields(header, fields)
        if not texts:
            return None
        if key not in base:
            stats["new_record"] += 1
            return None
        english_print, english_texts = base[key]
        if fingerprint != english_print:
            stats["structure"] += 1
            return None
        values = {}
        for field_key, value in texts.items():
            english_value = english_texts.get(field_key)
            # Untranslated, or only its quotes, dashes or spacing changed (some Korean
            # files have English lines whose apostrophes were lost to U+FFFD).
            if english_value == value or english_value is not None and \
                    english_key(english_value.removesuffix(b"\0")) == english_key(value.removesuffix(b"\0")):
                stats["same"] += 1
                continue
            try:
                text = value.removesuffix(b"\0").decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                stats["invalid_utf8"] += 1
                continue
            if not text or "\0" in text:
                continue
            values[field_key] = {"text": text, "nul": value.endswith(b"\0"),
                                 "en": english_texts.get(field_key, b"").removesuffix(b"\0").decode("latin-1")}
            stats["fields"] += 1
        if values:
            records[key] = {"structure": fingerprint, "values": values}
        return None

    transform(korean, collect)
    return {"records": records, "stats": stats, "english_sha256": digest(english), "masters": masters(english)}


def masters(data):
    """The MAST file names of a plugin's TES4 header, in order."""
    size = struct.unpack_from("<I", data, 4)[0]
    return [value.removesuffix(b"\0").decode("latin-1") for tag, value, _, _ in subrecords(data[24:24 + size]) if tag == b"MAST"]


def _owner(form, file_masters, own_name):
    """(file, low 24 bits): the plugin a FormID belongs to, whatever its load order index."""
    index = form >> 24
    name = file_masters[index] if index < len(file_masters) else own_name
    return name.lower(), form & 0xFFFFFF


def _field_bytes(tag, new, extended):
    if extended or len(new) > 65535:
        return b"XXXX\x04\x00" + struct.pack("<I", len(new)) + tag + b"\0\0" + new
    return tag + struct.pack("<H", len(new)) + new


# TTW's text has some apostrophes lost to U+FFFD on conversion; they compare as "'".
_SAME = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-",
                       "—": "-", " ": " ", "�": "'"})
_SPACES = re.compile(r"\s+")


def english_key(raw):
    """English text as plugins write it, made comparable: UTF-8 when it is (TTW writes some),
    else Windows-1252; curly quotes, dashes, ellipses and runs of white space evened out."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return _SPACES.sub(" ", text.translate(_SAME).replace("…", "...")).strip()


def _known_korean(raw, known):
    """Conservatively recover legacy Korean only when the text is identifiable."""
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError:
        decoded = None
    if decoded is not None:
        if _HANGUL.search(decoded):
            return decoded
        # Some conversions preserve CP949 bytes as Windows-1252/Latin-1 characters.
        for codec in ("cp1252", "latin-1"):
            try:
                candidate = decoded.encode(codec).decode("cp949")
            except UnicodeError:
                continue
            if candidate in known and _HANGUL.search(candidate):
                return candidate
        return None
    try:
        candidate = raw.decode("cp949")
    except UnicodeError:
        return None
    # Exact known translations include single-character names. For unknown
    # legacy strings require at least two Hangul syllables, not an isolated
    # possible misreading of an accented Western character.
    if _HANGUL.search(candidate) and (candidate in known or len(_HANGUL.findall(candidate)) >= 2):
        return candidate
    return None


def _recover_corrupted_field(raw, item, lines, tag):
    """Only reverse a known, exact corruption of a translation in this field.
    Never replace an unknown TTW-specific sentence solely from its record ID.
    """
    candidates = {ko for (field, _), ko in lines.items() if field == tag}
    if item is not None:
        candidates.add(item["text"])
    matches = set()
    for text in candidates:
        if not _HANGUL.search(text) or "\ufffd" in text:
            continue
        for source in ("cp949", "utf-8"):
            try:
                encoded = text.encode(source)
            except UnicodeEncodeError:
                continue
            for wrong in ("utf-8", "cp1252", "latin-1"):
                if source == wrong:
                    continue
                damaged = encoded.decode(wrong, errors="replace")
                if damaged != text and damaged.encode("utf-8") == raw:
                    matches.add(text)
    return next(iter(matches)) if len(matches) == 1 else None


def translate_by_text(data, own_name, tables, dictionary=None, extra=None, recover_legacy=False):
    """Apply tables to a converted plugin (TTW): records are found by their original file
    and ID, whatever the master index, and a field is replaced only while its text is still
    the English the table was made from (compared by english_key). Record structure is not
    compared.

    Then, for a field still in English: `dictionary` (sst.by_text), the same record and
    field with the same English; then any record of the same type and field whose same
    English has exactly one translation in the tables and dictionaries ("shared"); last,
    `extra` ({(record, field, English key): translation}, a supplement), by type, field
    and English the same way."""
    extra = extra or {}
    index = {}
    shared = defaultdict(set)
    known = defaultdict(set)
    for table in tables:
        for key, entry in table["records"].items():
            kind, form = key.split(":")
            index[(kind, *_owner(int(form, 16), table["masters"], table["plugin"]))] = entry["values"]
            for field_key, item in entry["values"].items():
                if recover_legacy:
                    known[(kind, field_key.split(":")[0].encode("ascii"))].add(item["text"])
                if item["en"]:
                    shared[(kind, field_key.split(":")[0].encode("ascii"), english_key(item["en"].encode("latin-1")))].add(item["text"])
    dictionary = dictionary or {}
    # The tables (the Korean masters) speak first; a dictionary, often another version
    # of the same translation, only for English the tables do not have.
    from_dictionaries = defaultdict(set)
    for (kind, _, _), lines in dictionary.items():
        for (tag, en), ko in lines.items():
            if recover_legacy:
                known[(kind, tag)].add(ko)
            if (kind, tag, en) not in shared:
                from_dictionaries[(kind, tag, en)].add(ko)
    shared.update(from_dictionaries)
    shared = {k: next(iter(v)) for k, v in shared.items() if len(v) == 1}
    if recover_legacy:
        for (kind, tag, _), ko in extra.items():
            known[(kind, tag)].add(ko)
    target_masters = masters(data)
    stats = {"changed": 0, "dictionary": 0, "shared": 0, "extra": 0, "already": 0, "english_differs": 0}

    if recover_legacy:
        stats.update(normalized=0, preserved=0, unresolved=0)

    def replace(header, fields):
        kind = header[:4].decode("ascii")
        key = (kind, *_owner(struct.unpack_from("<I", header, 12)[0], target_masters, own_name))
        values = index.get(key, {})
        lines = dictionary.get(key, {})
        counts = defaultdict(int)
        output = bytearray()
        for tag, value, original, extended in fields:
            n = counts[tag]
            counts[tag] += 1
            if not is_text(header[:4], tag, fields):
                output.extend(original)
                continue
            current = value.removesuffix(b"\0")
            if not current:
                output.extend(original)
                continue
            try:
                current_utf8 = current.decode("utf-8")
            except UnicodeDecodeError:
                current_utf8 = ""
            item = values.get(f"{tag.decode('ascii')}:{n}")
            if recover_legacy and current_utf8 and ("\ufffd" in current_utf8 or
                    (not current_utf8.isascii() and not _HANGUL.search(current_utf8))):
                recovered = _recover_corrupted_field(current, item, lines, tag)
                if recovered is not None:
                    stats["normalized"] += 1
                    output.extend(_field_bytes(tag, recovered.encode("utf-8") + (b"\0" if value.endswith(b"\0") else b""), extended))
                    continue
            if _HANGUL.search(current_utf8):
                if recover_legacy:
                    stats["preserved"] += 1
                    if "\ufffd" in current_utf8:
                        stats["unresolved"] += 1
                output.extend(original)
                continue
            en = english_key(current)
            candidates = [
                (item["text"] if item is not None and en == english_key(item["en"].encode("latin-1")) else None, "changed"),
                (lines.get((tag, en)), "dictionary"),
                (shared.get((kind, tag, en)), "shared"),
                (extra.get((kind, tag, en)), "extra"),
            ]
            # A "translation" that is the same English again (a dictionary line left
            # untranslated but respaced), or an English sentence with no Hangul at all,
            # gives way to the next source. Short English ("10mm JHP") can be a choice.
            def usable(text):
                if text is None or english_key(text.encode("utf-8")) == en:
                    return False
                return bool(_HANGUL.search(text)) or len(en.split()) < 8

            new, source = next(((text, name) for text, name in candidates if usable(text)), (None, None))
            if new is None:
                if recover_legacy:
                    legacy = _known_korean(current, known.get((kind, tag), ()))
                    if legacy is not None:
                        normalized = legacy.encode("utf-8")
                        if normalized != current:
                            stats["normalized"] += 1
                            output.extend(_field_bytes(tag, normalized + (b"\0" if value.endswith(b"\0") else b""), extended))
                            continue
                    if "\ufffd" in current_utf8:
                        stats["unresolved"] += 1
                if item is not None and current != item["text"].encode("utf-8"):
                    stats["english_differs"] += 1
                elif item is not None:
                    stats["already"] += 1
                output.extend(original)
                continue
            stats[source] += 1
            output.extend(_field_bytes(tag, new.encode("utf-8") + (b"\0" if value.endswith(b"\0") else b""), extended))
        return bytes(output)

    if data[:4] != b"TES4":
        raise ValueError("TES4 ESM/ESP 파일이 아닙니다")
    output = transform(data, replace)
    transform(output, lambda header, fields: None)
    return output, stats


def translate(data, catalog):
    stats = {"changed": 0, "already": 0, "incompatible": 0, "missing": 0}
    visited = set()

    def replace(header, fields):
        key, fingerprint = identity(header, fields)
        if key in visited:
            raise ValueError(f"중복 레코드 {key}")
        visited.add(key)
        entry = catalog["records"].get(key)
        if entry is None:
            return None
        if fingerprint != entry["structure"]:
            stats["incompatible"] += 1
            return None
        counts = defaultdict(int)
        output = bytearray()
        matched = set()
        for tag, value, original, extended in fields:
            index = counts[tag]
            counts[tag] += 1
            field_key = f"{tag.decode('ascii')}:{index}"
            item = entry["values"].get(field_key)
            if item is None:
                output.extend(original)
                continue
            if not is_text(header[:4], tag, fields) or "\0" in item["text"]:
                raise ValueError(f"허용되지 않은 번역 필드 {key}/{field_key}")
            matched.add(field_key)
            new = item["text"].encode("utf-8") + (b"\0" if item["nul"] else b"")
            if new == value:
                stats["already"] += 1
                output.extend(original)
                continue
            stats["changed"] += 1
            if extended or len(new) > 65535:
                output.extend(b"XXXX\x04\x00" + struct.pack("<I", len(new)))
                output.extend(tag + b"\0\0")
            else:
                output.extend(tag + struct.pack("<H", len(new)))
            output.extend(new)
        if matched != set(entry["values"]):
            raise ValueError(f"번역 필드가 일치하지 않습니다 {key}")
        return bytes(output)

    if data[:4] != b"TES4":
        raise ValueError("TES4 ESM/ESP 파일이 아닙니다")
    output = transform(data, replace)
    stats["missing"] = len(set(catalog["records"]) - visited)
    # Reparse the complete output before allowing any write.
    transform(output, lambda header, fields: None)
    return output, stats
