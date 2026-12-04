#!/usr/bin/env python3
"""누락 구간 기록(.state/gaps.tsv).

정기 수집이 INGEST_OK 로 끝났어도 일부 소스를 수집하지 못한 구간을 소스별로 적어 두고,
bin/recollect.sh 가 이 파일의 open 줄을 읽어 다시 수집한다.

  gaps.py record  --run ID --since E --until E --log PATH [--mcp-missing Slack,Gmail]
  gaps.py available --mcp-missing Slack,Gmail    # 지금 수집할 수 있는 소스(쉼표 구분)
  gaps.py plan    [--available slack,mail,...]   # 다시 수집할 구간 한 개: "since until sources". 없으면 exit 1
  gaps.py attempt --since E --until E --sources a,b
  gaps.py close   --run ID --since E --until E --log PATH
  gaps.py status

수집 결과는 로그의 마지막 `SOURCES: slack=ok mail=fail ...` 줄로 판정한다.
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wikiconf  # noqa: E402

WIKI = wikiconf.WIKI
PATH = os.environ.get("DEVWIKI_GAPS") or os.path.join(WIKI, ".state", "gaps.tsv")   # DEVWIKI_GAPS 는 시험용
HEADER = ["since", "until", "source", "detected_run", "status", "attempts", "closed_by"]
# 추적 대상 소스와 커넥터별 소스는 config/sources.json 에서 읽는다(사용 중이고 gap 추적 대상인 소스).
SOURCES = wikiconf.gap_sources()
MCP_SOURCES = wikiconf.connectors()
# 소스를 중지한 뒤에도 예전에 기록된 open 줄을 닫을 수 있도록, 설정에 있는 모든 소스 key 를 안다.
KNOWN = [s["key"] for s in wikiconf.sources()]
MAX_ATTEMPTS = 24   # 이 횟수만큼 다시 시도해도 닫히지 않으면 stale 로 바꾸고 자동 재시도를 멈춘다
MERGE_SLACK = 120   # 앞 구간의 끝과 뒤 구간의 시작이 이 초 이내면 한 구간으로 합친다


def load():
    rows = []
    if not os.path.exists(PATH):
        return rows
    with open(PATH, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#") or line.startswith("since\t"):
                continue
            p = line.split("\t")
            p += [""] * (len(HEADER) - len(p))
            r = dict(zip(HEADER, p))
            r["since"], r["until"] = int(r["since"]), int(r["until"])
            r["attempts"] = int(r["attempts"] or 0)
            rows.append(r)
    return rows


def save(rows):
    rows.sort(key=lambda r: (r["since"], r["source"]))
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\t".join(HEADER) + "\n")
        for r in rows:
            f.write("\t".join(str(r[h]) for h in HEADER) + "\n")
    os.replace(tmp, PATH)


def parse_sources(log_path):
    """로그의 마지막 SOURCES 줄을 {소스: 'ok'|'fail'} 로 돌려준다. 줄이 없으면 None."""
    try:
        text = open(log_path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    found = re.findall(r"(?m)^\W*SOURCES:\s*(.+)$", text)
    if not found:
        return None
    result = {}
    for k, v in re.findall(r"([a-z_]+)\s*=\s*([a-z]+)", found[-1]):
        if k in SOURCES or k in KNOWN:
            result[k] = "ok" if v == "ok" else "fail"
    return result


def kst(epoch):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(epoch))


def cmd_record(a):
    rows = load()
    parsed = parse_sources(a.log)
    failed = set()
    if parsed is None:
        print("SOURCES 줄 없음: 로그로는 소스별 결과를 판정하지 못했다")
    else:
        failed |= {s for s, v in parsed.items() if v != "ok"}
    for name in filter(None, (a.mcp_missing or "").split(",")):
        failed |= set(MCP_SOURCES.get(name.strip(), []))
    added = []
    for s in sorted(failed):
        if any(r["since"] == a.since and r["until"] == a.until and r["source"] == s for r in rows):
            continue
        rows.append({"since": a.since, "until": a.until, "source": s, "detected_run": a.run,
                     "status": "open", "attempts": 0, "closed_by": ""})
        added.append(s)
    if added:
        save(rows)
        print("누락 구간 기록: %s ~ %s / %s" % (kst(a.since), kst(a.until), ",".join(added)))
    else:
        print("누락 구간 없음")
    return 0


def pick(rows, available):
    """open 줄 중 가장 오래된 것에서 시작해 이어지는 구간을 합친다. (since, until, sources) 또는 None."""
    # 중지한 소스의 누락 구간은 다시 수집하지 않는다.
    opens = [r for r in rows if r["status"] == "open" and r["source"] in SOURCES
             and (not available or r["source"] in available)]
    if not opens:
        return None
    opens.sort(key=lambda r: r["since"])
    since, until, srcs = opens[0]["since"], opens[0]["until"], set()
    for r in opens:
        if r["since"] <= until + MERGE_SLACK:
            until = max(until, r["until"])
            srcs.add(r["source"])
    return since, until, [s for s in KNOWN if s in srcs]


def cmd_plan(a):
    available = set(filter(None, (a.available or "").split(",")))
    got = pick(load(), available)
    if not got:
        return 1
    print("%d %d %s" % (got[0], got[1], ",".join(got[2])))
    return 0


def in_range(r, a):
    return r["since"] >= a.since and r["until"] <= a.until


def cmd_attempt(a):
    rows = load()
    targets = set(a.sources.split(","))
    stale = []
    for r in rows:
        if r["status"] == "open" and in_range(r, a) and r["source"] in targets:
            r["attempts"] += 1
            if r["attempts"] >= MAX_ATTEMPTS:
                r["status"] = "stale"
                stale.append(r["source"])
    save(rows)
    if stale:
        print("STALE %s" % ",".join(sorted(set(stale))))
    return 0


def cmd_close(a):
    rows = load()
    parsed = parse_sources(a.log) or {}
    closed, left = set(), set()
    for r in rows:
        if r["status"] != "open" or not in_range(r, a):
            continue
        if parsed.get(r["source"]) == "ok":
            r["status"], r["closed_by"] = "closed", a.run
            closed.add(r["source"])
        else:
            left.add(r["source"])
    save(rows)
    print("닫음: %s / 남음: %s" % (",".join(sorted(closed)) or "없음", ",".join(sorted(left)) or "없음"))
    return 0 if not left else 2


def cmd_status(a):
    rows = load()
    for st in ("open", "stale"):
        sel = [r for r in rows if r["status"] == st]
        print("%s %d줄" % (st, len(sel)))
        for r in sel:
            print("  %s ~ %s  %-11s 발견 %s, 시도 %d" % (kst(r["since"]), kst(r["until"]), r["source"],
                                                    r["detected_run"], r["attempts"]))
    print("closed %d줄" % len([r for r in rows if r["status"] == "closed"]))
    return 0


def cmd_available(a):
    """연결되지 않은 커넥터의 소스를 뺀, 지금 수집할 수 있는 소스."""
    missing = set()
    for name in filter(None, (a.mcp_missing or "").split(",")):
        missing |= set(MCP_SOURCES.get(name.strip(), []))
    print(",".join(s for s in SOURCES if s not in missing))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record")
    p.add_argument("--run", required=True); p.add_argument("--since", type=int, required=True)
    p.add_argument("--until", type=int, required=True); p.add_argument("--log", required=True)
    p.add_argument("--mcp-missing", default="")
    p = sub.add_parser("plan"); p.add_argument("--available", default="")
    p = sub.add_parser("attempt")
    p.add_argument("--since", type=int, required=True); p.add_argument("--until", type=int, required=True)
    p.add_argument("--sources", required=True)
    p = sub.add_parser("close")
    p.add_argument("--run", required=True); p.add_argument("--since", type=int, required=True)
    p.add_argument("--until", type=int, required=True); p.add_argument("--log", required=True)
    sub.add_parser("status")
    p = sub.add_parser("available"); p.add_argument("--mcp-missing", default="")
    a = ap.parse_args()
    return {"record": cmd_record, "plan": cmd_plan, "attempt": cmd_attempt,
            "close": cmd_close, "status": cmd_status, "available": cmd_available}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
