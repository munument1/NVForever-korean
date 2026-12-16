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
import time

from esm_text import digest, english_key, extract_changes, translate, translate_by_text
import sst
import nvsd_install

BACKUP = "esm-ko-backup"
TTW_BACKUP = "esm-ko-backup-ttw"
STATE = "state.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    write_atomic(path, json.dumps(value, ensure_ascii=False, indent=1).encode("utf-8"))


def replace_file(source, destination):
    # Windows can briefly retain an executable's image after --version exits.
    for attempt in range(8):
        try:
            os.replace(source, destination)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in {5, 32} or attempt == 7:
                raise
            time.sleep(0.25)


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if os.name != "nt" and path.exists() else None
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        if mode is not None:
            temporary.chmod(mode)
        replace_file(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def plugins_in(folder):
    return sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in {".esm", ".esp"})


def plugin_path(folder, name):
    matches = [p for p in Path(folder).iterdir() if p.is_file() and p.name.casefold() == name.casefold()]
    if len(matches) > 1:
        raise ValueError(f"대소문자만 다른 플러그인이 둘 이상 있습니다: {name}")
    return matches[0] if matches else None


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


def load_tables(folders):
    tables = [read_json(p) for folder in folders for p in sorted(Path(folder).glob("*.json"))]
    if not tables:
        raise ValueError(f"번역 표가 없습니다: {', '.join(map(str, folders))}")
    return tables


def load_extra(paths):
    """Supplements: {"lines": [{"record", "field", "en", "ko"}]} files, as
    {(record, field, English key): translation} for translate_by_text."""
    out = {}
    for path in paths:
        for line in read_json(path)["lines"]:
            out[(line["record"], line["field"].encode("ascii"), english_key(line["en"].encode("utf-8")))] = line["ko"]
    return out


def apply(data_dir, tables_dir, log=print, extra_files=(), *, gmst_payload=None):
    """The game's own masters: each table to the plugin of its name, structure checked;
    then the supplements for what is still English."""
    extra = load_extra(extra_files)

    def jobs():
        for table in load_tables([tables_dir]):
            name = table["plugin"]
            target = plugin_path(data_dir, name)
            if target is None:
                log(f"건너뜀  {name}: 설치되어 있지 않습니다")
                continue

            def run(original, table=table, name=name):
                if digest(original) != table["english_sha256"]:
                    log(f"주의  {name}: 번역 표를 만든 영문 원본과 버전이 다릅니다. 구조가 맞는 레코드만 적용합니다")
                result, stats = translate(original, table)
                log(f"{name}  적용 {stats['changed']} / 이미 같음 {stats['already']} / "
                    f"구조 불일치 {stats['incompatible']} / 레코드 없음 {stats['missing']}")
                if extra:
                    result, more = translate_by_text(result, name, [], None, extra)
                    log(f"{name}  보충 번역 {more['extra']}")
                return result
            yield target.name, run
    _patch(Path(data_dir), jobs(), log, gmst_payload=gmst_payload)


def apply_ttw(data_dir, tables_dirs, sst_files=(), extra_files=(), log=print):
    """TTW's converted plugins: every table to every plugin in the folder, by original
    file and ID, replacing only text that is still the original English; then the
    xTranslator dictionaries and the supplements for what the tables leave."""
    tables = load_tables(tables_dirs)
    dictionary = sst.by_text(sst_files)
    extra = load_extra(extra_files)

    names = {table["plugin"].casefold() for table in tables} | {"taleoftwowastelands.esm", "yupttw.esm"}
    def jobs():
        for name in sorted(names):
            target = plugin_path(data_dir, name)
            if target is None:
                continue
            def run(original, name=target.name):
                result, stats = translate_by_text(original, name, tables, dictionary, extra, recover_legacy=True)
                log(f"{name}  번역 표 {stats['changed']} / 사전 {stats['dictionary']} / 같은 영문 {stats['shared']} / "
                    f"보충 {stats['extra']} / 이미 같음 {stats['already']} / 영문이 달라 건너뜀 {stats['english_differs']}")
                log(f"{name}  기존 한글 보존 {stats['preserved']} / CP949·변환 한글 UTF-8 정규화 {stats['normalized']} / 복구 불확실 {stats['unresolved']}")
                return result
            yield target.name, run
    _patch(Path(data_dir), jobs(), log, TTW_BACKUP)


