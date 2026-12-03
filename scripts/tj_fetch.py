"""TJ미디어 홈페이지에서 곡 목록을 받아 data/raw/tj_raw.json 을 갱신한다.

모드
  python scripts/tj_fetch.py daily   지난달 1일 이후 신곡만 받아서 추가 (요청 몇 번)
  python scripts/tj_fetch.py full    전체 다시 받기: 신곡 API 전체 + 국가별(가요/팝/일본) 전수 검색 (주 1회 권장)

사용하는 TJ 페이지 (2026-12 확인)
  POST /legacy/api/newSongOfMonth  searchYm=YYYYMM  → 그 달부터 지금까지 수록곡 (번호, 제목, 가수, 작사, 작곡, 수록일)
  GET  /song/accompaniment_search  nationType=KOR|ENG|JPN, strType=16(곡번호), searchTxt=숫자, pageRowCnt
       → 번호에 그 숫자가 들어간 곡을 국가별로 돌려줌. 0~9 열 번이면 그 나라 전곡이 나온다.
       신곡 API에 안 잡히는 60시리즈 전용곡도 여기서 잡힌다.
"""
import html as htmllib
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / 'data' / 'raw' / 'tj_raw.json'
BASE = 'https://www.tjmedia.com'
KST = timezone(timedelta(hours=9))
UA = 'Mozilla/5.0 (personal TJ songbook updater; once a day)'

S = requests.Session()
S.headers.update({'User-Agent': UA, 'Referer': BASE + '/song/accompaniment'})


def clean(s: str) -> str:
    s = re.sub(r'<[^>]+>', '', s or '')
    s = htmllib.unescape(s)
    s = s.replace('​', '').replace('﻿', '')
    return re.sub(r'\s+', ' ', s).strip()


def new_songs_since(ym: str) -> list[list]:
    r = S.post(BASE + '/legacy/api/newSongOfMonth', data={'searchYm': ym},
               headers={'X-Requested-With': 'XMLHttpRequest'}, timeout=120)
    r.raise_for_status()
    j = r.json()
    if str(j.get('resultCode')) != '99':
        raise RuntimeError(f'newSongOfMonth 실패: {j.get("resultCode")}')
    out = []
    for i in j['resultData']['items']:
        out.append([int(i['pro']), clean(i.get('indexTitle')), clean(i.get('indexSong')),
                    clean(i.get('word')), clean(i.get('com')), i.get('publishdate') or '',
                    1 if i.get('mv_yn') == 'Y' else 0, i.get('icongubun') or ''])
    return out


def _cell(chunk: str, cls: str) -> str:
    part = chunk.split(cls, 1)
    if len(part) < 2:
        return ''
    body = part[1].split('</li>', 1)[0]
    body = re.sub(r'^[^>]*>', '', body)
    return clean(body)


def search_rows(nation: str, text: str, rows: int = 50000) -> list[list]:
    """반주곡 검색 결과 HTML을 [번호, 제목, 가수, 작사, 작곡, '', 0, 아이콘, 국가] 목록으로."""
    params = {'pageRowCnt': rows, 'nationType': nation, 'strType': 16, 'searchTxt': text}
    r = S.get(BASE + '/song/accompaniment_search', params=params, timeout=180)
    r.raise_for_status()
    out = []
    for chunk in r.text.split('grid-container list')[1:]:
        p = chunk.split('class="num2">', 1)
        if len(p) < 2:
            continue
        num = clean(p[1].split('</p>', 1)[0])
        if not num.isdigit():
            continue
        t3 = chunk.split('title3', 1)[-1].split('title4', 1)[0]
        ps = [m for m in re.finditer(r'<p class="([^"]*)">([\s\S]*?)</p>', t3) if 'ico' not in m.group(1)]
        title = clean(ps[-1].group(2)) if ps else ''
        out.append([int(num), title, _cell(chunk, 'title4'), _cell(chunk, 'title5'), _cell(chunk, 'title6'),
                    '', 0, '60' if 'exclusive' in t3 else '', nation])
    return out


