# 활용: ingest, note, ask, dashboard, status, doctor, upgrade

모든 명령은 `$WIKI` 를 현재 디렉토리로 두고 실행한다.

## ingest: 지금 수집

- 평소 구간(마지막 성공 시각부터 지금까지): `bin/run_ingest.sh` 를 백그라운드로 실행하고 끝나면 `.state/logs/<실행ID>.log` 의 마지막 `SOURCES:` 줄과 `INGEST_OK` 여부, `log.md` 맨 위 항목을 알린다. 정기 실행과 같은 lock 을 쓰므로 이미 실행 중이면 바로 끝난다(`.state/logs/skipped.log`).
- 미리 보기: `DRY_RUN=1 bin/run_ingest.sh` 는 구간과 프롬프트만 출력한다.
- 구간을 지정한 실행(과거분 넣기, 범위를 넓힌 뒤 다시 읽기, 새 소스의 과거분): 스크립트를 쓰지 않고 현재 세션에서 wiki `CLAUDE.md` 의 "누락 구간 재수집 절차"를 직접 수행한다. 사용자에게 구간(시작·끝)과 대상 소스를 받고, 실행 ID 는 지금 시각으로 정한다. 한 번에 7일 이하로 나눈다. `.state/last_success_epoch` 는 바꾸지 않는다. 끝나면 `python3 bin/link_people.py --apply; python3 bin/wikictl.py index; python3 bin/wiki_lint.py; python3 dashboard/build.py` 를 실행한다.
- 누락 구간: `python3 bin/gaps.py status`. `open` 은 매시 점검이 다시 수집한다. 지금 하려면 `bin/recollect.sh`. `stale` 은 24회 실패해 자동 재시도를 멈춘 구간이라 원인(커넥터 연결, 읽을 수 없는 채널)을 확인한 뒤 구간 지정 실행으로 채운다.

## note: 메모 남기기

```bash
python3 bin/wikictl.py note "<내용>"
```
`inbox/<오늘>.md` 에 `- HH:MM 내용` 으로 추가된다. 다음 수집이 분류 기준대로 반영한다(아이디어, 피드백, 결정, 할 일 등).
- 사용자가 말한 내용을 줄이지 않고 그대로 적는다. 대상(시스템, 과제, 사람)이 빠져 있어 나중에 분류하기 어려워 보이면 한 번 묻고 덧붙인다.
- 바로 반영해 달라고 하면 `rules/collect/inbox.md` 와 `rules/classify.md` 대로 그 메모만 지금 반영하고 `python3 bin/manifest.py mark inbox/<파일> done`(그 파일의 다른 메모도 모두 반영했을 때) 또는 `partial:<줄번호>` 로 기록한다.
- 평가·보상·개인 사정, 비밀번호·token 은 적지 않는다.

## ask: wiki 로 질문

1. `index_brief.md` 에서 관련 페이지를 고른다. 사람 이름·시스템 이름은 Grep 으로 `pages/` 를 찾는다.
2. 페이지를 읽고 답한다. 근거로 페이지 경로를 붙인다. 날짜가 중요한 질문이면 페이지의 `updated` 와 해당 "이력" 줄의 날짜를 함께 말한다.
3. 페이지에 없으면 없다고 말하고 `raw/` 를 Grep 으로 찾는다. raw 에만 있는 내용이면 raw 경로를 근거로 답하고, 페이지로 남길지 묻는다.
4. `> 확인 필요:` 가 붙은 내용은 확인되지 않았다고 밝힌다.
5. 답하는 과정에서 정리할 가치가 있는 내용이 나오면 페이지로 남길지 묻는다. 남길 때는 `rules/classify.md` 를 따른다.

## dashboard

```bash
python3 bin/wikictl.py index && python3 bin/wiki_lint.py && python3 dashboard/build.py && open dashboard/index.html
```
`dashboard/index.html` 한 파일이고 외부 서버를 쓰지 않는다. wiki 내용 전체가 들어 있으므로 파일을 공유하면 wiki 를 공유하는 것과 같다.

| 탭 | 내용 |
|---|---|
| 현황 | 페이지 수, 분류별 분포, 최근 실행, 확인 필요가 많은 페이지 |
| 수집·점검 | 실행 이력(성공·실패 사유), 할 일(`todo.md`, GitHub 대응 필요), 점검(깨진 링크, 미분류, 금지 정보 후보 등), 로컬 문서·메모 반영 상태 |
| GitHub | github 소스의 `activity` 를 쓸 때. 사람별 활동, 저장소 용도·상태 |
| Notion | notion 소스를 쓸 때. 영역별·등급별 수정 페이지 |
| 링크 그래프 | 페이지 간 링크 |
| 설정 | 프로필, 수집 소스 표, 분류 기준 표, 재분류 대기 여부(읽기 전용) |

## status

아래를 실행해 요약한다.
```bash
python3 bin/wikictl.py show
python3 bin/wikictl.py reclass status
python3 bin/gaps.py status
python3 bin/wiki_lint.py --check
python3 bin/wikictl.py schedule status
```
그리고 `log.md` 맨 위 항목 1개, `.state/logs/failed.log` 마지막 5줄(있으면), `config/sources.md` 의 "변경 제안" 건수, `todo.md` "대기" 건수를 알린다. 사용자가 손봐야 할 것(실패, 재분류 대기, 변경 제안, 금지 정보 후보)을 먼저 말한다.

## doctor

`python3 bin/wikictl.py doctor`. `[!!]` 는 수집이 안 되는 문제, `[--]` 는 선택 사항이다.
- 커넥터 미연결: claude.ai 설정에서 연결. headless 실행은 로그인 세션의 커넥터를 쓴다
- `gh 로그인`: `gh auth login`
- 수집이 `인증 만료`로 실패: 터미널에서 `claude` 를 실행해 다시 로그인
- launchd 미등록: `python3 bin/wikictl.py schedule install`

## upgrade

skill 이 새 버전으로 설치됐을 때 wiki 의 스크립트·규칙을 맞춘다. `config/`, `pages/`, `raw/`, `inbox/`, `log.md`, `todo.md` 는 바뀌지 않는다.
```bash
python3 $SKILL/scripts/wiki_files.py upgrade $WIKI --dry-run     # 바뀔 파일 목록
python3 $SKILL/scripts/wiki_files.py upgrade $WIKI
cd $WIKI && python3 bin/wikictl.py sync && python3 bin/wikictl.py doctor
```
- 덮어쓰는 파일의 이전 내용은 `.state/upgrade_backup/<시각>/` 에 남는다.
- wiki 에서 직접 고친 배포 파일(`CLAUDE.md`, `rules/`, `bin/`)이 있으면 dry-run 에 "바뀌는 파일"로 나온다. 덮어쓰기 전에 그 변경을 `config/local_rules.md` 로 옮기거나 skill 패키지에 반영할지 사용자와 정한다.
- 현재 버전은 `.state/skill_version`, skill 버전은 `$SKILL/VERSION`.
