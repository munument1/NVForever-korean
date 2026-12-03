from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import os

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
        # Keep the Windows release's existing regression cases on both test hosts.
        programs = ["nvforever.exe", "nvforever-launcher.exe"]
        for name, value in [("PROGRAMS", programs), ("NVF_FILES", programs + ["lang/ko.toml"])]:
            setting = patch.object(patcher, name, value)
            setting.start()
            self.addCleanup(setting.stop)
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

    def test_update_preserves_runtime_settings_and_original_program_backups(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        ini = self.home / "NVForever.ini"
        ini.write_text(ini.read_text(encoding="utf-8") + "\n[Controls]\nForward=W\n\n[Display]\nResolution=2560x1440\n", encoding="utf-8")
        (self.package / "nvforever/nvforever.exe").write_bytes(b"new Korean engine")
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"new Korean engine")
        text = ini.read_text(encoding="utf-8")
        self.assertIn("Forward = W", text)
        self.assertIn("Resolution = 2560x1440", text)
        self.assertIn("language = ko", text)
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")
        text = ini.read_text(encoding="utf-8")
        self.assertIn("Forward = W", text)
        self.assertIn("Resolution = 2560x1440", text)
        self.assertIn("Language = en", text)
        self.assertNotIn("CodePage", text)

    def test_restore_keeps_new_settings_and_a_player_selected_language(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        ini = self.home / "NVForever.ini"
        ini.write_text(ini.read_text(encoding="utf-8").replace("language = ko", "language = ja") + "\n[Controls]\nForward=Up\n", encoding="utf-8")
        patcher.restore_nvforever(self.install, self.logs.append)
        text = ini.read_text(encoding="utf-8")
        self.assertIn("language = ja", text)
        self.assertIn("Forward = Up", text)

    def test_restore_keeps_settings_added_to_an_ini_created_by_the_installer(self):
        ini = self.home / "NVForever.ini"
        ini.unlink()
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        ini.write_text(ini.read_text(encoding="utf-8") + "\n[Controls]\nForward=W\n", encoding="utf-8")
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertIn("Forward = W", ini.read_text(encoding="utf-8"))
        self.assertNotIn("CodePage", ini.read_text(encoding="utf-8"))

    def test_restore_preserves_an_unreadable_ini_without_blocking_program_restore(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        ini = self.home / "NVForever.ini"
        ini.write_bytes(b"a malformed file\xff")
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual(ini.read_bytes(), b"a malformed file\xff")
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")

    def test_an_incomplete_package_does_not_remove_the_installed_patch(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        (self.package / "nvforever/lang/ko.toml").unlink()
        with self.assertRaises(FileNotFoundError):
            patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"korean engine")

    def test_a_failed_update_recovers_original_programs_and_keeps_user_settings_for_retry(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        ini = self.home / "NVForever.ini"
        ini.write_text(ini.read_text(encoding="utf-8") + "\n[Controls]\nForward=Up\n", encoding="utf-8")
        (self.package / "nvforever/nvforever-launcher.exe").write_bytes(b"new launcher")
        real = esm_ko.write_atomic

        def fail_new_launcher(path, data):
            if data == b"new launcher":
                raise OSError("locked launcher")
            real(path, data)

        with patch.object(esm_ko, "write_atomic", side_effect=fail_new_launcher):
            with self.assertRaises(OSError):
                patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")
        self.assertEqual((self.install / "nvforever-launcher.exe").read_bytes(), b"official launcher")
        self.assertIn("Forward = Up", ini.read_text(encoding="utf-8"))
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever-launcher.exe").read_bytes(), b"new launcher")

    def test_modified_programs_and_corrupt_backups_are_checked_before_any_restore(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        engine = self.install / "nvforever.exe"
        engine.write_bytes(b"another program")
        with self.assertRaises(ValueError):
            patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual((self.install / "nvforever-launcher.exe").read_bytes(), b"korean launcher")
        engine.write_bytes(b"korean engine")
        state = esm_ko.read_json(self.install / patcher.NVF_BACKUP / esm_ko.STATE)
        saved = next(e["saved"] for e in state["entries"] if Path(e["path"]) == engine)
        (self.install / patcher.NVF_BACKUP / saved).write_bytes(b"damaged backup")
        with self.assertRaises(ValueError):
            patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual(engine.read_bytes(), b"korean engine")

    def test_a_partly_completed_restore_can_be_retried(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        real = esm_ko.write_atomic
        calls = []

        def interrupt(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise OSError("interrupted restore")
            real(path, data)

        with patch.object(esm_ko, "write_atomic", side_effect=interrupt):
            with self.assertRaises(OSError):
                patcher.restore_nvforever(self.install, self.logs.append)
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")
        self.assertEqual((self.install / "nvforever-launcher.exe").read_bytes(), b"official launcher")

    def test_a_compatible_official_update_is_backed_up_instead_of_blocked(self):
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        engine = self.install / "nvforever.exe"
        engine.write_bytes(b"updated compatible official engine")
        old_state = (self.install / patcher.NVF_BACKUP / esm_ko.STATE).read_bytes()
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        archived = list(self.install.glob(patcher.NVF_BACKUP + "-previous-*"))
        self.assertEqual(len(archived), 1)
        self.assertEqual((archived[0] / esm_ko.STATE).read_bytes(), old_state)
        self.assertEqual(engine.read_bytes(), b"korean engine")
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual(engine.read_bytes(), b"updated compatible official engine")

    def test_a_copied_installation_never_restores_files_in_the_old_folder(self):
        import shutil
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        copied = self.root / "copied NVForever"
        shutil.copytree(self.install, copied)
        old_state = (self.install / patcher.NVF_BACKUP / esm_ko.STATE).read_bytes()
        with self.assertRaises(ValueError):
            patcher.restore_nvforever(copied, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"korean engine")
        patcher.install_nvforever(copied, self.home, self.package, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"korean engine")
        self.assertEqual((self.install / patcher.NVF_BACKUP / esm_ko.STATE).read_bytes(), old_state)
        self.assertEqual(len(list(copied.glob(patcher.NVF_BACKUP + "-previous-*"))), 1)

    def test_an_unreadable_old_journal_is_archived_before_a_fresh_backup(self):
        backup = self.install / patcher.NVF_BACKUP
        backup.mkdir()
        (backup / esm_ko.STATE).write_text("not json", encoding="utf-8")
        patcher.install_nvforever(self.install, self.home, self.package, self.logs.append)
        archived = list(self.install.glob(patcher.NVF_BACKUP + "-previous-*"))
        self.assertEqual((archived[0] / esm_ko.STATE).read_text(encoding="utf-8"), "not json")
        patcher.restore_nvforever(self.install, self.logs.append)
        self.assertEqual((self.install / "nvforever.exe").read_bytes(), b"official engine")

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


@unittest.skipIf(os.name == "nt", "native Linux permissions and paths")
class LinuxTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.install = self.root / "NVForever"
        self.install.mkdir()
        self.package = self.root / "package"
        self.home = self.root / "home"
        for name, data in [("nvforever", b"original engine"), ("nvforever-launcher", b"original launcher")]:
            (self.install / name).write_bytes(data)
            (self.install / name).chmod(0o750)
        for name in patcher.NVF_FILES:
            p = self.package / "nvforever" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"new data")
        mocked = patch.object(patcher, "check_engine_version")
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_native_install_update_restore_preserves_executable_permissions(self):
        patcher.install_nvforever(self.install, self.home, self.package, lambda _: None)
        for name in patcher.PROGRAMS:
            self.assertEqual((self.install / name).stat().st_mode & 0o777, 0o750)
        self.assertTrue((self.install / "fonts/cjk-fallback.otf").exists())
        (self.package / "nvforever/nvforever").write_bytes(b"newer engine")
        patcher.install_nvforever(self.install, self.home, self.package, lambda _: None)
        patcher.restore_nvforever(self.install, lambda _: None)
        self.assertEqual((self.install / "nvforever").read_bytes(), b"original engine")
        self.assertEqual((self.install / "nvforever").stat().st_mode & 0o777, 0o750)
        self.assertFalse((self.install / "fonts/cjk-fallback.otf").exists())

    def test_a_missing_launcher_is_installed_with_owner_execute_permission(self):
        (self.install / "nvforever-launcher").unlink()
        patcher.install_nvforever(self.install, self.home, self.package, lambda _: None)
        self.assertTrue(os.access(self.install / "nvforever-launcher", os.X_OK))
        patcher.restore_nvforever(self.install, lambda _: None)
        self.assertFalse((self.install / "nvforever-launcher").exists())

    def test_atomic_write_preserves_non_executable_data_permissions(self):
        p = self.root / "test.ini"
        p.write_bytes(b"original")
        p.chmod(0o640)
        esm_ko.write_atomic(p, b"new")
        self.assertEqual(p.stat().st_mode & 0o777, 0o640)

    def test_linux_home_follows_engine_environment_priority(self):
        with patch.dict(os.environ, {"NVFOREVER_HOME": "", "XDG_DATA_HOME": str(self.root)}, clear=False):
            self.assertEqual(patcher.nvforever_home(), self.root / "nvforever")
        with patch.dict(os.environ, {"NVFOREVER_HOME": str(self.home), "XDG_DATA_HOME": str(self.root)}, clear=False):
            self.assertEqual(patcher.nvforever_home(), self.home)
        with patch.dict(os.environ, {"NVFOREVER_HOME": "", "XDG_DATA_HOME": "relative"}, clear=False), patch.object(Path, "home", return_value=self.root):
            self.assertEqual(patcher.nvforever_home(), self.root / ".local/share/nvforever")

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
        self.assertEqual(esm_ko.plugin_path(data, "FalloutNV.esm").name, "falloutnv.esm")
        (data / "FalloutNV.esm").write_bytes(b"another")
        with self.assertRaises(ValueError):
            esm_ko.plugin_path(data, "FalloutNV.esm")


    def test_tilde_paths_are_expanded_before_install_and_restore(self):
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            patcher.install_nvforever("~/NVForever", "~/home", self.package, lambda _: None)
            patcher.restore_nvforever("~/NVForever", lambda _: None)
        self.assertEqual((self.install / "nvforever").read_bytes(), b"original engine")


if __name__ == "__main__":
    unittest.main()
