# llm-wiki-setup

macOS + Claude Code 환경에서 개인 업무 LLM wiki 를 Claude Code skill 로 셋업합니다.
Slack, 메일, Notion, GitHub, 로컬 문서, 짧은 메모를 정해진 시각에 수집해 분류 기준대로 페이지로 정리하고, 대시보드 한 파일로 보여 줍니다.
수집, 분류, 점검 방식은 각자 자기 Mac 에서 설정합니다.

## 목표

- 여러 소스의 메시지·문서와 지나가는 아이디어·피드백·메모를 구조화해 업무에 쓰고 최신으로 유지합니다.
- 각자의 커넥터 권한으로 읽은 내용을 토대로 개인화된 wiki 를 구성하고 유지합니다.

## 설치

```bash
git clone https://github.com/euzin/llm-wiki-setup.git
cd llm-wiki-setup
./install.sh            # skills/llm-wiki-setup 을 ~/.claude/skills/llm-wiki-setup 으로 복사
```
Claude Code 를 다시 시작한 뒤 아무 디렉토리에서 `/llm-wiki-setup setup` 을 실행합니다.
새 버전을 받을 때는 `git pull` 후 `./install.sh` 를 다시 실행하고, 이미 만든 wiki 에는 `/llm-wiki-setup upgrade` 로 반영합니다.

필요한 것
- macOS, `python3` 3.9 이상(표준 라이브러리만 씁니다), Claude Code CLI(`claude`)
- 쓸 소스의 claude.ai 커넥터 연결(Slack, Gmail, Notion). GitHub 는 `gh auth login` 이 필요합니다.
- 정기 실행은 launchd 가 수행합니다. Mac 이 켜져 있고 사용자가 로그인한 상태에서 동작합니다.

이 저장소는 Claude Code plugin 형식(`.claude-plugin/plugin.json`, `skills/`)도 갖추고 있어, plugin marketplace 저장소에 넣어 배포할 수 있습니다.

## 쓰는 방법

| 명령 | 하는 일 |
|---|---|
| `/llm-wiki-setup setup` | wiki 디렉토리를 만들고 프로필·소스·분류 기준·수집 시각을 정한 뒤 launchd 에 등록합니다 |
| `/llm-wiki-setup sources` | 소스를 추가·중지하고, 채널 등급·메일 조건·teamspace 를 바꾸고, 새 종류의 소스를 추가합니다 |
| `/llm-wiki-setup categories` | 분류를 추가·삭제하거나 이름과 기준 문구를 바꿉니다 |
| `/llm-wiki-setup reclassify` | 바뀐 분류 기준에 맞게 기존 페이지를 옮깁니다(계획 → 확인 → 적용, 되돌리기 가능) |
| `/llm-wiki-setup note <내용>` | 메모 한 줄을 `inbox/` 에 남깁니다. 다음 수집이 분류합니다 |
| `/llm-wiki-setup ask <질문>` | wiki 에서 찾아 근거 경로와 함께 답합니다 |
| `/llm-wiki-setup ingest` | 지금 수집하거나, 구간을 지정해 과거분을 수집합니다 |
| `/llm-wiki-setup dashboard` | 대시보드를 다시 만들어 엽니다 |
| `/llm-wiki-setup status`, `doctor` | 설정·실행·누락 구간·재분류 대기를 요약하고, 실행 환경을 점검합니다 |
| `/llm-wiki-setup upgrade` | 패키지 새 버전의 스크립트·규칙을 wiki 에 반영합니다 |

## 구조: 수집과 분류를 따로 설정합니다

```
소스 ──(수집)──▶ raw/ ──(분류·반영)──▶ pages/ ──▶ index.md, dashboard/index.html
   config/sources.json         config/categories.json
   config/sources.md           rules/classify.md
   rules/collect/<소스>.md
```

| 구분 | 파일 | 정하는 것 |
|---|---|---|
| 프로필 | `config/profile.json` | 소유자, 범위, 수집 시각, 수집 구간 |
| 수집 소스 | `config/sources.json` | 어떤 소스를 쓰는지, 커넥터, 허용 도구, organization·teamspace·디렉토리 |
| 수집 범위 | `config/sources.md` | 기록 대상 조건, 채널·영역별 등급(전부 읽음, 조건부, 건수만, 제외) |
| 수집 절차 | `rules/collect/<소스>.md` | 소스별 조회 방법과 raw 형식(패키지가 배포) |
| 분류 기준 | `config/categories.json` | 분류 목록, 디렉토리, 어떤 항목을 어디에 어떻게 적는지 |
| 분류 절차 | `rules/classify.md` | 기준을 적용하는 방법, 페이지 형식(패키지가 배포) |

