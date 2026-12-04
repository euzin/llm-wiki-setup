#!/bin/bash
# 누락 구간 재수집. launchd(com.<label>.recollect)가 매시 config/profile.json 의 recollect_minute 분에 실행한다.
# .state/gaps.tsv 에 open 줄이 없으면 아무것도 하지 않고 끝난다(claude 를 호출하지 않는다).
# open 줄이 있으면 가장 오래된 구간 하나를 골라, 지금 연결된 커넥터로 수집할 수 있는 소스만 다시 수집한다.
# 수동 실행: bin/recollect.sh          (DRY_RUN=1 이면 대상 구간과 프롬프트만 출력)
set -uo pipefail
. "$(dirname "$0")/lib_common.sh"

RLOG="$STATE/logs/recollect.log"  # 주기 점검 기록(건너뜀 사유 포함)
note() { echo "[$STAMP] $*" >> "$RLOG"; }

# 대상이 없으면 바로 끝낸다.
python3 "$WIKI/bin/gaps.py" plan >/dev/null || exit 0

# run_ingest.sh 와 같은 lock 을 쓴다. 정기 수집 중에는 실행하지 않는다.
if ! acquire_lock; then note "건너뜀: 다른 수집 실행 중(lock ${LOCK_AGE:-?}s)"; exit 0; fi

# 인증 방식과 커넥터 연결 상태를 확인하고, 지금 수집할 수 있는 소스를 정한다.
. "$WIKI/bin/lib_auth.sh"
select_auth
AVAILABLE=$(python3 "$WIKI/bin/gaps.py" available --mcp-missing "$MCP_MISSING")

PLAN=""
[ -n "$AVAILABLE" ] && PLAN=$(python3 "$WIKI/bin/gaps.py" plan --available "$AVAILABLE")
if [ -z "$PLAN" ]; then
  note "건너뜀: 누락 구간은 있으나 필요한 커넥터가 없음(인증 $AUTH_MODE, 미연결 $MCP_MISSING)"
  # 같은 날에는 한 번만 알린다.
  FLAG="$STATE/recollect_notified"
  TODAY=$(date -r "$NOW" '+%Y-%m-%d')
  if [ "$(cat "$FLAG" 2>/dev/null)" != "$TODAY" ]; then
    echo "$TODAY" > "$FLAG"
    "$WIKI/bin/notify.sh" "$TITLE 누락 구간 재수집 대기" "커넥터 미연결($MCP_MISSING). claude 로그인 세션과 claude.ai 커넥터 연결을 확인하세요"
  fi
  exit 0
fi
set -- $PLAN
SINCE=$1; UNTIL=$2; TARGETS=$3

SINCE_ISO=$(date -r "$SINCE" '+%Y-%m-%dT%H:%M:%S%z')
UNTIL_ISO=$(date -r "$UNTIL" '+%Y-%m-%dT%H:%M:%S%z')
SINCE_UTC=$(date -u -r "$SINCE" '+%Y-%m-%dT%H:%M:%SZ')
UNTIL_UTC=$(date -u -r "$UNTIL" '+%Y-%m-%dT%H:%M:%SZ')

PROMPT="CLAUDE.md 의 '누락 구간 재수집 절차'를 처음부터 끝까지 실행하라. 질문하지 말고 끝까지 진행한다.

- 실행 ID: $STAMP
- 재수집 구간(현지 시각): $SINCE_ISO ~ $UNTIL_ISO
- 재수집 구간(UTC): $SINCE_UTC ~ $UNTIL_UTC
- 재수집 구간(epoch): $SINCE ~ $UNTIL
- 대상 소스: $TARGETS (이 소스만 수집한다. 다른 소스와 로컬 파일 소스는 하지 않는다)

끝에서 둘째 줄에 대상 소스별 결과를 'SOURCES: <소스>=ok|fail ...' 형식 한 줄로 출력하고,
마지막 줄에 'INGEST_OK' 또는 'INGEST_FAIL: <사유>' 를 출력하라."

if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "인증 $AUTH_MODE / 미연결 커넥터: ${MCP_MISSING:-없음} / 수집 가능: $AVAILABLE"
  printf '%s\n' "$PROMPT"
  exit 0
fi

note "시작: $SINCE_ISO ~ $UNTIL_ISO / $TARGETS / 인증 $AUTH_MODE"
stale=$(python3 "$WIKI/bin/gaps.py" attempt --since "$SINCE" --until "$UNTIL" --sources "$TARGETS")

{
  echo "=== $STAMP 시작(시도 1/1) / 구간 $SINCE_ISO ~ $UNTIL_ISO"
  echo "=== 누락 구간 재수집 / 대상 소스 $TARGETS / 인증 $AUTH_MODE"
  load_allowed
  claude -p "$PROMPT" --permission-mode acceptEdits --allowedTools "${ALLOWED[@]}" --disallowedTools "${DENIED[@]}"
  echo "=== 종료 rc=$? $(date '+%Y-%m-%dT%H:%M:%S%z')"
} >> "$LOG" 2>&1

if grep -q '^INGEST_OK' "$LOG"; then
  res=$(python3 "$WIKI/bin/gaps.py" close --run "$STAMP" --since "$SINCE" --until "$UNTIL" --log "$LOG")
  note "종료: $res"
  echo "=== 누락 구간 정리: $res" >> "$LOG"
  "$WIKI/bin/notify.sh" "$TITLE 누락 구간 재수집" "$STAMP $res"
  result=0
else
  note "실패: INGEST_OK 없음. $LOG 확인. 다음 주기에 다시 시도"
  echo "[$STAMP] 재수집 실패. $LOG 확인" >> "$STATE/logs/failed.log"
  result=1
fi
if [ -n "$stale" ]; then
  note "$stale: 재시도 한도를 넘어 자동 재수집을 멈춤"
  "$WIKI/bin/notify.sh" "$TITLE 누락 구간 재수집 중단" "$STAMP $stale. .state/gaps.tsv 확인 필요"
fi

POST_RC=0
post_process >> "$LOG" 2>&1

exit "$result"
