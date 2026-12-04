#!/bin/bash
# 정기 수집. launchd(com.<label>.ingest)가 config/profile.json 의 schedule.ingest 시각에 실행한다.
# 수동 실행: bin/run_ingest.sh          (DRY_RUN=1 이면 프롬프트만 출력)
set -uo pipefail
. "$(dirname "$0")/lib_common.sh"

LAST="$STATE/last_success_epoch"
MIN_WINDOW=$(conf min_window)    # 최소 구간(기본 12시간)
MAX_WINDOW=$(conf max_window)    # 장기간 미실행 시 최대 구간(기본 7일)
SRC_KEYS="$(conf gap_sources)"   # SOURCES 줄에 쓰는 소스(사용 중인 원격 소스)
SRC_LINE="SOURCES:"
for k in $SRC_KEYS; do SRC_LINE="$SRC_LINE $k=ok"; done

if ! acquire_lock; then
  echo "[$STAMP] 이미 실행 중 (lock ${LOCK_AGE:-?}s)" >> "$STATE/logs/skipped.log"
  exit 0
fi

# 수집 구간: 마지막 성공 시각 ~ 현재.
if [ -f "$LAST" ]; then SINCE=$(cat "$LAST"); else SINCE=$((NOW - MIN_WINDOW)); fi
[ $((NOW - SINCE)) -lt "$MIN_WINDOW" ] && SINCE=$((NOW - MIN_WINDOW))
[ $((NOW - SINCE)) -gt "$MAX_WINDOW" ] && SINCE=$((NOW - MAX_WINDOW))

SINCE_ISO=$(date -r "$SINCE" '+%Y-%m-%dT%H:%M:%S%z')
NOW_ISO=$(date -r "$NOW" '+%Y-%m-%dT%H:%M:%S%z')
SINCE_UTC=$(date -u -r "$SINCE" '+%Y-%m-%dT%H:%M:%SZ')
NOW_UTC=$(date -u -r "$NOW" '+%Y-%m-%dT%H:%M:%SZ')

PROMPT="CLAUDE.md 의 '정기 수집 절차'를 처음부터 끝까지 실행하라. 질문하지 말고 끝까지 진행한다.

- 실행 ID: $STAMP
- 수집 구간(현지 시각): $SINCE_ISO ~ $NOW_ISO
- 수집 구간(UTC): $SINCE_UTC ~ $NOW_UTC
- 수집 구간(epoch): $SINCE ~ $NOW
- 수집 대상 소스는 config/sources.json 에서 enabled 가 true 인 소스다.

끝에서 둘째 줄에 소스별 결과를 '$SRC_LINE' 형식 한 줄로 출력하라.
도구가 없거나 오류가 나서 그 소스를 읽지 못했으면 ok 대신 fail 로 쓴다(읽었는데 0건이면 ok).
마지막 줄에 'INGEST_OK' 또는 'INGEST_FAIL: <사유>' 를 출력하라."

# 점검용: PROMPT_OVERRIDE 가 있으면 그 프롬프트로 한 번 실행하고 상태는 건드리지 않는다.
if [ -n "${PROMPT_OVERRIDE:-}" ]; then
  load_allowed
  claude -p "$PROMPT_OVERRIDE" --permission-mode acceptEdits --allowedTools "${ALLOWED[@]}" --disallowedTools "${DENIED[@]}"
  exit $?
fi

if [ "${DRY_RUN:-0}" = "1" ]; then
  printf '%s\n' "$PROMPT"
  exit 0
fi

. "$WIKI/bin/lib_auth.sh"
select_auth

# 실패 분류. 로그의 claude 출력에서 사유를 한 단어로 판정한다(원문은 알림에 넣지 않는다).
classify_failure() {
  if grep -qiE 'Failed to authenticate|time limit|claude auth login|setup-token|not logged in' "$1"; then echo "인증 만료"
  elif grep -qiE "couldn't reach|could not connect|ENOTFOUND|ECONNREFUSED|network" "$1"; then echo "네트워크 연결 실패"
  elif grep -q '^INGEST_FAIL' "$1"; then echo "수집 절차 실패(INGEST_FAIL)"
  else echo "INGEST_OK 없음(비정상 종료)"; fi
}

GH_ACTIVITY=$(conf github_activity)

