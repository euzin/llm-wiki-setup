#!/usr/bin/env python3
"""pages/ 본문에 나온 사람 이름을 사람 분류(config/categories.json 에서 role 이 people 인 분류) 페이지 링크로 바꾼다.

    python3 bin/link_people.py                 요약 출력
    python3 bin/link_people.py --show 30       바뀔 줄 30개까지 before/after 로 출력
    python3 bin/link_people.py --scope section 절(## / ###)마다 첫 등장 1회 (기본: page, 페이지당 1회)
    python3 bin/link_people.py --name 홍길동    특정 사람만
    python3 bin/link_people.py --page pages/projects/2026_예시.md

기본은 dry-run(파일을 쓰지 않음). --apply 를 주면 pages/ 를 고치고 log.md 에 건수를 남긴다(백업 없음, 바뀐 것이 없으면 log 도 쓰지 않는다).
직책이 공백 없이 붙은 경우(홍길동팀장)도 이름 부분만 링크한다.

이름 사전: 사람 분류 디렉토리의 *.md 중 frontmatter 가 `type: person` 이고 파일명에 `_` 가 없는 것.
링크하지 않는 곳: frontmatter, 코드블록, 인라인 코드, 제목(#), 인용(>), 기존 링크 텍스트·URL.
이름 경계: 앞이 한글이 아니고, 뒤가 한글이 아니거나 조사(이/가/은/는/을/를/님/과/와/의/에게/도/로 …)로 시작해야 한다.
"""
import argparse
import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wikiconf  # noqa: E402

WIKI = wikiconf.WIKI
PAGES = wikiconf.PAGES
_CAT = wikiconf.category_by_role("people")
PEOPLE_DIR = _CAT["dir"] if _CAT and _CAT.get("dir") else ""
PEOPLE = os.path.join(PAGES, PEOPLE_DIR) if PEOPLE_DIR else ""

TITLES = ["팀장", "셀장", "실장", "파트장", "본부장", "리더", "책임", "선임", "수석", "매니저", "프로", "사원", "대리", "과장", "차장", "부장", "이사", "씨"]
PARTICLES = TITLES + ["에게", "한테", "께서", "이랑", "으로", "이", "가", "은", "는", "을", "를", "님", "과", "와", "의", "도", "로", "만", "께", "랑"]
PROTECT_RES = [
    re.compile(r"`[^`]*`"),                    # 인라인 코드
    re.compile(r"\[[^\]]*\]\([^)]*\)"),        # markdown 링크 전체
    re.compile(r"<[^>]+>"),                    # html 태그
    re.compile(r"https?://\S+"),               # URL
]
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s")
SECTION_RE = re.compile(r"^\s{0,3}#{2,3}\s")


def load_names():
    names = []
    for fn in sorted(os.listdir(PEOPLE)):
        if not fn.endswith(".md") or "_" in fn:
            continue
        with open(os.path.join(PEOPLE, fn), encoding="utf-8") as f:
            head = f.read(600)
        if re.search(r"^type:\s*person\b", head, re.M):
            names.append(fn[:-3])
    return names


def build_name_re(names):
    alt = "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True))
    part = "|".join(PARTICLES)
    return re.compile(r"(?<![가-힣A-Za-z0-9])(" + alt + r")(?:(?![가-힣])|(?=(?:" + part + r")))")


def mask(line):
    """링크하지 않을 구간을 같은 길이의 \\x00 으로 덮는다."""
    for rx in PROTECT_RES:
        line = rx.sub(lambda m: "\x00" * len(m.group(0)), line)
    return line


