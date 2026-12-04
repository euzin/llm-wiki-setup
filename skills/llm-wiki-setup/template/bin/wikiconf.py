#!/usr/bin/env python3
"""wiki 설정 읽기 모듈. bin/ 과 dashboard/ 의 스크립트가 import 해서 쓴다.

설정 파일 3개는 서로 다른 것을 정한다.
    config/profile.json     누구의 wiki 인지, 실행 일정, 수집 구간, 페이지 크기 상한
    config/sources.json     수집 소스 목록(사용 여부, 필요한 커넥터, 허용 도구, 소스별 값)
    config/categories.json  분류 기준(분류 디렉토리, type, 어떤 항목을 어디에 반영하는지)

소스별 수집 범위(채널 등급, 메일 조건 등 사람이 읽고 고치는 내용)는 config/sources.md 에 있다.
"""
import json
import os
import re

WIKI = os.environ.get("LLMWIKI_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(WIKI, "config")
STATE = os.path.join(WIKI, ".state")
PAGES = os.path.join(WIKI, "pages")

FALLBACK_COLORS = ["#5b6fd6", "#1f9488", "#d08a1e", "#d1495b", "#4f9a3d", "#a657c2",
                   "#7d8696", "#2f8fd0", "#57606a", "#b8642b", "#3d8f6e", "#8a5fbf"]
ROLES = ("timeline", "people", "github_digest", "inbox")


class ConfigError(Exception):
    pass


def _load(name):
    path = os.path.join(CONFIG, name)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        raise ConfigError("설정 파일이 없다: config/%s" % name)
    except ValueError as e:
        raise ConfigError("config/%s 의 JSON 형식 오류: %s" % (name, e))


def profile():
    p = _load("profile.json")
    p.setdefault("title", "업무 wiki")
    p.setdefault("owner", {})
    p.setdefault("schedule", {})
    p["schedule"].setdefault("ingest", ["08:00", "20:00"])
    p["schedule"].setdefault("recollect_minute", 30)
    p.setdefault("window", {})
    p["window"].setdefault("min_hours", 12)
    p["window"].setdefault("max_days", 7)
    p.setdefault("max_page_kb", 25)
    if not p.get("label"):
        p["label"] = "llm-wiki-setup." + slug(os.path.basename(WIKI))
    return p


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "wiki"


def sources(enabled_only=False):
    data = _load("sources.json")
    out = []
    for s in data.get("sources", []):
        if not s.get("key"):
            raise ConfigError("config/sources.json: key 가 없는 소스가 있다")
        s.setdefault("label", s["key"])
        s.setdefault("enabled", False)
        s.setdefault("connector", "")
        s.setdefault("tools", [])
        s.setdefault("params", {})
        s.setdefault("raw", s["key"])
        # gap: 구간 단위 누락 추적 대상인지. 로컬 파일 소스(local_docs, inbox)는 파일 상태로 추적하므로 False.
        s.setdefault("gap", True)
        s.setdefault("rule", "rules/collect/%s.md" % s["key"])
        if s["enabled"] or not enabled_only:
            out.append(s)
    return out


def source(key):
    for s in sources():
        if s["key"] == key:
            return s
    return None


def gap_sources():
    """SOURCES 줄과 .state/gaps.tsv 에 쓰는 소스 key 목록(사용 중이고 gap 추적 대상)."""
    return [s["key"] for s in sources(True) if s["gap"]]


def connectors():
    """사용 중인 소스가 필요로 하는 claude.ai 커넥터 이름 → 소스 key 목록."""
    m = {}
    for s in sources(True):
        if s["connector"]:
            m.setdefault(s["connector"], []).append(s["key"])
    return m


def categories_raw():
    return _load("categories.json")


def categories():
    """분류 목록. 각 항목에 key, type, label, color 와 dir 또는 file 이 채워진다."""
    data = categories_raw()
    out, seen_key, seen_type, seen_loc = [], set(), set(), set()
    for i, c in enumerate(data.get("categories", [])):
        key = c.get("key")
        if not key:
            raise ConfigError("config/categories.json: key 가 없는 분류가 있다")
        if bool(c.get("dir")) == bool(c.get("file")):
            raise ConfigError("config/categories.json: 분류 %s 는 dir 과 file 중 하나만 가져야 한다" % key)
        c.setdefault("type", key)
        c.setdefault("label", key)
        c.setdefault("color", FALLBACK_COLORS[i % len(FALLBACK_COLORS)])
        c.setdefault("role", "")
        loc = c.get("dir") or c.get("file")
        if not re.match(r"^[^/\\.][^/\\]*$", loc) and not c.get("file"):
            raise ConfigError("config/categories.json: 분류 %s 의 dir 은 pages/ 바로 아래 한 단계 이름이어야 한다" % key)
        for val, seen, what in ((key, seen_key, "key"), (c["type"], seen_type, "type"), (loc, seen_loc, "dir/file")):
            if val in seen:
                raise ConfigError("config/categories.json: %s 가 겹친다: %s" % (what, val))
            seen.add(val)
        if c["role"] and c["role"] not in ROLES:
            raise ConfigError("config/categories.json: 분류 %s 의 role 은 %s 중 하나다" % (key, ", ".join(ROLES)))
        out.append(c)
    return out


def category_by_role(role):
    for c in categories():
        if c["role"] == role:
            return c
    return None


def category_of(rel):
    """pages/ 기준이 아닌 wiki 기준 상대경로(pages/…)가 속한 분류. 없으면 None."""
    if not rel.startswith("pages/"):
        return None
    rest = rel[len("pages/"):]
    for c in categories():
        if c.get("file") and rest == c["file"]:
            return c
        if c.get("dir") and rest.startswith(c["dir"] + "/"):
            return c
    return None


def parse_frontmatter(text):
    """(meta, body). meta 의 sources 는 list, 나머지는 문자열."""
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


def page_files():
    """pages/ 아래 모든 md 의 wiki 기준 상대경로."""
    out = []
    for root, _, files in os.walk(PAGES):
        for fn in files:
            if fn.endswith(".md"):
                out.append(os.path.relpath(os.path.join(root, fn), WIKI))
    return sorted(out)
