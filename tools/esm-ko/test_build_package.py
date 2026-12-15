from pathlib import Path
import json
import tempfile
import unittest

import build_package
import verify_release_gmst
from nvsd_gmst import json_bytes, sha


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tables = self.root / "tables"
        for game in ("FalloutNV", "Fallout3"):
            folder = self.tables / game
            folder.mkdir(parents=True)
            (folder / "Example.json").write_text(json.dumps({"plugin": "Example.esm"}))
        self.extra = self.root / "extra.json"
        self.extra.write_text('{"lines": []}')
        self.dictionary = self.root / "test.sst"
        self.dictionary.write_bytes(b"synthetic dictionary")

    def test_only_translation_data_is_packaged(self):
        out = self.root / "package"
        (out / "nvforever").mkdir(parents=True)
        (out / "nvforever/nvforever.exe").write_bytes(b"stale engine")
        build_package.build(self.tables, [self.dictionary], self.extra, out)
        self.assertEqual({p.name for p in out.iterdir()}, {"tables", "sst", "extra"})
        self.assertEqual((out / "sst/test.sst").read_bytes(), self.dictionary.read_bytes())
        self.assertEqual((out / "extra/ttw_extra_ko.json").read_bytes(), self.extra.read_bytes())
        for game in ("FalloutNV", "Fallout3"):
            self.assertEqual((out / "tables" / game / "Example.json").read_bytes(),
                             (self.tables / game / "Example.json").read_bytes())

    def test_gmst_packaged_byte_for_byte(self):
        raw = json_bytes({"GMST": [{"FORMID": "000990", "EDID": "sExample", "DATA": "한글"}]})
        gmst = self.root / "FalloutNV.esm.GMST.json"
        gmst.write_bytes(raw)
        out = self.root / "package"
        build_package.build(self.tables, [self.dictionary], self.extra, out, gmst=gmst)
        self.assertEqual((out / "nvsd" / gmst.name).read_bytes(), raw)
        m = {"sha256": sha(raw), "count": 1, "excluded": [{"EDID": "sAccept", "FORMID": "000801"}]}
        self.assertEqual(verify_release_gmst.verify(raw, m), 1)
        with self.assertRaises(ValueError):
            verify_release_gmst.verify(raw + b" ", m)
        with self.assertRaises(ValueError):
            verify_release_gmst.verify(raw, dict(m, count=2))
        with self.assertRaises(ValueError):
            verify_release_gmst.verify(raw, dict(m, excluded=[{"EDID": "sExample", "FORMID": "000990"}]))

    def test_missing_inputs_and_source_output_overlap_do_not_delete_data(self):
        out = self.root / "package"
        out.mkdir()
        sentinel = out / "keep.txt"
        sentinel.write_text("keep")
        with self.assertRaises(SystemExit):
            build_package.build(self.tables, [], self.extra, out)
        self.assertEqual(sentinel.read_text(), "keep")
        with self.assertRaises(SystemExit):
            build_package.build(self.tables, [self.dictionary], self.extra, self.tables)
        self.assertTrue((self.tables / "FalloutNV/Example.json").exists())


if __name__ == "__main__":
    unittest.main()
