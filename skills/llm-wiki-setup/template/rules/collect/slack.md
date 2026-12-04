# 수집 절차: slack

커넥터 Slack. raw 파일 `raw/YYYY/MM/<실행ID>_slack.md`. 채널별 등급과 DM 처리 기준은 `config/sources.md` 의 slack 절을 따른다.

## 조회
- 수집 구간에 작성된 메시지를 채널별로 묶는다. 스레드는 `slack_read_thread` 로 끝까지 읽는다.
- `slack_list_user_channels`(types=`public_channel,private_channel`, exclude_archived=true)로 참여 채널 목록을 얻는다. `config/sources.md` 에서 "전부 읽음", "조건부"인 채널은 채널마다 `slack_read_channel` 을 구간 시작 epoch 이후로 읽는다. 구간 검색 결과만으로 대신하지 않는다(검색은 20건 단위라 누락된다).
- DM·그룹 DM(`config/sources.json` 의 slack.params.dm 이 true 일 때): `slack_search_public_and_private` 를 `channel_types`=`im,mpim`, `after`=구간 시작 epoch, `before`=구간 끝 epoch, `sort`=timestamp 로 호출해 구간에 메시지가 있는 대화만 찾고, 그 대화만 `slack_read_channel` 로 읽는다.
- 누락 확인: `slack_search_public_and_private` 를 `after`=구간 시작 epoch, `before`=구간 끝 epoch, `channel_types`=`public_channel,private_channel`, `only_my_channels`=true, `sort`=timestamp 로 호출하고 cursor 로 끝까지 넘긴다.
- `slack_search_channels` 는 키워드 없이는 0건을 반환한다. 채널 목록 조회에 쓰지 않는다.
- 재수집처럼 구간 끝이 과거면 `slack_read_channel` 의 `latest`, 검색의 `before` 에 구간 끝 epoch 를 넣는다.

## 구간 판정
메시지 작성 시각 기준이다. 구간 전에 시작한 스레드에 구간 안의 답글이 달리면 스레드 전체를 읽고 구간 안의 답글만 적는다.

## raw 형식
```markdown
# <실행ID> slack
수집 구간: <시작> ~ <끝>

## #채널명
- 2026-11-24 08:12 홍길동: 요약 한두 문장 (링크)

## DM: 상대 이름
## 그룹 DM: 참여자
```
- "건수만" 채널은 `- #채널명: N건` 한 줄로 적는다. "제외" 채널은 적지 않는다.
- "전부 읽음" 채널 안의 bot 알림은 건수만 적는다. 알림에 사람이 답글을 달아 대응한 스레드는 읽고 적는다.
- `config/sources.md` 목록에 없는 채널을 발견하면 그 문서의 "목록에 없는 채널" 규칙으로 등급을 정해 처리하고, "변경 제안"에 채널 이름·ID·적용한 등급을 적는다.
- 읽을 수 없는 채널(`slack_ai_excluded_channel`, `channel_not_found`)은 `log.md` 의 "실패·확인 필요"에 적고 다시 시도하지 않도록 "변경 제안"에 남긴다.
