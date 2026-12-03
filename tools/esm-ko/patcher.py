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
import re

import esm_ko
from esm_text import digest

NVF_BACKUP = "nvf-korean-backup"
PROGRAMS = [name + (".exe" if os.name == "nt" else "") for name in ("nvforever", "nvforever-launcher")]
NVF_FILES = PROGRAMS + ["lang/ko.toml"]
if os.name != "nt":
    NVF_FILES += ["fonts/cjk-fallback.otf", "fonts/OFL.txt", "fonts/cjk-universal.otf", "fonts/Noto-OFL.txt"]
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
    home = Path.home()
    roots = [home / ".local/share/Steam", home / ".steam/steam", home / ".var/app/com.valvesoftware.Steam/data/Steam"]
    libraries = list(roots)
    for root in roots:
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        libraries.extend(Path(path.replace("\\\\", "\\")) for path in re.findall(r'"path"\s*"([^"\n]+)"', text))
    for library in libraries:
        game = library / "steamapps/common/Fallout New Vegas"
        try:
            nv_data(game)
            return str(game)
        except (OSError, ValueError):
            continue
    return ""


def nvforever_home():
    home = os.environ.get("NVFOREVER_HOME", "").strip()
    if home:
        return Path(home)
    if os.name == "nt":
        return documents_dir() / "My Games" / "NVForever"
    data = Path(os.environ.get("XDG_DATA_HOME", ""))
    return (data if data.is_absolute() else Path.home() / ".local/share") / "nvforever"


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
    install, home = Path(install).expanduser().resolve(), Path(home).expanduser().resolve()
    if not (install / PROGRAMS[0]).is_file():
        raise ValueError(f"{PROGRAMS[0]}가 있는 NVForever 폴더를 선택하세요")
    check_engine_version(install / PROGRAMS[0])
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
            if os.name != "nt" and target in {install / name for name in PROGRAMS}:
                target.chmod(target.stat().st_mode | 0o100)
            log(f"설치  {target}")
    except BaseException:
        if entries:
            log("오류가 나서 되돌립니다")
            restore_nvforever(install, log, entries)
        raise
    log("NVForever 한국어 설치 완료. 런처를 열면 한국어로 나옵니다.")


def restore_nvforever(install, log=print, entries=None, validate_only=False):
    install = Path(install).expanduser().resolve()
    backup = install / NVF_BACKUP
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
    game = Path(game).expanduser().resolve()
    candidates = [p for p in game.iterdir() if p.is_dir() and p.name.casefold() == "data"] if game.is_dir() else []
    if len(candidates) > 1:
        raise ValueError("Data와 data 폴더가 함께 있습니다. 사용할 게임 데이터 폴더를 먼저 정리하세요")
    data = candidates[0] if candidates else game / "Data"
    if not data.is_dir() or esm_ko.plugin_path(data, "FalloutNV.esm") is None:
        raise ValueError("Data\\FalloutNV.esm이 있는 New Vegas 게임 폴더를 선택하세요")
    return data


def ttw_folder(folder):
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir() or esm_ko.plugin_path(folder, "TaleOfTwoWastelands.esm") is None:
        raise ValueError("TaleOfTwoWastelands.esm이 있는 TTW 폴더를 선택하세요")
    return folder


def install_nv(game, package, log=print):
    esm_ko.apply(nv_data(game), package / "tables" / "FalloutNV", log, [package / "extra" / "ttw_extra_ko.json"])


def install_ttw(folder, package, log=print):
    esm_ko.apply_ttw(ttw_folder(folder), [package / "tables" / "Fallout3", package / "tables" / "FalloutNV"],
                     sorted((package / "sst").glob("*.sst")), [package / "extra" / "ttw_extra_ko.json"], log)


# ---- window ----------------------------------------------------------------------------

