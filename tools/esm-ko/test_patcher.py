from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import esm_ko
import patcher


class EngineVersionTests(unittest.TestCase):
    def test_a_transient_windows_file_lock_is_retried(self):
        blocked = PermissionError("sharing violation")
        blocked.winerror = 32
        with patch.object(esm_ko.os, "replace", side_effect=[blocked, None]) as replace, patch.object(esm_ko.time, "sleep"):
            esm_ko.replace_file(Path("source"), Path("destination"))
        self.assertEqual(replace.call_count, 2)
        self.assertEqual(replace.call_args_list[0], replace.call_args_list[1])

    def test_official_090_is_accepted(self):
        with patch.object(patcher.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="nvforever 0.9.0\n")):
            patcher.check_engine_version(Path("nvforever.exe"))

    def test_other_versions_are_rejected(self):
        for version in ("0.8.1", "0.10.0"):
            with patch.object(patcher.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=f"nvforever {version}\n")):
                with self.assertRaises(ValueError):
                    patcher.check_engine_version(Path("nvforever.exe"))


class NVForeverTests(unittest.TestCase):
    def setUp(self):
        version_check = patch.object(patcher, "check_engine_version")
        version_check.start()
        self.addCleanup(version_check.stop)
        self.root = Path(tempfile.mkdtemp())
        self.package = self.root / "package"
        for name, data in [("nvforever.exe", b"korean engine"), ("nvforever-launcher.exe", b"korean launcher"),
                           ("lang/ko.toml", "name = \"한국어\"\n".encode())]:
            (self.package / "nvforever" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.package / "nvforever" / name).write_bytes(data)
        self.install = self.root / "NVForever"
        (self.install / "lang").mkdir(parents=True)
        (self.install / "nvforever.exe").write_bytes(b"official engine")
        (self.install / "nvforever-launcher.exe").write_bytes(b"official launcher")
        self.home = self.root / "home"
        self.home.mkdir()
        (self.home / "NVForever.ini").write_text("[Game]\nPath=C:\\FNV\n\n[Settings]\nLanguage=en\n", encoding="utf-8")
        self.logs = []

    def test_install_sets_the_build_the_language_file_and_the_ini_and_restore_undoes_it(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"korean engine")
        self.assertTrue((self.install / "lang/ko.toml").exists())
        ini = (self.home / "NVForever.ini").read_text(encoding="utf-8")
        self.assertIn("CodePage = 65001", ini)
        self.assertIn("language = ko", ini)
        self.assertNotIn("Language = en", ini)
        self.assertIn("Path = C:\\FNV", ini)
        with self.assertRaises(ValueError):
            patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")
        self.assertFalse((self.install / "lang/ko.toml").exists())
        self.assertEqual((self.home / "NVForever.ini").read_text(encoding="utf-8"), "[Game]\nPath=C:\\FNV\n\n[Settings]\nLanguage=en\n")

    def test_a_home_without_settings_gets_a_new_ini_that_restore_removes(self):
        (self.home / "NVForever.ini").unlink()
        patcher.install_nvforever(self.install, self.home / "new", self.package, self.logs.append)
        self.assertIn("language = ko", (self.home / "new/NVForever.ini").read_text(encoding="utf-8"))
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertFalse((self.home / "new/NVForever.ini").exists())

    def test_a_failed_copy_puts_everything_back(self):
        real = esm_ko.write_atomic
        calls = []

        def fail_third(path, data):
            calls.append(path)
            if len([c for c in calls if c.name != esm_ko.STATE]) == 3:
                raise OSError("locked")
            real(path, data)
        with patch.object(esm_ko, "write_atomic", side_effect=fail_third):
            with self.assertRaises(OSError):
                patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")
        self.assertEqual((self.install / "nvforever-launcher.exe").read_bytes(), b"official launcher")
        self.assertFalse((self.install / "lang/ko.toml").exists())

    def test_folders_are_checked(self):
        with self.assertRaises(ValueError):
            patcher.install_nvforever(self.root, self.home, self.package, self.logs.append)
        with self.assertRaises(ValueError):
            patcher.nv_data(self.root)
        with self.assertRaises(ValueError):
            patcher.ttw_folder(self.root)


if __name__ == "__main__":
    unittest.main()
