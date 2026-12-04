#!/usr/bin/env python3
"""wiki 대시보드 생성기.

wiki 디렉토리(pages/, raw/, index.md, log.md, config/, .state/manifest.tsv,
.state/github_events.tsv, raw/**/*_notion_pages.tsv)를 읽어 dashboard/index.html 한 파일로 만든다. 외부 서버·CDN 을 쓰지 않는다.

    python3 dashboard/build.py

로컬 문서 소스의 원문은 HTML 에 넣지 않는다. 분류·소스 설정은 "설정" 탭에 읽기 전용으로 나온다.
"""
import json
import os
import re
import subprocess
import sys
import time
from urllib.parse import unquote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "bin"))
import wikiconf  # noqa: E402
import manifest  # noqa: E402
import wikictl  # noqa: E402

WIKI = wikiconf.WIKI
OUT = os.path.join(HERE, "index.html")
TEMPLATE = os.path.join(HERE, "template.html")

META_DOCS = ["index.md", "log.md", "todo.md", "CLAUDE.md", "config/sources.md", "config/local_rules.md",
             "rules/classify.md"] + [s["rule"] for s in wikiconf.sources(True)]


def role_dir(role):
    c = wikiconf.category_by_role(role)
    return c["dir"] if c and c.get("dir") else None
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_frontmatter(text):
    meta = {"sources": []}
    if not text.startswith("---\n"):
        return meta, text
    end = text.find("\n---", 4)
    if end < 0:
        return meta, text
    key = None
    for line in text[4:end].split("\n"):
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            val = re.sub(r"\s+#.*$", "", m.group(2)).strip()
            if key != "sources":
                meta[key] = val
        elif key == "sources" and line.strip().startswith("- "):
            meta["sources"].append(line.strip()[2:].strip())
    body = text[end + 4:].lstrip("\n")
    return meta, body


def iso(epoch):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(epoch))


def collect_docs():
    docs = {}

    def add(rel, kind):
        full = os.path.join(WIKI, rel)
        text = read(full)
        meta, body = parse_frontmatter(text)
        title = meta.get("title")
        m = re.match(r"^# +(.+)\n", body)
        if m:
            if not title:
                title = m.group(1).strip()
            body = body[m.end():].lstrip("\n")
        docs[rel] = {
            "path": rel,
            "kind": kind,  # page | meta | raw
            "type": meta.get("type") if kind == "page" else kind,
            "title": title or os.path.basename(rel),
            "updated": meta.get("updated", ""),
            "sources": meta["sources"],
            "body": body,
            "mtime": int(os.path.getmtime(full)),
            "warn": len(re.findall(r"확인 필요", body)) if kind == "page" else 0,
        }

    for root, _, files in os.walk(os.path.join(WIKI, "pages")):
        for fn in files:
            if fn.endswith(".md"):
                add(os.path.relpath(os.path.join(root, fn), WIKI), "page")
    for fn in META_DOCS:
        if os.path.exists(os.path.join(WIKI, fn)):
            add(fn, "meta")
    for root, _, files in os.walk(os.path.join(WIKI, "raw")):
        for fn in files:
            if fn.endswith(".md"):
                add(os.path.relpath(os.path.join(root, fn), WIKI), "raw")
    for d in docs.values():
        if d["kind"] == "page" and not d["type"]:
            c = wikiconf.category_of(d["path"])
            d["type"] = c["type"] if c else "etc"
    return docs


def link_analysis(docs):
    broken = []
    for d in docs.values():
        out = []
        base = os.path.dirname(d["path"])
        for url in LINK_RE.findall(d["body"]):
            if re.match(r"^(https?:|mailto:|#)", url):
                continue
            target = os.path.normpath(os.path.join(base, unquote(url.split("#")[0])))
            if target in docs:
                if target != d["path"] and target not in out:
                    out.append(target)
            elif d["kind"] == "page" and not os.path.exists(os.path.join(WIKI, target)):
                broken.append({"from": d["path"], "to": url})
        d["out"] = out
    inbound = {p: [] for p in docs}
    for d in docs.values():
        for t in d["out"]:
            inbound[t].append(d["path"])
    for d in docs.values():
        d["in"] = sorted(inbound[d["path"]])
    return broken


