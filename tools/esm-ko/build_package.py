"""Gather the patcher's data into package/ (then: python -m PyInstaller patcher.spec).

  python build_package.py --tables <tables folder> --sst <.sst ...> --extra <supplement.json>
                          --engine <nvforever.exe> --launcher <nvforever-launcher.exe>
"""
import argparse
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def build(tables, sst_files, extra, engine, launcher):
    out = HERE / "package"
    if out.exists():
        shutil.rmtree(out)
    for game in ("FalloutNV", "Fallout3"):
        files = sorted((Path(tables) / game).glob("*.json"))
        if not files:
            raise SystemExit(f"번역 표가 없습니다: {Path(tables) / game}")
        (out / "tables" / game).mkdir(parents=True)
        for f in files:
            shutil.copy2(f, out / "tables" / game / f.name)
    (out / "sst").mkdir()
    for f in sst_files:
        shutil.copy2(f, out / "sst" / Path(f).name)
    (out / "extra").mkdir()
    shutil.copy2(extra, out / "extra" / "ttw_extra_ko.json")
    (out / "nvforever" / "lang").mkdir(parents=True)
    shutil.copy2(engine, out / "nvforever" / "nvforever.exe")
    shutil.copy2(launcher, out / "nvforever" / "nvforever-launcher.exe")
    shutil.copy2(REPO / "lang" / "ko.toml", out / "nvforever" / "lang" / "ko.toml")
    shutil.copy2(REPO / "LICENSE", out / "nvforever" / "LICENSE")
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"package: {sum(1 for p in out.rglob('*') if p.is_file())} files, {total / 1048576:.1f} MB")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tables", required=True)
    p.add_argument("--sst", nargs="+", required=True)
    p.add_argument("--extra", required=True)
    p.add_argument("--engine", required=True)
    p.add_argument("--launcher", required=True)
    a = p.parse_args()
    build(a.tables, a.sst, a.extra, a.engine, a.launcher)
