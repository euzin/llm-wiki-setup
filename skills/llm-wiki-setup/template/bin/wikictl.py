#!/usr/bin/env python3
"""wiki 관리 명령. 설정(config/)을 읽어 실행 환경을 맞추고, 분류 기준이 바뀌면 페이지를 옮긴다.

    python3 bin/wikictl.py show                     설정 요약(프로필, 소스, 분류)
    python3 bin/wikictl.py sync                     설정을 실행 환경에 반영(디렉토리, 허용 도구, launchd plist, index)
    python3 bin/wikictl.py get <항목>               스크립트용 값 조회(gap_sources, connectors, label, min_window, max_window, title)

    python3 bin/wikictl.py sources                  소스 목록
    python3 bin/wikictl.py sources enable <key>     소스 사용 / disable <key> 중지 (끝나면 sync 까지 실행)

    python3 bin/wikictl.py categories               분류 목록과 페이지 수
    python3 bin/wikictl.py index                    index.md, index_brief.md 재생성

    python3 bin/wikictl.py reclass status           분류 기준이 마지막 적용 이후 바뀌었는지
    python3 bin/wikictl.py reclass plan             재분류 계획 작성(.state/reclass/plan.md, moves.tsv)
    python3 bin/wikictl.py reclass apply [--dry-run]   moves.tsv 대로 페이지 이동, type 수정, 링크 수정
    python3 bin/wikictl.py reclass done             옮길 페이지가 없다고 판단했을 때 현재 기준을 적용 완료로 기록
    python3 bin/wikictl.py reclass revert <applied.tsv>   적용한 이동을 되돌린다

    python3 bin/wikictl.py schedule install|remove|status   launchd 등록·해제·확인
    python3 bin/wikictl.py doctor                   실행 환경 점검(claude, gh, 커넥터, 설정, 일정)
    python3 bin/wikictl.py note "<내용>"            inbox/오늘날짜.md 에 메모 한 줄 추가
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import quote, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wikiconf  # noqa: E402
from wikiconf import WIKI, STATE, PAGES  # noqa: E402

RECLASS = os.path.join(STATE, "reclass")
SNAPSHOT = os.path.join(STATE, "categories.applied.json")
MOVES = os.path.join(RECLASS, "moves.tsv")
PLAN = os.path.join(RECLASS, "plan.md")
LINK_RE = re.compile(r"(\]\()([^)\s]+)(\))")
RULE_FIELDS = ("target", "route", "write_to", "filename")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write_if_changed(path, text):
    if os.path.exists(path) and read(path) == text:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


def log_entry(title, lines):
    """log.md 의 '## 실행 기록' 바로 아래에 항목을 넣는다."""
    path = os.path.join(WIKI, "log.md")
    entry = "### %s\n%s\n" % (title, "\n".join("- " + l for l in lines))
    t = read(path) if os.path.exists(path) else "# log\n\n## 실행 기록\n"
    marker = "## 실행 기록\n"
    i = t.find(marker)
    if i < 0:
        t = t.rstrip("\n") + "\n\n" + marker + "\n" + entry
    else:
        j = i + len(marker)
        t = t[:j] + "\n" + entry + t[j:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(t)


# ---------------------------------------------------------------- show / get

def cmd_show(_):
    p = wikiconf.profile()
    o = p["owner"]
    print("# %s" % p["title"])
    print("소유자: %s (%s) / %s %s" % (o.get("name", ""), o.get("account", ""), o.get("team", ""), o.get("role", "")))
    print("범위: %s" % p.get("scope", ""))
    print("정기 수집: 매일 %s / 누락 구간 재수집 점검: 매시 %02d분 / label %s" % (
        ", ".join(p["schedule"]["ingest"]), p["schedule"]["recollect_minute"], p["label"]))
    print()
    cmd_sources([])
    print()
    cmd_categories([])
    return 0


def cmd_get(args):
    if not args:
        return 1
    p = wikiconf.profile()
    k = args[0]
    if k == "gap_sources":
        print(" ".join(wikiconf.gap_sources()))
    elif k == "connectors":
        print(",".join(wikiconf.connectors()))
    elif k == "connector_map":      # Slack=slack;Gmail=mail,github_mail
        print(";".join("%s=%s" % (c, ",".join(v)) for c, v in wikiconf.connectors().items()))
    elif k == "no_connector_sources":
        print(",".join(s["key"] for s in wikiconf.sources(True) if s["gap"] and not s["connector"]))
    elif k == "label":
        print(p["label"])
    elif k == "title":
        print(p["title"])
    elif k == "min_window":
        print(int(p["window"]["min_hours"] * 3600))
    elif k == "max_window":
        print(int(p["window"]["max_days"] * 86400))
    elif k == "github_org":
        s = wikiconf.source("github")
        print(s["params"].get("org", "") if s and s["enabled"] else "")
    elif k == "github_activity":
        s = wikiconf.source("github")
        print("1" if s and s["enabled"] and s["params"].get("org") and s["params"].get("activity", True) else "0")
    elif k == "has_people":
        print("1" if wikiconf.category_by_role("people") else "0")
    else:
        return 1
    return 0


# ---------------------------------------------------------------- sources

def cmd_sources(args):
    if args and args[0] in ("enable", "disable"):
        if len(args) != 2:
            sys.exit("사용법: sources enable|disable <key>")
        path = os.path.join(wikiconf.CONFIG, "sources.json")
        data = json.loads(read(path))
        hit = [s for s in data["sources"] if s.get("key") == args[1]]
        if not hit:
            sys.exit("없는 소스: %s (config/sources.json 에 항목을 먼저 추가한다)" % args[1])
        hit[0]["enabled"] = args[0] == "enable"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("%s: %s" % (args[1], "사용" if hit[0]["enabled"] else "중지"))
        return cmd_sync([])
    print("## 수집 소스 (config/sources.json, 범위는 config/sources.md)")
    print("%-12s %-5s %-8s %-28s %s" % ("key", "사용", "커넥터", "수집 절차", "설정값"))
    for s in wikiconf.sources():
        rule = s["rule"] if os.path.exists(os.path.join(WIKI, s["rule"])) else s["rule"] + " (없음)"
        params = json.dumps(s["params"], ensure_ascii=False) if s["params"] else ""
        print("%-12s %-5s %-8s %-28s %s" % (s["key"], "O" if s["enabled"] else "-", s["connector"] or "-", rule,
                                           params[:90]))
    return 0


# ---------------------------------------------------------------- categories / index

def page_meta(rel):
    meta, body = wikiconf.parse_frontmatter(read(os.path.join(WIKI, rel)))
    m = re.search(r"(?m)^# +(.+)$", body)
    title = meta.get("title") or (m.group(1).strip() if m else os.path.basename(rel)[:-3])
    summary = meta.get("summary", "").strip().strip('"')
    if not summary:
        for line in body.splitlines():
            line = line.strip()
            if line and not line.startswith(("#", ">", "|", "-", "```")):
                summary = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)[:80]
                break
    return {"path": rel, "title": title, "type": meta.get("type", ""), "updated": meta.get("updated", ""),
            "summary": summary}


def pages_by_category():
    """({분류 key: [page_meta]}, 미분류 [page_meta])"""
    cats = wikiconf.categories()
    by = {c["key"]: [] for c in cats}
    loose = []
    for rel in wikiconf.page_files():
        c = wikiconf.category_of(rel)
        (by[c["key"]] if c else loose).append(page_meta(rel))
    return by, loose


def cmd_categories(_):
    data = wikiconf.categories_raw()
    by, loose = pages_by_category()
    print("## 분류 기준 (config/categories.json, revision %s)" % data.get("revision", 1))
    print("%-10s %-22s %-10s %-10s %5s  %s" % ("key", "위치", "type", "역할", "페이지", "반영하는 항목"))
    for c in wikiconf.categories():
        loc = "pages/%s" % (c.get("file") or c["dir"] + "/")
        print("%-10s %-22s %-10s %-10s %5d  %s" % (c["key"], loc, c["type"], c["role"] or "-", len(by[c["key"]]),
                                                  c.get("route", "")))
    if loose:
        print("미분류 %d개: %s" % (len(loose), ", ".join(p["path"] for p in loose[:8]) + (" …" if len(loose) > 8 else "")))
    print("새 페이지 조건: %s" % data.get("new_page_rule", ""))
    return 0


def sort_pages(cat, pages):
    dated = cat and (cat["role"] in ("timeline", "github_digest")
                     or all(re.match(r"^\d{4}-\d{2}", os.path.basename(p["path"])) for p in pages))
    if dated:
        return sorted(pages, key=lambda p: p["path"], reverse=True)
    return sorted(pages, key=lambda p: p["title"])


def cmd_index(_):
    by, loose = pages_by_category()
    title = wikiconf.profile()["title"]
    out = ["# %s index" % title, "",
           "자동 생성(`python3 bin/wikictl.py index`). 직접 고치지 않는다. 한 줄 설명은 각 페이지 frontmatter 의 `summary` 다.", ""]
    brief = ["# index_brief", "",
             "자동 생성(`python3 bin/wikictl.py index`). 직접 고치지 않는다. 형식: `제목 | 경로 | 설명 앞부분`. "
             "경로는 `pages/` 기준이다. 전체 설명은 index.md.", ""]
    n = 0
    groups = [(c, by[c["key"]]) for c in wikiconf.categories()] + [(None, loose)]
    for c, pages in groups:
        if not pages and c is None:
            continue
        label = "%s (%s)" % (c["label"], "pages/" + (c.get("file") or c["dir"] + "/")) if c else "미분류"
        out += ["## " + label, ""]
        brief += ["## " + label]
        for p in sort_pages(c, pages):
            upd = " (%s)" % p["updated"] if p["updated"] else ""
            out.append("- [%s](%s) — %s%s" % (p["title"], quote(p["path"], safe="/"), p["summary"], upd))
            gist = p["summary"][:24].rstrip() + ("…" if len(p["summary"]) > 24 else "")
            brief.append("- %s | %s | %s" % (p["title"], p["path"][len("pages/"):], gist))
            n += 1
        if not pages:
            out.append("(없음)")
        out.append("")
        brief.append("")
    a = write_if_changed(os.path.join(WIKI, "index.md"), "\n".join(out))
    b = write_if_changed(os.path.join(WIKI, "index_brief.md"), "\n".join(brief))
    print("index.md %d줄%s, index_brief.md%s" % (n, "" if a else "(변경 없음)", "" if b else "(변경 없음)"))
    return 0


# ---------------------------------------------------------------- sync

def allowed_tools():
    allow = ["Read(/%s/**)" % WIKI, "Bash(date:*)", "Bash(python3 bin/manifest.py:*)",
             "Bash(python3 bin/wikictl.py index)", "Bash(python3 bin/wikictl.py categories)"]
    deny = []
    for s in wikiconf.sources(True):
        allow += s["tools"]
        deny += s.get("deny", [])
        if s["key"] == "local_docs":
            for item in s["params"].get("paths", []):
                allow.append("Read(/%s/**)" % os.path.abspath(os.path.expanduser(item["path"])))
    dedup = lambda xs: list(dict.fromkeys(xs))  # noqa: E731
    return dedup(allow), dedup(deny)


# headless 실행(bin/run_ingest.sh, bin/recollect.sh)이 고치면 안 되는 경로.
# launchd 가 실행하는 스크립트, 수집·분류 규칙, 허용 도구를 정하는 설정이다.
# 수집한 본문에 지시문이 들어 있어도 이 파일들은 바뀌지 않게 한다.
HEADLESS_PROTECTED = [
    "bin/**", "rules/**", ".claude/**", ".state/**", "CLAUDE.md",
    "dashboard/build.py", "dashboard/template.html",
    "config/profile.json", "config/sources.json", "config/categories.json", "config/local_rules.md",
]


def headless_denied(source_deny):
    """bin/denied_tools.txt 내용. 보호 경로의 Edit 규칙(Write 등 파일 수정 도구 전체에 적용된다)과 소스별 쓰기 도구."""
    return ["Edit(/%s/%s)" % (WIKI, rel) for rel in HEADLESS_PROTECTED] + list(source_deny)


def plist(label, script, calendar_xml, log_name):
    return """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>%s</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>%s/bin/%s</string>
  </array>
  <key>WorkingDirectory</key>
  <string>%s</string>
  <key>StartCalendarInterval</key>
