# dev_wiki_setup

개인 업무 wiki(LLM wiki)를 Claude Code skill 로 셋업하고 운영하는 패키지다.
Slack, 메일, Notion, GitHub, 로컬 문서, 짧은 메모를 정해진 시각에 수집해 분류 기준대로 페이지로 정리하고, 대시보드 한 파일로 보여 준다.
인프라지원실 wiki 에서 쓰던 수집·분류·점검 방식을 각자 자기 Mac 에서 같은 방식으로 쓸 수 있게 옮겼다.

## 목표

- 여러 소스의 메시지·문서와 지나가는 아이디어·피드백·메모를 구조화해 업무에 쓰고 최신으로 유지한다.
- 1차 대상은 실장과 두 팀장이다. 쓰면서 나온 조정 사항(범위, 분류 기준, 절차)을 이 패키지에 모아 다음 버전에 반영한다.
- wiki 는 사람마다 따로 만든다. 각자의 커넥터 권한으로 읽은 내용만 자기 wiki 에 들어간다.

## 설치

```bash
./install.sh            # skills/dev-wiki 를 ~/.claude/skills/dev-wiki 로 복사
```
Claude Code 를 다시 시작한 뒤 아무 디렉토리에서 `/dev-wiki setup` 을 실행한다.

필요한 것
- macOS, `python3` 3.9 이상(표준 라이브러리만 쓴다), Claude Code CLI(`claude`)
- 쓸 소스의 claude.ai 커넥터 연결(Slack, Gmail, Notion). GitHub 는 `gh auth login`
- 정기 실행은 launchd 를 쓴다. Mac 이 켜져 있고 로그인된 상태에서 돈다

이 디렉토리는 Claude Code plugin 형식(`.claude-plugin/plugin.json`, `skills/`)도 갖추고 있어, 사내 plugin marketplace 저장소에 넣어 배포할 수도 있다.

## 쓰는 방법

| 명령 | 하는 일 |
|---|---|
| `/dev-wiki setup` | wiki 디렉토리 생성, 프로필·소스·분류 기준·수집 시각 결정, launchd 등록 |
| `/dev-wiki sources` | 소스 추가·중지, 채널 등급·메일 조건·teamspace 변경, 새 종류의 소스 추가 |
| `/dev-wiki categories` | 분류 추가·삭제·이름 변경, 기준 문구 변경 |
| `/dev-wiki reclassify` | 바뀐 분류 기준에 맞게 기존 페이지 이동(계획 → 확인 → 적용, 되돌리기 가능) |
| `/dev-wiki note <내용>` | 메모 한 줄을 `inbox/` 에 남긴다. 다음 수집이 분류한다 |
| `/dev-wiki ask <질문>` | wiki 에서 찾아 근거 경로와 함께 답한다 |
| `/dev-wiki ingest` | 지금 수집, 구간을 지정한 과거분 수집 |
| `/dev-wiki dashboard` | 대시보드 재생성 후 열기 |
| `/dev-wiki status`, `doctor` | 설정·실행·누락 구간·재분류 대기 요약, 실행 환경 점검 |
| `/dev-wiki upgrade` | 패키지 새 버전의 스크립트·규칙을 wiki 에 반영 |

## 구조: 수집과 분류를 따로 설정한다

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

- 수집 단계는 분류 기준을 보지 않고 `raw/` 까지만 쓴다. 그래서 분류 기준을 바꿔도 수집 원문은 그대로 두고 `pages/` 만 다시 분류할 수 있다.
- 분류 기준을 고치면 `wikictl.py reclass plan` 이 바뀐 점과 판단이 필요한 페이지를 뽑고, Claude 가 페이지별 이동을 정해 사용자 확인을 받은 뒤 `reclass apply` 가 파일 이동·`type` 수정·링크 수정·기록을 한다. `reclass revert` 로 되돌린다.
- 소스는 `sources enable|disable` 로 켜고 끈다. 패키지에 없는 소스(Jira 등)는 `sources.json` 항목과 `rules/collect/<key>.md` 를 추가하면 같은 흐름으로 수집된다.
- 대시보드 "설정" 탭이 소스 표, 분류 기준 표, 재분류 대기 여부를 보여 준다(읽기 전용).

