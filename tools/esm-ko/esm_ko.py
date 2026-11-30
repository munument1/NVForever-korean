"""Fallout 3 / New Vegas ESM Korean patcher (command line).

  extract  translated ESMs + English ESMs -> string tables (only translated strings)
  apply    string tables -> the game's Data ESMs, originals backed up first
  restore  put the backed-up originals back
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from esm_text import digest, extract_changes, translate

BACKUP = "esm-ko-backup"
STATE = "state.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    write_atomic(path, json.dumps(value, ensure_ascii=False, indent=1).encode("utf-8"))


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def plugins_in(folder):
    return sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in {".esm", ".esp"})


def extract(korean_dir, english_dir, out_dir, log=print):
    out_dir = Path(out_dir)
    done = 0
    for korean in plugins_in(korean_dir):
        english = Path(english_dir) / korean.name
        if not english.is_file():
            log(f"건너뜀  {korean.name}: 영문 원본이 없습니다")
            continue
        kr, en = korean.read_bytes(), english.read_bytes()
        if kr == en:
            log(f"건너뜀  {korean.name}: 영문 원본과 같은 파일입니다")
            continue
        table = extract_changes(kr, en)
        table["plugin"] = korean.name
        table["format"] = 1
        write_json(out_dir / f"{korean.name}.json", table)
        s = table["stats"]
        log(f"{korean.name}  번역 {s['fields']} / 미번역 {s['same']} / 구조 다름 {s['structure']} "
            f"/ 새 레코드 {s['new_record']} / UTF-8 아님 {s['invalid_utf8']}")
        done += 1
    if not done:
        raise ValueError("추출한 번역이 없습니다. 한국어 폴더와 영문 폴더를 확인하세요")


def apply(data_dir, tables_dir, log=print):
    data_dir = Path(data_dir)
    backup = data_dir.parent / BACKUP
    if (backup / STATE).exists():
        raise ValueError(f"이미 패치되어 있습니다. 먼저 restore를 실행하세요 ({backup})")
    tables = sorted(Path(tables_dir).glob("*.json"))
    if not tables:
        raise ValueError(f"번역 표가 없습니다: {tables_dir}")
    entries = []
    state = {"format": 1, "entries": entries}
    try:
        for path in tables:
            table = read_json(path)
            name = table["plugin"]
            target = data_dir / name
            if not target.is_file():
                log(f"건너뜀  {name}: 설치되어 있지 않습니다")
                continue
            original = target.read_bytes()
            if digest(original) != table["english_sha256"]:
                log(f"주의  {name}: 번역 표를 만든 영문 원본과 버전이 다릅니다. 구조가 맞는 레코드만 적용합니다")
            result, stats = translate(original, table)
            log(f"{name}  적용 {stats['changed']} / 이미 같음 {stats['already']} / "
                f"구조 불일치 {stats['incompatible']} / 레코드 없음 {stats['missing']}")
            if result == original:
                continue
            saved = backup / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
            entries.append({"plugin": name, "original": digest(original), "patched": digest(result)})
            write_json(backup / STATE, state)
            write_atomic(target, result)
            # Load order can follow modification times: keep the original's.
            shutil.copystat(saved, target)
    except BaseException:
        if entries:
            log("오류가 나서 바꾼 파일을 되돌립니다")
            restore(data_dir, log=log, entries=entries)
        raise
    if not entries:
        log("바뀐 파일이 없습니다")
        return
    log(f"완료. 원본은 {backup}에 있습니다. 되돌리려면 restore를 실행하세요")


def restore(data_dir, force=False, log=print, entries=None):
    """Put the originals back; `entries` is apply's own record when it rolls back."""
    data_dir = Path(data_dir)
    backup = data_dir.parent / BACKUP
    state_path = backup / STATE
    if entries is None:
        if not state_path.exists():
            raise ValueError(f"패치 기록이 없습니다 ({state_path})")
        entries = read_json(state_path)["entries"]
    for entry in entries:
        target = data_dir / entry["plugin"]
        saved = backup / entry["plugin"]
        if digest(saved.read_bytes()) != entry["original"]:
            raise ValueError(f"백업이 손상되었습니다: {saved}")
        current = digest(target.read_bytes()) if target.exists() else None
        if current not in {entry["patched"], entry["original"]} and not force:
            raise ValueError(f"패치 후 바뀐 파일입니다: {target}. 그래도 되돌리려면 --force")
    for entry in entries:
        os.replace(backup / entry["plugin"], data_dir / entry["plugin"])
        log(f"복원  {entry['plugin']}")
    state_path.unlink(missing_ok=True)
    log("복원 완료")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("extract", help="번역 ESM에서 번역 표 만들기")
    p.add_argument("--korean", required=True, help="한국어 ESM 폴더")
    p.add_argument("--english", required=True, help="같은 이름의 영문 원본 ESM 폴더")
    p.add_argument("--out", required=True, help="번역 표(JSON)를 쓸 폴더")
    p = commands.add_parser("apply", help="게임 Data의 ESM에 번역 표 적용 (원본 백업)")
    p.add_argument("--data", required=True, help="게임의 Data 폴더")
    p.add_argument("--tables", required=True, help="번역 표 폴더")
    p = commands.add_parser("restore", help="백업한 원본으로 되돌리기")
    p.add_argument("--data", required=True, help="게임의 Data 폴더")
    p.add_argument("--force", action="store_true", help="패치 후 바뀐 파일도 되돌리기")
    args = parser.parse_args(argv)
    try:
        if args.command == "extract":
            extract(args.korean, args.english, args.out)
        elif args.command == "apply":
            apply(args.data, args.tables)
        else:
            restore(args.data, args.force)
    except (ValueError, OSError) as error:
        print(f"오류  {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
