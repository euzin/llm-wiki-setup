#!/bin/bash
# 수집 실패·누락 알림(macOS 알림). 사용법: notify.sh "<제목>" "<본문>"
# 본문에는 실행 ID 와 실패 분류만 넣는다. 개인정보·원문·비밀정보를 넣지 않는다.
# 실패해도 종료 코드는 0 이다. 알림 실패가 수집 결과에 영향을 주면 안 된다.
TITLE="${1:-wiki}"
BODY="${2:-}"
osascript -e "display notification \"${BODY//\"/}\" with title \"${TITLE//\"/}\"" >/dev/null 2>&1
exit 0
