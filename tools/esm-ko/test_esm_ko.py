import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import esm_ko
from esm_text import digest, extract_changes, translate, translate_by_text
import sst


def sst_file(masters, lines):
    """An xTranslator SSU9 dictionary in the layout sst.py reads."""
    def text(s):
        raw = s.encode("utf-16-le")
        return struct.pack("<I", len(raw)) + raw
    out = b"SSU9\0" + struct.pack("<I", len(masters)) + b"".join(text(m) for m in masters) + bytes(4)
    for form, kind, name, en, ko in lines:
        out += struct.pack("<IBI", 0, 0, form) + kind + name + struct.pack("<HHIH", 0, 1, 0, 0) + text(en) + text(ko)
    return out


def field(tag, value, extended=False):
    if extended or len(value) > 65535:
        return b"XXXX\x04\0" + struct.pack("<I", len(value)) + tag + b"\0\0" + value
    return tag + struct.pack("<H", len(value)) + value


def record(tag, form, payload, compressed=False):
    if compressed:
        payload = struct.pack("<I", len(payload)) + zlib.compress(payload)
    return struct.pack("<4sIIIIHH", tag, len(payload), 0x40000 if compressed else 0, form, 0, 15, 0) + payload


def plugin(name, log="first", compressed=False, extra=b""):
    item = record(b"QUST", 123, field(b"EDID", b"TestQuest\0") + field(b"FULL", name.encode() + b"\0") +
                  field(b"CNAM", log.encode() + b"\0") + field(b"DATA", b"\xff\x10") + extra, compressed)
    group = b"GRUP" + struct.pack("<I", len(item) + 24) + b"QUST" + bytes(12) + item
    return record(b"TES4", 0, b"") + group


