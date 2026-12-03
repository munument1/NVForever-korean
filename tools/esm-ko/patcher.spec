# PyInstaller: one NVForeverKoreanPatcher.exe with package/ inside (build_package.py first).
from pathlib import Path

icon = Path(SPECPATH).parents[1] / "crates/nvf-launcher/assets/icon-64.png"
a = Analysis(["patcher.py"], datas=[("package", "package"), (str(icon), "ui")], excludes=["unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="NVForeverKoreanPatcher", console=False, upx=False, icon=str(icon))
