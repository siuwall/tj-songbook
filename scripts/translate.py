"""일본곡 제목을 한국어로 번역해 scripts/translations_auto.json 에 쌓는다.

GitHub Actions 안에서 GitHub Models(무료, GITHUB_TOKEN으로 인증)를 써서 번역한다.
- 한 번에 60개씩 묶어서 보내고, 하루 한도(대략 150번 요청)에 걸리면 멈췄다가 다음 날 이어서 한다.
- 이미 번역된 건 다시 보내지 않으므로, 처음 며칠만 많이 돌고 그 뒤엔 신곡 몇 개만 번역한다.
- 사람이 직접 고친 번역은 scripts/translations.json 에 넣으면 그게 항상 우선이다.

환경 변수: GITHUB_TOKEN (Actions에서 자동), TRANSLATE_MAX_REQUESTS (기본 120)
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / 'data' / 'raw' / 'tj_raw.json'
AUTO = Path(__file__).parent / 'translations_auto.json'
MANUAL = Path(__file__).parent / 'translations.json'
ENDPOINT = 'https://models.github.ai/inference/chat/completions'
MODELS = ['openai/gpt-4.1-mini', 'openai/gpt-4o-mini']
BATCH = 60

JP = re.compile(r'[぀-ヿ一-鿿]')
HANGUL = re.compile(r'[가-힣]')
PAREN = re.compile(r"[\(（]([^()（）]*)[\)）]")

GUIDE_MAIN = """너는 일본 노래 제목을 한국어로 옮기는 번역가야.
입력은 {"번호": {"t": "일본어 제목", "a": "가수"}} 형태의 JSON이야.
규칙:
- 한국에서 널리 쓰이는 정식 한국어 제목이 있으면 그걸 써.
- 없으면 자연스러운 한국어로 짧게 번역해. 영어 외래어(가타카나)는 한국식 표기로 (예: ドライフラワー → 드라이플라워).
- 제목에 들어 있는 영어, 숫자, 기호는 그대로 둬.
- 설명이나 따옴표를 덧붙이지 마.
출력은 {"번호": "한국어 제목"} 형태의 JSON 하나만."""

GUIDE_PAREN = """너는 노래방 곡 제목 뒤 괄호 속 설명(드라마·애니·영화·광고 이름과 OP/ED/OST 표시)을 한국어로 옮기는 번역가야.
입력은 {"번호": "일본어 설명"} 형태의 JSON이야.
규칙:
- 작품 이름은 한국 정식 제목(방영·개봉·정발 제목)을 우선 써. 없으면 자연스럽게 번역해.
- 용어: ドラマ→드라마, 映画→영화, アニメ/TVアニメ→애니, 劇場版→극장판, 主題歌→주제가, 挿入歌→삽입곡, テーマソング→테마송, CM→CM. OP, ED, OST, 숫자, 영어 이름은 그대로.
- 작품 이름은 작은따옴표로 감싸. 예: ドラマ'逃げるは恥だが役に立つ' OST → 드라마 '도망치는 건 부끄럽지만 도움이 된다' OST
- 설명을 덧붙이지 마.
출력은 {"번호": "한국어 설명"} 형태의 JSON 하나만."""


def load(p: Path) -> dict:
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8'))
        d.setdefault('main', {})
        d.setdefault('paren', {})
        return d
    return {'main': {}, 'paren': {}}


def save(d: dict) -> None:
    out = {'main': dict(sorted(d['main'].items())), 'paren': dict(sorted(d['paren'].items()))}
    AUTO.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding='utf-8')


def pending(auto: dict, manual: dict) -> tuple[list, list]:
    raw = json.loads(RAW.read_text(encoding='utf-8'))
    jpn = set(raw['nation'].get('JPN', []))
    songs = {r[0]: r for r in raw['catalog']}
    for r in raw['extra']:
        songs.setdefault(r[0], r)
    mains: dict[str, str] = {}
    parens: set[str] = set()
    for no in sorted(songs, reverse=True):  # 최근 곡부터
        if no not in jpn:
            continue
        title, singer = songs[no][1], songs[no][2]
        main = re.sub(r'\s+', ' ', PAREN.sub(' ', title)).strip()
        if JP.search(main) and main not in auto['main'] and main not in manual['main']:
            mains.setdefault(main, singer)
        for p in PAREN.findall(title):
            p = p.strip()
            if JP.search(p) and p not in auto['paren'] and p not in manual['paren']:
                parens.add(p)
    return list(mains.items()), sorted(parens)


class Stop(Exception):
    pass


def parse_json(text: str) -> dict:
    """모델 답에서 JSON만 꺼낸다 (```json 감싸기, 앞뒤 설명이 붙어도 됨)."""
    if not text:
        raise ValueError('빈 응답')
    t = text.strip()
    t = re.sub(r'^```(?:json)?\s*|\s*```$', '', t)
    a, b = t.find('{'), t.rfind('}')
    if a < 0 or b < a:
        raise ValueError('JSON 없음: ' + text[:120].replace('\n', ' '))
    return json.loads(t[a:b + 1])


FAILS = {'n': 0}


def ask(token: str, guide: str, payload: dict) -> dict:
    body = {
        'messages': [{'role': 'system', 'content': guide},
                     {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}],
        'temperature': 0.2,
    }
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json',
               'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}
    last = ''
    for model in MODELS:
        for attempt in range(3):
            url = ENDPOINT
            for _ in range(3):  # 리다이렉트가 오면 POST 그대로 다시 보냄 (requests는 GET으로 바꿔 버림)
                r = requests.post(url, headers=headers, json={**body, 'model': model}, timeout=120, allow_redirects=False)
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get('location'):
                    print(f'   리다이렉트 {r.status_code} → {r.headers["location"][:120]}')
                    url = requests.compat.urljoin(url, r.headers['location'])
                    continue
                break
            if r.status_code == 429:
                wait = int(r.headers.get('retry-after', '60') or 60)
                if wait > 180:
                    raise Stop(f'오늘 한도 도달 (다시 가능까지 {wait}초)')
                time.sleep(wait + 1)
                continue
            if r.status_code in (401, 403):
                raise Stop(f'GitHub Models 권한 없음 ({r.status_code}): workflow에 permissions: models: read 가 있는지 확인')
            if r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code != 200:
                last = f'{model} {r.status_code} {r.text[:300]}'
                print('  ', last)
                break  # 다음 모델로
            try:
                msg = r.json()['choices'][0]['message']
                out = parse_json(msg.get('content') or '')
                FAILS['n'] = 0
                return out
            except Exception as e:  # 형식이 깨진 응답
                last = (f'{model} 응답 해석 실패: {e} / 상태 {r.status_code} / 주소 {r.url} / '
                        f'형식 {r.headers.get("content-type")} / 원문: {r.text[:300]}')
                print('  ', last)
                break
    FAILS['n'] += 1
    if FAILS['n'] >= 3:
        raise Stop('연속 3번 실패 — 하루 한도를 아끼려고 멈춤. 위 오류를 확인해 줘')
    return {}


def clean_ko(s) -> str:
    if not isinstance(s, str):
        return ''
    s = s.strip().strip('"“”').strip()
    if not s or len(s) > 200 or not HANGUL.search(s):
        return ''
    return s


def main() -> None:
    token = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
    if not token:
        print('GITHUB_TOKEN 없음 — 번역 건너뜀')
        return
    limit = int(os.environ.get('TRANSLATE_MAX_REQUESTS', '120'))
    auto, manual = load(AUTO), load(MANUAL)
    mains, parens = pending(auto, manual)
    print(f'번역 대기: 제목 {len(mains)}개, 괄호 설명 {len(parens)}개')
    used = 0
    try:
        for i in range(0, len(parens), BATCH):
            if used >= limit:
                break
            part = parens[i:i + BATCH]
            res = ask(token, GUIDE_PAREN, {str(k): v for k, v in enumerate(part)})
            used += 1
            got = 0
            for k, v in res.items():
                if str(k).isdigit() and int(k) < len(part) and (ko := clean_ko(v)):
                    auto['paren'][part[int(k)]] = ko
                    got += 1
            save(auto)
            print(f'  괄호 {i + len(part)}/{len(parens)} (+{got})')
            time.sleep(4.5)
        for i in range(0, len(mains), BATCH):
            if used >= limit:
                break
            part = mains[i:i + BATCH]
            res = ask(token, GUIDE_MAIN, {str(k): {'t': t, 'a': a} for k, (t, a) in enumerate(part)})
            used += 1
            got = 0
            for k, v in res.items():
                if str(k).isdigit() and int(k) < len(part) and (ko := clean_ko(v)):
                    auto['main'][part[int(k)][0]] = ko
                    got += 1
            save(auto)
            print(f'  제목 {i + len(part)}/{len(mains)} (+{got})')
            time.sleep(4.5)
    except Stop as e:
        print(e)
    save(auto)
    left_m, left_p = pending(auto, manual)
    print(f'요청 {used}번 사용. 남은 번역: 제목 {len(left_m)}개, 괄호 {len(left_p)}개')


if __name__ == '__main__':
    sys.exit(main())
