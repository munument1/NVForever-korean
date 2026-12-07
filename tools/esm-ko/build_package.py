"""Gather only ESM translation data for PyInstaller.

  python build_package.py --tables <tables folder> --sst <.sst ...> --extra <supplement.json>
"""
import argparse
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def build(tables, sst_files, extra, out=None):
    out = Path(out or HERE / "package").resolve()
    tables, extra = Path(tables), Path(extra)
    sst_files = [Path(p) for p in sst_files]
    inputs = [tables, *sst_files, extra]
    if not tables.is_dir() or not extra.is_file() or not sst_files or any(not p.is_file() for p in sst_files):
        raise SystemExit("번역 표, TTW 사전, 보충 번역 입력 파일을 확인하세요")
    if len({p.name.casefold() for p in sst_files}) != len(sst_files):
        raise SystemExit("TTW 사전 파일명이 중복됩니다")
    if out == out.parent or out == REPO.resolve() or out in REPO.resolve().parents or any(
        p.resolve().is_relative_to(out) for p in inputs
    ):
        raise SystemExit("출력 폴더는 저장소 루트·상위 폴더·입력 파일의 폴더가 될 수 없습니다")
    for game in ("FalloutNV", "Fallout3"):
        if not list((tables / game).glob("*.json")):
            raise SystemExit(f"번역 표가 없습니다: {tables / game}")
    if out.exists():
        shutil.rmtree(out)
    for game in ("FalloutNV", "Fallout3"):
        (out / "tables" / game).mkdir(parents=True)
        for f in sorted((tables / game).glob("*.json")):
            shutil.copy2(f, out / "tables" / game / f.name)
    (out / "sst").mkdir()
    for f in sst_files:
        shutil.copy2(f, out / "sst" / f.name)
    (out / "extra").mkdir()
    shutil.copy2(extra, out / "extra" / "ttw_extra_ko.json")
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"package: {sum(1 for p in out.rglob('*') if p.is_file())} files, {total / 1048576:.1f} MB")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tables", required=True)
    p.add_argument("--sst", nargs="+", required=True)
    p.add_argument("--extra", required=True)
    p.add_argument("--out")
    a = p.parse_args()
    build(a.tables, a.sst, a.extra, a.out)
