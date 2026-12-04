#!/bin/bash
# dev-wiki skill 을 ~/.claude/skills/dev-wiki 로 복사한다. 다시 실행하면 새 버전으로 덮어쓴다.
# 이미 만든 wiki 디렉토리는 건드리지 않는다. wiki 의 스크립트·규칙은 Claude Code 에서 `/dev-wiki upgrade` 로 맞춘다.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)/skills/dev-wiki"
DST="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}/dev-wiki"

command -v python3 >/dev/null || { echo "python3 가 필요하다" >&2; exit 1; }
command -v claude >/dev/null || echo "주의: claude CLI 가 PATH 에 없다. 정기 수집을 쓰려면 Claude Code 를 설치한다"

mkdir -p "$DST"
# 복사만 한다(대상에만 있는 파일은 지우지 않는다).
rsync -a --exclude '__pycache__' --exclude '.DS_Store' "$SRC/" "$DST/"
echo "설치: $DST (버전 $(cat "$DST/VERSION"))"
echo "Claude Code 를 다시 시작한 뒤 '/dev-wiki setup' 을 실행한다. 기존 wiki 가 있으면 '/dev-wiki upgrade'."
