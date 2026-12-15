# PyInstaller: one Fallout3NTKoreanPatcher.exe with package/ inside (build_package.py first).
from pathlib import Path
import os
import hashlib
import json

icon = Path(SPECPATH).parents[1] / "crates/nvf-launcher/assets/icon-64.png"
package = os.environ.get("NVF_PATCHER_PACKAGE", str(Path(SPECPATH) / "package"))
# Only these data directories may enter the installer, even if an old
# full-engine package is accidentally selected.
payload = [(str(Path(package) / name), f"package/{name}") for name in ("tables", "sst", "extra")]
gmst = Path(package) / "nvsd" / "FalloutNV.esm.GMST.json"
if not gmst.is_file():
    raise SystemExit("Verified GMST payload required for this build")
manifest = json.loads((Path(SPECPATH) / "gmst-v0.1-manifest.json").read_text(encoding="utf-8"))
if hashlib.sha256(gmst.read_bytes()).hexdigest() != manifest["sha256"]:
    raise SystemExit("GMST payload does not match reviewed v0.1 manifest")
payload.append((str(gmst), "package/nvsd"))
a = Analysis(["patcher.py"], datas=payload + [(str(icon), "ui")], excludes=["unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="Fallout3NTKoreanPatcher", console=False, upx=False,
          icon=str(icon) if os.name == "nt" else None)