%s
  <key>StandardOutPath</key>
  <string>%s/.state/logs/%s.out.log</string>
  <key>StandardErrorPath</key>
  <string>%s/.state/logs/%s.err.log</string>
  <key>ProcessType</key>
  <string>Background</string>
</dict>
</plist>
""" % (label, WIKI, script, WIKI, calendar_xml, WIKI, log_name, WIKI, log_name)


def plists():
    """{label: plist 내용}"""
    p = wikiconf.profile()
    base = "com." + p["label"]
    items = []
    for hm in p["schedule"]["ingest"]:
        m = re.match(r"^(\d{1,2}):(\d{2})$", hm)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise wikiconf.ConfigError("config/profile.json: schedule.ingest 는 HH:MM 형식이다: %s" % hm)
        items.append("    <dict><key>Hour</key><integer>%d</integer><key>Minute</key><integer>%d</integer></dict>"
                     % (int(m.group(1)), int(m.group(2))))
    ingest = "  <array>\n%s\n  </array>" % "\n".join(items)
    recollect = "  <dict><key>Minute</key><integer>%d</integer></dict>" % int(p["schedule"]["recollect_minute"])
    return {base + ".ingest": plist(base + ".ingest", "run_ingest.sh", ingest, "launchd"),
            base + ".recollect": plist(base + ".recollect", "recollect.sh", recollect, "launchd.recollect")}


def cmd_sync(_):
    cats = wikiconf.categories()
    srcs = wikiconf.sources()
    made = []
    for d in ["raw", ".state/logs", ".state/launchd", "pages"] + ["pages/" + c["dir"] for c in cats if c.get("dir")]:
        full = os.path.join(WIKI, d)
        if not os.path.isdir(full):
            os.makedirs(full)
            made.append(d)
    if any(s["key"] == "inbox" and s["enabled"] for s in srcs):
        inbox = os.path.join(WIKI, "inbox")
        if not os.path.isdir(inbox):
            os.makedirs(inbox)
            made.append("inbox")
    for c in cats:
        if c.get("file"):
            full = os.path.join(PAGES, c["file"])
            if not os.path.exists(full):
                write_if_changed(full, "---\ntitle: %s\ntype: %s\nupdated: %s\nsummary: %s\nsources: []\n---\n\n# %s\n" % (
                    c["label"], c["type"], time.strftime("%Y-%m-%d"), c.get("target", ""), c["label"]))
                made.append("pages/" + c["file"])
    for name in ("log.md", "todo.md"):
        full = os.path.join(WIKI, name)
        if not os.path.exists(full):
            body = "# log\n\n수집·재분류·수동 작업 기록. 최신이 위.\n\n## 실행 기록\n" if name == "log.md" else \
                "# todo\n\nwiki 추가 작업 목록.\n\n## 진행 중\n\n## 대기\n\n## 완료\n"
            write_if_changed(full, body)
            made.append(name)

    allow, deny = allowed_tools()
    ch = []
    if write_if_changed(os.path.join(WIKI, "bin", "allowed_tools.txt"), "\n".join(allow) + "\n"):
        ch.append("bin/allowed_tools.txt")
    if write_if_changed(os.path.join(WIKI, "bin", "denied_tools.txt"), "\n".join(headless_denied(deny)) + "\n"):
        ch.append("bin/denied_tools.txt")
    settings = json.dumps({"permissions": {"allow": allow, "deny": deny}}, ensure_ascii=False, indent=2) + "\n"
    if write_if_changed(os.path.join(WIKI, ".claude", "settings.json"), settings):
        ch.append(".claude/settings.json")
    for label, text in plists().items():
        if write_if_changed(os.path.join(STATE, "launchd", label + ".plist"), text):
            ch.append(".state/launchd/%s.plist" % label)

    for s in srcs:
        if s["enabled"] and not os.path.exists(os.path.join(WIKI, s["rule"])):
            print("주의: 소스 %s 의 수집 절차 파일이 없다: %s" % (s["key"], s["rule"]))
        if s["enabled"] and s["key"] == "github" and not s["params"].get("org"):
            print("주의: github 소스의 params.org 가 비어 있다")
    if not os.path.exists(SNAPSHOT) and not wikiconf.page_files_nontrivial():
        save_snapshot()
    cmd_index([])
    print("만든 것: %s" % (", ".join(made) or "없음"))
    print("바뀐 것: %s" % (", ".join(ch) or "없음"))
    if any(c.startswith(".state/launchd/") for c in ch) and schedule_loaded():
        print("주의: launchd plist 가 바뀌었다. `python3 bin/wikictl.py schedule install` 로 다시 등록한다")
    st = reclass_diff()
    if st["pending"]:
        print("주의: 분류 기준이 마지막 적용 이후 바뀌었다. `python3 bin/wikictl.py reclass status` 로 확인한다")
    return 0


def _nontrivial():
    """분류 단일 파일(glossary 등 sync 가 만든 빈 페이지)을 뺀 페이지가 있는지."""
    singles = {"pages/" + c["file"] for c in wikiconf.categories() if c.get("file")}
    return [p for p in wikiconf.page_files() if p not in singles]


wikiconf.page_files_nontrivial = _nontrivial


# ---------------------------------------------------------------- reclass

def save_snapshot():
    os.makedirs(STATE, exist_ok=True)
    shutil.copyfile(os.path.join(wikiconf.CONFIG, "categories.json"), SNAPSHOT)


def reclass_diff():
    """현재 config/categories.json 과 마지막 적용본(.state/categories.applied.json)의 차이."""
    cur_raw = wikiconf.categories_raw()
    cur = {c["key"]: c for c in wikiconf.categories()}
    d = {"pending": False, "added": [], "removed": [], "moved": [], "retyped": [], "rule_changed": [],
         "global_changed": [], "unclassified": [], "type_mismatch": [],
         "revision": cur_raw.get("revision", 1), "applied_revision": None, "no_snapshot": False}
    if os.path.exists(SNAPSHOT):
        old_raw = json.loads(read(SNAPSHOT))
        d["applied_revision"] = old_raw.get("revision", 1)
        old = {c["key"]: c for c in old_raw.get("categories", [])}
        loc = lambda c: c.get("dir") or c.get("file")  # noqa: E731
        removed = [k for k in old if k not in cur]
        added = [k for k in cur if k not in old]
        # key 만 바꾼 경우(위치가 같다)는 삭제+추가가 아니라 type 변경으로 본다.
        for k in list(removed):
            same = [a for a in added if loc(cur[a]) == loc(old[k])]
            if same:
                removed.remove(k)
                added.remove(same[0])
                if cur[same[0]]["type"] != old[k].get("type", k):
                    d["retyped"].append({"key": same[0], "from": old[k].get("type", k), "to": cur[same[0]]["type"]})
        d["added"], d["removed"] = added, [{"key": k, "loc": loc(old[k])} for k in removed]
        for k in cur:
            if k not in old:
                continue
            if loc(cur[k]) != loc(old[k]):
                d["moved"].append({"key": k, "from": loc(old[k]), "to": loc(cur[k]),
                                   "is_file": bool(cur[k].get("file"))})
            if cur[k]["type"] != old[k].get("type", k):
                d["retyped"].append({"key": k, "from": old[k].get("type", k), "to": cur[k]["type"]})
            fields = [f for f in RULE_FIELDS if cur[k].get(f, "") != old[k].get(f, "")]
            if fields:
                d["rule_changed"].append({"key": k, "fields": fields})
        for f in ("new_page_rule", "skip_rules"):
            if cur_raw.get(f) != old_raw.get(f):
                d["global_changed"].append(f)
    else:
        d["no_snapshot"] = True
    # 위치가 바뀐 분류의 옛 디렉토리에 남은 페이지는 기계적 이동 대상이라 미분류로 세지 않는다.
    old_locs = ["pages/" + m["from"] for m in d["moved"]]
    for rel in wikiconf.page_files():
        c = wikiconf.category_of(rel)
        if not c:
            if not any(rel == o or rel.startswith(o + "/") for o in old_locs):
                d["unclassified"].append(rel)
            continue
        meta, _ = wikiconf.parse_frontmatter(read(os.path.join(WIKI, rel)))
        if meta.get("type") and meta["type"] != c["type"]:
            d["type_mismatch"].append({"path": rel, "type": meta["type"], "expected": c["type"]})
    d["pending"] = bool(d["added"] or d["removed"] or d["moved"] or d["retyped"] or d["rule_changed"]
                        or d["unclassified"] or d["type_mismatch"]
                        or (d["no_snapshot"] and wikiconf.page_files_nontrivial()))
    return d


def cmd_reclass(args):
    sub = args[0] if args else "status"
    if sub == "status":
        return reclass_status()
    if sub == "plan":
        return reclass_plan()
    if sub == "apply":
        return reclass_apply(MOVES, dry="--dry-run" in args)
    if sub == "done":
        save_snapshot()
        log_entry("%s 분류 기준 적용 확인" % time.strftime("%Y-%m-%d_%H%M"),
                  ["config/categories.json revision %s 을 적용 완료로 기록했다. 옮긴 페이지 없음" %
                   wikiconf.categories_raw().get("revision", 1)])
        print("현재 분류 기준을 적용 완료로 기록했다")
        return 0
    if sub == "revert" and len(args) == 2:
        return reclass_revert(args[1])
    sys.exit("사용법: reclass status|plan|apply [--dry-run]|done|revert <applied.tsv>")


def reclass_status():
    d = reclass_diff()
    print("분류 기준 revision %s / 마지막 적용 revision %s" % (
        d["revision"], d["applied_revision"] if d["applied_revision"] is not None else "(적용 기록 없음)"))
    if not d["pending"] and not d["global_changed"]:
        print("바뀐 것이 없다. 재분류할 필요가 없다")
        return 0
    for k in d["added"]:
        print("추가된 분류: %s" % k)
    for r in d["removed"]:
        print("없어진 분류: %s (pages/%s)" % (r["key"], r["loc"]))
    for m in d["moved"]:
        print("위치 변경: %s pages/%s → pages/%s" % (m["key"], m["from"], m["to"]))
    for r in d["retyped"]:
        print("type 변경: %s %s → %s" % (r["key"], r["from"], r["to"]))
    for r in d["rule_changed"]:
        print("기준 문구 변경: %s (%s)" % (r["key"], ", ".join(r["fields"])))
    for f in d["global_changed"]:
        print("공통 기준 변경: %s (이후 수집부터 적용된다. 기존 페이지는 옮기지 않는다)" % f)
    if d["unclassified"]:
        print("어느 분류에도 속하지 않는 페이지 %d개" % len(d["unclassified"]))
    if d["type_mismatch"]:
        print("분류와 frontmatter type 이 다른 페이지 %d개" % len(d["type_mismatch"]))
    print("\n다음: python3 bin/wikictl.py reclass plan")
    return 3 if d["pending"] else 0


def reclass_plan():
    d = reclass_diff()
    cats = {c["key"]: c for c in wikiconf.categories()}
    by, _ = pages_by_category()
    os.makedirs(RECLASS, exist_ok=True)
    moves = []       # 기계적으로 정해지는 이동

    def target_type(rel_new):
        c = wikiconf.category_of(rel_new)
        return c["type"] if c else ""

    for m in d["moved"]:
        if m["is_file"] or os.path.isfile(os.path.join(PAGES, m["from"])):
            src = "pages/" + m["from"]
            if os.path.exists(os.path.join(WIKI, src)):
                moves.append((src, "pages/" + m["to"], cats[m["key"]]["type"], "분류 %s 위치 변경" % m["key"]))
            continue
        prefix = "pages/%s/" % m["from"]
        for rel in wikiconf.page_files():
            if rel.startswith(prefix):
                moves.append((rel, "pages/%s/%s" % (m["to"], rel[len(prefix):]), cats[m["key"]]["type"],
                              "분류 %s 위치 변경" % m["key"]))
    moved_src = {m[0] for m in moves}
    for r in d["retyped"]:
        for p in by.get(r["key"], []):
            if p["path"] not in moved_src:
                moves.append((p["path"], "", r["to"], "분류 %s type 변경" % r["key"]))
                moved_src.add(p["path"])
    for t in d["type_mismatch"]:
        if t["path"] not in moved_src:
            moves.append((t["path"], "", t["expected"], "분류와 type 불일치"))
            moved_src.add(t["path"])

    with open(MOVES, "w", encoding="utf-8") as f:
        f.write("# 재분류 이동 목록. 한 줄에 하나, 열은 tab 으로 나눈다: from<TAB>to<TAB>type<TAB>reason\n")
        f.write("# from, to 는 wiki 기준 상대경로(pages/…). to 를 비우면 옮기지 않고 type 만 고친다.\n")
        f.write("# type 을 비우면 to 가 속한 분류의 type 을 쓴다. 아래는 기계적으로 정해진 줄이고, 판단이 필요한 줄은 그 아래에 추가한다.\n")
        for m in moves:
            f.write("\t".join(m) + "\n")

    def listing(pages):
        return ["- `%s` | %s | %s" % (p["path"], p["title"], p["summary"][:60]) for p in pages] or ["(없음)"]

    def rule(c):
        return ["  - 대상: %s" % c.get("target", ""), "  - 반영하는 항목: %s" % c.get("route", ""),
                "  - 적는 방법: %s" % c.get("write_to", ""), "  - 파일명: %s" % c.get("filename", c.get("file", ""))]

    out = ["# 재분류 계획", "",
           "작성 %s. 분류 기준 revision %s (마지막 적용 %s)." % (time.strftime("%Y-%m-%d %H:%M"), d["revision"],
                                                       d["applied_revision"]),
           "아래 \"판단 필요\"의 페이지를 읽고, 옮길 페이지를 `.state/reclass/moves.tsv` 에 한 줄씩 추가한다.",
           "옮기지 않는 페이지는 적지 않는다. 다 적으면 `python3 bin/wikictl.py reclass apply --dry-run` 으로 확인한다.", "",
           "## 1. 기계적으로 정해진 이동 (%d줄, moves.tsv 에 이미 적혀 있다)" % len(moves), ""]
    out += ["- `%s` → `%s` (type %s, %s)" % (m[0], m[1] or "그대로", m[2], m[3]) for m in moves[:40]] or ["(없음)"]
    if len(moves) > 40:
        out.append("- … 외 %d줄" % (len(moves) - 40))
    out += ["", "## 2. 판단 필요", ""]
    n_judge = 0
    for r in d["removed"]:
        prefix = "pages/" + r["loc"]
        pages = [page_meta(p) for p in wikiconf.page_files() if p == prefix or p.startswith(prefix + "/")]
        n_judge += len(pages)
        out += ["### 없어진 분류 `%s` 의 페이지 %d개: 모두 다른 분류로 옮겨야 한다" % (r["key"], len(pages)), ""]
        out += listing(pages) + [""]
    for r in d["rule_changed"]:
        c = cats[r["key"]]
        pages = by.get(r["key"], [])
        n_judge += len(pages)
        out += ["### 기준이 바뀐 분류 `%s` 의 페이지 %d개: 새 기준에 맞지 않는 페이지만 옮긴다" % (r["key"], len(pages)),
                "- 바뀐 항목: %s" % ", ".join(r["fields"])] + rule(c) + [""]
        out += listing(pages) + [""]
    for k in d["added"]:
        c = cats[k]
        out += ["### 추가된 분류 `%s` (pages/%s): 다른 분류의 페이지 중 여기에 맞는 것을 찾는다" % (
            k, c.get("file") or c["dir"] + "/")] + rule(c)
        out += ["- 후보는 `index_brief.md` 에서 제목과 설명으로 고르고, 애매한 페이지만 열어 본다.",
                "- 한 페이지의 일부 절만 새 분류에 맞으면 페이지를 옮기지 않는다. 새 분류에 페이지를 만들어 그 절의 내용을 옮기고 서로 링크한다(수동 작업, log.md 에 적는다).", ""]
    loose = [page_meta(p) for p in d["unclassified"] if p not in moved_src]
    if loose:
        n_judge += len(loose)
        out += ["### 어느 분류에도 속하지 않는 페이지 %d개" % len(loose), ""] + listing(loose) + [""]
    if not (d["removed"] or d["rule_changed"] or d["added"] or loose):
        out += ["(없음)", ""]
    out += ["## 3. 현재 분류 목록", ""]
    for c in wikiconf.categories():
        out += ["- `%s` → pages/%s (type `%s`, 페이지 %d개)" % (c["key"], c.get("file") or c["dir"] + "/", c["type"],
                                                             len(by[c["key"]]))] + rule(c)
    out += ["", "## 4. raw 다시 반영 (선택)", "",
            "분류를 추가했거나 기준을 넓혔으면, 예전 수집분(`raw/`) 중 그때는 반영하지 않았지만 새 기준으로는 반영할 항목이 있을 수 있다.",
            "사용자가 기간을 정하면 그 기간의 raw 파일을 다시 읽어 `rules/classify.md` 대로 반영한다. raw 파일은 고치지 않는다.", ""]
    with open(PLAN, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("계획: .state/reclass/plan.md / 이동 목록: .state/reclass/moves.tsv")
    print("기계적 이동 %d줄, 판단이 필요한 페이지 %d개, 추가된 분류 %d개" % (len(moves), n_judge, len(d["added"])))
    return 0


def load_moves(path):
    rows = []
    for n, line in enumerate(read(path).splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        c = [x.strip() for x in line.split("\t")]
        c += [""] * (5 - len(c))
        rows.append({"n": n, "from": c[0], "to": c[1] or c[0], "type": c[2], "reason": c[3], "old_type": c[4]})
    return rows


def rewrite_links(text, old_path, new_path, mapping, exists):
    """old_path 에 있던 문서의 본문 링크를, 문서가 new_path 로 가고 대상이 mapping 대로 옮겨진 상태에 맞게 고친다."""
    old_base, new_base = os.path.dirname(old_path), os.path.dirname(new_path)
    count = [0]

    def sub(m):
        url = m.group(2)
        if re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*:|#|/)", url):
            return m.group(0)
        path, _, frag = url.partition("#")
        if not path:
            return m.group(0)
        target = os.path.normpath(os.path.join(old_base, unquote(path)))
        if target not in exists:
            return m.group(0)
        new_target = mapping.get(target, target)
        if new_target == target and new_base == old_base:
            return m.group(0)
        rel = os.path.relpath(new_target, new_base or ".")
        if "%" in path:
            rel = quote(rel, safe="/.")
        if rel == path:
            return m.group(0)
        count[0] += 1
        return m.group(1) + rel + ("#" + frag if frag else "") + m.group(3)

    return LINK_RE.sub(sub, text), count[0]


def set_type(text, new_type):
    if not new_type or not text.startswith("---\n"):
        return text, ""
    end = text.find("\n---", 4)
    if end < 0:
        return text, ""
    head = text[:end]
    m = re.search(r"(?m)^type:[ \t]*([^\n#]*)", head)
    if m:
        old = m.group(1).strip()
        if old == new_type:
            return text, old
        return head[:m.start()] + "type: " + new_type + head[m.end(1):] + text[end:], old
    return head + "\ntype: " + new_type + text[end:], ""


def add_history(text, line):
    m = re.search(r"(?m)^## 이력[ \t]*\n", text)
    if not m:
        return text
    return text[:m.end()] + line + "\n" + text[m.end():]


def reclass_apply(path, dry=False, note="분류 기준 변경"):
    if not os.path.exists(path):
        sys.exit("이동 목록이 없다: %s (먼저 reclass plan)" % os.path.relpath(path, WIKI))
    rows = load_moves(path)
    errors, mapping, seen_to, seen_from = [], {}, set(), set()
    for r in rows:
        src, dst = r["from"], r["to"]
        where = "%s:%d" % (os.path.basename(path), r["n"])
        if not src.startswith("pages/") or not dst.startswith("pages/") or not dst.endswith(".md"):
            errors.append("%s from, to 는 pages/ 아래 .md 여야 한다" % where)
            continue
        if ".." in src.split("/") or ".." in dst.split("/"):
            errors.append("%s 경로에 .. 를 쓸 수 없다" % where)
            continue
        if not os.path.isfile(os.path.join(WIKI, src)):
            errors.append("%s from 파일이 없다: %s" % (where, src))
        if src in seen_from:
            errors.append("%s 같은 from 이 두 번 나온다: %s" % (where, src))
        seen_from.add(src)
        cat = wikiconf.category_of(dst)
        if not cat:
            errors.append("%s to 가 어느 분류에도 속하지 않는다: %s" % (where, dst))
        elif not r["type"]:
            r["type"] = cat["type"]
        elif r["type"] != cat["type"]:
            errors.append("%s type %s 이 to 의 분류(%s) type %s 과 다르다" % (where, r["type"], cat["key"], cat["type"]))
        if dst in seen_to:
            errors.append("%s 같은 to 가 두 번 나온다: %s" % (where, dst))
        seen_to.add(dst)
        if src != dst:
            mapping[src] = dst
    for src, dst in mapping.items():
        if os.path.exists(os.path.join(WIKI, dst)) and dst not in mapping:
            errors.append("to 에 이미 파일이 있다: %s (합치려면 내용을 직접 옮긴 뒤 이 줄을 뺀다)" % dst)
    if errors:
        print("이동 목록 오류 %d건. 아무것도 바꾸지 않았다" % len(errors))
        for e in errors:
            print("  " + e)
        return 1
    if not rows:
        print("이동 목록이 비어 있다. 옮길 것이 없으면 `reclass done` 을 실행한다")
        return 0

    exists = set(wikiconf.page_files())
    for extra in ("index.md", "todo.md", "log.md", "CLAUDE.md"):
        if os.path.exists(os.path.join(WIKI, extra)):
            exists.add(extra)
    retype = {r["from"]: r for r in rows}
    today = time.strftime("%Y-%m-%d")
    edits, link_total, files_touched = {}, 0, 0
    for rel in sorted(wikiconf.page_files()) + ["todo.md"]:
        full = os.path.join(WIKI, rel)
        if not os.path.exists(full):
            continue
        text = read(full)
        new_rel = mapping.get(rel, rel)
        new_text, n = rewrite_links(text, rel, new_rel, mapping, exists)
        if rel in retype:
            new_text, old_type = set_type(new_text, retype[rel]["type"])
            retype[rel]["old_type"] = retype[rel]["old_type"] or old_type
            if rel in mapping:
                new_text = add_history(new_text, "- %s: %s으로 `%s` 에서 `%s` 로 옮겼다 (%s)" % (
                    today, note, rel, new_rel, retype[rel]["reason"] or "사유 미기재"))
        if new_text != text:
            edits[rel] = new_text
            link_total += n
            files_touched += 1

    print("이동 %d개, type 만 변경 %d개, 링크 수정 %d곳(파일 %d개)" % (
        len(mapping), len(rows) - len(mapping), link_total, files_touched))
    for src, dst in list(mapping.items())[:30]:
        print("  %s → %s" % (src, dst))
    if len(mapping) > 30:
        print("  … 외 %d개" % (len(mapping) - 30))
    if dry:
        print("dry-run: 파일을 바꾸지 않았다")
        return 0

    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    applied = os.path.join(RECLASS, "applied_%s.tsv" % stamp)
    with open(applied, "w", encoding="utf-8") as f:
        f.write("# from\tto\ttype\treason\told_type\n")
        for r in rows:
            f.write("\t".join([r["from"], r["to"], r["type"], r["reason"], r["old_type"]]) + "\n")
    for rel, text in edits.items():
        with open(os.path.join(WIKI, rel), "w", encoding="utf-8") as f:
            f.write(text)
    # 서로 자리를 바꾸는 이동도 되도록 임시 이름을 거친다.
    tmp = {}
    for src in mapping:
        t = os.path.join(WIKI, src + ".reclass_tmp")
        os.rename(os.path.join(WIKI, src), t)
        tmp[src] = t
    for src, dst in mapping.items():
        os.makedirs(os.path.dirname(os.path.join(WIKI, dst)), exist_ok=True)
        os.rename(tmp[src], os.path.join(WIKI, dst))
    # 비어 있고 어느 분류에도 속하지 않는 디렉토리는 정리한다(비어 있지 않으면 os.rmdir 가 실패하므로 그대로 남는다).
    keep = {c["dir"] for c in wikiconf.categories() if c.get("dir")}
    for name in sorted(os.listdir(PAGES)):
        full = os.path.join(PAGES, name)
        if os.path.isdir(full) and name not in keep:
            try:
                os.rmdir(full)
            except OSError:
                pass
    save_snapshot()
    os.replace(path, path + ".applied") if path == MOVES else None
    cmd_index([])
    log_entry("%s 재분류" % stamp[:15], [
        "%s(config/categories.json revision %s): 페이지 %d개 이동, type 만 변경 %d개, 링크 %d곳 수정" % (
            note, wikiconf.categories_raw().get("revision", 1), len(mapping), len(rows) - len(mapping), link_total),
        "이동 기록: .state/reclass/%s (되돌리기: python3 bin/wikictl.py reclass revert .state/reclass/%s)" % (
            os.path.basename(applied), os.path.basename(applied)),
    ] + ["`%s` → `%s`" % (s, t) for s, t in list(mapping.items())[:50]])
    print("적용했다. 기록: .state/reclass/%s" % os.path.basename(applied))
    return 0


def reclass_revert(path):
    full = path if os.path.isabs(path) else os.path.join(WIKI, path)
    rows = load_moves(full)
    os.makedirs(RECLASS, exist_ok=True)
    rev = os.path.join(RECLASS, "revert.tsv")
    with open(rev, "w", encoding="utf-8") as f:
        for r in rows:
            f.write("\t".join([r["to"], r["from"], r["old_type"], "되돌리기: " + os.path.basename(path), r["type"]]) + "\n")
    print("주의: 되돌린 위치가 현재 분류 기준에 없으면 실패한다. 그 경우 config/categories.json 을 먼저 되돌린다")
    return reclass_apply(rev, note="재분류 되돌리기")


# ---------------------------------------------------------------- schedule / doctor / note

def agents_dir():
    return os.path.expanduser("~/Library/LaunchAgents")


def schedule_loaded():
    label = "com." + wikiconf.profile()["label"] + ".ingest"
    r = subprocess.run(["launchctl", "print", "gui/%d/%s" % (os.getuid(), label)], capture_output=True, text=True)
    return r.returncode == 0


def cmd_schedule(args):
    sub = args[0] if args else "status"
    items = plists()
    dom = "gui/%d" % os.getuid()
    if sub == "status":
        for label in items:
            r = subprocess.run(["launchctl", "print", "%s/%s" % (dom, label)], capture_output=True, text=True)
            print("%s: %s" % (label, "등록됨" if r.returncode == 0 else "등록 안 됨"))
        p = wikiconf.profile()
        print("정기 수집 %s / 누락 구간 점검 매시 %02d분" % (", ".join(p["schedule"]["ingest"]),
                                                  p["schedule"]["recollect_minute"]))
        return 0
    if sub not in ("install", "remove"):
        sys.exit("사용법: schedule install|remove|status")
    os.makedirs(agents_dir(), exist_ok=True)
    for label, text in items.items():
        dst = os.path.join(agents_dir(), label + ".plist")
        subprocess.run(["launchctl", "bootout", "%s/%s" % (dom, label)], capture_output=True, text=True)
        if sub == "remove":
            if os.path.exists(dst):
                os.remove(dst)
            print("해제: %s" % label)
            continue
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
        r = subprocess.run(["launchctl", "bootstrap", dom, dst], capture_output=True, text=True)
        print("%s: %s" % (label, "등록" if r.returncode == 0 else "등록 실패: " + r.stderr.strip()[:200]))
    return 0


def cmd_doctor(_):
    ok = True

    def line(good, name, detail=""):
        nonlocal ok
        ok = ok and good is not False
        print("[%s] %s%s" % ("ok" if good else ("--" if good is None else "!!"), name, " : " + detail if detail else ""))

    line(sys.version_info >= (3, 9), "python3", sys.version.split()[0])
    try:
        wikiconf.profile(), wikiconf.sources(), wikiconf.categories()
        line(True, "config/*.json")
    except wikiconf.ConfigError as e:
        line(False, "config/*.json", str(e))
        return 1
    line(bool(shutil.which("claude")), "claude CLI", shutil.which("claude") or "PATH 에 없다")
    used = wikiconf.sources(True)
    if any(s["key"] in ("github", "github_mail") for s in used):
        if shutil.which("gh"):
            r = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True)
            line(r.returncode == 0, "gh 로그인", "" if r.returncode == 0 else "gh auth login 필요")
        else:
            line(False, "gh CLI", "PATH 에 없다")
    need = wikiconf.connectors()
    if need and shutil.which("claude"):
        try:
            out = subprocess.run(["claude", "mcp", "list"], capture_output=True, text=True, timeout=120).stdout
        except Exception as e:  # noqa: BLE001
            out = ""
            line(False, "claude mcp list", str(e)[:100])
        for name, keys in need.items():
            good = bool(re.search(r"(?m)^claude\.ai %s: .*Connected" % re.escape(name), out))
            line(good, "커넥터 %s" % name, "소스 %s%s" % (",".join(keys), "" if good else " / claude.ai 설정에서 연결 필요"))
    for s in used:
        line(os.path.exists(os.path.join(WIKI, s["rule"])), "수집 절차 %s" % s["key"], s["rule"])
    line(os.path.exists(os.path.join(wikiconf.CONFIG, "sources.md")), "config/sources.md")
    tools_ok = all(os.path.exists(os.path.join(WIKI, "bin", n)) for n in ("allowed_tools.txt", "denied_tools.txt"))
    line(tools_ok, "headless 허용·금지 도구 목록", "" if tools_ok else "python3 bin/wikictl.py sync 필요")
    r = subprocess.run(["security", "find-generic-password", "-s", "llm-wiki-setup-claude-oauth-token"],
                       capture_output=True, text=True)
    line(None if r.returncode else True, "keychain llm-wiki-setup-claude-oauth-token",
         "있음" if r.returncode == 0 else "없음(로그인 세션으로 실행한다. 선택 사항)")
    line(None if not schedule_loaded() else True, "launchd 일정",
         "등록됨" if schedule_loaded() else "등록 안 됨(python3 bin/wikictl.py schedule install)")
    d = reclass_diff()
    line(None if d["pending"] else True, "분류 기준 적용", "재분류 대기" if d["pending"] else "최신")
    return 0 if ok else 1


def cmd_note(args):
    text = " ".join(args).strip()
    if not text:
        sys.exit('사용법: note "<내용>"')
    text = re.sub(r"\s*\n\s*", " / ", text)
    path = os.path.join(WIKI, "inbox", time.strftime("%Y-%m-%d") + ".md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("# %s 메모\n\n" % time.strftime("%Y-%m-%d"))
        f.write("- %s %s\n" % (time.strftime("%H:%M"), text))
    print("메모 추가: inbox/%s" % os.path.basename(path))
    return 0


def main():
    cmds = {"show": cmd_show, "get": cmd_get, "sync": cmd_sync, "sources": cmd_sources,
            "categories": cmd_categories, "index": cmd_index, "reclass": cmd_reclass,
            "schedule": cmd_schedule, "doctor": cmd_doctor, "note": cmd_note}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.stderr.write(__doc__)
        return 1
    try:
        return cmds[sys.argv[1]](sys.argv[2:])
    except wikiconf.ConfigError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    sys.exit(main())
