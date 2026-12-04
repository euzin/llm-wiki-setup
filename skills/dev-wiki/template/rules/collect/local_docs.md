# 수집 절차: local_docs

로컬 디렉토리의 문서(`.md`, `.txt`)를 읽는다. 커넥터가 없고 구간이 아니라 파일 상태로 추적한다. 대상 디렉토리는 `config/sources.json` 의 local_docs.params.paths(`name`, `path`, `exclude`)다.
이 소스는 raw 파일을 만들지 않는다. 원문 파일이 이미 로컬에 있으므로 페이지의 `sources` 에 `<이름>/<상대경로>`(필요하면 줄 범위)를 직접 적는다.

## 절차
1. `python3 bin/manifest.py pending` 으로 반영 대기 목록(`new`, `changed`, `partial:<줄>`)을 확인한다. 경로 표기가 `inbox/` 로 시작하는 줄은 inbox 소스다.
2. 한 번 실행에서 읽는 양은 합계 약 150KB(또는 3,000줄)까지다. 남은 파일은 다음 실행으로 넘긴다.
3. 작은 파일부터 처리한다. 상태가 `changed` 인 파일은 `new` 보다 먼저 처리한다. `changed` 파일은 "이전 줄수" 열을 보고, 뒤에 덧붙은 파일이면 그 줄 다음부터 읽는다.
4. 3,000줄이 넘는 파일은 1,500줄씩 읽고, 읽은 마지막 줄 번호를 `python3 bin/manifest.py mark <경로 표기> partial:<줄번호>` 로 기록한다. 다음 실행은 그 줄부터 이어 읽는다.
5. 읽은 내용을 `rules/classify.md` 대로 `pages/` 에 반영한다.
6. 파일을 끝까지 반영하면 `python3 bin/manifest.py mark <경로 표기> done` 을 실행한다. wiki 페이지에 반영하기 전에는 mark 하지 않는다.

원문 파일은 읽기 전용이다. 고치지 않는다.
성과·평가 문서에서 옮기는 것은 과제명, 수행 내용, 결과 수치, 일정, 담당자다. 평가 등급, 점수, 평가 코멘트, 개인 사전 평가는 옮기지 않는다.
