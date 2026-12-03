# TJ 목록집

TJ 노래방 곡 번호를 폰에서 바로 찾는 개인용 웹앱. 홈 화면에 추가하면 앱처럼 열리고, 한 번 열어 두면 인터넷이 약한 곳에서도 검색된다.

## 할 수 있는 것

- **검색**: 제목, 가수, 작사·작곡, 번호. 초성(`ㅂㄲㅇㄷ`), 치는 중인 글자(`사ㄹ`), 띄어 쓴 여러 단어(`요네즈 lemon`)
- **일본곡**: 한글 발음(`키미와 롯쿠`), 로마자(`yoru ni kakeru`), 가수 한글 이름(`요네즈 켄시`, `아이묭`), 애니 한국어 제목(`체인소맨`, `원령공주`)
- **일본곡 한국어 제목**: `恋(ドラマ'逃げるは恥だが役に立つ' OST)` → `사랑(드라마 '도망치는 건 부끄럽지만 도움이 된다' OST)`. 한국어 제목으로도 검색됨
- **분류**: 가요 / POP / J-POP / 애니 (+ 기타 외국곡은 전체에서)
- **신곡**: 최근 1주 / 1달, 날짜별로 묶어서
- **내 목록**: 즐겨찾기 + 직접 만든 목록 여러 개(혼코노, 친구들이랑…), 곡마다 내 키(±12)와 한 줄 메모, 노래방용 **번호 크게** 보기
- **듣기**: 유튜브 / 유튜브 뮤직 / TJ 반주 영상 검색으로 바로 연결
- **백업**: 내 목록을 파일이나 텍스트로 내보내고 다시 불러오기
- **다크 모드**: 위쪽 달 버튼, 또는 설정에서 밝게/어둡게/폰 설정 따라감

## 폴더

```
docs/                 웹앱 (GitHub Pages가 이 폴더를 그대로 올림)
  data/songs.json     앱이 읽는 곡 목록 (build.py가 만듦)
data/raw/tj_raw.json  TJ에서 받은 원본
scripts/tj_fetch.py   TJ 홈페이지에서 곡 목록 받기 (daily / full)
scripts/build.py      분류, 일본어 독음, 애니 태그를 붙여 docs/data 생성
scripts/aliases.json  가수·애니 작품의 한국어 이름 (마음대로 추가)
scripts/translate.py  일본곡 제목 자동 번역 (GitHub Models)
scripts/translations.json       직접 고친 번역 (항상 우선)
scripts/translations_auto.json  자동 번역 결과
.github/workflows/    매일 자동 업데이트
```

## 자동 업데이트

GitHub Actions가 매일 오전 6시쯤(한국 시간) 지난달 1일 이후 신곡을 받아 추가하고, 일요일엔 전체를 다시 받아 빠진 곡(60시리즈 전용곡 등)까지 맞춘다. 바뀐 게 있으면 커밋 → GitHub Pages에 자동 반영.

일본곡 제목 번역은 같은 작업 안에서 GitHub Models(GitHub 계정이면 무료)로 한다. 하루 요청 한도가 있어서 처음 6천 개 정도는 하루이틀에 걸쳐 채워지고, 그 뒤로는 신곡만 번역된다. 번역이 이상하면 `scripts/translations.json`에 TJ 표기 그대로를 키로 고친 제목을 넣으면 그게 우선한다.

손으로 돌리려면: Actions 탭 → "TJ 곡 목록 업데이트" → Run workflow (mode: `daily` 또는 `full`).

## 처음 설정 (한 번만)

1. 이 폴더를 GitHub 저장소로 올린다 (Pages 무료 사용은 공개 저장소).
2. Settings → Pages → Source: **Deploy from a branch**, Branch: `main`, 폴더 `/docs`.
3. Settings → Actions → General → Workflow permissions: **Read and write permissions**.
4. 몇 분 뒤 `https://<아이디>.github.io/<저장소>/` 로 접속 → 폰에서 홈 화면에 추가.

## 로컬에서 돌려 보기

```
pip install -r requirements.txt
python scripts/tj_fetch.py daily
python scripts/build.py
cd docs && python -m http.server 8000
```

## 참고

- TJ미디어 홈페이지에 공개된 반주곡 정보를 개인용으로 정리한 것. TJ미디어와 관계없음.
- 사용하는 TJ 페이지: `POST /legacy/api/newSongOfMonth`(수록일 포함 신곡), `GET /song/accompaniment_search`(국가별 검색). 사이트 구조가 바뀌면 `tj_fetch.py`를 고쳐야 한다. 받은 곡 수가 너무 적으면 저장하지 않고 멈추게 해 뒀다.
- 즐겨찾기와 메모는 폰 브라우저에만 저장된다. 폰을 바꾸거나 브라우저 데이터를 지우기 전엔 설정 → 내보내기.
