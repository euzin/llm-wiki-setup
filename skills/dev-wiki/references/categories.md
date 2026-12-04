# categories, reclassify: 분류 기준 관리와 재분류

분류 기준은 `config/categories.json` 한 파일에 있다. 수집 설정(`config/sources.*`)은 건드리지 않는다.
수집 원문(`raw/`)은 분류와 무관하게 쌓이므로, 기준을 바꾼 뒤 기존 페이지를 새 기준으로 옮기거나 예전 raw 를 다시 반영할 수 있다.

## categories.json 구조

```json
{
  "version": 1,
  "revision": 3,
  "categories": [
    {"key": "systems", "dir": "systems", "type": "system", "label": "시스템", "color": "#1f9488",
     "target": "운영하는 시스템·도구·저장소",
     "filename": "<시스템명>.md", "example": "dbgw.md",
     "route": "시스템의 구성·버전·정책·담당자 변경",
     "write_to": "\"이력\"에 한 줄. 현재 값이 바뀌면 \"현재 상태\"",
     "role": ""}
  ],
  "new_page_rule": "새 페이지를 만드는 조건",
  "skip_rules": ["pages/ 에 반영하지 않는 항목"]
}
```

| 필드 | 뜻 | 바꾸면 |
|---|---|---|
| `key` | 분류 식별자. 영문 | 위치(`dir`)가 같으면 이름만 바뀐 것으로 본다 |
| `dir` 또는 `file` | `pages/` 아래 디렉토리, 또는 한 파일(용어집) | 페이지가 새 위치로 옮겨진다(기계적) |
| `type` | 페이지 frontmatter 의 `type` | 그 분류 페이지의 `type` 이 고쳐진다(기계적) |
| `label`, `color` | index 와 대시보드에 보이는 이름·색 | 표시만 바뀐다. 재분류 불필요 |
| `target` | 어떤 대상의 페이지를 두는지 | 기존 페이지를 다시 판단한다 |
| `route` | raw 항목이 어떤 내용이면 여기에 반영하는지 | 기존 페이지를 다시 판단한다 |
| `write_to` | 어느 절에 어떻게 적는지 | 이후 수집부터 적용. 기존 페이지 형식은 필요할 때만 고친다 |
| `filename`, `example` | 파일명 규칙 | 이후 만드는 페이지부터 적용 |
| `role` | `timeline`(월별 일지), `people`(이름 링크 대상), `github_digest`(GitHub 알림 월별 요약). 분류 하나에만 준다 | 스크립트와 대시보드가 그 분류를 해당 용도로 쓴다 |
| `new_page_rule`, `skip_rules` | 공통 기준 | 이후 수집부터 적용 |
| `revision` | 기준을 고칠 때마다 1 올린다 | `log.md` 와 대시보드에 어느 기준으로 재분류했는지 남는다 |

## categories: 기준 바꾸기

1. `python3 bin/wikictl.py categories` 로 현재 분류와 분류별 페이지 수를 보여 준다. `todo.md` 의 "분류 추가 제안", "분류 기준 검토" 항목이 있으면 함께 보여 준다.
2. 사용자가 원하는 변경을 정리한다. 기준 문구는 사용자의 말을 그대로 옮기지 말고, 수집 실행이 raw 항목 하나를 보고 판단할 수 있는 문장으로 다듬어 확인받는다.
   - 좋은 `route`: "결론이 난 결정과 그 근거" / 나쁜 `route`: "중요한 것"
   - 두 분류의 `route` 가 겹치면 어느 쪽에 적는지(또는 양쪽 다) 문구에 적는다.
3. `config/categories.json` 을 고치고 `revision` 을 1 올린다.
   - 분류 추가: `key`, `dir`, `type`, `label`, `target`, `route`, `write_to`, `filename` 을 채운다. `color` 는 비워도 된다.
   - 분류 삭제: 항목을 지운다. 그 분류의 페이지는 재분류에서 모두 다른 분류로 옮겨야 한다. 페이지 파일은 지우지 않는다.
   - 분류 합치기: 남길 분류의 `target`·`route` 를 넓히고 없앨 분류를 지운다.
   - 분류 나누기: 새 분류를 추가하고 원래 분류의 `route` 를 좁힌다.
   - 디렉토리 이름 변경: `dir` 만 바꾼다.
4. `python3 bin/wikictl.py sync` 를 실행한다. JSON 오류나 `key`·`type`·`dir` 중복이 있으면 여기서 나온다.
5. `python3 bin/wikictl.py reclass status` 결과를 보여 준다. "재분류할 필요가 없다"가 아니면 이어서 재분류할지 묻는다. 지금 하지 않으면 대시보드 "설정" 탭과 `doctor` 에 "재분류 대기"로 남는다. 재분류 전에도 정기 수집은 새 기준으로 계속 돈다.

