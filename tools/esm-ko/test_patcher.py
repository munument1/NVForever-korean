from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os

import esm_ko
import patcher
import nvsd_install
from nvsd_gmst import json_bytes

GMST = json_bytes({"GMST": [{"FORMID": "000990", "EDID": "sExample", "DATA": "한글"}]})


def put_gmst(package):
    path = package / nvsd_install.PACKAGE_PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(GMST)


class PatcherTests(unittest.TestCase):
    def test_a_transient_windows_file_lock_is_retried(self):
        blocked = PermissionError("sharing violation")
        blocked.winerror = 32
        with patch.object(esm_ko.os, "replace", side_effect=[blocked, None]) as replace, patch.object(esm_ko.time, "sleep"):
            esm_ko.replace_file(Path("source"), Path("destination"))
        self.assertEqual(replace.call_count, 2)
        self.assertEqual(replace.call_args_list[0], replace.call_args_list[1])

    def test_folders_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                patcher.nv_data(Path(tmp))
            with self.assertRaises(ValueError):
                patcher.ttw_folder(Path(tmp))

    def test_check_reports_only_translation_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            for name in ("tables/FalloutNV", "tables/Fallout3", "sst", "extra"):
                (package / name).mkdir(parents=True)
            (package / "tables/FalloutNV/FalloutNV.json").write_text("{}")
            (package / "tables/Fallout3/Fallout3.json").write_text("{}")
            (package / "sst/ttw.sst").write_bytes(b"test")
            (package / "extra/ttw_extra_ko.json").write_text('{"lines": []}')
            put_gmst(package)
            self.assertEqual(patcher.check(package), {"tables": {"FalloutNV": 1, "Fallout3": 1},
                                                     "dictionaries": ["ttw.sst"], "extra_lines": 0, "gmst": 1})

    def test_apply_routes_only_to_esm_patching(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "Data"
            data.mkdir()
            (data / "FalloutNV.esm").write_bytes(b"test")
            package = root / "package"
            (package / "sst").mkdir(parents=True)
            dictionary = package / "sst/ttw.sst"
            dictionary.touch()
            put_gmst(package)
            log = lambda _: None
            with patch.object(esm_ko, "apply") as apply, patch.object(esm_ko, "apply_ttw") as apply_ttw:
                patcher.install_nv(root, package, log)
                (data / "TaleOfTwoWastelands.esm").write_bytes(b"test")
                patcher.install_ttw(data, package, log)
            extra = [package / "extra/ttw_extra_ko.json"]
            apply.assert_called_once_with(data.resolve(), package / "tables/FalloutNV", log, extra, gmst_payload=GMST)
            apply_ttw.assert_called_once_with(data.resolve(), [package / "tables/Fallout3", package / "tables/FalloutNV"],
                                              [dictionary], extra, log)

    def test_fo3_mode_does_not_use_ttw_supplements_and_rejects_ttw(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "Data"
            data.mkdir()
            (data / "Fallout3.esm").touch()
            package = root / "package"
            log = lambda _: None
            with patch.object(esm_ko, "apply") as apply:
                patcher.install_fo3(root, package, log)
                apply.assert_called_once_with(data.resolve(), package / "tables/Fallout3", log)
            (data / "FalloutNV.esm").touch()
            (data / "TaleOfTwoWastelands.esm").touch()
            with self.assertRaises(ValueError):
                patcher.install_fo3(root, package, log)
            with self.assertRaises(ValueError):
                patcher.install_nv(root, package, log)


@unittest.skipIf(os.name == "nt", "native Linux permissions and paths")
class LinuxTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
    def test_atomic_write_preserves_non_executable_data_permissions(self):
        p = self.root / "test.ini"
        p.write_bytes(b"original")
        p.chmod(0o640)
        esm_ko.write_atomic(p, b"new")
        self.assertEqual(p.stat().st_mode & 0o777, 0o640)

    def test_steam_library_on_another_disk_is_found(self):
        library = self.root / "other drive"
        data = library / "steamapps/common/Fallout New Vegas/Data"
        data.mkdir(parents=True)
        (data / "FalloutNV.esm").write_bytes(b"synthetic")
        steam = self.root / ".local/share/Steam/steamapps"
        steam.mkdir(parents=True)
        (steam / "libraryfolders.vdf").write_text('"libraryfolders" { "0" { "path" "' + str(library) + '" } }', encoding="utf-8")
        with patch.object(Path, "home", return_value=self.root):
            self.assertEqual(patcher.new_vegas_folder(), str(data.parent))



    def test_lowercase_linux_data_and_masters_are_accepted(self):
        data = self.root / "data"
        data.mkdir()
        (data / "falloutnv.esm").write_bytes(b"synthetic")
        (data / "taleoftwowastelands.esm").write_bytes(b"synthetic")
        self.assertEqual(patcher.nv_data(self.root), data)
        self.assertEqual(patcher.ttw_folder(data), data)
        self.assertTrue(patcher.same_data_folder(self.root, data))
        self.assertEqual(esm_ko.plugin_path(data, "FalloutNV.esm").name, "falloutnv.esm")
        (data / "FalloutNV.esm").write_bytes(b"another")
        with self.assertRaises(ValueError):
            esm_ko.plugin_path(data, "FalloutNV.esm")


    def test_tilde_game_path_is_expanded(self):
        data = self.root / "Data"
        data.mkdir()
        (data / "FalloutNV.esm").write_bytes(b"synthetic")
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            self.assertEqual(patcher.nv_data("~"), data.resolve())


if __name__ == "__main__":
    unittest.main()
