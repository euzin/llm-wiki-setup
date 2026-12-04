# 수집 절차: github_mail

커넥터 Gmail. GitHub 가 사용자에게 보낸 알림 메일을 mail 과 별도로 읽어 PR·issue 논의와 본인에게 온 요청을 정리한다. 건수 집계가 아니라 내용 파악이 목적이다.
raw 파일 `raw/YYYY/MM/<실행ID>_github_mail.md`. 대상 organization 은 `config/sources.json` 의 github.params.org 다.

## 조회
- `search_threads` 를 `from:notifications@github.com after:YYYY/MM/DD before:YYYY/MM/DD` 로 호출하고 pageToken 으로 끝까지 넘긴다. 메시지 시각이 수집 구간 밖이면 뺀다.
- 스레드마다 `get_thread` 로 본문을 읽는다. 제목만 보고 적지 않는다. 본문이 잘렸거나 맥락이 필요하면 `gh pr view <번호> --repo <org>/<저장소> --comments`, `gh issue view` 로 보완한다.
- 스레드는 저장소 → PR·issue 단위로 묶는다. 알림 사유(review 요청, 멘션, 할당, 작성자, 구독, CI)는 메일 본문 끝의 사유 문구와 Cc 주소(`review_requested@`, `mention@`, `assign@`, `author@`, `ci_activity@`, `security_alert@` 등)로 판단한다.

## 적는 것과 적지 않는 것
- 적는 것: PR·issue 가 무엇을 바꾸거나 요청하는지, review 지적과 그에 대한 답·수정, 승인·변경 요청·머지·닫힘, 미해결 쟁점, CI(Actions) 실패의 workflow·branch·실패 단계, Dependabot·secret scanning 같은 보안 알림, 사용자에게 온 review 요청·멘션·할당.
- 적지 않는 것: diff 원문, 비밀정보(`[비밀정보 생략]`), 대상 organization 밖 저장소의 알림(건수만), 내용 없이 push 만 알리는 메일(건수만).
- github 소스의 raw(`<실행ID>_github.md`)에 같은 PR 이 있으면 변경 내용은 그쪽에 두고 여기에는 논의·결론만 적는다.

## raw 형식
첫 줄 아래에 `건수: 알림 메일 N통(스레드 M), 사유별 …` 을 적고 저장소별로 묶는다.

## 반영 (분류에 role 이 github_digest 인 분류가 있을 때)
그 분류의 `<YYYY-MM>.md`(메일 수신 월 기준)를 갱신한다. 같은 PR·issue 의 줄이 이미 있으면 새 줄을 만들지 않고 그 줄 끝에 날짜와 함께 이어 적는다.
- `## 대응 필요`: 사용자에게 온 review 요청·멘션·할당 중 아직 끝나지 않은 것. 머지·닫힘·응답이 확인되면 줄을 지우지 않고 `(완료 YYYY-MM-DD)` 를 붙인다. 대시보드 "할 일"이 이 절을 읽는다.
- `## 저장소별 요약` 아래 `### <org>/<저장소>`: `- #번호 제목 (작성자, 상태): 논의와 결론 (raw/...)`
- `## CI·보안 알림`: 날짜, 저장소, workflow 또는 알림 종류, 원인과 조치
- `## 알림 건수`: 실행 ID 별 메일 수·스레드 수·사유별 건수 표

role 이 github_digest 인 분류가 없으면 `rules/classify.md` 의 일반 절차만 따른다. 알림에서 시스템 구성·정책 변경, 장애, 과제 진행이 확인되면 어느 경우든 해당 분류에도 반영한다.