## reclassify: 기존 페이지를 새 기준에 맞추기

wiki `CLAUDE.md` 의 "재분류 절차"와 같다. 대화에서 할 때의 순서는 아래와 같다.

1. `python3 bin/wikictl.py reclass plan`
   - `.state/reclass/plan.md`: 바뀐 점, 기계적으로 정해진 이동, 판단이 필요한 페이지 목록, 현재 분류 기준
   - `.state/reclass/moves.tsv`: 이동 목록. 기계적 이동(디렉토리 이름 변경, `type` 변경)은 이미 적혀 있다
2. `plan.md` 의 "판단 필요"를 처리한다.
   - 없어진 분류의 페이지: 전부 새 위치를 정한다.
   - 기준이 바뀐 분류의 페이지: 새 `target`·`route` 에 맞지 않는 페이지만 옮긴다.
   - 추가된 분류: `index_brief.md` 에서 제목과 설명으로 후보를 고르고, 판단되지 않는 페이지만 연다.
   - 어느 분류에도 속하지 않는 페이지: 맞는 분류로 옮긴다. 맞는 분류가 없으면 사용자에게 분류를 추가할지 묻는다.
   - 페이지가 많으면(수십 개 이상) 분류별로 나눠 판단하고, 판단 근거를 `reason` 열에 짧게 적는다.
3. 옮길 페이지를 `moves.tsv` 에 한 줄씩 추가한다. 형식은 `from<TAB>to<TAB>type<TAB>reason`. `type` 은 비워도 된다(`to` 가 속한 분류의 `type` 이 들어간다). 파일명은 새 분류의 `filename` 규칙에 맞춘다.
   - 한 페이지의 일부만 다른 분류에 맞으면 옮기지 않고, 새 분류에 페이지를 만들어 그 내용을 옮긴 뒤 서로 링크한다.
   - `to` 에 같은 대상의 페이지가 이미 있으면 내용을 합치고 `moves.tsv` 에는 적지 않는다.
4. `python3 bin/wikictl.py reclass apply --dry-run` 결과(이동 수, 링크 수정 수, 이동 목록)를 사용자에게 보여 주고 확인받는다. 오류가 나오면 아무것도 바뀌지 않은 상태다. `moves.tsv` 를 고치고 다시 실행한다.
5. `python3 bin/wikictl.py reclass apply`
   - 파일 이동, frontmatter `type` 수정, 모든 페이지와 `todo.md` 의 상대 링크 수정, 옮긴 페이지 "이력"에 한 줄, `log.md` 기록, `index.md` 재생성, 현재 기준을 적용 완료로 기록
   - 이동 기록은 `.state/reclass/applied_<시각>.tsv` 에 남는다
6. 옮길 페이지가 하나도 없으면 `python3 bin/wikictl.py reclass done`.
7. `python3 bin/wiki_lint.py --check` 로 깨진 링크와 미분류가 0 인지 확인하고, `python3 dashboard/build.py` 로 대시보드를 다시 만든다.
8. 분류를 추가했거나 `route` 를 넓혔으면 예전 raw 를 다시 반영할지 묻는다. 기간을 받아 그 기간의 `raw/YYYY/MM/*.md` 를 읽고 `rules/classify.md` 대로 반영한다. 새 기준으로 달라지는 분류에 해당하는 항목만 본다. 이미 반영된 줄은 넣지 않는다. 끝나면 `log.md` 에 `### <날짜> raw 재반영` 항목(기간, 읽은 raw 파일 수, 신규·갱신 페이지)을 쓴다. raw 는 고치지 않는다. local_docs·inbox 는 raw 가 없으므로 다시 반영하려면 원문 파일을 다시 읽는다.

## 되돌리기

```bash
python3 bin/wikictl.py reclass revert .state/reclass/applied_<시각>.tsv
```
이동을 반대로 적용한다. 되돌릴 위치가 현재 분류 기준에 없으면 실패하므로, `config/categories.json` 을 먼저 이전 내용으로 되돌리고 `sync` 한 뒤 실행한다. 재분류 뒤에 수집이 그 페이지를 고쳤어도 내용은 유지되고 위치만 돌아간다.

## 한계

- 스크립트는 파일을 옮기고 링크를 고친다. 어느 페이지가 어느 분류에 맞는지는 Claude 가 판단하고 사용자가 확인한다.
- `raw/` 와 `log.md` 안의 예전 경로 표기는 고치지 않는다. 기록 당시의 경로로 남는다.
- `config/github_repo_notes.tsv` 의 "관련 wiki 페이지" 열은 자동으로 고쳐지지 않는다. 옮긴 페이지가 그 열에 있으면 직접 고친다.
