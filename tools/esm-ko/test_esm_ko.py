import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import esm_ko
from esm_text import digest, extract_changes, translate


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

    def test_translation_into_a_long_field(self):
        table = extract_changes(plugin("한" * 30000), plugin("a"))
        result, stats = translate(plugin("a"), table)
        self.assertEqual(stats["changed"], 1)
        self.assertIn(b"XXXX", result)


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
        self.assertFalse((self.root / "game" / esm_ko.BACKUP / esm_ko.STATE).exists())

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
        self.assertFalse((self.root / "game" / esm_ko.BACKUP / esm_ko.STATE).exists())

    def test_cli_reports_errors(self):
        self.assertEqual(esm_ko.main(["restore", "--data", str(self.data)]), 1)


if __name__ == "__main__":
    unittest.main()