# 수집 1회 실행. 실패하면 15분, 1시간 뒤에 한 번씩 다시 시도한다(구간·lock 은 그대로 유지).
RETRY_WAITS=(0 900 3600)
ok=0
reason=""
for i in 0 1 2; do
  wait_s=${RETRY_WAITS[$i]}
  [ "$wait_s" -gt 0 ] && sleep "$wait_s"
  {
    echo "=== $STAMP 시작(시도 $((i+1))/3) / 구간 $SINCE_ISO ~ $NOW_ISO"
    echo "=== 인증 $AUTH_MODE / 미연결 커넥터: ${MCP_MISSING:-없음}"
    if [ "$GH_ACTIVITY" = "1" ]; then
      # 저장소 목록(.state/github_repos.tsv)을 먼저 갱신한다. 신규·삭제·archive·이름 변경은
      # .state/github_repo_changes.tsv 에 쌓이고, 수집이 그 파일을 읽어 wiki 에 반영한다. 실패해도 수집은 계속한다.
      python3 "$WIKI/bin/github_activity.py" --repos-only
      echo "=== 저장소 목록 갱신 종료 rc=$?"
    fi
    # 허용 도구는 bin/allowed_tools.txt, 금지 도구는 bin/denied_tools.txt 에 한 줄에 하나씩 있다(python3 bin/wikictl.py sync 가 만든다).
    load_allowed
    claude -p "$PROMPT" --permission-mode acceptEdits --allowedTools "${ALLOWED[@]}" --disallowedTools "${DENIED[@]}"
    rc=$?
    echo "=== 종료 rc=$rc $(date '+%Y-%m-%dT%H:%M:%S%z')"
  } >> "$LOG" 2>&1
  if grep -q '^INGEST_OK' "$LOG"; then ok=1; break; fi
  reason=$(classify_failure "$LOG")
  echo "[$STAMP] 시도 $((i+1))/3 실패: $reason" >> "$STATE/logs/failed.log"
  # 로그인 세션이 만료됐으면 다음 시도는 token 인증으로 한다. 커넥터가 빠진 소스는 누락 구간으로 남는다.
  [ "$reason" = "인증 만료" ] && fallback_to_token && echo "[$STAMP] 로그인 세션 만료. token 인증으로 전환" >> "$STATE/logs/failed.log"
  if [ "$i" -lt 2 ]; then
    "$WIKI/bin/notify.sh" "$TITLE 수집 실패" "$STAMP 시도 $((i+1))/3 실패($reason). ${RETRY_WAITS[$((i+1))]}초 뒤 재시도"
  fi
done

# 성공으로 끝난 경우에만 구간 시작점을 옮긴다. 실패하면 다음 실행이 같은 구간을 다시 수집한다.
if [ "$ok" = 1 ]; then
  echo "$NOW" > "$LAST"
  result=0
  [ "$i" -gt 0 ] && "$WIKI/bin/notify.sh" "$TITLE 수집 복구" "$STAMP 시도 $((i+1))/3 에서 성공"
  # 수집하지 못한 소스가 있으면 .state/gaps.tsv 에 누락 구간으로 적는다. bin/recollect.sh 가 다시 수집한다.
  gap=$(python3 "$WIKI/bin/gaps.py" record --run "$STAMP" --since "$SINCE" --until "$NOW" --log "$LOG" --mcp-missing "$MCP_MISSING" 2>&1)
  echo "=== 누락 구간 점검: $gap" >> "$LOG"
  case "$gap" in *"누락 구간 기록"*) "$WIKI/bin/notify.sh" "$TITLE 누락 구간 발생" "$STAMP ${gap##*/ }. 다음 점검 주기에 다시 수집합니다" ;; esac
else
  echo "[$STAMP] 최종 실패. $LOG 확인" >> "$STATE/logs/failed.log"
  "$WIKI/bin/notify.sh" "$TITLE 수집 최종 실패" "$STAMP 3회 모두 실패($reason). 다음 실행에서 같은 구간을 다시 수집합니다"
  result=1
fi

# GitHub 활동 건별 기록(.state/github_events.tsv) 갱신. 대시보드 "GitHub" 탭이 읽는다.
# 구간 시작 하루 전부터 다시 읽는다(key 가 같으면 덮어쓰므로 중복되지 않는다).
if [ "$GH_ACTIVITY" = "1" ]; then
  {
    echo "=== GitHub 활동 수집 $(date '+%Y-%m-%dT%H:%M:%S%z')"
    python3 "$WIKI/bin/github_activity.py" --since "$(date -u -r $((SINCE - 86400)) '+%Y-%m-%dT%H:%M:%SZ')"
    grc=$?
    echo "=== GitHub 활동 수집 종료 rc=$grc"
  } >> "$LOG" 2>&1
  [ "$grc" -ne 0 ] && echo "[$STAMP] GitHub 활동 수집 실패 rc=$grc. $LOG 확인" >> "$STATE/logs/failed.log"
fi

# 수집이 실패해도 일부 페이지가 바뀌었을 수 있으므로 정리는 항상 실행한다.
POST_RC=0
post_process >> "$LOG" 2>&1
[ "$POST_RC" -ne 0 ] && echo "[$STAMP] 대시보드 재생성 실패 rc=$POST_RC. $LOG 확인" >> "$STATE/logs/failed.log"

exit "$result"