def manifest_status():
    rows = []
    path = os.path.join(WIKI, ".state", "manifest.tsv")
    if os.path.exists(path):
        for line in read(path).splitlines():
            c = line.split("\t")
            if len(c) >= 5:
                rows.append({"path": c[0], "size": int(c[2]), "status": c[3], "at": c[4]})

    try:
        pending = [{k: str(v) for k, v in p.items()} for p in manifest.pending()]
        tracked = [{"name": n, "path": p} for n, p, _ in manifest.roots()]
    except Exception as e:  # 실패해도 대시보드는 만든다
        print(f"manifest pending 실패: {e}", file=sys.stderr)
        pending, tracked = None, []
    return {"rows": rows, "pending": pending, "unconverted": [], "roots": tracked}


def parse_log(docs):
    entries = []
    cur = None
    for line in docs["log.md"]["body"].splitlines() if "log.md" in docs else []:
        m = re.match(r"^### +(.+)$", line)
        if m:
            cur = {"title": m.group(1).strip(), "items": []}
            entries.append(cur)
            continue
        m = re.match(r"^- ([^:]{1,20}): (.*)$", line)
        if cur is not None and m:
            cur["items"].append([m.group(1), m.group(2)])
    return entries


def classify_failure(text):
    """bin/run_ingest.sh 의 classify_failure 와 같은 기준으로 실패 사유를 한 단어로 판정한다."""
    if re.search(r"Failed to authenticate|time limit|claude auth login|setup-token|not logged in", text, re.I):
        return "인증 만료"
    if re.search(r"couldn't reach|could not connect|ENOTFOUND|ECONNREFUSED|network", text, re.I):
        return "네트워크 연결 실패"
    if re.search(r"(?m)^INGEST_FAIL", text):
        return "수집 절차 실패(INGEST_FAIL)"
    return "INGEST_OK 없음(비정상 종료)"


def run_health(raw_sources):
    """.state/logs/<실행ID>.log 를 읽어 실행별 성공·실패, 사유, 소요 시간, 시도 횟수를 만든다.
    수동 실행(log.md 의 '수동:' 항목)은 .state/logs 에 로그가 없으므로 포함되지 않는다."""
    logdir = os.path.join(WIKI, ".state", "logs")
    runs = []
    if not os.path.isdir(logdir):
        return runs
    for name in sorted(os.listdir(logdir)):
        m = re.match(r"^(\d{4}-\d{2}-\d{2}_\d{4})\.log$", name)
        if not m:
            continue
        text = read(os.path.join(logdir, name))
        ok = bool(re.search(r"(?m)^INGEST_OK", text))
        head = re.search(r"구간 (\S+) ~ (\S+)", text)
        end = re.findall(r"=== 종료 rc=(\d+) (\S+)", text)
        attempts = len(re.findall(r"=== \S+ 시작", text))
        runs.append({
            "id": m.group(1),
            "ok": ok,
            "reason": "" if ok else classify_failure(text),
            "from": head.group(1) if head else "",
            "to": head.group(2) if head else "",
            "attempts": attempts,
            "rc": int(end[-1][0]) if end else None,
            "sources": sorted(raw_sources.get(m.group(1), [])),
        })
    return runs


def load_lint():
    """bin/wiki_lint.py 가 쓴 .state/lint.json. 없으면 None."""
    p = os.path.join(WIKI, ".state", "lint.json")
    try:
        return json.loads(read(p))
    except (OSError, ValueError):
        return None


def followups(docs):
    """열려 있는 후속 조치: todo.md 의 진행 중·대기, GitHub 알림 페이지의 '대응 필요' 중 끝나지 않은 줄."""
    todo = []
    p = os.path.join(WIKI, "todo.md")
    if os.path.exists(p):
        sec = ""
        for line in read(p).splitlines():
            if line.startswith("## "):
                sec = line[3:].strip()
            elif sec in ("진행 중", "대기") and line.startswith("- [ ]"):
                todo.append({"section": sec, "text": line[5:].strip()})
    gh = []
    gdir = role_dir("github_digest")
    for path, d in sorted(docs.items()):
        if not gdir or not re.match(r"^pages/%s/\d{4}-\d{2}\.md$" % re.escape(gdir), path):
            continue
        sec = ""
        for line in d["body"].splitlines():
            if line.startswith("## "):
                sec = line[3:].strip()
            elif sec == "대응 필요" and line.startswith("- "):
                t = line[2:].strip()
                if "(완료" in t or re.match(r"^없", t):
                    continue
                gh.append({"path": path, "text": t})
    return {"todo": todo, "github": gh}


