"""Replace the authorized v0.1 prerelease assets only after both platform builds pass.

The old files are first backed up and verified. Upload under temporary names, verify
server hashes, rename, update notes, recheck, then remove obsolete backup assets.
The tag, release ID, prerelease state and Latest release must remain unchanged.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO = "munument1/NVForever-korean"
RID = 474853483
LATEST = 467239432
TAG = "v0.1"
SOURCE = "e701c86036e45277b990f0111cc9370f0794f2e1"
GMST = "21e46cc90edddf9083b5278e5fc34e235122ab5bb62bc7c7dd396647bea188df"
OLD = {
    "Fallout3NTKoreanPatcher.exe": (854386213, 27994418, "74a6d28acdd5f2372f2b07256e464e198d2ff34078c9fed475873ab922de83bb"),
    "Fallout3NTKoreanPatcher-linux-x86_64.tar.gz": (854386208, 40692312, "e62eb743bbce73a084deb92c8d601f0528f1bc2b93f9c7ef9feb14ab22fca84f"),
    "PATCHER-LICENSE.txt": (854386212, 1066, "3da0a1c6bae4ad0780d5cb6a9ae64cb1ac872314e0bc05456d16531bf3292a47"),
    "SHA256SUMS.txt": (854386210, 290, "b6839a79b5cf7a64f1c08a02f2d0969b37da0c706791b1b6d5a0a4dffb0ed981"),
}
CHANGED = tuple(n for n in OLD if n != "PATCHER-LICENSE.txt")
MARKER = "<!-- gmst-v0.1-manifest: "
RUN = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
ROOT = Path("release")
BACKUP = Path("rollback")


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def api(path, *args):
    return json.loads(gh("api", f"repos/{REPO}/{path}", *args))


def asset_meta(release):
    items = release["assets"]
    if len({a["name"] for a in items}) != len(items):
        raise RuntimeError("Duplicate release asset names")
    return {a["name"]: a for a in items}


def digest(p):
    return hashlib.file_digest(p.open("rb"), "sha256").hexdigest()


def info(p):
    return {"size": p.stat().st_size, "digest": "sha256:" + digest(p)}


def matches(a, expected):
    return a.get("state") == "uploaded" and all(a.get(k) == v for k, v in expected.items())


def header(r):
    if r["id"] != RID or r["tag_name"] != TAG or r["draft"] or not r["prerelease"]:
        raise RuntimeError("Unexpected v0.1 state")
    if api("releases/latest")["id"] != LATEST:
        raise RuntimeError("Latest release changed")


def old_release():
    r = api(f"releases/{RID}")
    header(r)
    a = asset_meta(r)
    if set(a) != set(OLD):
        raise RuntimeError("Release assets changed since authorization")
    for name, (id_, size, sha) in OLD.items():
        if not matches(a[name], {"id": id_, "size": size, "digest": "sha256:" + sha}):
            raise RuntimeError(f"Original release asset changed: {name}")
    if MARKER in (r.get("body") or ""):
        raise RuntimeError("GMST update already present")
    return r


def validate_new():
    if {p.name for p in ROOT.iterdir() if p.is_file()} != set(OLD):
        raise RuntimeError("Unexpected candidate file names")
    out = {n: info(ROOT / n) for n in OLD}
    if out["PATCHER-LICENSE.txt"] != {"size": OLD["PATCHER-LICENSE.txt"][1],
                                      "digest": "sha256:" + OLD["PATCHER-LICENSE.txt"][2]}:
        raise RuntimeError("License changed unexpectedly")
    sums = {}
    for line in (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        m = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_.-]+)", line)
        if not m or m[2] in sums:
            raise RuntimeError("Invalid SHA256SUMS")
        sums[m[2]] = "sha256:" + m[1]
    if sums != {n: out[n]["digest"] for n in OLD if n != "SHA256SUMS.txt"}:
        raise RuntimeError("Candidate checksum mismatch")
    if any(not out[n]["size"] for n in OLD):
        raise RuntimeError("Empty candidate file")
    return out


def backup():
    r = old_release()
    validate_new()
    BACKUP.mkdir(exist_ok=False)
    gh("release", "download", TAG, "--repo", REPO, "--dir", str(BACKUP))
    for name, (_, size, sha) in OLD.items():
        if info(BACKUP / name) != {"size": size, "digest": "sha256:" + sha}:
            raise RuntimeError(f"Original backup verification failed: {name}")
    (BACKUP / "release.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    print("Original release assets downloaded and hash verified.")


def rename(id_, name):
    r = api(f"releases/assets/{id_}", "--method", "PATCH", "-f", "name=" + name)
    if r["id"] != id_ or r["name"] != name:
        raise RuntimeError("Unexpected asset rename result")


def delete(id_):
    gh("api", f"repos/{REPO}/releases/assets/{id_}", "--method", "DELETE")


def set_body(body):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "body.json"
        p.write_text(json.dumps({"body": body}, ensure_ascii=False), encoding="utf-8")
        r = api(f"releases/{RID}", "--method", "PATCH", "--input", str(p))
    if r["id"] != RID or r.get("body") != body:
        raise RuntimeError("Unexpected release notes update")


def verify_canonical(out, body, expected_names):
    r = api(f"releases/{RID}")
    header(r)
    a = asset_meta(r)
    if set(a) != set(expected_names) or r.get("body") != body:
        raise RuntimeError("Unexpected release files or notes after replacement")
    for n, meta in out.items():
        if not matches(a[n], meta):
            raise RuntimeError(f"Published asset verification failed: {n}")
    return r


def publish():
    original = old_release()
    saved = json.loads((BACKUP / "release.json").read_text(encoding="utf-8"))
    if saved.get("body") != original.get("body"):
        raise RuntimeError("Release notes changed during backup")
    for name, (_, size, sha) in OLD.items():
        if info(BACKUP / name) != {"size": size, "digest": "sha256:" + sha}:
            raise RuntimeError("Backup missing or changed")
    out = validate_new()
    manifest = {"source": SOURCE, "gmst": GMST, "count": 1315, "assets": out}
    body = original["body"].replace(
        "소스는 태그의 tools/esm-ko에 있습니다.",
        f"GMST 통합 패처 소스: [고정 커밋](https://github.com/{REPO}/tree/{SOURCE}/tools/esm-ko)."
    )
    body += ("\n\n## GMST 보충 번역 통합\n"
             "- New Vegas ESM 번역 선택 시 원본에 없는 문자열 GMST 1,315개를 "
             "UTF-8 Data/Strings/FalloutNV.esm.GMST.json으로 함께 설치합니다.\n"
             "- NVForever의 네이티브 NVSD 지원을 이용합니다. 공식 한국어 번역과 용어를 통일했고 "
             "충돌 후보 2개는 제외했습니다. 대상 ESM 충돌 검사는 설치 전에 수행합니다.\n"
             "- Fallout 3 및 TTW 번역 방식은 그대로입니다. Windows/Linux 회귀 테스트 및 "
             "내장 번역 자료 바이트 검증을 통과했습니다. 실제 게임 내 표시 검증은 미실시입니다.\n"
             f"- GMST JSON SHA-256: {GMST}\n"
             + MARKER + json.dumps(manifest, ensure_ascii=True, separators=(",", ":")) + " -->\n")
    # Nothing is deleted until the replacement is fully verified.
    tempnames = {n: n + ".gmst-new-" + RUN for n in CHANGED}
    backups = {n: n + ".gmst-old-" + RUN for n in CHANGED}
    staged = {}
    swapped = False
    try:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            for name in CHANGED:
                shutil.copyfile(ROOT / name, p / tempnames[name])
            gh("release", "upload", TAG, "--repo", REPO, *[str(p / tempnames[n]) for n in CHANGED])
        r = api(f"releases/{RID}")
        header(r)
        a = asset_meta(r)
        if set(a) != set(OLD) | set(tempnames.values()) or r.get("body") != original["body"]:
            raise RuntimeError("Release changed while staging")
        for n in CHANGED:
            item = a[tempnames[n]]
            if not matches(item, out[n]):
                raise RuntimeError(f"Staged asset hash mismatch: {n}")
            staged[n] = item["id"]
        for n, (id_, size, sha) in OLD.items():
            if not matches(a[n], {"id": id_, "size": size, "digest": "sha256:" + sha}):
                raise RuntimeError("Original asset changed while staging")
        for n in CHANGED:
            rename(OLD[n][0], backups[n])
            rename(staged[n], n)
        set_body(body)
        verify_canonical(out, body, set(OLD) | set(backups.values()))
        swapped = True
    except BaseException:
        # Recover by immutable asset IDs, never clobber unrelated files.
        try:
            r = api(f"releases/{RID}")
            byid = {a["id"]: a for a in r["assets"]}
            for n in CHANGED:
                if n in staged and byid.get(staged[n], {}).get("name") == n:
                    rename(staged[n], tempnames[n])
                if byid.get(OLD[n][0], {}).get("name") == backups[n]:
                    rename(OLD[n][0], n)
            if r.get("body") == body:
                set_body(original["body"])
            current = asset_meta(api(f"releases/{RID}"))
            for n in CHANGED:
                item = current.get(tempnames[n])
                if item and matches(item, out[n]):
                    delete(item["id"])
            old_release()
            print("Rollback verified; original release preserved.")
        except BaseException as rollback_error:
            print("Rollback incomplete; original asset backup artifact retained:", rollback_error, file=sys.stderr)
        raise
    if not swapped:
        raise RuntimeError("Replacement not verified")
    for n in CHANGED:
        delete(OLD[n][0])
    final = verify_canonical(out, body, OLD)
    print("Updated existing prerelease:", final["html_url"])
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"backup", "publish"}:
        raise SystemExit("Usage: replace_gmst_release.py backup|publish")
    {"backup": backup, "publish": publish}[sys.argv[1]]()