def _patch(data_dir, jobs, log, backup_name=BACKUP, *, gmst_payload=None):
    backup = data_dir / backup_name  # inside: a sibling would be a mod beside an MO2 mod folder
    if (backup / STATE).exists():
        raise ValueError(f"이미 패치되어 있습니다. 먼저 restore를 실행하세요 ({backup})")
    gmst_target = None
    if gmst_payload is not None:
        gmst_target, gmst_payload = nvsd_install.prepare(data_dir, gmst_payload, log)
    entries = []
    state = {"format": 1, "entries": entries}
    try:
        for name, run in jobs:
            target = data_dir / name
            original = target.read_bytes()
            result = run(original)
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
        if gmst_target is not None:
            entries.append({"plugin": gmst_target.relative_to(data_dir).as_posix(), "original": None,
                            "patched": digest(gmst_payload), "kind": nvsd_install.KIND})
            write_json(backup / STATE, state)
            try:
                nvsd_install.write_new(gmst_target, gmst_payload)
            except FileExistsError:
                # A file appeared after preflight; do not claim or delete it.
                entries.pop()
                if not entries:
                    (backup / STATE).unlink(missing_ok=True)
                raise
            log(f"GMST JSON 설치  {gmst_target}")
    except BaseException:
        if entries:
            log("오류가 나서 바꾼 파일을 되돌립니다")
            restore(data_dir, log=log, entries=entries, backup_name=backup_name)
        raise
    if not entries:
        log("바뀐 파일이 없습니다")
        return
    command = "restore --ttw" if backup_name == TTW_BACKUP else "restore"
    log(f"완료. 원본은 {backup}에 있습니다. 되돌리려면 {command}를 실행하세요")


def restore(data_dir, force=False, log=print, entries=None, backup_name=BACKUP):
    """Put the originals back; `entries` is apply's own record when it rolls back."""
    data_dir = Path(data_dir)
    backup = data_dir / backup_name  # inside: a sibling would be a mod beside an MO2 mod folder
    state_path = backup / STATE
    if entries is None:
        if not state_path.exists():
            raise ValueError(f"패치 기록이 없습니다 ({state_path})")
        entries = read_json(state_path)["entries"]
    gmst_targets = []
    for entry in entries:
        if entry.get("kind") == nvsd_install.KIND:
            gmst_targets.append(nvsd_install.restore_target(data_dir, entry))
            continue
        target = data_dir / entry["plugin"]
        saved = backup / entry["plugin"]
        if digest(saved.read_bytes()) != entry["original"]:
            raise ValueError(f"백업이 손상되었습니다: {saved}")
        current = digest(target.read_bytes()) if target.exists() else None
        if current not in {entry["patched"], entry["original"]} and not force:
            raise ValueError(f"패치 후 바뀐 파일입니다: {target}. 그래도 되돌리려면 --force")
    for target in gmst_targets:
        target.unlink(missing_ok=True)
        log(f"GMST JSON 복원  {target}")
    for entry in entries:
        if entry.get("kind") == nvsd_install.KIND:
            continue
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
    p.add_argument("--extra", nargs="*", default=[], help="보충 번역 파일 (JSON)")
    p = commands.add_parser("apply-ttw", help="TTW가 변환한 ESM에 번역 표 적용 (원본 백업)")
    p.add_argument("--data", required=True, help="TTW ESM이 있는 폴더")
    p.add_argument("--tables", required=True, nargs="+", help="번역 표 폴더 (Fallout3, FalloutNV 여러 개 가능)")
    p.add_argument("--sst", nargs="*", default=[], help="xTranslator 사전 (예: taleoftwowastelands_en_ko.sst)")
    p.add_argument("--extra", nargs="*", default=[], help="보충 번역 파일 (JSON)")
    p = commands.add_parser("restore", help="백업한 원본으로 되돌리기")
    p.add_argument("--data", required=True, help="게임의 Data 폴더")
    p.add_argument("--force", action="store_true", help="패치 후 바뀐 파일도 되돌리기")
    p.add_argument("--ttw", action="store_true", help="TTW 변환 후 별도 백업 복원")
    args = parser.parse_args(argv)
    try:
        if args.command == "extract":
            extract(args.korean, args.english, args.out)
        elif args.command == "apply":
            apply(args.data, args.tables, extra_files=args.extra)
        elif args.command == "apply-ttw":
            apply_ttw(args.data, args.tables, args.sst, args.extra)
        else:
            data = Path(args.data)
            if not args.ttw and data.is_dir() and plugin_path(data, "TaleOfTwoWastelands.esm") is not None:
                raise ValueError("TTW 폴더는 restore --ttw로 복원하세요. 이전 버전 백업은 이전 패처를 사용하세요")
            restore(data, args.force, backup_name=TTW_BACKUP if args.ttw else BACKUP)
    except (ValueError, OSError) as error:
        print(f"오류  {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
