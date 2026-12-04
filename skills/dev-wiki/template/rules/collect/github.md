# 수집 절차: github

gh CLI(커넥터 없음). raw 파일 `raw/YYYY/MM/<실행ID>_github.md`. 대상 organization 은 `config/sources.json` 의 github.params.org(아래 `<org>`)이고, 제외 저장소와 항목별 처리는 `config/sources.md` 의 github 절을 따른다.

## 조회
- `gh search commits --owner <org> --committer-date ">=<구간 시작 UTC>"`, `gh search prs --owner <org> --updated ">=<구간 시작 UTC>"`, `gh search issues --owner <org> --updated ">=<구간 시작 UTC>"`
- commit 은 committer date, PR·issue 는 updated 시각으로 구간을 판정한다.

## 항목별 처리 (config/sources.md 에 다르게 적지 않았다면)
| 항목 | 처리 |
|---|---|
| default branch 에 들어간 commit | 저장소별로 묶어 무엇이 바뀌었는지 적는다 |
| PR (생성, 머지, 닫힘) | 번호, 작성자, 상태, 변경 내용. 본문이 비어 있으면 제목과 변경 파일 경로로 적는다 |
| issue (생성, 닫힘, 댓글) | 번호, 요청 내용, 결론 |
| dependency 갱신, 포맷·오타 수정만 있는 commit | 저장소별 건수만 |
| default branch 에 머지되지 않은 branch 의 commit | PR 이 있으면 PR 로 적고, 없으면 적지 않는다 |
| commit·PR 본문의 비밀번호·token·key | `[비밀정보 생략]` |

## 저장소 변경 (github.params.activity 가 true 일 때)
- `bin/run_ingest.sh` 가 수집 전에 `bin/github_activity.py --repos-only` 로 `gh repo list` 결과를 `.state/github_repos.tsv` 에 남기고, 직전 목록과 저장소 id 로 비교해 달라진 점을 `.state/github_repo_changes.tsv`(`ts`, `change`, `id`, `name`, `detail`)에 추가한다. 이 두 파일은 읽기만 한다.
- `.state/github_repo_changes.tsv` 에서 `ts`(UTC)가 수집 구간 시작 이후인 줄을 raw 의 `## 저장소 변경` 절에 적는다. 파일이 없거나 해당 줄이 없으면 절을 만들지 않는다.
- `change` 별 반영: `created` 는 저장소 설명·README(`gh repo view <org>/<저장소>`)로 용도를 확인해 그 저장소를 다루는 기존 페이지가 있으면 "이력"에 적고, 없으면 `log.md` 에 "신규 저장소: 페이지 생성 후보"로 적는다. `deleted`(삭제 또는 org 밖 이전. 둘을 구분하지 못한다)·`archived`·`renamed` 는 그 저장소를 다루는 페이지의 "현재 상태"와 "이력"을 고친다. 일지 분류(role timeline)가 있으면 모든 변경을 한 줄씩 적는다.
- `config/github_repo_notes.tsv`(저장소, 용도, 관련 wiki 페이지, 근거)는 대시보드 "GitHub" 탭의 "저장소"가 읽는다. `created` 면 README 와 GitHub 설명을 읽고 용도를 한두 문장으로 적은 줄을 추가한다. README 와 설명이 모두 없으면 용도를 비우고 근거에 사유를 적는다. `renamed` 면 그 줄의 저장소 이름을 새 이름으로 고친다. `deleted` 는 줄을 지우지 않는다.
- 저장소 수를 적을 때는 `.state/github_repos.tsv` 에서 `status` 가 `deleted` 가 아닌 줄을 센다.

사람별 활동 건수는 이 절차에서 세지 않는다. `bin/run_ingest.sh` 가 수집 뒤에 `bin/github_activity.py` 를 실행해 `.state/github_events.tsv` 에 쌓고, 대시보드 "GitHub" 탭이 그 파일을 집계한다. GitHub 계정과 이름의 대응은 `config/github_users.tsv` 에 적는다.
