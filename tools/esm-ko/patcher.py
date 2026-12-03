"""NVForever Korean patcher: three independent options, each with its own restore.

  1. New Vegas ESM      the game's Data masters (translation tables + supplement)
  2. TTW                the TTW installer's output (tables + TTW dictionaries + supplement)
  3. NVForever          the Korean build, lang/ko.toml and NVForever.ini's text settings

The data sits in `package/` beside this file, or inside the bundled executable.
"""
import configparser
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import queue
import uuid

import esm_ko
from esm_text import digest

NVF_BACKUP = "nvf-korean-backup"
NVF_FILES = ["nvforever.exe", "nvforever-launcher.exe", "lang/ko.toml"]
INI_SETTINGS = [("Text", "CodePage", "65001"), ("Settings", "language", "ko")]


def check_engine_version(executable):
    # Schemas and the other official programs must match the replacement engine.
    try:
        result = subprocess.run([str(executable), "--version"], capture_output=True, text=True,
                                timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError("NVForever 버전을 확인하지 못했습니다. 공식 0.9.0을 먼저 설치하세요") from error
    if result.returncode != 0 or result.stdout.strip() != "nvforever 0.9.0":
        raise ValueError("이 패쳐는 NVForever 0.9.0용입니다. 공식 0.9.0 배포본을 먼저 설치하세요")


def package_dir():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "package"
    return Path(__file__).resolve().parent / "package"


def documents_dir():
    """The Documents known folder (a redirected Documents is followed), as NVForever finds it."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        guid = (ctypes.c_byte * 16)(*bytes.fromhex("D0 9A D3 FD 8F 23 AF 46 AD B4 6C 85 48 03 69 C7".replace(" ", "")))
        path = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) == 0:
            try:
                return Path(path.value)
            finally:
                ctypes.windll.ole32.CoTaskMemFree(path)
    return Path.home() / "Documents"


def new_vegas_folder():
    """The folder the game's installer recorded, else the usual Steam place."""
    if os.name == "nt":
        import winreg
        for key in (r"SOFTWARE\WOW6432Node\Bethesda Softworks\FalloutNV", r"SOFTWARE\Bethesda Softworks\FalloutNV"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                    return winreg.QueryValueEx(k, "Installed Path")[0].rstrip("\\")
            except OSError:
                pass
    return r"C:\Program Files (x86)\Steam\steamapps\common\Fallout New Vegas"


def nvforever_home():
    home = os.environ.get("NVFOREVER_HOME", "").strip()
    return Path(home) if home else documents_dir() / "My Games" / "NVForever"


def ini_with_korean(text):
    config = configparser.ConfigParser(interpolation=None, strict=False)
    config.optionxform = str
    config.read_string(text)
    for section, key, value in INI_SETTINGS:
        if not config.has_section(section):
            config.add_section(section)
        for old in [k for k in config[section] if k.lower() == key.lower()]:
            config.remove_option(section, old)
        config.set(section, key, value)
    out = io.StringIO()
    config.write(out)
    return out.getvalue().encode("utf-8")


def restored_ini(current, original, log):
    """Undo only our two settings when the game or player has since edited the INI."""
    config = configparser.ConfigParser(interpolation=None, strict=False)
    source = configparser.ConfigParser(interpolation=None, strict=False)
    config.optionxform = source.optionxform = str
    try:
        config.read_string((current or b"").decode("utf-8-sig"))
        source.read_string((original or b"").decode("utf-8-sig"))
    except (UnicodeError, configparser.Error):
        log("설정 파일을 해석할 수 없어 그대로 보존합니다. 실행 파일 복원은 계속합니다.")
        return current
    changed = False
    for section, key, installed in INI_SETTINGS:
        at = next((s for s in config.sections() if s.lower() == section.lower()), None)
        old_section = next((s for s in source.sections() if s.lower() == section.lower()), None)
        old_key = next((k for k in source[old_section] if k.lower() == key.lower()), None) if old_section else None
        for found in [k for k in config[at] if k.lower() == key.lower()] if at else []:
            if config[at][found] != installed:
                continue  # The player chose a different value: keep that too.
            config.remove_option(at, found)
            if old_key:
                config.set(at, old_key, source[old_section][old_key])
            changed = True
        if at and not config[at] and not old_section:
            config.remove_section(at)
    if not changed:
        return current
    if not config.sections() and not config.defaults():
        return None
    out = io.StringIO()
    config.write(out)
    return out.getvalue().encode("utf-8")


# ---- option 3: NVForever ---------------------------------------------------------------

def install_nvforever(install, home, package, log=print):
    """Copy the Korean build and ko.toml into `install`, set NVForever.ini in `home`.
    Every file it replaces is copied to install/nvf-korean-backup first."""
    install, home = Path(install), Path(home)
    if not (install / "nvforever.exe").is_file():
        raise ValueError("nvforever.exe가 있는 NVForever 폴더를 선택하세요")
    check_engine_version(install / "nvforever.exe")
    payload = [(install / name, (package / "nvforever" / name).read_bytes()) for name in NVF_FILES]
    backup = install / NVF_BACKUP
    ini = home / "NVForever.ini"
    if (backup / esm_ko.STATE).exists():
        log("기존 한국어 패치를 업데이트합니다. 사용자 설정은 보존합니다.")
        try:
            previous = esm_ko.read_json(backup / esm_ko.STATE)["entries"]
            allowed = {p.resolve() for p, _ in payload} | {ini.resolve()}
            if any(Path(e["path"]).resolve() not in allowed for e in previous):
                raise ValueError("another installation's backup")
            restore_nvforever(install, lambda _: None, validate_only=True)
        except (OSError, ValueError, KeyError, TypeError):
            # An official update or copied folder may leave an older patch's journal.
            # Keep it intact, then back up the selected 0.9.0 installation as it is now.
            archived = install / f"{NVF_BACKUP}-previous-{uuid.uuid4().hex[:12]}"
            if backup.resolve().parent != install.resolve() or archived.resolve().parent != install.resolve():
                raise ValueError("백업 경로가 설치 폴더 밖에 있습니다")
            backup.rename(archived)
            log(f"이전 백업은 {archived}에 보존합니다. 현재 파일을 새로 백업하여 업데이트합니다.")
        else:
            restore_nvforever(install, log)
    targets = payload
    targets.append((ini, ini_with_korean(ini.read_text(encoding="utf-8-sig") if ini.exists() else "")))
    entries = []
    try:
        for n, (target, data) in enumerate(targets):
            old = target.read_bytes() if target.exists() else None
            if old == data:
                continue
            if old is not None:
                backup.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup / str(n))
            entries.append({"path": str(target), "saved": str(n) if old is not None else None,
                            "original": digest(old) if old is not None else None, "patched": digest(data)})
            esm_ko.write_json(backup / esm_ko.STATE, {"format": 1, "entries": entries})
            esm_ko.write_atomic(target, data)
            log(f"설치  {target}")
    except BaseException:
        if entries:
            log("오류가 나서 되돌립니다")
            restore_nvforever(install, log, entries)
        raise
    log("NVForever 한국어 설치 완료. 런처를 열면 한국어로 나옵니다.")


def restore_nvforever(install, log=print, entries=None, validate_only=False):
    backup = Path(install) / NVF_BACKUP
    state = backup / esm_ko.STATE
    if entries is None:
        if not state.exists():
            raise ValueError(f"NVForever 설치 기록이 없습니다 ({state})")
        entries = esm_ko.read_json(state)["entries"]
    plans = []
    allowed_programs = {(Path(install) / name).resolve() for name in NVF_FILES}
    for entry in entries:
        target = Path(entry["path"])
        is_ini = target.name.lower() == "nvforever.ini"
        if not is_ini and target.resolve() not in allowed_programs:
            raise ValueError("다른 설치 폴더의 복원 기록입니다. 선택한 폴더에 한국어 패치를 다시 적용하세요")
        data = target.read_bytes() if target.exists() else None
        current = digest(data) if data is not None else None
        if current == entry["original"]:
            continue  # A previous restore may already have finished this file.
        if not is_ini and current != entry["patched"]:
            raise ValueError(f"설치 후 바뀐 파일입니다: {target}")
        original = (backup / entry["saved"]).read_bytes() if entry["saved"] is not None else None
        if (digest(original) if original is not None else None) != entry["original"]:
            raise ValueError(f"복원 백업이 손상되었습니다: {target}")
        if is_ini and current != entry["patched"]:
            original = restored_ini(data, original, log)
        plans.append((target, original))
    if validate_only:
        return
    for target, data in reversed(plans):
        if data is None:
            target.unlink(missing_ok=True)
        else:
            esm_ko.write_atomic(target, data)
        log(f"복원  {target}")
    state.unlink(missing_ok=True)
    log("NVForever 복원 완료")


# ---- options 1 and 2 -------------------------------------------------------------------

def nv_data(game):
    data = Path(game) / "Data"
    if not (data / "FalloutNV.esm").is_file():
        raise ValueError("Data\\FalloutNV.esm이 있는 New Vegas 게임 폴더를 선택하세요")
    return data


def ttw_folder(folder):
    folder = Path(folder)
    if not (folder / "TaleOfTwoWastelands.esm").is_file():
        raise ValueError("TaleOfTwoWastelands.esm이 있는 TTW 폴더를 선택하세요")
    return folder


def install_nv(game, package, log=print):
    esm_ko.apply(nv_data(game), package / "tables" / "FalloutNV", log, [package / "extra" / "ttw_extra_ko.json"])


def install_ttw(folder, package, log=print):
    esm_ko.apply_ttw(ttw_folder(folder), [package / "tables" / "Fallout3", package / "tables" / "FalloutNV"],
                     sorted((package / "sst").glob("*.sst")), [package / "extra" / "ttw_extra_ko.json"], log)


# ---- window ----------------------------------------------------------------------------

def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    package = package_dir()
    root = tk.Tk()
    root.title("NVForever 한국어 패쳐")
    root.geometry("820x620")
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="NVForever 한국어 패쳐", font=("맑은 고딕", 16, "bold")).pack(anchor="w")
    ttk.Label(frame, wraplength=780, text="필요한 것만 고르세요. 바꾸는 파일은 먼저 백업하고, 각 항목은 따로 복원할 수 있습니다. "
              "게임과 런처를 끄고 실행하세요.").pack(anchor="w", pady=(4, 10))

    options = []

    def option(title, note, default, pick_file=False):
        box = ttk.LabelFrame(frame, text=title, padding=8)
        box.pack(fill="x", pady=4)
        on = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="적용", variable=on).pack(anchor="w")
        ttk.Label(box, text=note, wraplength=760, foreground="#555").pack(anchor="w")
        rows = []
        for label, value in default:
            row = ttk.Frame(box)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=16).pack(side="left")
            var = tk.StringVar(value=value)
            ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
            ttk.Button(row, text="찾기", command=lambda v=var: v.set(filedialog.askdirectory() or v.get())).pack(side="left", padx=4)
            rows.append(var)
        options.append((on, rows))

    option("1. New Vegas ESM 번역", "Steam 영문 원본 FalloutNV.esm과 DLC에 한국어 번역을 적용합니다.",
           [("게임 폴더", new_vegas_folder())])
    option("2. TTW 번역", "영문 원본으로 설치한 TTW 결과물(TaleOfTwoWastelands.esm이 있는 폴더)에 적용합니다. "
           "TTW 설치기를 다시 돌릴 때는 먼저 복원하세요.", [("TTW 폴더", "")])
    option("3. NVForever 런처·UI 한국어", "한국어 지원 NVForever 실행 파일과 ko.toml을 설치하고 설정에 UTF-8과 한국어를 켭니다.",
           [("NVForever 폴더", ""), ("설정 폴더", str(nvforever_home()))])

    output = tk.Text(frame, height=12, state="disabled", wrap="word")
    messages = queue.Queue()
    buttons = []

    def run(kind):
        chosen = [(i, [v.get().strip() for v in rows]) for i, (on, rows) in enumerate(options) if on.get()]
        if not chosen:
            messagebox.showinfo("선택", "적용할 항목을 고르세요")
            return
        if any(not all(paths) for _, paths in chosen):
            messagebox.showerror("경로", "선택한 항목의 폴더를 모두 지정하세요")
            return
        same = {0, 1} <= {i for i, _ in chosen} and \
            Path(chosen[0][1][0], "Data").resolve() == Path(chosen[1][1][0]).resolve()
        if same and kind == "apply":
            messagebox.showerror("경로", "TTW를 게임 Data 폴더에 설치했다면 2번(TTW)만 고르세요. "
                                 "TTW 번역이 New Vegas ESM도 함께 번역합니다.")
            return
        for b in buttons:
            b.configure(state="disabled")

        def work():
            for i, paths in chosen:
                try:
                    if kind == "apply":
                        [lambda: install_nv(paths[0], package, messages.put),
                         lambda: install_ttw(paths[0], package, messages.put),
                         lambda: install_nvforever(paths[0], paths[1], package, messages.put)][i]()
                    else:
                        [lambda: esm_ko.restore(nv_data(paths[0]), log=messages.put),
                         lambda: esm_ko.restore(ttw_folder(paths[0]), log=messages.put),
                         lambda: restore_nvforever(paths[0], messages.put)][i]()
                except Exception as error:
                    messages.put(f"오류  {error}")
            messages.put(None)
        threading.Thread(target=work).start()

    row = ttk.Frame(frame)
    row.pack(fill="x", pady=8)
    for label, kind in [("적용", "apply"), ("복원", "restore")]:
        b = ttk.Button(row, text=label, command=lambda k=kind: run(k))
        b.pack(side="left", padx=(0, 8))
        buttons.append(b)
    output.pack(fill="both", expand=True)

    def poll():
        while not messages.empty():
            m = messages.get()
            if m is None:
                for b in buttons:
                    b.configure(state="normal")
                continue
            output.configure(state="normal")
            output.insert("end", m + "\n")
            output.see("end")
            output.configure(state="disabled")
        root.after(100, poll)

    def close():
        if any(str(b["state"]) == "disabled" for b in buttons):
            messagebox.showinfo("작업 중", "파일 작업이 끝날 때까지 기다려 주세요")
        else:
            root.destroy()
    root.protocol("WM_DELETE_WINDOW", close)
    poll()
    root.mainloop()


def check(package):
    """What the bundled data holds (--check): the tables, dictionaries, supplement and build."""
    tables = {g: len(list((package / "tables" / g).glob("*.json"))) for g in ("FalloutNV", "Fallout3")}
    dictionaries = [p.name for p in sorted((package / "sst").glob("*.sst"))]
    extra = len(esm_ko.read_json(package / "extra" / "ttw_extra_ko.json")["lines"])
    build = [n for n in NVF_FILES if (package / "nvforever" / n).is_file()]
    return {"tables": tables, "dictionaries": dictionaries, "extra_lines": extra, "nvforever": build}


if __name__ == "__main__":
    if "--check" in sys.argv:
        result = check(package_dir())
        out = Path(sys.argv[sys.argv.index("--check") + 1]) if len(sys.argv) > sys.argv.index("--check") + 1 else None
        text = json.dumps(result, ensure_ascii=False)
        out.write_text(text, encoding="utf-8") if out else print(text)
    else:
        gui()
