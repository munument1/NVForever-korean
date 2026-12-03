"""Gather the patcher's data into package/ (then: python -m PyInstaller patcher.spec).

  python build_package.py --tables <tables folder> --sst <.sst ...> --extra <supplement.json>
                          --engine <nvforever.exe> --launcher <nvforever-launcher.exe>
"""
import argparse
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def build(tables, sst_files, extra, engine, launcher, out=None, font=None, font_license=None, fallback_font=None, fallback_license=None):
    out = Path(out or HERE / "package").resolve()
    native = Path(engine).suffix.lower() != ".exe"
    if native and not all((font, font_license, fallback_font, fallback_license)):
        raise SystemExit("Linux 패키지에는 --font, --font-license, --fallback-font, --fallback-license가 필요합니다")
    inputs = [Path(tables), *map(Path, sst_files), Path(extra), Path(engine), Path(launcher)]
    inputs += [Path(p) for p in (font, font_license, fallback_font, fallback_license) if p]
    if any(not p.exists() for p in inputs):
        raise SystemExit("패키지 입력 파일을 찾지 못했습니다")
    if out == out.parent or out == REPO.resolve() or out in REPO.resolve().parents or any(p.resolve().is_relative_to(out) for p in inputs):
        raise SystemExit("출력 폴더는 저장소 루트·상위 폴더·입력 파일의 폴더가 될 수 없습니다")
    for game in ("FalloutNV", "Fallout3"):
        if not list((Path(tables) / game).glob("*.json")):
            raise SystemExit(f"번역 표가 없습니다: {Path(tables) / game}")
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
    suffix = "" if native else ".exe"
    shutil.copy2(engine, out / "nvforever" / f"nvforever{suffix}")
    shutil.copy2(launcher, out / "nvforever" / f"nvforever-launcher{suffix}")
    if native:
        for name in ("nvforever", "nvforever-launcher"):
            (out / "nvforever" / name).chmod(0o755)
        (out / "nvforever/fonts").mkdir()
        shutil.copy2(font, out / "nvforever/fonts/cjk-fallback.otf")
        shutil.copy2(font_license, out / "nvforever/fonts/OFL.txt")
        shutil.copy2(fallback_font, out / "nvforever/fonts/cjk-universal.otf")
        shutil.copy2(fallback_license, out / "nvforever/fonts/Noto-OFL.txt")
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
    p.add_argument("--out")
    p.add_argument("--font")
    p.add_argument("--font-license")
    p.add_argument("--fallback-font")
    p.add_argument("--fallback-license")
    a = p.parse_args()
    build(a.tables, a.sst, a.extra, a.engine, a.launcher, a.out, a.font, a.font_license, a.fallback_font, a.fallback_license)
