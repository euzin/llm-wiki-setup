#!/usr/bin/env python3
"""GitHub organization 활동 수집기. 대상 organization 은 config/sources.json 의 github.params.org 다.

gh CLI 로 organization 의 commit, PR, review, comment, issue 를 읽어
.state/github_events.tsv 에 한 줄에 한 건씩 누적한다. 대시보드의 "GitHub 활동" 탭이
이 파일을 사람별로 집계한다. LLM 을 거치지 않으므로 건수는 GitHub API 응답과 같다.

    python3 bin/github_activity.py                  # 최근 3일
    python3 bin/github_activity.py --since 2026-11-01T00:00:00Z
    python3 bin/github_activity.py --full           # 저장소 생성 이후 전체

    python3 bin/github_activity.py --repos-only     # 저장소 목록만 갱신

같은 구간을 다시 수집해도 key(1열)가 같으면 덮어쓰므로 중복되지 않는다.
제목은 첫 줄만 저장한다. 본문·diff 는 저장하지 않는다.

저장소 목록은 실행할 때마다 .state/github_repos.tsv 에 남기고 직전 내용과 저장소 id 로 비교한다.
신규·삭제·archive·이름 변경·공개 범위 변경은 .state/github_repo_changes.tsv 에 한 줄씩 추가한다.
목록에서 사라진 저장소는 행을 지우지 않고 status 를 deleted 로 바꾼다(삭제와 org 밖 이전을 구분하지 못한다).
이름이 바뀌면 github_events.tsv 의 옛 이름 행을 새 이름으로 고친다.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wikiconf  # noqa: E402

_SRC = wikiconf.source("github") or {"enabled": False, "params": {}}
ORG = _SRC["params"].get("org", "") if _SRC["enabled"] else ""
WIKI = wikiconf.WIKI
OUT = os.path.join(WIKI, ".state", "github_events.tsv")
REPOS = os.path.join(WIKI, ".state", "github_repos.tsv")
CHANGES = os.path.join(WIKI, ".state", "github_repo_changes.tsv")
RCOLS = ["id", "name", "status", "empty", "visibility", "created_at", "pushed_at",
         "first_seen", "last_seen", "removed_at", "prev_names", "language", "description"]
# status: active | archived | deleted.  empty: 1 이면 commit 이 없는 저장소.  prev_names: 옛 이름(쉼표 구분)
CCOLS = ["ts", "change", "id", "name", "detail"]
# change: created | deleted | restored | renamed | archived | unarchived | visibility
COLS = ["key", "ts", "repo", "kind", "ref", "login", "name", "title", "url", "extra"]
# kind: commit | pr_open | pr_merge | pr_close | review | review_comment | comment | issue_open | issue_close
SECRET_RE = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,})")

Q_PR = """
query($q: String!, $endCursor: String) {
  search(query: $q, type: ISSUE, first: 40, after: $endCursor) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest {
      number title url createdAt mergedAt closedAt state
      repository { name }
      author { __typename login }
      mergedBy { __typename login }
      reviews(first: 100) { nodes { databaseId state submittedAt url author { __typename login } } }
      comments(first: 100) { nodes { databaseId createdAt url author { __typename login } } }
      reviewThreads(first: 100) { nodes { comments(first: 50) { nodes { databaseId createdAt url author { __typename login } } } } }
    } }
  }
}"""

Q_ISSUE = """
query($q: String!, $endCursor: String) {
  search(query: $q, type: ISSUE, first: 50, after: $endCursor) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on Issue {
      number title url createdAt closedAt state
      repository { name }
      author { __typename login }
      comments(first: 100) { nodes { databaseId createdAt url author { __typename login } } }
      timelineItems(last: 5, itemTypes: [CLOSED_EVENT]) { nodes { ... on ClosedEvent { createdAt actor { __typename login } } } }
    } }
  }
}"""


def gh(args):
    r = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("gh %s: %s" % (" ".join(args[:3]), r.stderr.strip()[:300]))
    return r.stdout


def gh_json_stream(args):
    """--paginate 출력(JSON 문서가 이어 붙은 형태)을 문서 단위로 읽는다."""
    out = gh(args)
    dec = json.JSONDecoder()
    i, n = 0, len(out)
    while i < n:
        while i < n and out[i].isspace():
            i += 1
        if i >= n:
            break
        obj, i = dec.raw_decode(out, i)
        yield obj


def who(actor):
    if not actor:
        return ""
    login = actor.get("login") or ""
    if actor.get("__typename") == "Bot" and not login.endswith("[bot]"):
        login += "[bot]"
    return login


def clean(s):
    s = (s or "").split("\n", 1)[0]
    s = re.sub(r"[\t\r]+", " ", s).strip()
    return SECRET_RE.sub("[비밀정보 생략]", s)[:200]


def load():
    rows = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for line in f.read().splitlines()[1:]:
                c = line.split("\t")
                if len(c) == len(COLS):
                    rows[c[0]] = dict(zip(COLS, c))
    return rows


def save(rows):
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\t".join(COLS) + "\n")
        for r in sorted(rows.values(), key=lambda r: (r["ts"], r["key"])):
            f.write("\t".join(r[c] for c in COLS) + "\n")
    os.replace(tmp, OUT)


def load_repos():
    rows = {}
    if os.path.exists(REPOS):
        with open(REPOS, encoding="utf-8") as f:
            for line in f.read().splitlines()[1:]:
                c = line.split("\t")
                if len(c) >= 11:  # language, description 열은 나중에 추가했다. 없으면 빈 값으로 채운다
                    rows[c[0]] = dict(zip(RCOLS, c + [""] * (len(RCOLS) - len(c))))
    return rows


def sync_repos(listed, events):
    """gh repo list 결과를 직전 snapshot 과 저장소 id 로 비교해 github_repos.tsv 를 갱신한다.

    변경 내역(dict 목록)을 돌려준다. 이름이 바뀐 저장소는 events 의 옛 이름 행을 새 이름으로 고친다.
    """
    if not listed:
        raise RuntimeError("gh repo list 결과가 0건이다. 저장소 목록을 갱신하지 않는다")
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    old = load_repos()
    first = not old
    changes = []

    def log(change, r, detail=""):
        changes.append({"ts": now, "change": change, "id": r["id"], "name": r["name"], "detail": detail})

    seen = set()
    for rp in listed:
        rid = rp["id"]
        seen.add(rid)
        status = "archived" if rp.get("isArchived") else "active"
        cur = {"id": rid, "name": rp["name"], "status": status, "empty": "1" if rp.get("isEmpty") else "0",
               "visibility": (rp.get("visibility") or "").lower(), "created_at": rp.get("createdAt") or "",
               "pushed_at": rp.get("pushedAt") or "", "first_seen": now, "last_seen": now,
               "removed_at": "", "prev_names": "", "language": (rp.get("primaryLanguage") or {}).get("name") or "",
               "description": clean(rp.get("description"))}
        prev = old.get(rid)
        if prev is None:
            if not first:
                log("created", cur, "생성 %s, %s" % (cur["created_at"], cur["visibility"]))
        else:
            cur["first_seen"] = prev["first_seen"]
            cur["prev_names"] = prev["prev_names"]
            if prev["status"] == "deleted":
                log("restored", cur, "목록에서 사라졌다가 다시 나타남(사라진 시각 %s)" % prev["removed_at"])
                prev = dict(prev, status=status)
            if prev["name"] != cur["name"]:
                names = [n for n in prev["prev_names"].split(",") if n and n != cur["name"]]
                if prev["name"] not in names:
                    names.append(prev["name"])
                cur["prev_names"] = ",".join(names)
                log("renamed", cur, "%s → %s" % (prev["name"], cur["name"]))
                rename_events(events, prev["name"], cur["name"])
            if prev["status"] != status:
                log("archived" if status == "archived" else "unarchived", cur)
            if prev["visibility"] and prev["visibility"] != cur["visibility"]:
                log("visibility", cur, "%s → %s" % (prev["visibility"], cur["visibility"]))
        old[rid] = cur
    for rid, prev in old.items():
        if rid not in seen and prev["status"] != "deleted":
            prev["status"], prev["removed_at"] = "deleted", now
            log("deleted", prev, "gh repo list 에서 사라짐. 마지막 확인 %s" % prev["last_seen"])

    tmp = REPOS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\t".join(RCOLS) + "\n")
        for r in sorted(old.values(), key=lambda r: r["name"].lower()):
            f.write("\t".join(r[c] for c in RCOLS) + "\n")
    os.replace(tmp, REPOS)
    if changes:
        new_file = not os.path.exists(CHANGES)
        with open(CHANGES, "a", encoding="utf-8") as f:
            if new_file:
                f.write("\t".join(CCOLS) + "\n")
            for c in changes:
                f.write("\t".join(clean(c[k]) for k in CCOLS) + "\n")
    return changes


def rename_events(events, old_name, new_name):
    """저장소 이름이 바뀌면 이미 쌓인 이벤트의 repo, key, url 을 새 이름으로 고친다."""
    for key in [k for k, r in events.items() if r["repo"] == old_name]:
        r = events.pop(key)
        r["repo"] = new_name
        r["key"] = new_name + key[len(old_name):]
        r["url"] = r["url"].replace("/%s/%s/" % (ORG, old_name), "/%s/%s/" % (ORG, new_name))
        events.setdefault(r["key"], r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="UTC ISO 시각 (예: 2026-11-01T00:00:00Z). 기본은 3일 전")
    ap.add_argument("--full", action="store_true", help="전체 기간")
    ap.add_argument("--repos-only", action="store_true", help="저장소 목록(github_repos.tsv)만 갱신")
    a = ap.parse_args()
    if not ORG:
        print("github 소스를 쓰지 않거나 params.org 가 비어 있다. 건너뜀")
        return 0
    if a.full:
        since = "2000-01-01T00:00:00Z"
    else:
        since = a.since or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3 * 86400))
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", since):
        sys.exit("--since 는 YYYY-MM-DDTHH:MM:SSZ 형식이어야 한다")

    rows = load()
    before = len(rows)
    errors = []

    def put(kind, repo, ident, ts, login, title, url, ref="", name="", extra=""):
        if not ts or ts < since:
            return
        key = "%s/%s/%s" % (repo, kind, ident)
        rows[key] = {"key": key, "ts": ts, "repo": repo, "kind": kind, "ref": str(ref), "login": login or "",
                     "name": clean(name), "title": clean(title), "url": url or "", "extra": extra}

    # 0) 저장소 목록 snapshot. 실패하면 직전 snapshot 을 그대로 둔다.
    repos = []
    try:
        repos = json.loads(gh(["repo", "list", ORG, "--limit", "1000", "--json",
                               "id,name,pushedAt,createdAt,isArchived,isEmpty,visibility,defaultBranchRef,"
                               "description,primaryLanguage"]))
        changes = sync_repos(repos, rows)
        print("github_repos.tsv: %d개 확인, 변경 %d건" % (len(repos), len(changes)))
        for c in changes:
            print("저장소 변경: %s %s %s" % (c["change"], c["name"], c["detail"]))
        if any(c["change"] == "renamed" for c in changes):
            save(rows)
    except Exception as e:
        errors.append("repo list: %s" % e)
    if a.repos_only:
        for e in errors:
            print("실패: " + e, file=sys.stderr)
        return 1 if errors else 0

    # 1) default branch commit
    for rp in repos:
        if not rp.get("defaultBranchRef") or not rp["defaultBranchRef"].get("name"):
            continue
        if (rp.get("pushedAt") or "") < since:
            continue
        repo = rp["name"]
        try:
            for page in gh_json_stream(["api", "--paginate", "-X", "GET", "repos/%s/%s/commits" % (ORG, repo),
                                        "-f", "since=" + since, "-f", "per_page=100"]):
                for c in page:
                    cm = c["commit"]
                    login = (c.get("author") or {}).get("login") or ""
                    if (c.get("author") or {}).get("type") == "Bot" and not login.endswith("[bot]"):
                        login += "[bot]"
                    merge = len(c.get("parents") or []) > 1
                    put("commit", repo, c["sha"], cm["committer"]["date"], login, cm["message"], c["html_url"],
                        ref=c["sha"][:7], name=cm["author"]["name"], extra="merge" if merge else "")
        except Exception as e:  # 한 저장소가 실패해도 나머지는 계속한다
            errors.append("%s commits: %s" % (repo, e))

    # 2) PR, review, comment
    day = since[:10]
    try:
        for page in gh_json_stream(["api", "graphql", "--paginate", "-f", "query=" + Q_PR,
                                    "-f", "q=org:%s is:pr updated:>=%s" % (ORG, day)]):
            for p in page["data"]["search"]["nodes"]:
                if not p:
                    continue
                repo, n, t = p["repository"]["name"], p["number"], p["title"]
                put("pr_open", repo, n, p["createdAt"], who(p["author"]), t, p["url"], ref="#%d" % n)
                if p["mergedAt"]:
                    put("pr_merge", repo, n, p["mergedAt"], who(p["mergedBy"]), t, p["url"], ref="#%d" % n,
                        extra="author=" + who(p["author"]))
                elif p["closedAt"]:
                    put("pr_close", repo, n, p["closedAt"], "", t, p["url"], ref="#%d" % n,
                        extra="author=" + who(p["author"]))
                for r in p["reviews"]["nodes"]:
                    # PENDING 은 제출 전이다. 작성자가 자기 PR 에 남긴 COMMENTED 는 답글이므로 review 로 세지 않는다.
                    if r["state"] == "PENDING" or (r["state"] == "COMMENTED" and who(r["author"]) == who(p["author"])):
                        continue
                    put("review", repo, r["databaseId"], r["submittedAt"], who(r["author"]), t, r["url"],
                        ref="#%d" % n, extra=r["state"])
                for c in p["comments"]["nodes"]:
                    put("comment", repo, c["databaseId"], c["createdAt"], who(c["author"]), t, c["url"], ref="#%d" % n)
                for th in p["reviewThreads"]["nodes"]:
                    for c in th["comments"]["nodes"]:
                        put("review_comment", repo, c["databaseId"], c["createdAt"], who(c["author"]), t, c["url"],
                            ref="#%d" % n)
    except Exception as e:
        errors.append("pr: %s" % e)

    # 3) issue
    try:
        for page in gh_json_stream(["api", "graphql", "--paginate", "-f", "query=" + Q_ISSUE,
                                    "-f", "q=org:%s is:issue updated:>=%s" % (ORG, day)]):
            for p in page["data"]["search"]["nodes"]:
                if not p:
                    continue
                repo, n, t = p["repository"]["name"], p["number"], p["title"]
                put("issue_open", repo, n, p["createdAt"], who(p["author"]), t, p["url"], ref="#%d" % n)
                if p["closedAt"]:
                    ev = p["timelineItems"]["nodes"]
                    closer = who(ev[-1].get("actor")) if ev and ev[-1] else ""
                    put("issue_close", repo, n, p["closedAt"], closer, t, p["url"], ref="#%d" % n)
                for c in p["comments"]["nodes"]:
                    put("comment", repo, c["databaseId"], c["createdAt"], who(c["author"]), t, c["url"], ref="#%d" % n)
    except Exception as e:
        errors.append("issue: %s" % e)

    save(rows)
    print("github_events.tsv: %d건 (신규 %d), since %s" % (len(rows), len(rows) - before, since))
    for e in errors:
        print("실패: " + e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
