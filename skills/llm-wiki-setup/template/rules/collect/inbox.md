# 수집 절차: inbox

사용자가 남긴 짧은 메모(아이디어, 피드백, 회의 중 적은 한 줄, 나중에 확인할 것)다. `inbox/YYYY-MM-DD.md` 에 `- HH:MM 내용` 형식으로 쌓인다.
`python3 bin/wikictl.py note "<내용>"` 으로 추가하거나 사용자가 파일을 직접 쓴다. 커넥터가 없고 파일 상태로 추적한다. raw 파일을 만들지 않고, 페이지의 `sources` 에 `inbox/YYYY-MM-DD.md` 를 적는다.

## 절차
1. `python3 bin/manifest.py pending` 에서 경로 표기가 `inbox/` 로 시작하는 줄을 처리한다. `changed` 면 "이전 줄수" 다음 줄부터 읽는다.
2. 메모 한 줄을 raw 항목 하나로 보고 `rules/classify.md` 대로 반영한다. 메모는 사용자가 직접 남긴 것이므로 `config/sources.md` 의 기록 대상 조건을 따지지 않는다.
3. 메모가 짧아 대상을 알 수 없으면 반영하지 않고 `todo.md` 의 "대기"에 "메모 확인: <날짜> <내용 앞부분>" 으로 적는다.
4. 메모에 할 일이 있으면("~ 확인하기", "~ 요청하기") `todo.md` 의 "대기"에도 적는다.
5. 처리가 끝나면 `python3 bin/manifest.py mark inbox/<파일> done` 을 실행한다.

inbox 파일은 고치거나 지우지 않는다.
