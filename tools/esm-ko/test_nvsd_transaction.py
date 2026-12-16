import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nvsd_gmst as n
import nvsd_install as install
import esm_ko
import struct


def record(tag, form, payload=b""):
    return struct.pack("<4sIIIII", tag, len(payload), 0, form, 0, 0) + payload


class GMSTTransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.master = self.data / "FalloutNV.esm"
        self.original = record(b"TES4", 0)
        self.master.write_bytes(self.original)
        self.raw = n.json_bytes({"GMST": [{"FORMID": "000990", "EDID": "sExample", "DATA": "한글"}]})
        self.log = lambda _: None
        self.target = self.data / "Strings" / n.FILENAME

    def apply(self):
        esm_ko._patch(self.data, [("FalloutNV.esm", lambda raw: raw + record(b"MISC", 1))],
                      self.log, gmst_payload=self.raw)

    def test_joint_apply_and_restore(self):
        self.apply()
        self.assertEqual(self.target.read_bytes(), install.remap(self.data, self.raw, self.log))
        self.assertNotEqual(self.master.read_bytes(), self.original)
        esm_ko.restore(self.data, log=self.log)
        self.assertEqual(self.master.read_bytes(), self.original)
        self.assertFalse(self.target.exists())

    def test_existing_identical_left_alone(self):
        install.write_new(self.target, install.remap(self.data, self.raw, self.log))
        self.apply()
        esm_ko.restore(self.data, log=self.log)
        self.assertEqual(self.target.read_bytes(), install.remap(self.data, self.raw, self.log))

    def test_existing_different_blocks_before_patch(self):
        install.write_new(self.target, b"other")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual(self.master.read_bytes(), self.original)
        self.assertEqual(self.target.read_bytes(), b"other")

    def test_remap_matches_edid_and_reserves_other_ids(self):
        def gmst(form, name):
            payload = struct.pack("<4sH", b"EDID", len(name) + 1) + name + b"\0"
            return record(b"GMST", form, payload)

        self.master.write_bytes(self.original + gmst(0x990, b"fWrong") + gmst(0x803, b"sExisting"))
        (self.data / "Other.esp").write_bytes(self.original + record(b"MISC", 0xfeffff))
        payload = {"GMST": [
            {"FORMID": "000990", "EDID": "sExample", "DATA": chr(0xac00)},
            {"FORMID": "000999", "EDID": "sexisting", "DATA": chr(0xac00)},
        ]}
        out = n.identities(install.remap(self.data, n.json_bytes(payload), self.log))
        self.assertEqual(out, {"sexample": ("sExample", 0xfefffe), "sexisting": ("sExisting", 0x803)})

    def test_changed_json_blocks_restore(self):
        self.apply()
        self.target.write_bytes(b"other")
        with self.assertRaises(ValueError):
            esm_ko.restore(self.data, log=self.log)
        self.assertNotEqual(self.master.read_bytes(), self.original)
        self.assertEqual(self.target.read_bytes(), b"other")

    def test_json_failure_rolls_back_master(self):
        with patch.object(install, "write_new", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.apply()
        self.assertEqual(self.master.read_bytes(), self.original)
        self.assertFalse(self.target.exists())

    def test_json_only_patch_is_restorable(self):
        esm_ko._patch(self.data, [], self.log, gmst_payload=self.raw)
        self.assertEqual(self.target.read_bytes(), install.remap(self.data, self.raw, self.log))
        esm_ko.restore(self.data, log=self.log)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.master.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
