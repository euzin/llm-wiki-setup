# run_ingest.sh, recollect.sh 가 source 해서 쓴다. wiki 위치는 이 파일의 위치로 정한다(디렉토리를 옮겨도 동작한다).
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export LANG="ko_KR.UTF-8"

WIKI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="$WIKI/.state"
LOCK="$STATE/run.lock"
mkdir -p "$STATE/logs"
cd "$WIKI" || exit 1

conf() { python3 "$WIKI/bin/wikictl.py" get "$1"; }

TITLE="$(conf title)"
[ -n "$TITLE" ] || { echo "config/ 를 읽지 못했다. python3 bin/wikictl.py doctor 로 확인" >&2; exit 1; }

NOW=$(date +%s)
STAMP=$(date -r "$NOW" '+%Y-%m-%d_%H%M')
LOG="$STATE/logs/$STAMP.log"

# 중복 실행 방지. 3시간 넘은 lock 은 비정상 종료로 보고 해제한다. 잡지 못하면 1 을 돌려준다.
acquire_lock() {
  if [ -d "$LOCK" ]; then
    local age=$(( NOW - $(stat -f '%m' "$LOCK") ))
    if [ "$age" -lt 10800 ]; then LOCK_AGE=$age; return 1; fi
    rmdir "$LOCK"
  fi
  mkdir "$LOCK" || return 1
  trap 'rmdir "$LOCK" 2>/dev/null' EXIT
}

# headless 실행의 허용 도구(ALLOWED)와 금지 도구(DENIED)를 읽는다. 두 파일은 python3 bin/wikictl.py sync 가 만든다.
# DENIED 에는 bin/, rules/, CLAUDE.md, .claude/, .state/, 설정 JSON 의 파일 수정 금지 규칙과 소스별 쓰기 도구가 들어 있다.
# 어느 한 파일이라도 없으면 실행하지 않는다(금지 목록 없이 수집하지 않는다).
load_allowed() {
  local f line
  for f in allowed_tools.txt denied_tools.txt; do
    [ -s "$WIKI/bin/$f" ] || { echo "bin/$f 가 없다. python3 bin/wikictl.py sync 를 실행한다" >&2; exit 1; }
  done
  ALLOWED=()
  while IFS= read -r line; do [ -n "$line" ] && ALLOWED+=("$line"); done < "$WIKI/bin/allowed_tools.txt"
  DENIED=()
  while IFS= read -r line; do [ -n "$line" ] && DENIED+=("$line"); done < "$WIKI/bin/denied_tools.txt"
}

# 수집 뒤 정리: 사람 이름 링크, index, 점검, 대시보드. 실패해도 수집 결과에는 영향이 없다.
post_process() {
  if [ "$(conf has_people)" = "1" ]; then
    echo "=== 사람 링크 $(date '+%Y-%m-%dT%H:%M:%S%z')"
    python3 "$WIKI/bin/link_people.py" --apply
    echo "=== 사람 링크 종료 rc=$?"
  fi
  echo "=== index 생성 $(date '+%Y-%m-%dT%H:%M:%S%z')"
  python3 "$WIKI/bin/wikictl.py" index
  echo "=== index 생성 종료 rc=$?"
  echo "=== wiki 점검 $(date '+%Y-%m-%dT%H:%M:%S%z')"
  python3 "$WIKI/bin/wiki_lint.py"
  echo "=== wiki 점검 종료 rc=$?"
  echo "=== 대시보드 재생성 $(date '+%Y-%m-%dT%H:%M:%S%z')"
  python3 "$WIKI/dashboard/build.py"
  POST_RC=$?
  echo "=== 대시보드 재생성 종료 rc=$POST_RC"
}
