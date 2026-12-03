"""data/raw/tj_raw.json -> docs/data/songs.json (앱이 읽는 압축 형식)

곡 한 줄: [번호, 제목, 가수, 작사, 작곡, 수록일, 국가, 플래그, 제목독음, 제목검색보조, 가수검색보조, 가수한글명, 한국어제목]
- 국가: K 가요 / E 팝송 / J 일본곡 / X 기타 외국곡
- 플래그 비트: 1 뮤직비디오, 2 60시리즈 이상 전용곡, 4 애니
- 뒤쪽 빈 칸은 잘라서 용량을 줄임
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jp_reading import reading  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / 'data' / 'raw' / 'tj_raw.json'
OUT = ROOT / 'docs' / 'data'
KST = timezone(timedelta(hours=9))

ALIASES = json.loads((Path(__file__).parent / 'aliases.json').read_text(encoding='utf-8'))
ARTISTS: dict[str, list[str]] = ALIASES['artists']
KR_ARTISTS: dict[str, list[str]] = ALIASES.get('kr_artists', {})
WORKS: dict[str, list[str]] = ALIASES['works']

def _load_tr(name: str) -> dict:
    p = Path(__file__).parent / name
    if not p.exists():
        return {'main': {}, 'paren': {}}
    d = json.loads(p.read_text(encoding='utf-8'))
    return {'main': d.get('main', {}), 'paren': d.get('paren', {})}


TR_AUTO = _load_tr('translations_auto.json')
TR_MANUAL = _load_tr('translations.json')
JP_CHAR = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')


def ko_title(title: str) -> str:
    """일본곡 제목의 한국어 번역 (본제목 + 괄호 설명). 번역이 하나도 없으면 빈 문자열."""
    main = re.sub(r'\s+', ' ', PAREN.sub(' ', title)).strip()
    parens = [p.strip() for p in PAREN.findall(title)]
    hit = False
    if JP_CHAR.search(main):
        mk = TR_MANUAL['main'].get(main) or TR_AUTO['main'].get(main)
        if mk:
            hit = True
        else:
            mk = main
    else:
        mk = main
    out = mk
    for p in parens:
        pk = p
        if JP_CHAR.search(p):
            t = TR_MANUAL['paren'].get(p) or TR_AUTO['paren'].get(p)
            if t:
                pk, hit = t, True
        out += f'({pk})'
    return out if hit and out != title else ''


ANIME_MARK = re.compile(r"(アニメ|劇場版|(?<![A-Za-z])(?:OP|ED)\d*(?![A-Za-z])|애니|극장판|TV만화|만화영화)")
NOT_ANIME = re.compile(r"(ドラマ|드라마|テーマ'|CM|ゲーム|게임)")
PAREN = re.compile(r"[\(（]([^()（）]*)[\)）]")
QUOTED = re.compile(r"['‘’\"「『]([^'‘’\"」』]+)['‘’\"」』]")
GENERIC = re.compile(r"(劇場版|アニメ|映画|テーマ|OST|主題歌|挿入歌|(?<![A-Za-z])(?:OP|ED)\d*(?![A-Za-z])|TV|애니|극장판|ver\.?|Ver\.?)")


def norm_word(s: str) -> str:
    s = (s or '').replace('×', 'x').replace('✕', 'x')
    return re.sub(r'[\s\'"‘’「」『』・:：!！?？.,~〜\-]+', '', s).lower()


def work_names(title: str) -> list[str]:
    """제목 괄호 안의 작품명 후보 (OP/ED/OST 같은 꼬리표를 뗀 것)."""
    names = []
    for inner in PAREN.findall(title or ''):
        q = QUOTED.findall(inner)
        cands = q if q else [inner]
        for c in cands:
            c = GENERIC.sub(' ', c)
            c = re.sub(r'\s+', ' ', c).strip(" '\"")
            if len(norm_word(c)) >= 3:
                names.append(c)
    return names


def main() -> None:
    raw = json.loads(RAW.read_text(encoding='utf-8'))
    nat_of: dict[int, str] = {}
    for code, key in (('K', 'KOR'), ('J', 'JPN'), ('E', 'ENG')):
        for n in raw['nation'].get(key, []):
            nat_of[n] = code

    songs: dict[int, list] = {}
    for r in raw['catalog']:
        songs[r[0]] = list(r[:8])
    for r in raw['extra']:
        if r[0] not in songs:
            songs[r[0]] = list(r[:8])

    # 1) 애니 작품명 학습: OP/ED/アニメ/劇場版 표시가 붙은 곡의 괄호 속 작품명을 모은다
    anime_works = {norm_word(w) for w in WORKS}
    for no, r in songs.items():
        t = r[1]
        if ANIME_MARK.search(t) and not NOT_ANIME.search(t):
            for w in work_names(t):
                anime_works.add(norm_word(w))
    anime_works = {w for w in anime_works if len(w) >= 3}

    works_norm = {norm_word(k): v for k, v in WORKS.items()}
    def artist_pat(k: str):
        # 짧은 영문 이름(IU, Eve, Ado)은 단어 경계로만 맞춘다 (XIUMIN에 IU가 걸리지 않게)
        if re.fullmatch(r'[A-Za-z0-9 .]{1,4}', k):
            return re.compile(r'(?<![a-z0-9])' + re.escape(k.lower()) + r'(?![a-z0-9])')
        return norm_word(k)
    artists_norm = sorted(((artist_pat(k), v, True) for k, v in ARTISTS.items()), key=lambda x: -len(str(x[0])))
    artists_norm += [(artist_pat(k), v, False) for k, v in KR_ARTISTS.items()]

    rows = []
    stats = {'K': 0, 'E': 0, 'J': 0, 'X': 0, 'anime': 0}
    for no in sorted(songs):
        r = songs[no]
        _, title, singer, word, com, date, mv, icon = r
        nat = nat_of.get(no, 'X')
        flags = (1 if mv else 0) | (2 if str(icon) == '60' else 0)

        parens = ' '.join(PAREN.findall(title))
        pn = norm_word(parens)
        is_anime = False
        if parens and (nat in ('J', 'K')):
            if ANIME_MARK.search(parens) and not NOT_ANIME.search(parens):
                is_anime = True
            elif any(w in pn for w in anime_works):
                is_anime = True
        if is_anime:
            flags |= 4
            stats['anime'] += 1

        tr = tx = sx = sa = ''
        tn = norm_word(title)
        sn = norm_word(singer)
        extra_t: list[str] = []
        extra_s: list[str] = []
        for k, v in works_norm.items():
            if k and k in tn:
                extra_t += v
        sl = singer.lower()
        for k, v, show in artists_norm:
            ok = bool(k.search(sl)) if isinstance(k, re.Pattern) else bool(k and k in sn)
            if ok:
                extra_s += v
                if show and not sa and nat == 'J':
                    sa = v[0]
        if nat == 'J' or extra_t or extra_s:
            main_title = PAREN.sub(' ', title).strip()
            tr = reading(main_title)[0]  # 화면에 보여줄 독음은 괄호 앞 본제목만
            h, ro = reading(title)
            if h and h != tr:
                extra_t.append(h)
            if ro:
                extra_t.append(ro)
            sh, sro = reading(singer)
            if sh:
                extra_s.append(sh)
            if sro:
                extra_s.append(sro)
        ko = ko_title(title) if nat == 'J' else ''
        if ko:
            extra_t.append(ko)
        tx = ' '.join(dict.fromkeys(extra_t))
        sx = ' '.join(dict.fromkeys(extra_s))

        if date == '2001-01-01':  # TJ가 옛날 곡에 일괄로 붙인 날짜 → 날짜 모름으로 처리
            date = ''
        row = [no, title, singer, word if word not in ('-',) else '', com if com not in ('-',) else '',
               date, nat, flags, tr, tx, sx, sa, ko]
        while row and row[-1] in ('', None) and len(row) > 8:
            row.pop()
        rows.append(row)
        stats[nat] += 1

    OUT.mkdir(parents=True, exist_ok=True)
    updated = raw.get('fetched') or datetime.now(KST).isoformat()
    updated_kst = datetime.fromisoformat(updated.replace('Z', '+00:00')).astimezone(KST)
    payload = {
        'updated': updated_kst.strftime('%Y-%m-%d %H:%M'),
        'count': len(rows),
        'songs': rows,
    }
    # 한 줄에 한 곡: git이 바뀐 줄만 저장해서 저장소가 덜 커짐
    head = json.dumps({k: v for k, v in payload.items() if k != 'songs'}, ensure_ascii=False)[:-1]
    body = ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows)
    text = head + ',"songs":[\n' + body + '\n]}\n'
    (OUT / 'songs.json').write_text(text, encoding='utf-8')
    meta = {'updated': payload['updated'], 'count': len(rows), 'version': updated_kst.strftime('%Y%m%d%H%M'), 'stats': stats}
    (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
    print(f"songs.json {len(text)/1e6:.1f}MB, {len(rows)} songs, {stats}")


if __name__ == '__main__':
    main()