class TextTests(unittest.TestCase):
    def test_only_translated_strings_are_kept(self):
        for compressed in (False, True):
            english = plugin("Quest", "first", compressed)
            korean = plugin("퀘스트", "first", compressed)
            table = extract_changes(korean, english)
            values = table["records"]["QUST:0000007B"]["values"]
            self.assertEqual(set(values), {"FULL:0"})
            self.assertEqual(table["stats"], {"fields": 1, "same": 1, "invalid_utf8": 0, "new_record": 0, "structure": 0})
            self.assertEqual(table["english_sha256"], digest(english))
            result, stats = translate(english, table)
            self.assertEqual(result, plugin("퀘스트", "first", compressed) if not compressed else result)
            self.assertEqual(stats["changed"], 1)
            again, stats = translate(result, table)
            self.assertEqual(again, result)
            self.assertEqual(stats["changed"], 0)

    def test_changed_structure_is_left_out(self):
        table = extract_changes(plugin("퀘스트", extra=field(b"INTV", b"\1")), plugin("Quest"))
        self.assertEqual(table["records"], {})
        self.assertEqual(table["stats"]["structure"], 1)

    def test_record_missing_from_english_is_counted(self):
        english = record(b"TES4", 0, b"")
        table = extract_changes(plugin("퀘스트"), english)
        self.assertEqual(table["records"], {})
        self.assertEqual(table["stats"]["new_record"], 1)

    def test_body_part_names_and_a_rebuilt_world_cache(self):
        def world(name, ofst):
            return record(b"TES4", 0, b"") + record(b"WRLD", 60, field(b"FULL", name.encode() + b"\0") + field(b"OFST", ofst))

        def body(name):
            return record(b"TES4", 0, b"") + record(b"BPTD", 7, field(b"BPTN", name.encode() + b"\0") + field(b"BPNN", b"Bip01\0"))

        table = extract_changes(world("황무지", b""), world("Wasteland", b"\1\2\3\4"))
        result, _ = translate(world("Wasteland", b"\1\2\3\4"), table)
        self.assertEqual(result, world("황무지", b"\1\2\3\4"), "the English cache is kept")
        table = extract_changes(body("머리"), body("Head"))
        self.assertEqual(set(table["records"]["BPTD:00000007"]["values"]), {"BPTN:0"})

    def test_ttw_mode_follows_the_original_file_and_checks_the_english(self):
        def weapon(form, name, extra=b"", master_list=()):
            head = b"".join(field(b"MAST", m.encode() + b"\0") + field(b"DATA", bytes(8)) for m in master_list)
            return record(b"TES4", 0, head) + record(b"WEAP", form, field(b"FULL", name.encode() + b"\0") + extra)

        table = extract_changes(weapon(0x000123, "레이저 소총"), weapon(0x000123, "Laser Rifle"))
        table["plugin"] = "Fallout3.esm"
        # TTW's Fallout3.esm: masters in front, so its own records have index 01, and
        # converted fields differ; the English text still matches.
        ttw = weapon(0x01000123, "Laser Rifle", field(b"DNAM", b"\1\2"), ["FalloutNV.esm"])
        result, stats = translate_by_text(ttw, "Fallout3.esm", [table])
        self.assertEqual(result, weapon(0x01000123, "레이저 소총", field(b"DNAM", b"\1\2"), ["FalloutNV.esm"]))
        self.assertEqual(stats, {"changed": 1, "dictionary": 0, "shared": 0, "extra": 0, "already": 0, "english_differs": 0})
        # A FalloutNV.esm record with the same low ID is not Fallout 3's.
        other = weapon(0x00000123, "Laser Rifle", master_list=["FalloutNV.esm"])
        self.assertEqual(translate_by_text(other, "Fallout3.esm", [table])[1]["changed"], 0)
        # TTW changed the English: kept as it is.
        edited = weapon(0x01000123, "Laser Rifle (TTW)", master_list=["FalloutNV.esm"])
        result, stats = translate_by_text(edited, "Fallout3.esm", [table])
        self.assertEqual(result, edited)
        self.assertEqual(stats["english_differs"], 1)
        # ... unless a dictionary has that English for that record and field.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ttw_en_ko.sst"
            path.write_bytes(sst_file(["FalloutNV.esm", "Fallout3.esm"], [
                (0x01000123, b"WEAP", b"FULL", "Laser Rifle (TTW)", "레이저 소총 (TTW)"),
                (0x01000123, b"WEAP", b"FULL", "Untranslated", "Untranslated"),
                (0x05000001, b"WEAP", b"FULL", "Out of the list", "목록 밖")]))
            lines = sst.by_text([path])
        self.assertEqual(lines, {("WEAP", "fallout3.esm", 0x123): {(b"FULL", "Laser Rifle (TTW)"): "레이저 소총 (TTW)"}})
        result, stats = translate_by_text(edited, "Fallout3.esm", [table], lines)
        self.assertEqual(result, weapon(0x01000123, "레이저 소총 (TTW)", master_list=["FalloutNV.esm"]))
        self.assertEqual((stats["dictionary"], stats["english_differs"]), (1, 0))

    def test_ttw_mode_evens_out_quotes_and_shares_one_translation(self):
        def item(form, text, kind=b"MISC"):
            return record(b"TES4", 0, b"") + record(kind, form, field(b"FULL", text + b"\0"))

        table = extract_changes(item(1, "아빠의 노트".encode()) + record(b"MISC", 2, field(b"FULL", "왼쪽 집게".encode() + b"\0")),
                                item(1, b"Dad\x92s Note") + record(b"MISC", 2, field(b"FULL", b"Left Claw\0")))
        table["plugin"] = "Fallout3.esm"
        # TTW writes UTF-8 quotes; the same record still matches.
        ttw = item(1, "Dad’s Note".encode())
        self.assertEqual(translate_by_text(ttw, "Fallout3.esm", [table])[0], item(1, "아빠의 노트".encode()))
        # Another record with the same English and field takes the one translation.
        other = item(0x77, b"Left Claw")
        result, stats = translate_by_text(other, "TTW.esm", [table])
        self.assertEqual(result, item(0x77, "왼쪽 집게".encode()))
        self.assertEqual(stats["shared"], 1)
        # Not across record types, and not when the same English has two translations.
        self.assertEqual(translate_by_text(item(0x77, b"Left Claw", b"WEAP"), "TTW.esm", [table])[1]["shared"], 0)
        twice = dict(table, plugin="Anchorage.esm", records={"MISC:00000002": {"structure": "", "values": {
            "FULL:0": {"text": "왼 집게발", "nul": True, "en": "Left Claw"}}}})
        self.assertEqual(translate_by_text(other, "TTW.esm", [table, twice])[1]["shared"], 0)

    def test_a_supplement_fills_english_left_and_apply_reads_it(self):
        def item(form, text):
            return record(b"TES4", 0, b"") + record(b"DIAL", form, field(b"TDUM", text + b"\0"))

        extra = {("DIAL", b"TDUM", "Me buy things."): "나 물건 사."}
        result, stats = translate_by_text(item(5, b"Me buy things."), "FalloutNV.esm", [], None, extra)
        self.assertEqual(result, item(5, "나 물건 사.".encode()))
        self.assertEqual(stats["extra"], 1)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Data").mkdir()
            (root / "Data/Test.esm").write_bytes(plugin("Quest") + record(b"DIAL", 9, field(b"TDUM", b"Me buy things.\0")))
            (root / "tables").mkdir()
            table = extract_changes(plugin("퀘스트"), plugin("Quest"))
            table["plugin"] = "Test.esm"
            esm_ko.write_json(root / "tables/Test.esm.json", table)
            esm_ko.write_json(root / "extra.json", {"format": 1, "lines": [
                {"record": "DIAL", "field": "TDUM", "en": "Me buy things.", "ko": "나 물건 사."}]})
            esm_ko.apply(root / "Data", root / "tables", lambda _: None, [root / "extra.json"])
            self.assertEqual((root / "Data/Test.esm").read_bytes(),
                             plugin("퀘스트") + record(b"DIAL", 9, field(b"TDUM", "나 물건 사.".encode() + b"\0")))

    def test_a_dictionary_line_is_translated_in_place(self):
        data = sst_file(["FalloutNV.esm"], [(0x123, b"DIAL", b"TDUM", "Pizza.", "Pizza."),
                                            (0x124, b"DIAL", b"TDUM", "I with me.", "I with me.")])
        _, entries = sst.read(data)
        new = sst.with_translations(data, {entries[0]["ko_at"]: "피자."})
        _, after = sst.read(new)
        self.assertEqual([e["ko"] for e in after], ["피자.", "I with me."])
        strip = lambda e: {k: v for k, v in e.items() if k not in ("ko", "ko_at")}
        self.assertEqual([strip(e) for e in after], [strip(e) for e in entries])

    def test_translation_into_a_long_field(self):
        table = extract_changes(plugin("한" * 30000), plugin("a"))
        result, stats = translate(plugin("a"), table)
        self.assertEqual(stats["changed"], 1)
        self.assertIn(b"XXXX", result)

    def test_legacy_korean_ttw_normalization_and_english_matching(self):
        def item(form, text):
            return record(b"MISC", form, field(b"FULL", text + b"\0"))
        head = record(b"TES4", 0, b"")
        en = head + item(1, b"Laser") + item(2, b"Gun") + item(3, b"Water")
        ko = head + item(1, "레이저".encode()) + item(2, "총".encode()) + item(3, "물".encode())
        table = extract_changes(ko, en)
        table["plugin"] = "Fallout3.esm"
        converted = head + item(1, "기존 번역".encode()) + item(2, "총".encode("cp949")) + item(3, b"Water")
        out, stats = translate_by_text(converted, "Fallout3.esm", [table], recover_legacy=True)
        self.assertEqual(out, head + item(1, "기존 번역".encode()) + item(2, "총".encode()) + item(3, "물".encode()))
        self.assertEqual((stats["preserved"], stats["normalized"], stats["changed"]), (1, 1, 1))
        again, stats = translate_by_text(out, "Fallout3.esm", [table], recover_legacy=True)
        self.assertEqual(again, out)
        self.assertEqual(stats["normalized"], 0)
        mojibake = head + item(1, "레이저".encode("cp949").decode("latin-1").encode())
        self.assertEqual(translate_by_text(mojibake, "Fallout3.esm", [table], recover_legacy=True)[0],
                         head + item(1, "레이저".encode()))

    def test_ttw_recovers_only_exact_known_corruption(self):
        en = plugin("Laser")
        ko = plugin("레이저 소총")
        table = extract_changes(ko, en)
        table["plugin"] = "Fallout3.esm"
        for source, wrong in (("cp949", "utf-8"), ("cp949", "cp1252"), ("utf-8", "cp1252")):
            corrupted = "레이저 소총".encode(source).decode(wrong, errors="replace")
            out, stats = translate_by_text(plugin(corrupted), "Fallout3.esm", [table], recover_legacy=True)
            self.assertEqual(out, ko)
            self.assertEqual(stats["normalized"], 1)
        unknown = plugin("TTW \ufffd unknown")
        out, stats = translate_by_text(unknown, "Fallout3.esm", [table], recover_legacy=True)
        self.assertEqual(out, unknown)
        self.assertEqual(stats["unresolved"], 1)

    def test_fo3_utf8_preserves_characters_outside_cp949(self):
        en = plugin("Quest", "first")
        ko = plugin("퀘스트", "특수 ©")
        table = extract_changes(ko, en)
        out, stats = translate(en, table)
        self.assertEqual(out, ko)
        self.assertEqual(stats["changed"], 2)


class PatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        for name in ("korean", "english", "game/Data"):
            (self.root / name).mkdir(parents=True)
        (self.root / "korean/Test.esm").write_bytes(plugin("퀘스트"))
        (self.root / "english/Test.esm").write_bytes(plugin("Quest"))
        self.data = self.root / "game/Data"
        (self.data / "Test.esm").write_bytes(plugin("Quest"))
        os.utime(self.data / "Test.esm", (1_000_000, 1_000_000))
        self.logs = []
        esm_ko.extract(self.root / "korean", self.root / "english", self.root / "tables", self.logs.append)

    def test_apply_keeps_mtime_and_restore_returns_the_original(self):
        esm_ko.apply(self.data, self.root / "tables", self.logs.append)
        target = self.data / "Test.esm"
        self.assertEqual(target.read_bytes(), plugin("퀘스트"))
        self.assertEqual(int(target.stat().st_mtime), 1_000_000)
        with self.assertRaises(ValueError):
            esm_ko.apply(self.data, self.root / "tables", self.logs.append)
        esm_ko.restore(self.data, log=self.logs.append)
        self.assertEqual(target.read_bytes(), plugin("Quest"))
        self.assertFalse((self.data / esm_ko.BACKUP / esm_ko.STATE).exists())

    def test_ttw_uses_separate_snapshot_after_original_patch(self):
        esm_ko.apply(self.data, self.root / "tables", self.logs.append)
        target = self.data / "Test.esm"
        legacy = (self.data / esm_ko.BACKUP / esm_ko.STATE).read_bytes()
        converted = plugin("퀘스트") + record(b"MISC", 321, field(b"FULL", "기존 한글".encode("cp949") + b"\0"))
        target.write_bytes(converted)
        other = self.data / "Other.esp"
        other.write_bytes(b"not a supported master")
        esm_ko.apply_ttw(self.data, [self.root / "tables"], log=self.logs.append)
        self.assertIn("기존 한글".encode(), target.read_bytes())
        self.assertEqual((self.data / esm_ko.BACKUP / esm_ko.STATE).read_bytes(), legacy)
        self.assertEqual(other.read_bytes(), b"not a supported master")
        esm_ko.restore(self.data, log=self.logs.append, backup_name=esm_ko.TTW_BACKUP)
        self.assertEqual(target.read_bytes(), converted)
        self.assertEqual((self.data / esm_ko.BACKUP / esm_ko.STATE).read_bytes(), legacy)

    def test_restore_refuses_a_file_changed_after_patching(self):
        esm_ko.apply(self.data, self.root / "tables", self.logs.append)
        (self.data / "Test.esm").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            esm_ko.restore(self.data, log=self.logs.append)
        esm_ko.restore(self.data, force=True, log=self.logs.append)
        self.assertEqual((self.data / "Test.esm").read_bytes(), plugin("Quest"))

    def test_failed_write_rolls_back(self):
        with patch.object(esm_ko, "write_atomic", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                esm_ko.apply(self.data, self.root / "tables", self.logs.append)
        self.assertEqual((self.data / "Test.esm").read_bytes(), plugin("Quest"))
        self.assertFalse((self.data / esm_ko.BACKUP / esm_ko.STATE).exists())

    def test_cli_reports_errors(self):
        self.assertEqual(esm_ko.main(["restore", "--data", str(self.data)]), 1)


if __name__ == "__main__":
    unittest.main()
