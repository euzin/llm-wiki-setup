# setup: wiki 새로 만들기

끝나면 wiki 디렉토리, 채워진 설정 파일 4개, launchd 일정, 첫 대시보드가 있어야 한다. 질문은 단계마다 묶어서 한다(AskUserQuestion 이 있으면 사용).

## 0. 사전 확인

아래를 확인하고, 안 되는 항목은 해결 방법과 함께 알린다. 안 되는 소스는 빼고 계속 진행할 수 있다.

- macOS 이고 `python3`(3.9 이상), `claude` CLI 가 PATH 에 있다.
- 쓸 소스의 claude.ai 커넥터가 연결돼 있다: `claude mcp list` 에 `claude.ai Slack`, `claude.ai Gmail`, `claude.ai Notion` 이 `Connected` 로 나온다. 없으면 claude.ai 설정의 커넥터에서 연결하라고 안내한다.
- GitHub 를 쓰면 `gh auth status` 가 성공한다.
- 정기 실행은 이 Mac 이 켜져 있고 사용자가 로그인한 상태에서 돈다. 잠자기에서 깨어나면 launchd 가 놓친 시각의 작업을 한 번 실행한다.

## 1. 기본 정보

묻는 것
- wiki 디렉토리(기본 `~/dev/my_wiki`). 이미 wiki 가 있는 디렉토리면 새로 만들지 않고 `upgrade` 나 설정 변경으로 안내한다.
- 소유자 이름, 사내 계정, 팀, 역할
- 이 wiki 가 다루는 범위 한 문장(예: "DB운영팀의 시스템·과제·장애와 팀장 본인에게 온 요청")
- 분류 기준 preset. `python3 $SKILL/scripts/wiki_files.py presets` 결과를 보여 주고 고르게 한다. 나중에 `/llm-wiki-setup categories` 로 바꿀 수 있다.
  - `personal`: 주제, 과제, 결정, 회의, 아이디어, 피드백, 사람, 일지, 용어. 개인 업무 정리용
  - `ops_team`: 조직, 시스템, 과제, 장애, 운영 절차, 구성원, 일지, GitHub 알림, 용어. 운영 조직의 업무 이력용
- 쓸 소스(여러 개): slack, mail, github_mail, notion, github, local_docs, inbox(기본 사용)
- 정기 수집 시각(기본 08:00, 20:00)

실행
```bash
python3 $SKILL/scripts/wiki_files.py new <wiki 디렉토리> --preset <preset>
```
`config/profile.json` 의 `title`, `owner`, `scope`, `schedule.ingest` 를 채운다. `label` 은 비워 두면 `llm-wiki-setup.<디렉토리 이름>` 이 된다. 한 Mac 에 wiki 를 여러 개 두면 `label` 이 서로 달라야 한다.

## 2. 수집 소스

고른 소스마다 `config/sources.json` 의 `enabled` 를 true 로 바꾸고 아래를 채운다. 범위 표는 제안 → 확인 → 기록 순서로 한다.

먼저 `config/sources.md` 의 "1.1 기록 대상 > 주체 조건"을 소유자와 범위에 맞게 쓴다. 괄호로 된 예시 줄은 지우고 실제 조건으로 바꾼다. 쓰지 않는 소스의 절은 지운다. 맨 위 "최종 정의" 날짜를 적는다.

### slack
1. `slack_list_user_channels`(types=`public_channel,private_channel`, exclude_archived=true)로 참여 채널을 모두 얻는다.
2. 채널마다 등급(전부 읽음, 조건부, 건수만, 제외)을 제안한다. 근거는 채널 이름, 목적 설명, 범위 문장이다. 판단이 어려우면 `slack_read_channel` 로 최근 메시지 몇 개만 본다.
   - 소유자 팀의 채널, 팀으로 오는 요청·협의 채널, 장애 공유 채널 → 전부 읽음
   - 상위 조직·전사 공지 채널 → 조건부("적는 조건"을 함께 제안)
   - 외부 협업(Slack Connect)·알림 전용 채널 → 건수만
   - 업무와 무관한 채널, 개인 채널 → 제외
3. 표로 보여 주고 사용자가 고친 결과를 `config/sources.md` 2장의 표에 채널 이름과 ID 로 적는다.
4. "목록에 없는 채널" 규칙을 이 조직의 채널 이름 규칙에 맞게 쓴다.
5. DM 을 수집할지 묻는다. 수집하지 않으면 `sources.json` 의 slack.params.dm 을 false 로 바꾸고 "DM·그룹 DM" 절에 "수집하지 않는다"로 적는다.

### mail
- 3장의 기본 조건을 보여 주고, 본문까지 읽을 외부 업체, 제외할 발신자·메일링리스트를 묻는다.

### github_mail
- mail 과 github 를 모두 쓸 때만 권한다. 분류에 `role` 이 `github_digest` 인 분류가 없으면(`personal` preset) 월별 요약 페이지 없이 일반 분류로만 반영된다고 알린다. 필요하면 `/llm-wiki-setup categories` 로 그 분류를 추가한다.

