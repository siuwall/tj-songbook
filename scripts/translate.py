"""일본곡 제목을 한국어로 번역해 scripts/translations_auto.json 에 쌓는다.

- GEMINI_API_KEY(저장소 Secrets)가 있으면 Google Gemini 무료 API로 본제목과 괄호 설명을 모두 번역한다.
- 없으면 GitHub Actions 안에서 오픈소스 모델(Meta NLLB-200)로 괄호 설명만 번역한다.
  (본제목은 이 모델 품질이 낮아서 건너뜀)
- 괄호 설명은 구조를 나눠서 옮긴다: ドラマ'작품명' OST → 드라마 '작품명 번역' OST
  (용어는 사전으로, 작품명만 모델로. 애니 작품은 aliases.json 의 한국 정식 제목을 우선)
- 이미 번역된 건 다시 하지 않아서, 처음 한 번만 오래 걸리고 그 뒤엔 신곡 몇 개만 한다.
- 사람이 고친 번역은 scripts/translations.json 에 넣으면 항상 그게 우선이다.

  python scripts/translate.py --count     번역할 게 몇 개인지만 출력 (무거운 라이브러리 없이)
  python scripts/translate.py             번역 실행 (torch, transformers 필요)
  python scripts/translate.py --sample 번호,번호,...   해당 곡만 시험 번역해서 출력 (저장 안 함)
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / 'data' / 'raw' / 'tj_raw.json'
AUTO = Path(__file__).parent / 'translations_auto.json'
MANUAL = Path(__file__).parent / 'translations.json'
ALIASES = Path(__file__).parent / 'aliases.json'
MODEL = os.environ.get('TRANSLATE_MODEL', 'facebook/nllb-200-distilled-600M')
GEMINI_KEY = os.environ.get('GEMINI_API_KEY', '').strip()
GEMINI_MODELS = [m for m in [os.environ.get('GEMINI_MODEL', '').strip(), 'gemini-flash-latest', 'gemini-flash-lite-latest', 'gemini-2.5-flash'] if m]

GUIDE_MAIN = """너는 일본 노래 제목을 한국어로 옮기는 번역가야.
입력은 {"번호": {"t": "일본어 제목", "a": "가수"}} 형태의 JSON이야.
- 한국에서 널리 쓰이는 정식 한국어 제목이 있으면 그걸 써.
- 없으면 노래 제목답게 자연스럽고 짧은 한국어로 번역해. 영어 외래어(가타카나)는 한국식 표기로 (예: ドライフラワー → 드라이플라워, マリーゴールド → 마리골드).
- 제목 안의 영어, 숫자, 기호는 그대로 둬. 존댓말 어미(~요)는 원문에 없으면 붙이지 마.
- 설명이나 따옴표를 덧붙이지 마.
출력은 {"번호": "한국어 제목"} JSON 하나만."""

GUIDE_PAREN = """너는 노래방 곡 제목 뒤 괄호 속 설명(드라마·애니·영화·광고 이름과 OP/ED/OST 표시)을 한국어로 옮기는 번역가야.
입력은 {"번호": "일본어 설명"} 형태의 JSON이야.
- 작품 이름은 한국 정식 제목(방영·개봉·정발 제목)을 우선 쓰고, 없으면 자연스럽게 번역해.
- 용어: ドラマ→드라마, 映画→영화, アニメ/TVアニメ→애니, 劇場版→극장판, 主題歌→주제가, 挿入歌→삽입곡, テーマソング→테마송. OP, ED, OST, CM, 숫자, 영어 이름은 그대로.
- 작품 이름은 작은따옴표로 감싸. 예: ドラマ'逃げるは恥だが役に立つ' OST → 드라마 '도망치는 건 부끄럽지만 도움이 된다' OST
출력은 {"번호": "한국어 설명"} JSON 하나만."""

JP = re.compile(r'[぀-ヿ一-鿿]')
HANGUL = re.compile(r'[가-힣]')
PAREN = re.compile(r"[\(（]([^()（）]*)[\)）]")

# 괄호 앞쪽 꼬리표 / 뒤쪽 꼬리표
PREFIX = [
    ('NHK連続テレビ小説', 'NHK 아침드라마'), ('連続テレビ小説', 'NHK 아침드라마'), ('TBS日曜劇場', 'TBS 일요극장'),
    ('日曜劇場', '일요극장'), ('Netflixシリーズ', '넷플릭스 시리즈'), ('Netflix', '넷플릭스'),
    ('TVアニメ', '애니'), ('TV アニメ', '애니'), ('TVA', '애니'), ('アニメ', '애니'), ('劇場版', '극장판'),
    ('映画', '영화'), ('ドラマ', '드라마'), ('ABEMA', 'ABEMA'), ('ゲーム', '게임'), ('恋愛番組', '연애 프로그램'),
]
SUFFIX = {
    '主題歌': '주제가', '挿入歌': '삽입곡', 'テーマソング': '테마송', 'イメージソング': '이미지송',
    'TVCM': 'CM', 'CM': 'CM', 'OST': 'OST',
}
TAIL = re.compile(r'\s*((?:\d+(?:st|nd|rd|th)\s*)?(?:OP|ED)\s*\d*|OST|主題歌|挿入歌|テーマソング|イメージソング|TV ?CM|CM|Character Song|Image Song)\s*$', re.I)


def load(p: Path) -> dict:
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8'))
        return {'main': d.get('main', {}), 'paren': d.get('paren', {})}
    return {'main': {}, 'paren': {}}


def save(d: dict) -> None:
    out = {'main': dict(sorted(d['main'].items())), 'paren': dict(sorted(d['paren'].items()))}
    AUTO.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding='utf-8')


def collect(auto: dict, manual: dict, only: set | None = None) -> tuple[list, list]:
    raw = json.loads(RAW.read_text(encoding='utf-8'))
    jpn = set(raw['nation'].get('JPN', []))
    songs = {r[0]: r for r in raw['catalog']}
    for r in raw['extra']:
        songs.setdefault(r[0], r)
    mains, parens = {}, {}
    for no in sorted(songs, reverse=True):
        if no not in jpn or (only and no not in only):
            continue
        title = songs[no][1]
        main = re.sub(r'\s+', ' ', PAREN.sub(' ', title)).strip()
        if JP.search(main) and (only or (main not in auto['main'] and main not in manual['main'])):
            mains.setdefault(main, no)
        for p in PAREN.findall(title):
            p = p.strip()
            if JP.search(p) and (only or (p not in auto['paren'] and p not in manual['paren'])):
                parens.setdefault(p, no)
    return list(mains), list(parens)


def work_aliases() -> list[tuple[str, str]]:
    if not ALIASES.exists():
        return []
    a = json.loads(ALIASES.read_text(encoding='utf-8'))
    return sorted(((k, v[0]) for k, v in a.get('works', {}).items()), key=lambda x: -len(x[0]))


def split_paren(p: str):
    """"ドラマ'作品' OST" → ('드라마', '作品', '', 'OST'). 작품명이 없으면 None."""
    s = p.strip()
    pre = ''
    for jp, ko in PREFIX:
        if s.startswith(jp):
            pre, s = ko, s[len(jp):].strip()
            break
    tail = ''
    m = TAIL.search(s)
    if m:
        t = re.sub(r'\s+', '', m.group(1))
        tail = SUFFIX.get(t, SUFFIX.get(t.upper(), m.group(1).strip()))
        s = s[:m.start()].strip()
    extra = ''
    q = re.fullmatch(r"['‘’\"「『]+(.+?)['‘’\"」』]+\s*(.*)", s)
    if q:
        s, extra = q.group(1).strip(), q.group(2).strip()
    if not s:
        return None
    return pre, s, extra, tail


class Translator:
    def __init__(self):
        import torch  # 무거운 라이브러리는 필요할 때만
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        torch.set_num_threads(max(1, os.cpu_count() or 2))
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(MODEL, src_lang='jpn_Jpan')
        self.model = AutoModelForSeq2SeqLM.from_pretrained(MODEL)
        self.model.eval()
        self.bos = self.tok.convert_tokens_to_ids('kor_Hang')

    def __call__(self, texts: list[str], batch: int = 24) -> list[str]:
        out = []
        for i in range(0, len(texts), batch):
            part = texts[i:i + batch]
            enc = self.tok(part, return_tensors='pt', padding=True, truncation=True, max_length=96)
            with self.torch.no_grad():
                gen = self.model.generate(**enc, forced_bos_token_id=self.bos, max_new_tokens=64, num_beams=4)
            out += [t.strip() for t in self.tok.batch_decode(gen, skip_special_tokens=True)]
        return out


TERMS = [(re.compile(r'第\s*(\d+)\s*期'), r'\1기'), (re.compile(r'第\s*(\d+)\s*クール'), r'\1쿨'),
         (re.compile(r'第\s*(\d+)\s*シーズン'), r'시즌\1'), (re.compile(r'劇場版'), '극장판'), (re.compile(r'劇場総集編'), '극장 총집편')]


def pieces(name: str, aliases) -> list[tuple[str, str]]:
    """작품명을 [('ko', 한국어), ('jp', 번역할 일본어), ('x', 그대로)] 조각으로 나눈다."""
    parts = [('?', name)]
    for k, ko in aliases:
        nxt = []
        for kind, txt in parts:
            if kind != '?' or k not in txt:
                nxt.append((kind, txt))
                continue
            a, _, b = txt.partition(k)
            nxt += [('?', a), ('ko', ko), ('?', b)]
        parts = nxt
    out = []
    for kind, txt in parts:
        if kind != '?':
            out.append((kind, txt))
            continue
        for rx, rep in TERMS:
            txt = rx.sub(lambda m, rep=rep: ' ' + m.expand(rep) + ' ', txt)
        txt = txt.strip(' -・:：')
        if not txt:
            continue
        out.append(('jp' if JP.search(txt) else 'x', txt))
    return out


def good(ko: str, src: str) -> str:
    ko = (ko or '').strip()
    ko = re.sub(r'^["“”\'「]+|["“”\'」]+[.。]*$', '', ko).strip()
    ko = re.sub(r'[.。]+$', '', ko).strip() if not src.rstrip().endswith(('.', '。')) else ko
    if not ko or len(ko) > 3 * len(src) + 20 or not HANGUL.search(ko):
        return ''
    return ko


def translate_all(tr, mains: list[str], parens: list[str], log=print):
    aliases = work_aliases()
    res_m, res_p = {}, {}
    plans, names = {}, []
    for p in parens:
        sp = split_paren(p)
        if sp is None:
            plans[p] = ('raw',)
            names.append(p)
            continue
        pre, name, extra, tail = sp
        pcs = pieces(name, aliases) + ([('sep', '')] + pieces(extra, aliases) if extra else [])
        plans[p] = ('parts', pre, pcs, tail)
        names += [t for k, t in pcs if k == 'jp']
    names = list(dict.fromkeys(names))
    t0 = time.time()
    done = dict(zip(names, tr(names))) if names else {}
    log(f'  작품명 {len(names)}개 번역 ({time.time() - t0:.0f}초)')
    for p, plan in plans.items():
        if plan[0] == 'raw':
            ko = good(done.get(p, ''), p)
        else:
            _, pre, pcs, tail = plan
            name_ko, extra_ko, cur, ok = [], [], None, True
            cur = name_ko
            for kind, txt in pcs:
                if kind == 'sep':
                    cur = extra_ko
                    continue
                if kind == 'jp':
                    txt = good(done.get(txt, ''), txt)
                    if not txt:
                        ok = False
                        break
                cur.append(txt)
            if not ok or not name_ko:
                continue
            nm = re.sub(r'\s+', ' ', ' '.join(name_ko)).strip()
            ex = re.sub(r'\s+', ' ', ' '.join(extra_ko)).strip()
            quoted = f"'{nm}'" if (pre or tail) else nm
            ko = ' '.join(x for x in (pre, quoted, ex, tail) if x)
        if ko:
            res_p[p] = ko
    t0 = time.time()
    for i in range(0, len(mains), 240):
        part = mains[i:i + 240]
        for src, ko in zip(part, tr(part)):
            ko = good(ko, src)
            if ko:
                res_m[src] = ko
        log(f'  제목 {min(i + 240, len(mains))}/{len(mains)} ({time.time() - t0:.0f}초)')
    return res_m, res_p


class Gemini:
    """Google Gemini 무료 API로 번역 (GEMINI_API_KEY 가 있을 때). 제목 번역 품질이 훨씬 좋다."""
    URL = 'https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent'

    def __init__(self, key: str):
        import requests
        self.rq = requests
        self.key = key
        self.models = list(GEMINI_MODELS)
        self.fails = 0

    def ask(self, guide: str, payload: dict) -> dict:
        body = {'systemInstruction': {'parts': [{'text': guide}]},
                'contents': [{'role': 'user', 'parts': [{'text': json.dumps(payload, ensure_ascii=False)}]}],
                'generationConfig': {'temperature': 0.2, 'responseMimeType': 'application/json'}}
        while self.models:
            model = self.models[0]
            for attempt in range(4):
                r = self.rq.post(self.URL.format(model), headers={'x-goog-api-key': self.key, 'Content-Type': 'application/json'},
                                 json=body, timeout=120)
                if r.status_code == 429:
                    if attempt == 3:
                        raise RuntimeError('Gemini 하루 한도 도달 — 다음 실행 때 이어서 함')
                    time.sleep(30 * (attempt + 1))
                    continue
                if r.status_code >= 500:
                    time.sleep(10 * (attempt + 1))
                    continue
                break
            if r.status_code == 404:
                print(f'   모델 {model} 없음 → 다음 모델로')
                self.models.pop(0)
                continue
            if r.status_code in (400, 401, 403):
                raise RuntimeError(f'Gemini 키/권한 문제 ({r.status_code}): {r.text[:200]}')
            if r.status_code != 200:
                print(f'   Gemini {r.status_code}: {r.text[:200]}')
                return {}
            try:
                parts = r.json()['candidates'][0]['content']['parts']
                text = ''.join(p.get('text', '') for p in parts)
                a, b = text.find('{'), text.rfind('}')
                return json.loads(text[a:b + 1])
            except Exception as e:
                print(f'   응답 해석 실패: {e}')
                return {}
        raise RuntimeError('쓸 수 있는 Gemini 모델이 없음 (GEMINI_MODEL 로 지정 가능)')

    def run(self, mains: list[str], singers: dict, parens: list[str], log=print):
        rm, rp = {}, {}
        B = 80
        try:
            for i in range(0, len(parens), B):
                part = parens[i:i + B]
                res = self.ask(GUIDE_PAREN, {str(k): v for k, v in enumerate(part)})
                for k, v in res.items():
                    if str(k).isdigit() and int(k) < len(part) and (ko := good(v, part[int(k)])):
                        rp[part[int(k)]] = ko
                log(f'  괄호 {min(i + B, len(parens))}/{len(parens)}')
                time.sleep(6)
            for i in range(0, len(mains), B):
                part = mains[i:i + B]
                res = self.ask(GUIDE_MAIN, {str(k): {'t': t, 'a': singers.get(t, '')} for k, t in enumerate(part)})
                for k, v in res.items():
                    if str(k).isdigit() and int(k) < len(part) and (ko := good(v, part[int(k)])):
                        rm[part[int(k)]] = ko
                log(f'  제목 {min(i + B, len(mains))}/{len(mains)}')
                time.sleep(6)
        except RuntimeError as e:
            log(str(e))
        return rm, rp


def singers_of(mains: list[str]) -> dict:
    raw = json.loads(RAW.read_text(encoding='utf-8'))
    out = {}
    want = set(mains)
    for r in raw['catalog'] + raw['extra']:
        main = re.sub(r'\s+', ' ', PAREN.sub(' ', r[1])).strip()
        if main in want and main not in out:
            out[main] = r[2]
    return out


def main() -> None:
    args = sys.argv[1:]
    auto, manual = load(AUTO), load(MANUAL)
    if args[:1] == ['--count']:
        m, p = collect(auto, manual)
        print(len(m) + len(p) if GEMINI_KEY else len(p))
        return
    if args[:1] == ['--sample']:
        only = {int(x) for x in args[1].split(',')}
        m, p = collect(auto, manual, only)
        rm, rp = translate_all(Translator(), m, p)
        for k in m:
            print('제목 |', k, '→', rm.get(k, '(실패)'))
        for k in p:
            print('괄호 |', k, '→', rp.get(k, '(실패)'))
        return
    m, p = collect(auto, manual)
    print(f'번역 대기: 제목 {len(m)}개, 괄호 설명 {len(p)}개')
    if not m and not p:
        return
    if GEMINI_KEY:
        print('Gemini로 번역')
        rm, rp = Gemini(GEMINI_KEY).run(m, singers_of(m), p)
    else:
        # 키가 없으면 오픈소스 모델로 괄호 설명만 (본제목은 품질이 낮아서 건너뜀)
        print('Gemini 키 없음 → 오픈소스 모델로 괄호 설명만 번역')
        rm, rp = translate_all(Translator(), [], p)
    auto['main'].update(rm)
    auto['paren'].update(rp)
    save(auto)
    print(f'번역 저장: 제목 {len(rm)}개, 괄호 {len(rp)}개')


if __name__ == '__main__':
    main()
