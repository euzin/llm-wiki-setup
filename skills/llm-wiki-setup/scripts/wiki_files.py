#!/usr/bin/env python3
"""wiki 디렉토리를 만들거나(new), skill 이 배포하는 파일만 새 버전으로 바꾼다(upgrade).

    python3 wiki_files.py new <wiki 디렉토리> [--preset personal|ops_team]
    python3 wiki_files.py upgrade <wiki 디렉토리> [--dry-run]
    python3 wiki_files.py presets

new      template/ 을 복사하고 preset 의 분류 기준을 config/categories.json 으로 둔다.
         대상 디렉토리에 CLAUDE.md 나 config/ 가 이미 있으면 아무것도 하지 않는다.
upgrade  skill 이 배포하는 파일(CLAUDE.md, bin/, dashboard/build.py, dashboard/template.html, rules/)만 바꾼다.
         config/, pages/, raw/, inbox/, log.md, todo.md, .state/ 는 건드리지 않는다.
         내용이 달라 덮어쓰는 파일은 .state/upgrade_backup/<시각>/ 에 먼저 복사한다.
         config/sources.json 에 새 버전에서 추가된 소스가 있으면 enabled=false 로 덧붙인다.
"""
import filecmp
import json
import os
import shutil
import sys
import time

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(SKILL, "template")
PRESETS = os.path.join(SKILL, "presets")
# upgrade 가 바꾸는 범위. 그 밖의 파일은 사용자 것이다.
MANAGED_DIRS = ["bin", "rules"]
MANAGED_FILES = ["CLAUDE.md", "dashboard/build.py", "dashboard/template.html"]
SKIP_NAMES = {"__pycache__", ".DS_Store", "allowed_tools.txt", "denied_tools.txt"}


def version():
    try:
        with open(os.path.join(SKILL, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "unknown"


def presets():
    out = {}
    for fn in sorted(os.listdir(PRESETS)):
        if fn.startswith("categories_") and fn.endswith(".json"):
            with open(os.path.join(PRESETS, fn), encoding="utf-8") as f:
                data = json.load(f)
            out[fn[len("categories_"):-5]] = (os.path.join(PRESETS, fn), data)
    return out


def template_files(only_managed=False):
    """template/ 기준 상대경로 목록."""
    out = []
    for root, dirs, files in os.walk(TEMPLATE):
        dirs[:] = [d for d in dirs if d not in SKIP_NAMES]
        for fn in files:
            if fn in SKIP_NAMES or fn.endswith(".pyc"):
                continue
            rel = os.path.relpath(os.path.join(root, fn), TEMPLATE)
            if only_managed and not (rel in MANAGED_FILES or rel.split(os.sep)[0] in MANAGED_DIRS):
                continue
            out.append(rel)
    return sorted(out)


def copy(rel, dst_root):
    dst = os.path.join(dst_root, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(os.path.join(TEMPLATE, rel), dst)


def cmd_new(target, preset):
    target = os.path.abspath(os.path.expanduser(target))
    ps = presets()
    if preset not in ps:
        sys.exit("없는 preset: %s (있는 것: %s)" % (preset, ", ".join(ps)))
    if os.path.exists(os.path.join(target, "CLAUDE.md")) or os.path.exists(os.path.join(target, "config")):
        sys.exit("이미 wiki 가 있는 디렉토리다: %s (기존 wiki 는 upgrade 를 쓴다)" % target)
    os.makedirs(target, exist_ok=True)
    for rel in template_files():
        copy(rel, target)
    shutil.copyfile(ps[preset][0], os.path.join(target, "config", "categories.json"))
    os.makedirs(os.path.join(target, ".state"), exist_ok=True)
    with open(os.path.join(target, ".state", "skill_version"), "w", encoding="utf-8") as f:
        f.write(version() + "\n")
    print("wiki 생성: %s (preset %s, skill %s)" % (target, preset, version()))
    print("다음: config/profile.json, config/sources.json, config/sources.md 를 채우고 `python3 bin/wikictl.py sync` 를 실행한다")
    return 0


def cmd_upgrade(target, dry):
    target = os.path.abspath(os.path.expanduser(target))
    if not os.path.exists(os.path.join(target, "config", "categories.json")):
        sys.exit("wiki 디렉토리가 아니다: %s" % target)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    backup = os.path.join(target, ".state", "upgrade_backup", stamp)
    added, changed = [], []
    for rel in template_files(only_managed=True):
        dst = os.path.join(target, rel)
        if not os.path.exists(dst):
            added.append(rel)
        elif not filecmp.cmp(os.path.join(TEMPLATE, rel), dst, shallow=False):
            changed.append(rel)
    # 새 버전에서 추가된 소스 정의를 사용 안 함 상태로 덧붙인다.
    with open(os.path.join(TEMPLATE, "config", "sources.json"), encoding="utf-8") as f:
        tpl_sources = json.load(f)["sources"]
    spath = os.path.join(target, "config", "sources.json")
    with open(spath, encoding="utf-8") as f:
        cur = json.load(f)
    have = {s.get("key") for s in cur.get("sources", [])}
    new_sources = [dict(s, enabled=False) for s in tpl_sources if s["key"] not in have]

    print("skill %s → wiki %s" % (version(), target))
    print("새 파일 %d개: %s" % (len(added), ", ".join(added) or "없음"))
    print("바뀌는 파일 %d개: %s" % (len(changed), ", ".join(changed) or "없음"))
    print("추가되는 소스 정의: %s" % (", ".join(s["key"] for s in new_sources) or "없음"))
    if dry:
        print("dry-run: 파일을 바꾸지 않았다")
        return 0
    for rel in changed:
        bdst = os.path.join(backup, rel)
        os.makedirs(os.path.dirname(bdst), exist_ok=True)
        shutil.copy2(os.path.join(target, rel), bdst)
    for rel in added + changed:
        copy(rel, target)
    if new_sources:
        bdst = os.path.join(backup, "config", "sources.json")
        os.makedirs(os.path.dirname(bdst), exist_ok=True)
        shutil.copy2(spath, bdst)
        cur["sources"] = cur.get("sources", []) + new_sources
        with open(spath, "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False, indent=2)
            f.write("\n")
    with open(os.path.join(target, ".state", "skill_version"), "w", encoding="utf-8") as f:
        f.write(version() + "\n")
    if changed or new_sources:
        print("이전 파일 백업: %s" % os.path.relpath(backup, target))
    print("다음: `python3 bin/wikictl.py sync` 와 `python3 bin/wikictl.py doctor` 를 실행한다")
    return 0


def main():
    a = sys.argv[1:]
    if a and a[0] == "presets":
        for name, (_, data) in presets().items():
            print("%s: %s" % (name, data.get("description", "")))
            print("   분류: %s" % ", ".join("%s(%s)" % (c["label"], c["key"]) for c in data["categories"]))
        return 0
    if len(a) >= 2 and a[0] == "new":
        preset = a[a.index("--preset") + 1] if "--preset" in a else "personal"
        return cmd_new(a[1], preset)
    if len(a) >= 2 and a[0] == "upgrade":
        return cmd_upgrade(a[1], "--dry-run" in a)
    sys.stderr.write(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
