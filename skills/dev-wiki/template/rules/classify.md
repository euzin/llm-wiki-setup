# 분류·반영 절차 (raw → pages)

수집 단계가 쓴 `raw/` 항목을 `config/categories.json` 의 분류 기준대로 `pages/` 에 반영한다.
분류 목록과 기준 문구는 이 문서에 적지 않는다. 항상 `config/categories.json` 을 읽어서 쓴다(`python3 bin/wikictl.py categories` 로 표를 볼 수 있다).

## categories.json 읽는 법

분류 한 개의 필드
- `dir`: `pages/` 아래 디렉토리. `file` 이면 `pages/` 바로 아래 한 파일로 된 분류다(예: 용어집).
- `type`: 이 분류 페이지의 frontmatter `type` 값
- `target`: 이 분류에 어떤 대상의 페이지를 두는지
- `route`: raw 항목이 어떤 내용이면 이 분류에 반영하는지
- `write_to`: 페이지의 어느 절에 어떻게 적는지
- `filename`, `example`: 파일명 규칙
- `role`: 스크립트가 특별히 다루는 분류. `timeline`(월별 일지), `people`(이름 링크 대상), `github_digest`(GitHub 알림 월별 요약)

공통 필드
- `new_page_rule`: 새 페이지를 만드는 조건
- `skip_rules`: `pages/` 에 반영하지 않는 항목. raw 에만 남는다

## 반영 순서

1. raw 항목마다 `route` 가 맞는 분류를 모두 고른다. 한 항목이 여러 분류에 해당하면 각각 반영한다(예: 장애 한 건 → 장애 페이지, 시스템 페이지의 "이력", 일지 한 줄).
2. `skip_rules` 에 해당하거나 맞는 분류가 없으면 반영하지 않는다. 맞는 분류가 없는 항목이 여러 실행에서 반복되면 `config/sources.md` 의 "변경 제안"이 아니라 `todo.md` 의 "대기"에 "분류 기준 검토: …" 로 적는다.
3. 분류마다 대상 페이지를 찾는다. `index_brief.md` 와 Grep 으로 같은 대상의 기존 페이지를 먼저 찾고, 있으면 갱신한다.
4. 없으면 `new_page_rule` 을 만족할 때만 새 페이지를 만든다. 파일명은 `filename` 규칙을 따른다. 만족하지 않으면 raw 에만 남긴다.
5. `write_to` 대로 적는다. 추가하기 전에 같은 날짜·같은 내용의 줄이 있는지 확인한다. 같은 구간을 다시 수집해도 중복 항목이 생기면 안 된다.
6. `role` 이 `timeline` 인 분류가 있으면, 날짜가 있는 사건은 해당 월 파일에 한 줄씩 추가한다.
7. 갱신한 페이지의 `updated`, `sources`, `summary` 를 고친다.
8. `role` 이 `people` 인 분류에 페이지가 있는 사람의 이름이 본문에 처음 나오면 그 페이지로 가는 상대경로 링크로 쓴다. 한 페이지에서 첫 등장 1회만 건다. frontmatter, 제목(`#`), 인용(`>`), 코드블록, 인라인 코드, 이미 걸린 링크 안에는 걸지 않는다. 직접 걸지 않아도 `bin/link_people.py --apply` 가 수집 뒤에 걸어 준다.
9. `index.md`, `index_brief.md`, `open_questions.md` 는 고치지 않는다. 스크립트가 만든다.

`pages/` 아래에 `config/categories.json` 에 없는 디렉토리를 만들지 않는다. 새 분류가 필요해 보이면 만들지 말고 `todo.md` 의 "대기"에 "분류 추가 제안: 이름, 대상, 근거가 된 raw 항목" 으로 적는다. 분류는 사용자가 정한다.

## 페이지 형식

```markdown
---
title: dbgw
type: system
updated: 2026-11-24
summary: DB 접근 권한을 중계하는 gateway. DB운영팀이 운영한다
sources:
  - ref_docs/ops_docs/2025_confluence.md
  - raw/2026/11/2026-11-24_0900_slack.md
---

# dbgw

한두 문단 요약. 무엇이고 누가 담당하는지.

## 현재 상태
## 이력
- 2026-11-23: PR #12 로 권한 조회 API 추가 (raw/2026/11/2026-11-24_0900_github.md)

## 관련 페이지
- [kafka](../systems/kafka.md)
```

- `type` 은 페이지가 있는 분류의 `type` 과 같아야 한다.
- `summary` 는 한 줄(80자 안팎)이다. `index.md` 의 설명으로 쓰인다. 줄바꿈, 따옴표, `#` 을 넣지 않는다.
- 절 구성은 분류의 `write_to` 에 나온 절을 포함한다. 위 예시의 "현재 상태", "이력", "관련 페이지"는 기본 구성이다.
- 모든 사실에는 출처를 붙인다. 출처는 `raw/...` 파일, 로컬 문서 표기(`<이름>/<상대경로>`, 필요하면 줄 범위), `inbox/...` 파일이다.
- 페이지 간 링크는 상대경로 markdown 링크로 쓴다.
- 새 정보가 기존 내용과 다르면 기존 문장을 지우지 않고 "이력"에 날짜와 함께 남긴 뒤 "현재 상태"를 고친다. 어느 쪽이 맞는지 판단할 수 없으면 `> 확인 필요:` 로 표시한다.
- 한 페이지가 `config/profile.json` 의 `max_page_kb` 를 넘으면 오래된 "이력"을 `<파일명>_이력_<연도>.md` 로 나누고 서로 링크한다.
- `CLAUDE.md` 의 "기록하지 않는 정보"와 "문체"를 따른다.