GH_KINDS = ["commit", "pr_open", "pr_merge", "pr_close", "review", "review_comment", "comment",
            "issue_open", "issue_close"]
ACCOUNT_RE = re.compile(r"[a-z][a-z0-9]*\.[a-z0-9]+")


def github_activity(docs):
    """.state/github_events.tsv(bin/github_activity.py 가 쓴다)를 사람 이름으로 묶어 넘긴다.

    사람 판정 순서: bin/github_users.tsv 의 별칭(사내 계정, login, 작성자 이름) → 사내 계정 → login → 작성자 이름.
    """
    path = os.path.join(WIKI, ".state", "github_events.tsv")
    if not os.path.exists(path):
        return None
    src = wikiconf.source("github") or {"params": {}}
    suffix = src["params"].get("login_account_suffix", "")
    pdir = role_dir("people")
    alias = {}
    ap = os.path.join(WIKI, "config", "github_users.tsv")
    if os.path.exists(ap):
        for line in read(ap).splitlines():
            c = line.split("\t")
            if len(c) >= 2 and not line.startswith("#"):
                alias[c[0].strip().lower()] = c[1].strip()

    def account(login, name):
        # 사내 계정 `first.last` 가 GitHub login `first-last<suffix>` 로 만들어지는 조직이면 suffix 로 되돌린다.
        for v in (login.lower(), name.lower()):
            m = suffix and re.match(r"^([a-z0-9]+)-([a-z0-9]+)%s$" % re.escape(suffix.lower()), v)
            if m:
                return m.group(1) + "." + m.group(2)
        m = ACCOUNT_RE.search(name.lower().split("@")[0])
        return m.group(0) if m else ""

    def person(login, name):
        if login.endswith("[bot]") or name.endswith("[bot]"):
            return "(bot)"
        acc = account(login, name)
        for k in (acc, login.lower(), name.lower()):
            if k and k in alias:
                return alias[k]
        return acc or login or name or "(작성자 정보 없음)"

    people, repos, events, seen_alias = [], [], [], {}
    pidx, ridx = {}, {}
    for line in read(path).splitlines()[1:]:
        c = line.split("\t")
        if len(c) != 10 or c[3] not in GH_KINDS:
            continue
        _, ts, repo, kind, ref, login, name, title, _url, extra = c
        # PR 머지·닫힘은 버튼을 누른 사람이 아니라 PR 작성자의 실적으로 센다.
        if kind in ("pr_merge", "pr_close") and extra.startswith("author="):
            login, name = extra[7:], ""
        who = person(login, name)
        if who not in pidx:
            pidx[who] = len(people)
            people.append(who)
        if repo not in ridx:
            ridx[repo] = len(repos)
            repos.append(repo)
        seen_alias.setdefault(who, set()).update(x for x in (login, name) if x)
        try:
            local = time.strftime("%Y-%m-%d %H:%M", time.localtime(
                __import__("calendar").timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))))
        except ValueError:
            continue
        flag = 1 if (kind == "commit" and extra == "merge") else 0
        st = extra if kind == "review" else ""
        events.append([local, ridx[repo], GH_KINDS.index(kind), pidx[who], ref, title, flag, st])
    events.sort(key=lambda e: e[0])

    # 저장소 목록은 .state/github_repos.tsv(gh repo list snapshot) 기준이다. 이벤트가 없는 저장소도 넣는다.
    def local_day(ts):
        try:
            return time.strftime("%Y-%m-%d", time.localtime(
                __import__("calendar").timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))))
        except ValueError:
            return ""

    notes = {}
    np_ = os.path.join(WIKI, "config", "github_repo_notes.tsv")
    if os.path.exists(np_):
        for line in read(np_).splitlines():
            c = line.split("\t")
            if len(c) >= 2 and not line.startswith("#"):
                c += [""] * (4 - len(c))
                notes[c[0].strip()] = {"use": c[1].strip(), "src": c[3].strip(),
                                       "pages": [p.strip() for p in c[2].split(",") if p.strip() in docs]}
    meta = {}
    rp = os.path.join(WIKI, ".state", "github_repos.tsv")
    if os.path.exists(rp):
        for line in read(rp).splitlines()[1:]:
            c = line.split("\t")
            if len(c) < 11:
                continue
            c += [""] * (13 - len(c))
            m = {"st": c[2], "empty": c[3] == "1", "vis": c[4], "created": local_day(c[5]), "pushed": local_day(c[6]),
                 "removed": local_day(c[9]), "prev": [n for n in c[10].split(",") if n], "lang": c[11], "desc": c[12]}
            # 삭제된 저장소와 같은 이름으로 새 저장소가 생기면 남아 있는 쪽을 쓴다.
            if c[1] not in meta or meta[c[1]]["st"] == "deleted":
                meta[c[1]] = m
    for name in sorted(meta):
        if name not in ridx:
            ridx[name] = len(repos)
            repos.append(name)
    changes = []
    cp = os.path.join(WIKI, ".state", "github_repo_changes.tsv")
    if os.path.exists(cp):
        for line in read(cp).splitlines()[1:]:
            c = line.split("\t")
            if len(c) == 5:
                changes.append({"day": local_day(c[0]), "change": c[1], "name": c[3], "detail": c[4]})
    return {
        # st 가 unknown 이면 이벤트는 있지만 snapshot 에 없는 저장소다.
        "repo_meta": [dict(meta.get(n, {"st": "unknown", "empty": False, "vis": "", "created": "", "pushed": "",
                                        "removed": "", "prev": [], "lang": "", "desc": ""}),
                           **notes.get(n, {"use": "", "src": "", "pages": []})) for n in repos],
        "repo_changes": changes[-50:][::-1],
        "repo_snapshot": bool(meta),
        "org": src["params"].get("org", ""),
        "kinds": GH_KINDS,
        "people": [{"name": n,
                    "page": ("pages/%s/%s.md" % (pdir, n)) if pdir and ("pages/%s/%s.md" % (pdir, n)) in docs else None,
                    "alias": sorted(seen_alias.get(n, []))} for n in people],
        "repos": repos,
        "events": events,
        "collected": iso(os.path.getmtime(path)),
    }


