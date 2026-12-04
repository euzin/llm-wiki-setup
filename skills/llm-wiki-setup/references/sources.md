# sources: 수집 소스 관리

수집 설정은 세 군데로 나뉜다. 바꾸려는 내용에 맞는 파일만 고친다. 분류 기준(`config/categories.json`)은 건드리지 않는다.

| 바꾸려는 것 | 파일 |
|---|---|
| 소스를 쓸지 말지, organization·teamspace·디렉토리 같은 값 | `config/sources.json` |
| 무엇을 읽고 무엇을 뺄지(채널 등급, 메일 조건, 제외 대상, 기록 대상 조건) | `config/sources.md` |
| 소스를 조회하는 방법, raw 형식 | `rules/collect/<소스>.md` (skill 배포. 직접 만든 소스만 wiki 에서 고친다) |

시작할 때 `python3 bin/wikictl.py sources` 와 `config/sources.md` 의 "변경 제안"을 보여 준다.

## 소스 사용·중지

```bash
python3 bin/wikictl.py sources enable <key>
python3 bin/wikictl.py sources disable <key>
```
- 명령이 `sync` 까지 실행한다. headless 허용 도구(`bin/allowed_tools.txt`), 금지 도구(`bin/denied_tools.txt`)와 다음 실행의 `SOURCES:` 줄이 그에 맞게 바뀐다.
- 새로 켜는 소스는 `references/setup.md` 2장의 해당 절을 따라 값과 범위를 채운다. 커넥터가 필요한 소스면 `python3 bin/wikictl.py doctor` 로 연결을 확인한다.
- 켠 시점 이전 기간은 수집되지 않는다. 과거분이 필요하면 `/llm-wiki-setup ingest` 의 구간 지정 실행을 안내한다.
- 중지해도 이미 수집한 `raw/` 와 `pages/` 는 그대로 둔다. 그 소스의 열린 누락 구간(`.state/gaps.tsv`)은 재수집 대상에서 빠진다.

## 수집 범위 변경

`config/sources.md` 를 고친다. 예
- 채널 등급 변경: 해당 채널 줄을 다른 등급 표로 옮긴다. "조건부"로 옮기면 "적는 조건"을 함께 적는다.
- 새 채널 추가: 채널 이름과 ID 를 확인해(`slack_search_channels` 에 이름 일부를 넣거나 `slack_list_user_channels`) 표에 넣는다.
- 메일 제외 발신자, Notion 영역 등급, GitHub 제외 저장소, 로컬 문서에서 옮기지 않는 내용
- 기록 대상의 주체 조건·내용 조건

"변경 제안"에 쌓인 항목은 하나씩 보여 주고 반영·폐기를 정한다. 반영하면 위 표로 옮기고, 폐기하면 취소선과 날짜를 남겨 같은 제안이 반복되지 않게 한다.
고친 뒤 맨 위 "최종 정의" 날짜를 바꾼다. `sources.md` 만 고쳤으면 `sync` 는 필요 없다. 다음 수집부터 적용된다.

범위를 넓혔을 때 이미 지난 구간에는 적용되지 않는다. 지난 구간을 새 범위로 다시 읽으려면 `/llm-wiki-setup ingest` 의 구간 지정 실행을 쓴다.

## 값 변경

`config/sources.json` 의 `params` 를 고치고 `python3 bin/wikictl.py sync` 를 실행한다.
- github: `org`, `activity`, `login_account_suffix`
- notion: `teamspaces`(`name`, `id`, 선택 `also_page_url`)
- local_docs: `paths`(`name`, `path`, `exclude`). `name` 을 바꾸면 페이지 `sources` 의 표기와 `.state/manifest.tsv` 의 기록이 맞지 않게 되므로 바꾸지 않는다
- slack: `dm`

## 새 종류의 소스 추가

skill 에 없는 소스(예: Jira, Google Drive, 캘린더, 사내 도구)를 넣는 방법이다.

1. 읽을 방법을 확인한다: claude.ai 커넥터, MCP 서버, CLI 중 무엇으로 읽는지, 어떤 도구 이름을 쓰는지(`claude mcp list`, 현재 세션의 도구 목록).
2. `config/sources.json` 의 `sources` 에 항목을 추가한다.
   ```json
   {
     "key": "jira", "label": "Jira", "enabled": true,
     "connector": "Atlassian",
     "tools": ["mcp__claude_ai_Atlassian__searchJiraIssuesUsingJql", "mcp__claude_ai_Atlassian__getJiraIssue"],
     "deny": ["mcp__claude_ai_Atlassian__editJiraIssue"],
     "params": {"project": "INFRA"}
   }
   ```
   - `key`: 영문 소문자와 `_`. raw 파일 이름(`<실행ID>_<key>.md`)과 `SOURCES:` 줄에 쓰인다.
   - `connector`: `claude mcp list` 에 `claude.ai <이름>` 으로 나오는 이름. 커넥터가 아니면 빈 문자열.
   - `tools`: headless 실행에서 허용할 읽기 도구. `deny`: 쓰기 도구. `sync` 가 `.claude/settings.json` 의 deny 와 `bin/denied_tools.txt` 에 넣는다.
   - `gap`: 구간으로 다시 수집할 수 없는 소스(파일 상태로 추적)면 false.
3. `rules/collect/<key>.md` 를 쓴다. 기존 절차 파일과 같은 구성으로 조회 방법(구간을 거는 인자), 구간 판정 기준 시각, raw 형식을 적는다. 쓰기 전에 현재 세션에서 도구를 실제로 호출해 구간 조회가 되는지 확인한다.
4. `config/sources.md` 에 그 소스의 절을 추가해 등급과 제외 대상을 적는다.
5. `python3 bin/wikictl.py sync && python3 bin/wikictl.py doctor` 를 실행한다.
6. `PROMPT_OVERRIDE` 로 그 소스만 시험한다.
   ```bash
   PROMPT_OVERRIDE="rules/collect/<key>.md 대로 최근 24시간을 조회해 raw 형식으로 출력만 하라. 파일은 쓰지 않는다." bin/run_ingest.sh
   ```

직접 만든 `rules/collect/<key>.md` 는 skill 에 같은 이름의 파일이 없으므로 `upgrade` 해도 바뀌지 않는다. 다른 사람도 쓸 소스면 skill 패키지의 `template/` 에 넣어 배포한다.