### notion
1. 사용자가 속한 teamspace 를 Notion 커넥터로 조회한다(teamspace 목록 도구가 있으면 그것을, 없으면 `notion-search` 결과의 teamspace 정보를 쓴다). ID 를 얻지 못하면 사용자에게 teamspace 주소를 받아 ID 를 뽑는다.
2. teamspace 마다 등급을 제안하고 확인받는다. 수집할 teamspace 를 `sources.json` 의 notion.params.teamspaces 에 `{"name": "...", "id": "..."}` 로 적고, 등급과 "적는 조건"은 `config/sources.md` 5장에 적는다.
3. 자동 생성 페이지가 많은 teamspace 는 업무 문서가 있는 상위 페이지 주소를 `also_page_url` 로 추가한다(`rules/collect/notion.md`).

### github
- organization 이름을 `sources.json` 의 github.params.org 에 적는다(하나).
- 사람별 활동 집계와 저장소 변경 추적(`params.activity`)을 쓸지 묻는다. 쓰면 `config/github_users.tsv` 에 GitHub login 과 이름을 적는다. 사내 계정 `first.last` 가 GitHub login `first-last<접미사>` 로 만들어지는 조직이면 `params.login_account_suffix` 에 접미사를 적는다.
- 제외할 저장소가 있으면 `config/sources.md` 6장에 적는다.

### local_docs
- 읽을 디렉토리를 묻고 `sources.json` 의 local_docs.params.paths 에 `{"name": "<표기 이름>", "path": "<경로>", "exclude": ["<glob>"]}` 로 적는다. `.md`, `.txt` 만 읽는다. pptx·pdf 는 사용자가 md 로 바꿔 넣어야 한다.
- 평가·인사 문서가 섞인 디렉토리면 `exclude` 로 빼거나, `config/sources.md` 7장 "옮기지 않는 내용"에 적는다.
- 파일이 많으면 첫 반영에 여러 번의 실행이 걸린다(실행당 약 150KB). `python3 bin/manifest.py pending` 으로 양을 보여 준다.

### inbox
- 기본 사용이다. `/llm-wiki-setup note <내용>` 으로 메모를 남기면 다음 수집에서 반영된다고 알린다.

## 3. 분류 기준

`python3 bin/wikictl.py categories` 로 preset 의 분류를 보여 주고, 뺄 분류·더할 분류·이름을 바꿀 분류가 있는지 묻는다. 바꾸는 방법은 `references/categories.md` 를 따른다. 아직 페이지가 없으므로 재분류는 필요 없다.

## 4. 반영과 점검

```bash
cd <wiki 디렉토리>
python3 bin/wikictl.py sync
python3 bin/wikictl.py doctor
DRY_RUN=1 bin/run_ingest.sh        # 실행 프롬프트와 SOURCES 줄 확인
```
`doctor` 의 `[!!]` 줄을 해결한다. `[--]` 는 선택 사항이다.

## 5. 첫 수집

첫 실행은 최근 12시간(`window.min_hours`)을 수집한다. 두 가지 중 하나를 고르게 한다.
- 지금 실행: `bin/run_ingest.sh` 를 백그라운드로 실행하고 `.state/logs/<실행ID>.log` 로 결과를 확인한다. 소스가 많으면 수십 분 걸린다.
- 다음 정기 시각까지 기다린다.

과거 기간을 한 번에 넣고 싶어 하면, `window.max_days` 가 7일이라 그 이상은 자동으로 수집하지 않는다고 알린다. 더 긴 기간은 `/llm-wiki-setup ingest` 의 구간 지정 실행을 여러 번 나눠서 한다.

## 6. 일정 등록

`.state/launchd/` 의 plist 두 개(정기 수집, 누락 구간 재수집 점검)가 무엇을 언제 실행하는지 보여 주고 확인받은 뒤 등록한다.
```bash
python3 bin/wikictl.py schedule install
python3 bin/wikictl.py schedule status
```
headless 실행의 인증은 이 Mac 의 claude 로그인 세션을 쓴다. 로그인 세션이 만료되면 수집이 실패하고 macOS 알림이 온다. `claude setup-token` 토큰을 keychain 항목 `llm-wiki-setup-claude-oauth-token` 에 넣어 두면 만료 시 그 토큰으로 바꿔 실행하지만, 그 토큰으로는 claude.ai 커넥터가 불러와지지 않을 수 있어 커넥터 소스는 누락 구간으로 남는다. 토큰 등록은 사용자가 직접 한다(`bin/lib_auth.sh` 머리말의 명령).

## 7. 마무리

- `mkdir -p ~/.config/llm-wiki-setup` 후 `~/.config/llm-wiki-setup/default` 에 wiki 디렉토리 절대경로를 한 줄로 쓴다.
- `python3 dashboard/build.py && open dashboard/index.html` 로 대시보드를 연다. "설정" 탭에서 소스와 분류 기준을 확인할 수 있다고 알린다.
- 요약을 알린다: wiki 위치, 사용하는 소스, 분류 목록, 수집 시각, 자주 쓸 명령(`/llm-wiki-setup note`, `/llm-wiki-setup ask`, `/llm-wiki-setup sources`, `/llm-wiki-setup categories`, `/llm-wiki-setup status`).
- 첫 며칠은 `config/sources.md` 의 "변경 제안"과 `todo.md` 의 "분류 기준 검토" 항목을 보고 범위와 기준을 다듬으라고 권한다.
