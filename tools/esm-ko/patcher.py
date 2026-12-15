"""Fallout 3NT Korean ESM Patcher (0.1).
Three independent options: Fallout 3, New Vegas and TTW masters.
No engine, launcher, interface files, or NVForever settings are installed.
Translation data is in package/ beside this file or in the executable.
"""
import json
import os
from pathlib import Path
import sys
import threading
import queue
import re

import esm_ko
import nvsd_install

VERSION = "0.1"
TITLE = "Fallout 3NT Korean ESM Patcher"


def package_dir():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "package"
    return Path(__file__).resolve().parent / "package"


def game_folder(registry_name, steam_names, validator):
    if os.name == "nt":
        import winreg
        for base in (r"SOFTWARE\WOW6432Node\Bethesda Softworks", r"SOFTWARE\Bethesda Softworks"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + "\\" + registry_name) as k:
                    path = winreg.QueryValueEx(k, "Installed Path")[0].rstrip("\\")
                    validator(path)
                    return path
            except (OSError, ValueError):
                pass
        roots = [Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam"]
    else:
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
        for name in steam_names:
            game = library / "steamapps/common" / name
            try:
                validator(game)
                return str(game)
            except (OSError, ValueError):
                continue
    return ""


def new_vegas_folder():
    return game_folder("FalloutNV", ("Fallout New Vegas",), nv_data)


def fallout3_folder():
    return game_folder("Fallout3", ("Fallout 3 goty", "Fallout 3 GOTY", "Fallout 3"), fo3_data)


def game_data(game, master):
    game = Path(game).expanduser().resolve()
    candidates = [p for p in game.iterdir() if p.is_dir() and p.name.casefold() == "data"] if game.is_dir() else []
    if len(candidates) > 1:
        raise ValueError("Data와 data 폴더가 함께 있습니다. 사용할 게임 데이터 폴더를 먼저 정리하세요")
    data = candidates[0] if candidates else game / "Data"
    if not data.is_dir() or esm_ko.plugin_path(data, master) is None:
        raise ValueError(f"Data/{master}가 있는 게임 폴더를 선택하세요")
    return data


def nv_data(game):
    return game_data(game, "FalloutNV.esm")


def fo3_data(game):
    data = game_data(game, "Fallout3.esm")
    if any(esm_ko.plugin_path(data, name) is not None for name in ("FalloutNV.esm", "TaleOfTwoWastelands.esm")):
        raise ValueError("TTW 변환본에는 Fallout 3 독립 패치를 적용할 수 없습니다. TTW 항목을 선택하세요")
    return data


def ttw_folder(folder):
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir() or esm_ko.plugin_path(folder, "TaleOfTwoWastelands.esm") is None:
        raise ValueError("TaleOfTwoWastelands.esm이 있는 TTW 폴더를 선택하세요")
    return folder


def same_data_folder(game, ttw):
    try:
        return nv_data(game) == ttw_folder(ttw)
    except (OSError, ValueError):
        return False  # Invalid selections are reported by the worker.


def standalone_nv_data(game):
    data = nv_data(game)
    if any(esm_ko.plugin_path(data, name) is not None for name in ("TaleOfTwoWastelands.esm", "Fallout3.esm")):
        raise ValueError("TTW 항목을 선택하세요. New Vegas 원본 패치 및 복원은 TTW에 적용하지 않습니다")
    return data


def install_nv(game, package, log=print):
    data = standalone_nv_data(game)
    payload = package / nvsd_install.PACKAGE_PATH
    if not payload.is_file():
        raise ValueError("GMST 번역 자료가 없습니다. 배포본을 다시 확인하세요")
    esm_ko.apply(data, package / "tables" / "FalloutNV", log,
                 [package / "extra" / "ttw_extra_ko.json"], gmst_payload=payload.read_bytes())


def install_fo3(game, package, log=print):
    esm_ko.apply(fo3_data(game), package / "tables" / "Fallout3", log)


def restore_ttw(folder, log=print):
    data = ttw_folder(folder)
    if not (data / esm_ko.TTW_BACKUP / esm_ko.STATE).exists():
        raise ValueError("이 버전의 TTW 백업이 없습니다. 이전 버전 백업은 이전 패처에서 복원하세요")
    esm_ko.restore(data, log=log, backup_name=esm_ko.TTW_BACKUP)


def install_ttw(folder, package, log=print):
    esm_ko.apply_ttw(ttw_folder(folder), [package / "tables" / "Fallout3", package / "tables" / "FalloutNV"],
                     sorted((package / "sst").glob("*.sst")), [package / "extra" / "ttw_extra_ko.json"], log)


# ---- window ----------------------------------------------------------------------------

def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter import font as tkfont

    package = package_dir()
    root = tk.Tk()
    root.title(TITLE)
    height = min(850, max(720, root.winfo_screenheight() - 80))
    root.geometry(f"960x{height}")
    root.minsize(880, 720)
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
    ttk.Label(header, text=TITLE, font=(face, 19, "bold")).pack(side="left")
    ttk.Label(header, text=f"v{VERSION}", foreground=accent).pack(side="right")
    ttk.Label(frame, text="Fallout 3 · New Vegas · TTW ESM 번역. 엔진·런처·글꼴·설정은 변경하지 않습니다.",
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
        return box

    option("1. New Vegas ESM 번역", "Steam 영문 원본 FalloutNV.esm·DLC 번역과 NVForever용 GMST JSON을 함께 설치합니다.",
           [("게임 폴더", new_vegas_folder())])
    option("2. Fallout 3 ESM 번역", "원본 Fallout3.esm 및 DLC 전용. UTF-8 한글 표시를 지원하는 실행 환경이 필요합니다.",
           [("게임 폴더", fallout3_folder())])
    option("3. TTW 번역", "TTW 변환 결과물에 적용합니다. 기존 한글을 보존하고 식별 가능한 CP949를 UTF-8로 변환합니다.",
           [("TTW 폴더", "")])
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
        paths_by_option = {i: paths[0] for i, paths in chosen}
        same = {0, 2} <= paths_by_option.keys() and same_data_folder(paths_by_option[0], paths_by_option[2])
        if same and kind == "apply":
            messagebox.showerror("경로", "TTW를 게임 Data 폴더에 설치했다면 3번(TTW)만 고르세요. "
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
                         lambda: install_fo3(paths[0], package, messages.put),
                         lambda: install_ttw(paths[0], package, messages.put)][i]()
                    else:
                        [lambda: esm_ko.restore(standalone_nv_data(paths[0]), log=messages.put),
                         lambda: esm_ko.restore(fo3_data(paths[0]), log=messages.put),
                         lambda: restore_ttw(paths[0], log=messages.put)][i]()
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
    output.insert("end", "게임을 종료한 뒤 적용하세요. 모든 번역은 UTF-8로 저장합니다. UTF-8 한글 표시 환경이 필요합니다.\n")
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
    """Report only the bundled translation data (--check)."""
    tables = {g: len(list((package / "tables" / g).glob("*.json"))) for g in ("FalloutNV", "Fallout3")}
    dictionaries = [p.name for p in sorted((package / "sst").glob("*.sst"))]
    extra = len(esm_ko.read_json(package / "extra" / "ttw_extra_ko.json")["lines"])
    gmst = len(nvsd_install.validate_payload((package / nvsd_install.PACKAGE_PATH).read_bytes()))
    return {"tables": tables, "dictionaries": dictionaries, "extra_lines": extra, "gmst": gmst}


if __name__ == "__main__":
    if "--check" in sys.argv:
        result = check(package_dir())
        out = Path(sys.argv[sys.argv.index("--check") + 1]) if len(sys.argv) > sys.argv.index("--check") + 1 else None
        text = json.dumps(result, ensure_ascii=False)
        out.write_text(text, encoding="utf-8") if out else print(text)
    else:
        gui()