NT_GRADES = ["record", "count", "exclude"]
NT_FILE_RE = re.compile(r"^(.+)_notion_pages\.tsv$")
NT_EDITED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?$")


def notion_activity(docs):
    """raw/YYYY/MM/<실행ID>_notion_pages.tsv(정기 수집이 쓴다)를 모아 넘긴다.

    열: edited, area, title, url, grade, count, editor, note. 형식이 틀린 줄은 건너뛰고 stderr 에 남긴다.
    같은 페이지(url, 없으면 area+title)의 같은 수정 시각 줄은 먼저 나온 실행의 것만 센다.
    """
    files = []
    for root, _, fns in os.walk(os.path.join(WIKI, "raw")):
        for fn in fns:
            if NT_FILE_RE.match(fn):
                files.append(os.path.relpath(os.path.join(root, fn), WIKI))
    if not files:
        return None
    areas, aidx, rows, runs, seen = [], {}, [], [], set()
    latest = 0
    for rel in sorted(files, key=os.path.basename):
        run = NT_FILE_RE.match(os.path.basename(rel)).group(1)
        md = rel[:-len("_notion_pages.tsv")] + "_notion.md"
        st = {"id": run, "md": md if md in docs else None, "record": 0, "count": 0, "exclude": 0, "dup": 0}
        runs.append(st)
        latest = max(latest, os.path.getmtime(os.path.join(WIKI, rel)))
        for n, line in enumerate(read(os.path.join(WIKI, rel)).splitlines(), 1):
            if not line.strip() or line.startswith("#") or line.startswith("edited\t"):
                continue
            c = [x.strip() for x in line.split("\t")]
            c += [""] * (8 - len(c))
            edited, area, title, url, grade, count, editor, note = c[:8]
            if not NT_EDITED_RE.match(edited) or not area or not title or grade not in NT_GRADES \
                    or not re.match(r"^[1-9]\d*$", count):
                print(f"{rel}:{n} 형식 오류로 건너뜀: {line[:80]}", file=sys.stderr)
                continue
            if not url.startswith("https://"):
                url = ""
            key = (url or area + "\t" + title, edited)
            if key in seen:
                st["dup"] += 1
                continue
            seen.add(key)
            if area not in aidx:
                aidx[area] = len(areas)
                areas.append(area)
            st[grade] += int(count)
            rows.append([edited, aidx[area], title, url, NT_GRADES.index(grade), int(count), editor, note,
                         len(runs) - 1])
    rows.sort(key=lambda r: r[0])
    return {"grades": NT_GRADES, "areas": areas, "rows": rows, "runs": runs, "collected": iso(latest)}


