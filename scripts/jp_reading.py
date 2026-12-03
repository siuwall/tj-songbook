"""일본어 제목/가수명을 한글 독음과 로마자로 바꿔 검색용 키를 만든다.

- 한자/가나 -> 히라가나: pykakasi
- 히라가나 -> 한글: 아래 표 (노래방에서 사람들이 실제로 치는 표기에 가깝게)
"""
import re

import pykakasi

_kks = pykakasi.kakasi()

BASE = {
    'あ': '아', 'い': '이', 'う': '우', 'え': '에', 'お': '오',
    'か': '카', 'き': '키', 'く': '쿠', 'け': '케', 'こ': '코',
    'が': '가', 'ぎ': '기', 'ぐ': '구', 'げ': '게', 'ご': '고',
    'さ': '사', 'し': '시', 'す': '스', 'せ': '세', 'そ': '소',
    'ざ': '자', 'じ': '지', 'ず': '즈', 'ぜ': '제', 'ぞ': '조',
    'た': '타', 'ち': '치', 'つ': '츠', 'て': '테', 'と': '토',
    'だ': '다', 'ぢ': '지', 'づ': '즈', 'で': '데', 'ど': '도',
    'な': '나', 'に': '니', 'ぬ': '누', 'ね': '네', 'の': '노',
    'は': '하', 'ひ': '히', 'ふ': '후', 'へ': '헤', 'ほ': '호',
    'ば': '바', 'び': '비', 'ぶ': '부', 'べ': '베', 'ぼ': '보',
    'ぱ': '파', 'ぴ': '피', 'ぷ': '푸', 'ぺ': '페', 'ぽ': '포',
    'ま': '마', 'み': '미', 'む': '무', 'め': '메', 'も': '모',
    'や': '야', 'ゆ': '유', 'よ': '요',
    'ら': '라', 'り': '리', 'る': '루', 'れ': '레', 'ろ': '로',
    'わ': '와', 'ゐ': '이', 'ゑ': '에', 'を': '오', 'ゔ': '부',
    'ぁ': '아', 'ぃ': '이', 'ぅ': '우', 'ぇ': '에', 'ぉ': '오',
    'ゃ': '야', 'ゅ': '유', 'ょ': '요', 'ゎ': '와',
}

COMBO = {
    'きゃ': '캬', 'きゅ': '큐', 'きょ': '쿄', 'ぎゃ': '갸', 'ぎゅ': '규', 'ぎょ': '교',
    'しゃ': '샤', 'しゅ': '슈', 'しょ': '쇼', 'じゃ': '자', 'じゅ': '주', 'じょ': '조',
    'ちゃ': '차', 'ちゅ': '추', 'ちょ': '초', 'ぢゃ': '자', 'ぢゅ': '주', 'ぢょ': '조',
    'にゃ': '냐', 'にゅ': '뉴', 'にょ': '뇨', 'ひゃ': '햐', 'ひゅ': '휴', 'ひょ': '효',
    'びゃ': '뱌', 'びゅ': '뷰', 'びょ': '뵤', 'ぴゃ': '퍄', 'ぴゅ': '퓨', 'ぴょ': '표',
    'みゃ': '먀', 'みゅ': '뮤', 'みょ': '묘', 'りゃ': '랴', 'りゅ': '류', 'りょ': '료',
    'ふぁ': '파', 'ふぃ': '피', 'ふぇ': '페', 'ふぉ': '포', 'ふゅ': '퓨',
    'てぃ': '티', 'でぃ': '디', 'とぅ': '투', 'どぅ': '두', 'てゅ': '튜', 'でゅ': '듀',
    'うぃ': '위', 'うぇ': '웨', 'うぉ': '워', 'いぇ': '예', 'きぇ': '케',
    'ゔぁ': '바', 'ゔぃ': '비', 'ゔぇ': '베', 'ゔぉ': '보',
    'しぇ': '셰', 'じぇ': '제', 'ちぇ': '체', 'つぁ': '차', 'つぃ': '치', 'つぇ': '체', 'つぉ': '초',
}

_JONG_S = 19  # ㅅ 받침 index
_JONG_N = 4   # ㄴ 받침 index


def _kata_to_hira(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if 0x30A1 <= o <= 0x30F6:
            out.append(chr(o - 0x60))
        else:
            out.append(ch)
    return ''.join(out)


def _add_final(prev: str, jong: int) -> str | None:
    if not prev:
        return None
    o = ord(prev)
    if 0xAC00 <= o <= 0xD7A3 and (o - 0xAC00) % 28 == 0:
        return chr(o + jong)
    return None


def kana_to_hangul(text: str) -> str:
    s = _kata_to_hira(text)
    out: list[str] = []
    i = 0
    while i < len(s):
        two = s[i:i + 2]
        ch = s[i]
        if two in COMBO:
            out.append(COMBO[two])
            i += 2
            continue
        if ch in ('っ',):
            merged = _add_final(out[-1] if out else '', _JONG_S)
            if merged:
                out[-1] = merged
            i += 1
            continue
        if ch == 'ん':
            merged = _add_final(out[-1] if out else '', _JONG_N)
            out[-1:] = [merged] if merged else (out[-1:] + ['ㄴ'] if out else ['ㄴ'])
            i += 1
            continue
        if ch in ('ー', '〜', '～'):
            i += 1
            continue
        out.append(BASE.get(ch, ch))
        i += 1
    return ''.join(out)


_HAS_JP = re.compile(r'[぀-ヿ一-鿿々〆ヵヶ]')


def has_japanese(text: str) -> bool:
    return bool(_HAS_JP.search(text or ''))


_KANA_ONLY = re.compile(r'^[぀-ヿー]+$')

try:
    import fugashi  # MeCab + UniDic: 君は -> キミワ 처럼 문맥 읽기가 정확함
    _tagger = fugashi.Tagger()
except Exception:  # pragma: no cover - 형태소 분석기가 없으면 pykakasi만 사용
    _tagger = None


def _to_kana(text: str) -> str:
    if _tagger is None:
        return ''.join(p['hira'] for p in _kks.convert(text))
    out = []
    for w in _tagger(text):
        surf = w.surface
        f = w.feature
        pron = getattr(f, 'pron', None)
        kana = getattr(f, 'kana', None)
        pos1 = getattr(f, 'pos1', '')
        if pos1 == '助詞' and surf in ('は', 'へ', 'を') and pron and pron != '*':
            out.append(pron)
        elif _KANA_ONLY.match(surf):
            out.append(surf)
        elif pron and pron != '*':
            out.append(pron)
        elif kana and kana != '*':
            out.append(kana)
        else:
            out.append(surf)
        # MeCab은 공백을 버리므로 원문 공백을 살린다
        if w.white_space:
            out.insert(len(out) - 1, ' ')
    return ''.join(out)


def reading(text: str) -> tuple[str, str]:
    """(한글 독음, 로마자) — 일본어가 없으면 빈 문자열."""
    if not has_japanese(text):
        return '', ''
    kana = _to_kana(text)
    roma = ''.join(p['hepburn'] for p in _kks.convert(kana))
    hangul = kana_to_hangul(kana)
    hangul = re.sub(r'\s+', ' ', hangul).strip()
    roma = re.sub(r'[^a-z0-9]+', '', roma.lower())
    return hangul, roma


if __name__ == '__main__':
    for t in ['米津玄師', '打上花火', '残酷な天使のテーゼ', 'マリーゴールド', '夜に駆ける',
              'チェンソーマン', 'ずっと真夜中でいいのに。', 'ハルノヒ', '君はロックを聴かない']:
        print(t, reading(t))
