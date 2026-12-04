# 수집 절차: notion

커넥터 Notion. raw 파일 `raw/YYYY/MM/<실행ID>_notion.md` 와 `raw/YYYY/MM/<실행ID>_notion_pages.tsv`. 영역별 등급은 `config/sources.md` 의 notion 절을 따른다.
대상은 수집 구간에 수정된 페이지 중 사용자가 접근할 수 있는 것이다. 변경된 내용 위주로 적는다.

## 조회
- 키워드 검색 1회로 끝내지 않는다. `notion-search` 를 `query`="" 로 두고 teamspace 마다 따로 호출한다. teamspace 목록은 `config/sources.json` 의 notion.params.teamspaces(`name`, `id`)다.
  - 인자: `teamspace_id`, `sort`=`last_edited`, `filters.last_edited_date_range.start_date`=구간 시작 날짜(현지 날짜 `YYYY-MM-DD`), `page_size`=50, `max_highlight_length`=0. 결과 `timestamp`(UTC)로 구간 밖을 거른다.
- teamspace 마다 결과가 `page_size` 를 채우면 가장 오래된 `timestamp` 가 구간 시작보다 새로운지 확인하고, 새로우면 `last_edited_date_range.end_date` 를 그 날짜로 바꿔 한 번 더 호출한다.
- teamspace 항목에 `also_page_url` 이 있으면 그 `page_url` 로 한 번 더 호출한다(자동 생성 페이지가 결과를 채워 업무 문서가 밀려나는 teamspace 용).
- 같은 시각에 대량으로 수정된 페이지 묶음은 이관·일괄 갱신으로 보고 건수 한 줄로 묶는다.
- teamspaces 가 비어 있으면 `notion-search` 를 `query`="" 와 날짜 필터만으로 호출하고, `log.md` 의 "실패·확인 필요"에 "notion teamspace 미설정"을 적는다.

## notion_pages.tsv
수집에서 확인한 수정 페이지를 한 줄에 하나씩 적는 건별 기록이다. `dashboard/build.py` 가 읽어 대시보드 "Notion" 탭을 만든다. 확인한 수정 페이지가 없으면 만들지 않는다.
- 첫 줄은 header `edited	area	title	url	grade	count	editor	note` 이고 열은 tab 으로 나눈다. 값 안에 tab·줄바꿈을 넣지 않는다. `#` 으로 시작하는 줄은 주석이다.
  - `edited`: 수정 시각 현지 시각 `YYYY-MM-DD HH:MM`. 시각을 모르면 `YYYY-MM-DD`, 날짜도 모르면 수집 구간 끝 날짜
  - `area`: teamspace 이름 또는 최상위 페이지 이름. 이전 실행의 tsv 와 같은 표기를 쓴다
  - `title`: 페이지 제목. 필요하면 `상위 / 제목`. `url`: `https://` 로 시작하는 Notion 링크, 모르면 비운다
  - `grade`: `record`(`_notion.md` 에 내용을 적음), `count`(건수만 적음), `exclude`(범위 밖이라 내용을 적지 않음)
  - `count`: 그 줄이 나타내는 페이지 수. 페이지 하나면 1, 일괄 갱신 묶음이면 건수, 건수를 모르면 1 로 적고 `note` 에 "건수 미기록"
  - `editor`: 수정자 이름. 확인되지 않으면 비운다. `note`: 한 줄 요약
- Private 영역의 개인 메모, 평가·면담·채용 페이지는 tsv 에도 줄을 만들지 않는다. `note` 에도 "기록하지 않는 정보"를 적지 않는다.
- 직전 실행과 구간이 겹쳐 같은 수정을 다시 본 경우 `edited` 와 `url`(없으면 `area`·`title`)을 직전 tsv 와 똑같이 적는다. `build.py` 가 같은 줄을 한 번만 센다.

## 구간 판정
페이지 최종 수정 시각 기준이다.
