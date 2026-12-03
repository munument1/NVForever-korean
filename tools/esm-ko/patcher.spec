# PyInstaller: one NVForeverKoreanPatcher.exe with package/ inside (build_package.py first).
from pathlib import Path
import os

icon = Path(SPECPATH).parents[1] / "crates/nvf-launcher/assets/icon-64.png"
package = os.environ.get("NVF_PATCHER_PACKAGE", str(Path(SPECPATH) / "package"))
a = Analysis(["patcher.py"], datas=[(package, "package"), (str(icon), "ui")], excludes=["unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="NVForeverKoreanPatcher", console=False, upx=False,
          icon=str(icon) if os.name == "nt" else None)
