from pathlib import Path
import json
import os
import tempfile
import unittest

import build_package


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

    def test_windows_payload_keeps_exe_names(self):
        engine, launcher = self.root / "engine.exe", self.root / "launcher.exe"
        engine.write_bytes(b"engine")
        launcher.write_bytes(b"launcher")
        out = self.root / "package-windows"
        build_package.build(self.tables, [self.dictionary], self.extra, engine, launcher, out=out)
        self.assertEqual((out / "nvforever/nvforever.exe").read_bytes(), b"engine")
        self.assertTrue((out / "nvforever/lang/ko.toml").is_file())
        self.assertFalse((out / "nvforever/nvforever").exists())

    @unittest.skipIf(os.name == "nt", "Linux executable modes")
    def test_linux_payload_has_native_programs_fonts_licenses_and_execute_bits(self):
        engine, launcher = self.root / "engine", self.root / "launcher"
        engine.write_bytes(b"engine")
        launcher.write_bytes(b"launcher")
        fonts = [self.root / name for name in ("primary.otf", "primary.txt", "fallback.otf", "fallback.txt")]
        for i,p in enumerate(fonts):p.write_bytes(str(i).encode())
        out = self.root / "package-linux"
        build_package.build(self.tables, [self.dictionary], self.extra, engine, launcher, out, *fonts)
        self.assertEqual((out / "nvforever/nvforever").read_bytes(), b"engine")
        self.assertTrue(os.access(out / "nvforever/nvforever-launcher", os.X_OK))
        for i,name in enumerate(("cjk-fallback.otf", "OFL.txt", "cjk-universal.otf", "Noto-OFL.txt")):
            self.assertEqual((out / "nvforever/fonts" / name).read_bytes(), str(i).encode())
        self.assertFalse((out / "nvforever/nvforever.exe").exists())

    def test_missing_inputs_and_source_output_overlap_do_not_delete_data(self):
        engine, launcher = self.root / "engine", self.root / "launcher"
        engine.write_bytes(b"engine")
        launcher.write_bytes(b"launcher")
        out = self.root / "package-linux"
        out.mkdir()
        sentinel = out / "keep.txt"
        sentinel.write_text("keep")
        with self.assertRaises(SystemExit):
            build_package.build(self.tables, [], self.extra, engine, launcher, out)
        self.assertEqual(sentinel.read_text(), "keep")
        windows = self.root / "engine.exe"
        windows.write_bytes(b"engine")
        with self.assertRaises(SystemExit):
            build_package.build(self.tables, [], self.extra, windows, windows, self.tables)
        self.assertTrue((self.tables / "FalloutNV/Example.json").exists())


if __name__ == "__main__":
    unittest.main()