- 수집 단계는 분류 기준을 보지 않고 `raw/` 까지만 씁니다. 그래서 분류 기준을 바꿔도 수집 원문은 그대로 두고 `pages/` 만 다시 분류할 수 있습니다.
- 분류 기준을 고치면 `wikictl.py reclass plan` 이 바뀐 점과 판단이 필요한 페이지를 뽑습니다. Claude 가 페이지별 이동을 정해 사용자 확인을 받으면 `reclass apply` 가 파일 이동·`type` 수정·링크 수정·기록을 합니다. `reclass revert` 로 되돌립니다.
- 소스는 `sources enable|disable` 로 켜고 끕니다. 패키지에 없는 소스(Jira 등)는 `sources.json` 항목과 `rules/collect/<key>.md` 를 추가하면 같은 흐름으로 수집됩니다.
- 대시보드 "설정" 탭이 소스 표, 분류 기준 표, 재분류 대기 여부를 보여 줍니다(읽기 전용).

분류 기준 preset
- `personal`: 주제, 과제, 결정, 회의, 아이디어, 피드백, 사람, 일지, 용어
- `ops_team`: 조직, 시스템, 과제, 장애, 운영 절차, 구성원, 일지, GitHub 알림, 용어

## 패키지 구성

```
.claude-plugin/plugin.json      plugin 정보
install.sh                      ~/.claude/skills/llm-wiki-setup 으로 복사
LICENSE                         MIT
skills/llm-wiki-setup/
  SKILL.md                      명령과 지킬 것
  VERSION
  references/                   setup, sources, categories(재분류 포함), usage 절차
  presets/                      분류 기준 preset
  scripts/wiki_files.py         wiki 생성(new), 배포 파일만 교체(upgrade)
  template/                     wiki 디렉토리로 복사되는 파일
    CLAUDE.md                   wiki 운영 규칙(정기 수집, 누락 구간 재수집, 재분류, 점검, 질의)
    config/                     profile.json, sources.json, sources.md, categories.json, local_rules.md
    rules/                      classify.md, collect/<소스>.md
    bin/                        run_ingest.sh, recollect.sh, wikictl.py, manifest.py, gaps.py,
                                wiki_lint.py, link_people.py, github_activity.py, wikiconf.py
    dashboard/                  build.py, template.html
    inbox/
```

## 개인정보와 권한

- wiki 는 로컬 디렉토리입니다. 수집은 읽기 도구만 허용하고, Slack·메일·Notion 쓰기 도구는 headless 실행에서 deny 로 막습니다.
- 평가·보상·개인 사정, 비밀번호·token·key, 주민번호·계좌·전화번호 같은 민감정보는 기록하지 않습니다(wiki `CLAUDE.md`).
- wiki 에는 소유자의 권한으로 읽은 내용이 들어 있습니다. 디렉토리나 `dashboard/index.html` 을 다른 사람에게 넘기면 그 사람의 권한 밖 내용이 함께 넘어갈 수 있습니다.
- 권한별로 문서를 나눠 유지하는 기능은 없습니다.

## 보안

정기 수집은 Claude Code 를 headless(`claude -p`)로 실행해 Slack·메일·Notion·GitHub 본문을 읽습니다. 본문에 Claude 를 향한 지시문이 섞여 있을 수 있어 아래 두 가지로 막습니다.

- wiki `CLAUDE.md` 가 수집한 본문을 기록 대상으로만 다루도록 정합니다. 본문 안의 지시는 따르지 않고, 그런 문장이 있었다는 사실만 `log.md` 에 남깁니다.
- headless 실행은 `bin/denied_tools.txt` 에 적힌 경로를 고치지 못합니다. 대상은 launchd 가 실행하는 `bin/`, 수집·분류 규칙인 `rules/` 와 `CLAUDE.md`, 권한 설정인 `.claude/`, 실행 상태인 `.state/`, 대시보드 생성 코드, `config/` 의 `profile.json`·`sources.json`·`categories.json`·`local_rules.md` 입니다. headless 실행이 쓰는 곳은 `raw/`, `pages/`, `log.md`, `todo.md`, `config/sources.md`, `config/github_repo_notes.tsv` 입니다.
- 허용 도구(`bin/allowed_tools.txt`)와 금지 도구(`bin/denied_tools.txt`)는 `python3 bin/wikictl.py sync` 가 `config/sources.json` 을 읽어 만듭니다. 두 파일 중 하나라도 없으면 수집을 실행하지 않습니다.

지시문 주입을 완전히 막는 방법은 없습니다. 신뢰하지 않는 발신자가 많은 채널이나 메일함은 `config/sources.md` 에서 "건수만" 또는 "제외"로 두는 것을 권합니다.

## 라이선스

[MIT](LICENSE)