분류 기준 preset
- `personal`: 주제, 과제, 결정, 회의, 아이디어, 피드백, 사람, 일지, 용어
- `ops_team`: 조직, 시스템, 과제, 장애, 운영 절차, 구성원, 일지, GitHub 알림, 용어 (인프라지원실 wiki 와 같은 구성)

## 패키지 구성

```
.claude-plugin/plugin.json      plugin 정보
install.sh                      ~/.claude/skills/dev-wiki 로 복사
skills/dev-wiki/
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

wiki 디렉토리에서 패키지가 배포하는 파일(`CLAUDE.md`, `rules/`, `bin/`, `dashboard/build.py`, `dashboard/template.html`)과 사용자 파일(`config/`, `pages/`, `raw/`, `inbox/`, `log.md`, `todo.md`)은 겹치지 않는다. `upgrade` 는 앞쪽만 바꾸고 이전 내용을 `.state/upgrade_backup/` 에 남긴다.

## 개인정보와 권한

- wiki 는 로컬 디렉토리다. 수집은 읽기 도구만 허용하고 Slack·메일·Notion 쓰기 도구는 headless 실행에서 deny 로 막는다.
- 평가·보상·개인 사정, 비밀번호·token·key, 주민번호·계좌·전화번호는 기록하지 않는다(wiki `CLAUDE.md`). `bin/wiki_lint.py` 가 후보 줄을 찾아 대시보드 "점검"에 보여 준다.
- wiki 에는 소유자의 권한으로 읽은 내용이 들어 있다. 디렉토리나 `dashboard/index.html` 을 다른 사람에게 넘기면 그 사람의 권한 밖 내용이 함께 넘어갈 수 있다. 권한별로 문서를 나눠 유지하는 기능은 이 버전에 없다(아래 "다음 단계").
- 이 패키지에는 특정인의 채널 목록, 계정 대응표, wiki 내용이 들어 있지 않다. 각자 셋업에서 채운다.

## 운영하면서 모을 것 (1차 대상자)

- `config/sources.md` 의 "변경 제안"에서 반복되는 유형 → 채널 이름 규칙 기본값으로 반영
- `todo.md` 의 "분류 추가 제안", "분류 기준 검토" → preset 조정
- 각자 `config/local_rules.md` 에 쓴 규칙 중 공통으로 쓸 것 → `template/CLAUDE.md` 로 이동
- 직접 만든 `rules/collect/<소스>.md` → `template/rules/collect/` 로 이동
- 수집 실패 사유(`.state/logs/failed.log`)와 누락 구간이 잦은 소스

반영하면 `skills/dev-wiki/VERSION` 을 올리고 다시 배포한다. 각자 `./install.sh` 후 `/dev-wiki upgrade` 를 실행한다.

## 다음 단계 (이 버전에 없는 것)

- 실 안에서 권한이 다른 사람들이 같은 문서를 권한 범위 안에서 함께 유지하는 방식. 지금은 사람마다 wiki 가 따로다. 후보: 분류나 페이지 단위로 공개 범위를 표시하고 공개 범위에 맞는 페이지만 공용 저장소로 내보내는 방식
- 대시보드에서 설정을 직접 고치는 기능. 지금은 "설정" 탭이 읽기 전용이고 변경은 `/dev-wiki sources`, `/dev-wiki categories` 로 한다
- macOS 외 환경(launchd 대신 cron·systemd)
- 기존 인프라지원실 wiki 를 이 구조로 옮기는 작업(`sources.md` 를 `config/` 로, 페이지 frontmatter 에 `summary` 추가, `bin/` 교체)
