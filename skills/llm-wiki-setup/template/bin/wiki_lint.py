#!/usr/bin/env python3
"""wiki 점검(읽기 전용). pages/, raw/ 는 수정하지 않는다.

    python3 bin/wiki_lint.py            점검하고 .state/lint.json, open_questions.md 를 쓴다
    python3 bin/wiki_lint.py --check    파일을 쓰지 않고 요약만 출력한다

점검: 깨진 링크, frontmatter 누락(title, type, updated, summary, sources), 고아 페이지, 페이지 크기 상한,
어느 분류에도 속하지 않는 페이지, 분류와 type 이 다른 페이지, 금지 정보(비밀정보·주민번호·전화번호·개인 평가 문구), 확인 필요 항목.
index.md 와 index_brief.md 는 `python3 bin/wikictl.py index` 가 만든다.
run_ingest.sh 가 대시보드 생성 직전에 실행한다. 실패해도 수집 결과에는 영향이 없다.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wikiconf  # noqa: E402

WIKI = wikiconf.WIKI
sys.path.insert(0, os.path.join(WIKI, "dashboard"))
import build  # noqa: E402  (collect_docs, link_analysis 를 재사용한다)

MAX_PAGE_KB = wikiconf.profile()["max_page_kb"]
REQUIRED_FM = ["title", "type", "updated", "summary"]

SECRET_RES = [
    ("주민번호", re.compile(r"\b\d{6}-[1-4]\d{6}\b")),
    ("휴대전화", re.compile(r"\b01[016789]-\d{3,4}-\d{4}\b")),
    ("AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
# 개인 평가·보상 문구. "옮기지 않았다" 처럼 제외했다고 적은 줄은 위반이 아니다.
PERSONAL_RE = re.compile(r"(개인|사전) ?평가|평가 ?(등급|코멘트)|연봉|성과급|인센티브|징계")
NEGATION_RE = re.compile(r"않|제외|없|금지|옮기지|기록하지")

UNRESOLVABLE_RE = re.compile(r"원문에 (없|적혀 있지 않|풀이가 없|풀이 없)|원문만으로는|알 수 없|확인되지 않|기록 없음|기록이 없")


def page_text(rel):
    with open(os.path.join(WIKI, rel), encoding="utf-8") as f:
        return f.read()


def frontmatter_missing(text, single_file=False):
    meta, _ = build.parse_frontmatter(text)
    missing = [k for k in REQUIRED_FM if not meta.get(k)]
    # 용어집처럼 한 파일로 된 분류는 처음에 비어 있으므로 sources 를 요구하지 않는다.
    if not meta.get("sources") and not single_file:
        missing.append("sources")
    return missing


def open_questions(docs):
    """각 페이지의 '> 확인 필요:' 블록(연속된 인용 줄)과 본문 중간의 '확인 필요' 줄을 모은다."""
    rows = []
    for d in docs.values():
        if d["kind"] != "page":
            continue
        for i, line in enumerate(d["body"].splitlines(), 1):
            if "확인 필요" not in line:
                continue
            text = re.sub(r"^\s*>\s*", "", line).strip()
            rows.append({
                "path": d["path"], "title": d["title"], "type": d["type"], "line": i,
                "text": text[:300],
                "kind": "원문에 없음" if UNRESOLVABLE_RE.search(text) else "판단 필요",
            })
    return rows


def forbidden(docs):
    hits = []
    for d in docs.values():
        if d["kind"] not in ("page", "raw"):
            continue
        for i, line in enumerate(d["body"].splitlines(), 1):
            for name, rx in SECRET_RES:
                if rx.search(line):
                    hits.append({"path": d["path"], "line": i, "rule": name})
            if d["kind"] == "page" and PERSONAL_RE.search(line) and not NEGATION_RE.search(line):
                hits.append({"path": d["path"], "line": i, "rule": "개인 평가·보상 문구 후보"})
    return hits


def render_open_questions(rows):
    unres = [r for r in rows if r["kind"] == "원문에 없음"]
    need = [r for r in rows if r["kind"] == "판단 필요"]
    out = ["# open_questions", "",
           "자동 생성(bin/wiki_lint.py). 수정하지 않는다. 각 페이지의 `확인 필요` 표시를 모았다. 해소하려면 해당 페이지의 표시를 지우고 \"이력\"에 날짜와 근거를 남긴다.",
           "", f"- 판단 필요(원문들이 서로 다르거나 추정): {len(need)}건",
           f"- 원문에 없음(새 소스가 나오기 전에는 해소 어려움): {len(unres)}건", ""]
    for title, items in (("판단 필요", need), ("원문에 없음", unres)):
        out += [f"## {title}", ""]
        cur = None
        for r in sorted(items, key=lambda r: (r["type"] or "", r["path"], r["line"])):
            if r["path"] != cur:
                cur = r["path"]
                out.append(f"### [{r['title']}]({r['path']}) ({r['type']})")
            out.append(f"- L{r['line']}: {r['text']}")
        out.append("")
    return "\n".join(out)


def main():
    check_only = "--check" in sys.argv
    docs = build.collect_docs()
    broken = build.link_analysis(docs)
    pages = [d for d in docs.values() if d["kind"] == "page" and not os.path.basename(d["path"]).startswith("_")]
    fm_missing = []
    for d in pages:
        cat = wikiconf.category_of(d["path"])
        miss = frontmatter_missing(page_text(d["path"]), bool(cat and cat.get("file")))
        if miss:
            fm_missing.append({"path": d["path"], "missing": miss})
    big = sorted(({"path": d["path"], "kb": round(os.path.getsize(os.path.join(WIKI, d["path"])) / 1024, 1)}
                  for d in pages if os.path.getsize(os.path.join(WIKI, d["path"])) > MAX_PAGE_KB * 1024),
                 key=lambda x: -x["kb"])
    orphans = sorted(d["path"] for d in pages if not [s for s in d["in"] if s != "index.md"])
    oq = open_questions(docs)
    forb = forbidden(docs)

    lint = {
        "pages": len(pages),
        "broken_links": broken,
        "not_in_index": [],
        "index_dangling": [],
        "unclassified": sorted(d["path"] for d in pages if not wikiconf.category_of(d["path"])),
        "type_mismatch": sorted(d["path"] for d in pages if wikiconf.category_of(d["path"])
                                and d["type"] != wikiconf.category_of(d["path"])["type"]),
        "frontmatter_missing": fm_missing,
        "orphans": orphans,
        "oversized": {"limit_kb": MAX_PAGE_KB, "pages": big},
        "forbidden": forb,
        "open_questions": {
            "total": len(oq),
            "pages": len({r["path"] for r in oq}),
            "need_judgement": sum(1 for r in oq if r["kind"] == "판단 필요"),
            "not_in_source": sum(1 for r in oq if r["kind"] == "원문에 없음"),
            "items": [[r["path"], r["title"], r["line"], r["kind"], r["text"][:200]] for r in oq],
        },
    }
    print(f"페이지 {lint['pages']} / 깨진 링크 {len(broken)} / 미분류 {len(lint['unclassified'])} / "
          f"type 불일치 {len(lint['type_mismatch'])} / frontmatter 누락 {len(fm_missing)} / 고아 {len(orphans)} / "
          f"{MAX_PAGE_KB}KB 초과 {len(big)} / 금지 정보 후보 {len(forb)} / "
          f"확인 필요 {len(oq)}건(판단 필요 {lint['open_questions']['need_judgement']}, 원문에 없음 {lint['open_questions']['not_in_source']})")
    if check_only:
        return 0
    os.makedirs(os.path.join(WIKI, ".state"), exist_ok=True)
    with open(os.path.join(WIKI, ".state", "lint.json"), "w", encoding="utf-8") as f:
        json.dump(lint, f, ensure_ascii=False, indent=1)
    with open(os.path.join(WIKI, "open_questions.md"), "w", encoding="utf-8") as f:
        f.write(render_open_questions(oq))
    return 0


if __name__ == "__main__":
    sys.exit(main())