def config_view(pages):
    """"설정" 탭에 보여 줄 프로필, 수집 소스, 분류 기준, 재분류 대기 상태."""
    prof = wikiconf.profile()
    raw = wikiconf.categories_raw()
    count = {}
    for d in pages:
        c = wikiconf.category_of(d["path"])
        count[c["key"] if c else ""] = count.get(c["key"] if c else "", 0) + 1
    cats = [{"key": c["key"], "loc": "pages/" + (c.get("file") or c["dir"] + "/"), "type": c["type"],
             "label": c["label"], "color": c["color"], "role": c["role"], "target": c.get("target", ""),
             "route": c.get("route", ""), "write_to": c.get("write_to", ""),
             "filename": c.get("filename", c.get("file", "")), "pages": count.get(c["key"], 0)}
            for c in wikiconf.categories()]
    srcs = []
    for s in wikiconf.sources():
        params = {k: v for k, v in s["params"].items()}
        srcs.append({"key": s["key"], "label": s["label"], "enabled": s["enabled"], "connector": s["connector"],
                     "rule": s["rule"] if os.path.exists(os.path.join(WIKI, s["rule"])) else "",
                     "gap": s["gap"], "params": json.dumps(params, ensure_ascii=False) if params else ""})
    try:
        diff = wikictl.reclass_diff()
    except Exception as e:  # 실패해도 대시보드는 만든다
        print(f"reclass_diff 실패: {e}", file=sys.stderr)
        diff = None
    return {"title": prof["title"], "owner": prof["owner"], "scope": prof.get("scope", ""),
            "schedule": prof["schedule"], "label": prof["label"], "categories": cats, "sources": srcs,
            "revision": raw.get("revision", 1), "new_page_rule": raw.get("new_page_rule", ""),
            "skip_rules": raw.get("skip_rules", []), "unclassified": count.get("", 0), "reclass": diff,
            "roles": {r: role_dir(r) for r in ("timeline", "people", "github_digest")}}


def main():
    docs = collect_docs()
    broken = link_analysis(docs)
    pages = [d for d in docs.values() if d["kind"] == "page"]
    index_text = docs["index.md"]["body"] if "index.md" in docs else ""

    timeline = []
    tdir = role_dir("timeline")
    for d in pages:
        m = tdir and re.match(r"^pages/%s/(\d{4})-(\d{2})\.md$" % re.escape(tdir), d["path"])
        if m:
            n = len(re.findall(r"(?m)^- ", d["body"]))
            timeline.append({"y": int(m.group(1)), "m": int(m.group(2)), "n": n, "path": d["path"]})

    raw_by_source = {}
    raw_runs = set()
    raw_sources = {}
    for d in docs.values():
        if d["kind"] == "raw":
            m = re.match(r"^(\d{4}-\d{2}-\d{2}_\d{4})_(.+)\.md$", os.path.basename(d["path"]))
            if m:
                raw_runs.add(m.group(1))
                raw_sources.setdefault(m.group(1), []).append(m.group(2))
                raw_by_source[m.group(2)] = raw_by_source.get(m.group(2), 0) + 1

    last_success = None
    p = os.path.join(WIKI, ".state", "last_success_epoch")
    if os.path.exists(p):
        try:
            last_success = iso(int(read(p).strip()))
        except ValueError:
            pass

    stat = {
        "generated": iso(time.time()),
        "last_success": last_success,
        "runs": run_health(raw_sources),
        "lint": load_lint(),
        "followups": followups(docs),
        "manifest": manifest_status(),
        "log": parse_log(docs),
        "raw": {"by_source": raw_by_source, "runs": len(raw_runs)},
        "timeline": sorted(timeline, key=lambda t: (t["y"], t["m"])),
        "broken": broken,
        "orphans": sorted(d["path"] for d in pages
                          if not [s for s in d["in"] if s != "index.md"]),
        "not_indexed": [],
        "config": config_view(pages),
        "github": github_activity(docs),
        "notion": notion_activity(docs),
    }

    data = {"docs": sorted(docs.values(), key=lambda d: d["path"]), "stat": stat}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = read(TEMPLATE).replace("/*__DATA__*/null", blob, 1)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"{OUT} 생성: 문서 {len(docs)}개(페이지 {len(pages)}), {len(html.encode()) // 1024} KB")


if __name__ == "__main__":
    main()