def register_private_font(package):
    """Make the bundled Linux font available to this process without installing it system-wide."""
    if os.name == "nt":
        return
    import ctypes
    import ctypes.util
    try:
        library = ctypes.CDLL(ctypes.util.find_library("fontconfig") or "libfontconfig.so.1")
        library.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        library.FcConfigAppFontAddFile.restype = ctypes.c_int
        for name in ("cjk-fallback.otf", "cjk-universal.otf"):
            font = package / "nvforever/fonts" / name
            if font.is_file():
                library.FcConfigAppFontAddFile(None, os.fsencode(font))
    except OSError:
        pass  # Tk can still use an installed Korean font.


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter import font as tkfont

    package = package_dir()
    register_private_font(package)
    root = tk.Tk()
    root.title("NVForever 한국어 설치기")
    height = min(740, max(680, root.winfo_screenheight() - 100))
    root.geometry(f"960x{height}")
    root.minsize(880, 680)
    bg, panel, field = "#15191e", "#1d232a", "#101419"
    text, muted, accent, edge = "#e8edf2", "#b1bdca", "#f1b74a", "#465361"
    root.configure(background=bg)
    available = set(tkfont.families(root))
    face = next((name for name in ("맑은 고딕", "Malgun Gothic", "Pretendard", "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic") if name in available), "DejaVu Sans")
    root.option_add("*Font", (face, 10))
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background=bg)
    style.configure("Panel.TFrame", background=panel)
    style.configure("TLabel", background=bg, foreground=text)
    style.configure("Muted.TLabel", foreground=muted)
    style.configure("Panel.TLabel", background=panel, foreground=muted)
    style.configure("TEntry", fieldbackground=field, foreground=text, insertcolor=accent,
                    bordercolor=edge, lightcolor=edge, darkcolor=edge, padding=6)
    style.map("TEntry", bordercolor=[("focus", accent)], foreground=[("disabled", muted)],
              fieldbackground=[("disabled", "#252d36")])
    style.configure("Option.TCheckbutton", background=panel, foreground=text,
                    font=(face, 12, "bold"), padding=(0, 2), focuscolor=accent)
    style.map("Option.TCheckbutton", background=[("active", panel)],
              foreground=[("disabled", muted), ("selected", accent)])
    style.configure("TButton", background="#2a333e", foreground=text, bordercolor=edge,
                    lightcolor=edge, darkcolor=edge, padding=(12, 6), focusthickness=1, focuscolor=accent)
    style.map("TButton", background=[("active", "#394757"), ("pressed", "#222a33")],
              foreground=[("disabled", muted)])
    style.configure("Primary.TButton", background=accent, foreground=field, bordercolor=accent,
                    lightcolor=accent, darkcolor=accent, font=(face, 10, "bold"), padding=(22, 9))
    style.map("Primary.TButton", background=[("disabled", "#36404c"), ("pressed", "#d69c36"),
              ("active", "#ffcc70")], foreground=[("disabled", "#b1bdca")], bordercolor=[("disabled", edge)],
              lightcolor=[("disabled", edge)], darkcolor=[("disabled", edge)], focuscolor=[("disabled", edge)])
    style.configure("Horizontal.TProgressbar", background=accent, troughcolor=field,
                    bordercolor=bg, lightcolor=accent, darkcolor=accent)
    style.configure("Vertical.TScrollbar", background="#465361", troughcolor=field,
                    bordercolor=field, arrowcolor=muted)
    style.map("Vertical.TScrollbar", background=[("disabled", "#252d36"), ("active", "#5a6a7a")],
              lightcolor=[("disabled", "#252d36")], darkcolor=[("disabled", "#252d36")])

    frame = ttk.Frame(root, padding=(24, 18, 24, 18))
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(5, weight=1)
    header = ttk.Frame(frame)
    header.grid(row=0, column=0, sticky="ew")
    assets = Path(sys._MEIPASS) / "ui" if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2] / "crates/nvf-launcher/assets"
    icon = tk.PhotoImage(file=str(assets / "icon-64.png"))
    root.iconphoto(True, icon)
    mark = icon.subsample(2, 2)
    ttk.Label(header, image=mark).pack(side="left", padx=(0, 10))
    ttk.Label(header, text="NVForever 한국어 설치기", font=(face, 21, "bold")).pack(side="left")
    ttk.Label(header, text="NVForever 0.9.0", foreground=accent).pack(side="right")
    ttk.Label(frame, text="필요한 항목을 선택하세요. 변경 전 백업하며, 선택한 항목만 적용하거나 복원합니다.",
              style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 14))

    options, inputs = [], []
    busy = False
    selected_text = tk.StringVar(value="적용할 항목을 선택하세요")
    status = tk.StringVar(value="대기 중")
    sections = ttk.Frame(frame, style="Panel.TFrame", padding=(16, 8))
    sections.grid(row=2, column=0, sticky="ew")
    sections.columnconfigure(0, weight=1)
    notes = []

    def selection_changed():
        count = sum(on.get() for on, _ in options)
        selected_text.set(f"{count}개 항목 선택됨" if count else "적용할 항목을 선택하세요")
        if not busy:
            for button in buttons:
                button.configure(state="normal" if count else "disabled")

    def option(title, note, defaults):
        box = ttk.Frame(sections, style="Panel.TFrame", padding=(0, 8))
        box.grid(row=len(options), column=0, sticky="ew")
        box.columnconfigure(1, weight=1)
        on = tk.BooleanVar(value=False)
        check = ttk.Checkbutton(box, text=title, variable=on, command=selection_changed, style="Option.TCheckbutton")
        check.grid(row=0, column=0, columnspan=3, sticky="w")
        inputs.append(check)
        label = ttk.Label(box, text=note, wraplength=860, style="Panel.TLabel")
        label.grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 7))
        notes.append(label)
        rows = []
        for i, (label, value) in enumerate(defaults, 2):
            ttk.Label(box, text=label, style="Panel.TLabel", width=16).grid(row=i, column=0, sticky="w", pady=3)
            var = tk.StringVar(value=value)
            entry = ttk.Entry(box, textvariable=var)
            entry.grid(row=i, column=1, sticky="ew", pady=3)
            browse = ttk.Button(box, text="폴더 찾기", command=lambda v=var: v.set(filedialog.askdirectory(parent=root) or v.get()))
            browse.grid(row=i, column=2, padx=(8, 0), pady=3)
            inputs.extend([entry, browse])
            rows.append(var)
        options.append((on, rows))

    option("1. New Vegas ESM 번역", "Steam 영문 원본 FalloutNV.esm과 DLC에 한국어 번역을 적용합니다.",
           [("게임 폴더", new_vegas_folder())])
    option("2. TTW 번역", "영문 원본으로 설치한 TTW 결과물에 적용합니다. TTW 설치기를 다시 실행할 때는 먼저 복원하세요.",
           [("TTW 폴더", "")])
    option("3. NVForever 런처·UI 한국어", "한국어 지원 실행 파일과 UI를 설치합니다. 기존 0.9.0 한국어 패치 업데이트도 이 항목만 선택하세요.",
           [("NVForever 폴더", ""), ("설정 폴더", str(nvforever_home()))])
    sections.bind("<Configure>", lambda e: [label.configure(wraplength=max(420, e.width - 32)) for label in notes])

    actions = ttk.Frame(frame)
    actions.grid(row=3, column=0, sticky="ew", pady=(14, 10))
    ttk.Label(actions, textvariable=selected_text, style="Muted.TLabel").pack(side="left")
    messages = queue.Queue()
    buttons = []

    def run(kind):
        nonlocal busy
        if busy:
            return
        chosen = [(i, [v.get().strip() for v in rows]) for i, (on, rows) in enumerate(options) if on.get()]
        if not chosen:
            messagebox.showinfo("선택", "적용할 항목을 고르세요", parent=root)
            return
        if any(not all(paths) for _, paths in chosen):
            messagebox.showerror("경로", "선택한 항목의 폴더를 모두 지정하세요", parent=root)
            return
        same = {0, 1} <= {i for i, _ in chosen} and \
            Path(chosen[0][1][0], "Data").resolve() == Path(chosen[1][1][0]).resolve()
        if same and kind == "apply":
            messagebox.showerror("경로", "TTW를 게임 Data 폴더에 설치했다면 2번(TTW)만 고르세요. "
                                 "TTW 번역이 New Vegas ESM도 함께 번역합니다.", parent=root)
            return
        busy = True
        for widget in buttons + inputs:
            widget.configure(state="disabled")
        status.set("적용 중…" if kind == "apply" else "복원 중…")
        status_label.configure(foreground=accent)
        progress.configure(mode="indeterminate", value=0)
        progress.start(12)

        def work():
            errors = 0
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
                    errors += 1
                    messages.put(f"오류  {error}")
            messages.put((kind, errors))
        threading.Thread(target=work).start()

    apply_button = ttk.Button(actions, text="선택 항목 적용", style="Primary.TButton", command=lambda: run("apply"), state="disabled")
    apply_button.pack(side="right")
    restore_button = ttk.Button(actions, text="선택 항목 복원", command=lambda: run("restore"), state="disabled")
    restore_button.pack(side="right", padx=(0, 8))
    buttons.extend([apply_button, restore_button])
    log_heading = ttk.Frame(frame)
    log_heading.grid(row=4, column=0, sticky="ew", pady=(0, 7))
    ttk.Label(log_heading, text="작업 기록", font=(face, 10, "bold")).pack(side="left")
    status_label = ttk.Label(log_heading, textvariable=status, style="Muted.TLabel")
    status_label.pack(side="right")
    log_frame = ttk.Frame(frame)
    log_frame.grid(row=5, column=0, sticky="nsew")
    log_frame.rowconfigure(0, weight=1)
    log_frame.columnconfigure(0, weight=1)
    output = tk.Text(log_frame, height=4, wrap="word", background=field, foreground=text,
                     insertbackground=accent, selectbackground="#71501d", selectforeground="#ffffff",
                     borderwidth=0, highlightthickness=1, highlightbackground=edge, highlightcolor=accent,
                     padx=12, pady=10, font=(face, 10))
    output.grid(row=0, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=output.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    output.configure(yscrollcommand=scrollbar.set)
    output.tag_configure("error", foreground="#ffb4a9")
    output.insert("end", "게임과 NVForever 런처를 종료한 뒤 적용하세요. 진행 상황과 결과가 여기에 표시됩니다.\n")
    output.configure(state="disabled")
    progress = ttk.Progressbar(frame, mode="determinate")
    progress.grid(row=6, column=0, sticky="ew", pady=(8, 0))

    def poll():
        nonlocal busy
        while True:
            try:
                message = messages.get_nowait()
            except queue.Empty:
                break
            if isinstance(message, tuple):
                kind, errors = message
                busy = False
                progress.stop()
                progress.configure(mode="determinate", value=0 if errors else 100)
                for widget in inputs:
                    widget.configure(state="normal")
                selection_changed()
                status.set("오류 발생 · 작업 기록을 확인하세요" if errors else "적용 완료" if kind == "apply" else "복원 완료")
                status_label.configure(foreground="#ffb4a9" if errors else accent)
                continue
            output.configure(state="normal")
            output.insert("end", str(message) + "\n", "error" if str(message).startswith("오류") else "")
            output.see("end")
            output.configure(state="disabled")
        root.after(100, poll)

    def close():
        if busy:
            messagebox.showinfo("작업 중", "파일 작업이 끝날 때까지 기다려 주세요", parent=root)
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