def scan_page(path, name_re, only_name=None, scope="page"):
    """반환: (hits, already, plain_total)
    hits: [(lineno, name, before, after)] 링크를 걸 첫 등장
    already: 이미 people 링크가 있는 이름 집합
    plain_total: 링크 없는 등장 총수(이름별)
    """
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    self_name = os.path.splitext(os.path.basename(path))[0] if os.path.dirname(path) == PEOPLE else None
    text = "\n".join(lines)
    already = set(re.findall(r"\]\((?:[./]*%s/)?([^/)]+)\.md\)" % re.escape(PEOPLE_DIR), text))

    i = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() == "---":
                i = j + 1
                break

    hits = []
    new_lines = list(lines)
    plain_total = defaultdict(int)
    seen = set(already)
    in_code = False
    for idx in range(i, len(lines)):
        line = lines[idx]
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if scope == "section" and SECTION_RE.match(line):
            seen = set(already)
        if HEADING_RE.match(line) or line.lstrip().startswith(">"):
            continue
        masked = mask(line)
        out = []
        pos = 0
        changed = False
        for m in name_re.finditer(masked):
            nm = m.group(1)
            if nm == self_name or (only_name and nm != only_name):
                continue
            plain_total[nm] += 1
            if nm in seen:
                continue
            seen.add(nm)
            rel = os.path.relpath(os.path.join(PEOPLE, nm + ".md"), os.path.dirname(path))
            out.append(line[pos:m.start(1)])
            out.append("[%s](%s)" % (nm, rel))
            pos = m.end(1)
            changed = True
            hits.append((idx + 1, nm, line, None))
        if changed:
            out.append(line[pos:])
            new = "".join(out)
            new_lines[idx] = new
            # 같은 줄의 hit 에 after 를 채운다
            n_line = sum(1 for h in hits if h[0] == idx + 1)
            for k in range(len(hits) - n_line, len(hits)):
                ln, nm, before, _ = hits[k]
                hits[k] = (ln, nm, before, new)
    return hits, already, plain_total, new_lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scope", choices=["page", "section"], default="page")
    ap.add_argument("--name")
    ap.add_argument("--page", help="WIKI 기준 상대경로 한 파일만")
    ap.add_argument("--apply", action="store_true", help="pages/ 를 실제로 수정하고 log.md 에 기록")
    ap.add_argument("--show", type=int, default=0, help="before/after 를 보여 줄 줄 수")
    args = ap.parse_args()

    if not PEOPLE or not os.path.isdir(PEOPLE):
        print("사람 분류(role: people)가 없다. 건너뜀")
        return 0
    names = load_names()
    if not names:
        print("사람 페이지가 없다. 건너뜀")
        return 0
    name_re = build_name_re(names)

    if args.page:
        files = [os.path.join(WIKI, args.page)]
    else:
        files = []
        for root, _, fns in os.walk(PAGES):
            files += [os.path.join(root, f) for f in fns if f.endswith(".md")]
        files.sort()

    per_name_pages = defaultdict(set)     # 새 링크가 붙을 페이지
    per_name_links = defaultdict(int)     # 새 링크 수
    per_name_already = defaultdict(set)   # 이미 링크된 페이지
    per_name_plain = defaultdict(int)     # 링크 없는 등장 총수
    per_dir = defaultdict(lambda: [0, 0])  # 디렉토리별 [페이지 수, 링크 수]
    shown = 0
    sample = []
    changed_pages = 0

    for p in files:
        hits, already, plain, new_lines = scan_page(p, name_re, args.name, args.scope)
        rel = os.path.relpath(p, WIKI)
        if args.apply and hits:
            with open(p, "w", encoding="utf-8") as f:
                f.write("\n".join(new_lines))
        for nm in already:
            per_name_already[nm].add(rel)
        for nm, c in plain.items():
            per_name_plain[nm] += c
        if hits:
            changed_pages += 1
            d = os.path.relpath(os.path.dirname(p), PAGES)
            per_dir[d][0] += 1
            per_dir[d][1] += len(hits)
            for ln, nm, before, after in hits:
                per_name_pages[nm].add(rel)
                per_name_links[nm] += 1
                if shown < args.show:
                    sample.append((rel, ln, before, after))
                    shown += 1

    print("# link_people %s (scope=%s)" % ("APPLY" if args.apply else "dry-run, 파일을 쓰지 않음", args.scope))
    print("사람 페이지 %d명, 검사 %d개 페이지" % (len(names), len(files)))
    print("링크가 붙을 페이지 %d개, 새 링크 %d개\n" % (changed_pages, sum(per_name_links.values())))

    print("## 이름별")
    print("%-8s %8s %8s %10s %12s" % ("이름", "새링크", "대상페이지", "이미링크됨", "평문등장총수"))
    for nm in names:
        if args.name and nm != args.name:
            continue
        print("%-8s %8d %8d %10d %12d" % (nm, per_name_links[nm], len(per_name_pages[nm]),
                                            len(per_name_already[nm]), per_name_plain[nm]))

    print("\n## 디렉토리별")
    print("%-12s %8s %8s" % ("디렉토리", "페이지", "새링크"))
    for d, (pg, ln) in sorted(per_dir.items()):
        print("%-12s %8d %8d" % (d, pg, ln))

    if sample:
        print("\n## 변경 예시 (%d줄)" % len(sample))
        for rel, ln, before, after in sample:
            print("\n%s:%d" % (rel, ln))
            print("- " + before.strip()[:240])
            print("+ " + after.strip()[:240])
    if args.apply and links_total(per_name_links):
        write_log(changed_pages, sum(per_name_links.values()), per_name_links, args.scope)
    return 0


def links_total(d):
    return sum(d.values())


def write_log(pages, links, per_name, scope):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    detail = ", ".join("%s %d" % (n, c) for n, c in sorted(per_name.items(), key=lambda x: -x[1]) if c)
    entry = ("### %s 사람 링크 일괄 적용\n"
             "- bin/link_people.py --apply (scope=%s): pages %d개에 새 링크 %d개. 이름이 사람 페이지로 연결되도록 첫 등장 1회를 markdown 링크로 바꿨다. 백업 없음.\n"
             "- 이름별: %s\n\n") % (now, scope, pages, links, detail)
    path = os.path.join(WIKI, "log.md")
    with open(path, encoding="utf-8") as f:
        t = f.read()
    marker = "## 실행 기록\n"
    i = t.find(marker)
    if i < 0:
        t += "\n" + marker + "\n" + entry
    else:
        j = i + len(marker)
        t = t[:j] + "\n" + entry.rstrip("\n") + "\n" + t[j:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(t)


if __name__ == "__main__":
    sys.exit(main())
