#!/usr/bin/env python3
"""로컬 파일 소스(local_docs, inbox)의 wiki 반영 여부를 .state/manifest.tsv 로 추적한다.

    python3 bin/manifest.py pending                       반영이 필요한 파일(new / changed / partial)
    python3 bin/manifest.py mark <이름/상대경로> done      파일 전체를 반영했다고 기록
    python3 bin/manifest.py mark <이름/상대경로> partial:<줄번호>   해당 줄까지 반영했다고 기록
    python3 bin/manifest.py roots                         추적하는 디렉토리 목록

추적 대상
    local_docs  config/sources.json 의 local_docs.params.paths 에 적은 디렉토리의 .md, .txt
                항목 형식: {"name": "ref_docs", "path": "~/docs/ref", "exclude": ["origin/*"]}
    inbox       wiki 의 inbox/ 디렉토리(짧은 메모). 이름은 inbox

파일은 `이름/디렉토리 기준 상대경로` 로 부른다(예: ref_docs/team_plans/2026.md, inbox/2026-12-03.md).
wiki 페이지의 sources 에도 이 표기를 쓴다.

manifest.tsv 열: 경로 \t mtime(epoch) \t size(bytes) \t 상태 \t 기록시각 \t 기록 당시 줄수
changed 로 나온 파일은 "이전 줄수" 열을 보고, 뒤에 덧붙은 파일이면 그 줄 다음부터 읽는다.
"""
import fnmatch
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wikiconf  # noqa: E402

MAN = os.path.join(wikiconf.STATE, "manifest.tsv")
EXTS = (".md", ".txt")


def roots():
    """[(이름, 절대경로, exclude 목록)]"""
    out = []
    s = wikiconf.source("local_docs")
    if s and s["enabled"]:
        for item in s["params"].get("paths", []):
            path = os.path.abspath(os.path.expanduser(item["path"]))
            out.append((item.get("name") or os.path.basename(path), path, item.get("exclude", [])))
    s = wikiconf.source("inbox")
    if s and s["enabled"]:
        out.append(("inbox", os.path.join(wikiconf.WIKI, "inbox"), ["README.md"]))
    return out


def list_files():
    """{표기 경로: 절대경로}"""
    found = {}
    wiki = wikiconf.WIKI + os.sep
    for name, base, exclude in roots():
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for fn in files:
                full = os.path.join(root, fn)
                if not fn.endswith(EXTS) or fn.startswith("."):
                    continue
                # wiki 자신은 소스가 아니다(inbox 만 예외).
                if name != "inbox" and full.startswith(wiki):
                    continue
                rel = os.path.relpath(full, base)
                if any(fnmatch.fnmatch(rel, pat) for pat in exclude):
                    continue
                found["%s/%s" % (name, rel)] = full
    return found


def load():
    rows = {}
    if os.path.exists(MAN):
        with open(MAN, encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) >= 5:
                    c += [""] * (6 - len(c))
                    rows[c[0]] = c
    return rows


def count_lines(path):
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def pending():
    """[{path, size, lines, status, prev_lines}]"""
    rows = load()
    out = []
    for key, full in sorted(list_files().items()):
        st = os.stat(full)
        cur = {"path": key, "size": st.st_size, "lines": count_lines(full), "status": "new", "prev_lines": ""}
        e = rows.get(key)
        if e:
            if e[1] != str(int(st.st_mtime)) or e[2] != str(st.st_size):
                cur["status"] = "changed"
                cur["prev_lines"] = e[3].split(":", 1)[1] if e[3].startswith("partial:") else e[5]
            elif e[3] != "done":
                cur["status"] = e[3]
            else:
                continue
        out.append(cur)
    return out


def mark(key, status):
    if status != "done" and not (status.startswith("partial:") and status[8:].isdigit()):
        sys.exit("상태는 done 또는 partial:<줄번호>")
    files = list_files()
    if key not in files:
        sys.exit("추적 대상이 아니다: %s (python3 bin/manifest.py pending 의 경로 표기를 쓴다)" % key)
    st = os.stat(files[key])
    rows = load()
    rows[key] = [key, str(int(st.st_mtime)), str(st.st_size), status,
                 time.strftime("%Y-%m-%dT%H:%M:%S%z"), str(count_lines(files[key]))]
    os.makedirs(wikiconf.STATE, exist_ok=True)
    tmp = MAN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for k in sorted(rows):
            f.write("\t".join(rows[k]) + "\n")
    os.replace(tmp, MAN)
    print("기록: %s -> %s" % (key, status))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "pending":
        print("경로\t크기(bytes)\t줄수\t상태\t이전 줄수")
        for p in pending():
            print("%s\t%s\t%s\t%s\t%s" % (p["path"], p["size"], p["lines"], p["status"], p["prev_lines"]))
    elif cmd == "mark" and len(sys.argv) == 4:
        mark(sys.argv[2], sys.argv[3])
    elif cmd == "roots":
        for name, base, exclude in roots():
            print("%s\t%s\t%s" % (name, base, ",".join(exclude)))
    else:
        sys.stderr.write(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except wikiconf.ConfigError as e:
        sys.exit(str(e))
