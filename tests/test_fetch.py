"""TJ 응답 파서를 저장해 둔 실제 응답으로 확인한다 (네트워크 없이)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import tj_fetch

HERE = Path(__file__).parent

class Resp:
    def __init__(self, text): self.text = text
    def raise_for_status(self): pass
    def json(self): return json.loads(self.text)

tj_fetch.S.get = lambda *a, **k: Resp((HERE / 'fixture_search.html').read_text())
tj_fetch.S.post = lambda *a, **k: Resp((HERE / 'fixture_newsong.json').read_text())

rows = tj_fetch.search_rows('JPN', '2894')
assert rows and all(isinstance(r[0], int) for r in rows), rows[:2]
assert all('2894' in str(r[0]) for r in rows), [r[0] for r in rows]
assert not any('전용곡' in r[1] for r in rows), [r[1] for r in rows if '전용곡' in r[1]]
for r in rows[:6]: print(r)
new = tj_fetch.new_songs_since('202612')
assert new and new[0][5].startswith('2026-12'), new[0]
print(len(rows), 'search rows OK;', len(new), 'new songs OK:', new[0])