def load_raw() -> dict:
    if RAW.exists():
        return json.loads(RAW.read_text(encoding='utf-8'))
    return {'catalog': [], 'extra': [], 'nation': {'KOR': [], 'JPN': [], 'ENG': []}}


def save_raw(d: dict) -> None:
    d['fetched'] = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    for k in d['nation']:
        d['nation'][k] = sorted(set(d['nation'][k]))
    d['catalog'].sort(key=lambda r: -int(r[0]))
    d['extra'].sort(key=lambda r: int(r[0]))
    RAW.parent.mkdir(parents=True, exist_ok=True)
    # 한 줄에 한 곡씩 써서 매일 커밋해도 저장소가 덜 커지게
    def rows(xs):
        return ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in xs)
    nat = ',\n'.join(f'"{k}":' + json.dumps(v, separators=(',', ':')) for k, v in d['nation'].items())
    text = ('{"fetched":' + json.dumps(d['fetched']) + ',\n"catalog":[\n' + rows(d['catalog']) + '\n],\n"extra":[\n'
            + rows(d['extra']) + '\n],\n"nation":{\n' + nat + '\n}}\n')
    RAW.write_text(text, encoding='utf-8')


def full() -> None:
    catalog = new_songs_since('198001')
    print('신곡 API 전체:', len(catalog))
    have = {r[0] for r in catalog}
    nation = {'KOR': set(), 'JPN': set(), 'ENG': set()}
    extra: dict[int, list] = {}
    for nat in ('JPN', 'ENG', 'KOR'):
        for dg in '1234567890':
            rows = search_rows(nat, dg)
            for r in rows:
                nation[nat].add(r[0])
                if r[0] not in have and r[0] not in extra:
                    extra[r[0]] = r
            print(f'  {nat} {dg}: {len(rows)}곡 (누적 {len(nation[nat])})')
            time.sleep(1.5)
    if len(catalog) < 50000 or len(nation['KOR']) < 40000:
        raise SystemExit('받은 곡 수가 너무 적음 — TJ 사이트 구조가 바뀌었을 수 있어서 저장하지 않음')
    d = {'catalog': catalog, 'extra': list(extra.values()), 'nation': {k: list(v) for k, v in nation.items()}}
    save_raw(d)
    print('저장:', len(catalog) + len(extra), '곡')


def lookup_nation(no: int) -> str | None:
    for nat in ('KOR', 'JPN', 'ENG'):
        rows = search_rows(nat, str(no), rows=100)
        time.sleep(0.8)
        if any(r[0] == no for r in rows):
            return nat
    return None


def daily() -> None:
    d = load_raw()
    if not d['catalog']:
        print('기존 데이터가 없어서 전체 받기로 진행')
        return full()
    now = datetime.now(KST)
    first_prev = (now.replace(day=1) - timedelta(days=1)).replace(day=1)
    fresh = new_songs_since(first_prev.strftime('%Y%m'))
    known = {int(r[0]): i for i, r in enumerate(d['catalog'])}
    nat_known = {n for v in d['nation'].values() for n in v}
    added = updated = 0
    for r in fresh:
        if r[0] in known:
            d['catalog'][known[r[0]]] = r
            updated += 1
        else:
            d['catalog'].append(r)
            added += 1
        if r[0] not in nat_known:
            nat = lookup_nation(r[0])
            if nat:
                d['nation'][nat].append(r[0])
                nat_known.add(r[0])
    # 신곡 API로 넘어온 곡은 extra(전용곡 목록)에서 빼서 중복을 없앤다
    cat_nos = {int(r[0]) for r in d['catalog']}
    d['extra'] = [r for r in d['extra'] if int(r[0]) not in cat_nos]
    save_raw(d)
    print(f'신곡 확인 {len(fresh)}곡 — 새로 추가 {added}, 갱신 {updated}')


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'daily'
    {'daily': daily, 'full': full}[mode]()
