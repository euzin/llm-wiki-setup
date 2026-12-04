# 수집 절차: mail

커넥터 Gmail. raw 파일 `raw/YYYY/MM/<실행ID>_mail.md`. 본문까지 읽는 메일, 제목만 적는 메일, 제외 메일의 기준은 `config/sources.md` 의 mail 절을 따른다.

## 조회
- `search_threads` 의 query 는 `after:YYYY/MM/DD before:YYYY/MM/DD -category:promotions -category:social` 형식으로 쓴다(`before` 는 구간 끝 다음날). epoch 값을 넣으면 0건이 반환된다. pageToken 으로 끝까지 넘긴다.
- 날짜 단위로만 걸러진다. 검색 결과에 시각이 없으면 `get_thread` 로 메시지 시각을 확인해 구간 밖 메시지를 뺀다.
- 0건이면 `newer_than:1d` 로 한 번 더 조회해 정말 없는지 확인한다.
- github_mail 소스를 쓰는 wiki 에서는 GitHub 알림 메일(`notifications@github.com`)을 이 파일에 적지 않는다. `rules/collect/github_mail.md` 로 따로 처리한다. github_mail 소스를 쓰지 않으면 자동 발송 메일로 보고 제외한다.

## 본문 읽기 원칙
- 기록 대상 메일은 반드시 `get_thread` 로 본문을 읽고 적는다. 발신 메일도 같다. 제목만 보고 기록하지 않는다.
- 이전 실행이 "본문 미확인"으로 기록한 메일은 이번 실행에서 다시 읽는다. 본문을 읽으면 이전 raw 를 고치지 않고 이번 raw 파일에 "보완: 이전 raw 의 해당 줄" 로 적는다.
- 본문을 읽지 못하면(도구 오류, 권한, 길이 제한) raw 에 "(본문 미확인: 사유)"를 적고 `log.md` 의 "실패·확인 필요"에 건명과 사유를 남긴다. 사유 없이 "미확인"만 적지 않는다.
- 첨부 파일은 읽지 않는다. 파일명과 종류만 적는다.
- 평가·보상·인사 발령·채용 메일은 제목으로 판단되면 본문을 읽지 않는다.

## 구간 판정
메시지 수신·발신 시각 기준이다. 스레드의 이전 메시지는 맥락 파악용으로만 읽는다.

## raw 형식
```markdown
# <실행ID> mail
수집 구간: <시작> ~ <끝>

## 스레드 제목
- 2026-11-24 10:05 발신자 → 수신(To/Cc 요약): 요청·결정·일정·수치 요약. 첨부: 파일명(종류)
```
