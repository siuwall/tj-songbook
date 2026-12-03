{
'use strict';

/* ================= 기본 도구 ================= */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const NAT_NAME = { K: '가요', E: 'POP', J: 'J-POP', X: '기타 외국곡' };
const F = { no: 0, t: 1, s: 2, w: 3, c: 4, d: 5, n: 6, f: 7, tr: 8, tx: 9, sx: 10, sa: 11, ko: 12 };
const FLAG_MV = 1, FLAG_60 = 2, FLAG_ANI = 4;
const PAGE = 120;

let toastTimer;
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('on'), 2200);
}

/* ================= 저장 (이 브라우저에만) ================= */
const STORE_KEY = 'tjbook.v1';
let store = { lists: [], memos: {}, recent: [], ui: {} };
let storageOk = true;
function ensureFav() {
  if (!store.lists.find(l => l.id === 'fav')) store.lists.unshift({ id: 'fav', name: '즐겨찾기', items: [] });
}
function loadStore() {
  try {
    const s = JSON.parse(localStorage.getItem(STORE_KEY) || 'null');
    if (s && Array.isArray(s.lists)) store = Object.assign({ memos: {}, recent: [], ui: {} }, s);
  } catch (e) { storageOk = false; }
  ensureFav();
}
function saveStore() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); }
  catch (e) { if (storageOk) toast('이 브라우저는 저장이 안 돼서 이번에만 기억해. 백업을 꼭 해 둬'); storageOk = false; }
}
const listById = id => store.lists.find(l => l.id === id);
const inList = (id, no) => !!listById(id)?.items.some(it => it.no === no);
function toggleInList(id, no, on) {
  const l = listById(id); if (!l) return;
  const has = l.items.some(it => it.no === no);
  const want = on === undefined ? !has : on;
  if (want && !has) l.items.push({ no, at: Date.now() });
  if (!want && has) l.items = l.items.filter(it => it.no !== no);
  saveStore();
  return want;
}

/* ================= 한글/일본어 정규화 ================= */
const CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
function norm(s) {
  if (!s) return '';
  s = s.normalize('NFKC').toLowerCase().replace(/[×✕]/g, 'x');
  let out = '';
  for (const ch of s) {
    const o = ch.codePointAt(0);
    if (o >= 0x30a1 && o <= 0x30f6) out += String.fromCodePoint(o - 0x60); // 가타카나 → 히라가나
    else if (o >= 0x1100 && o <= 0x1112) out += CHO[o - 0x1100]; // NFKC가 바꾼 자음(ᄉ)을 다시 ㅅ으로
    else out += ch;
  }
  return out.replace(/[^\p{L}\p{N}]/gu, '');
}
function cho(s) {
  let out = '';
  for (const ch of s) {
    const o = ch.charCodeAt(0);
    out += (o >= 0xac00 && o <= 0xd7a3) ? CHO[Math.floor((o - 0xac00) / 588)] : ch;
  }
  return out;
}
// 일본어 독음용 느슨한 비교: 카/가, 타/다, 츠/즈, 받침 ㅅ(っ), 긴 소리(오우→오) 차이를 무시
const LOOSE_INI = [0, 0, 2, 3, 3, 5, 6, 7, 7, 9, 12, 11, 12, 12, 12, 0, 3, 7, 18];
function loose(s) {
  let out = '', prevV = -1;
  for (const ch of s) {
    const o = ch.charCodeAt(0);
    if (o < 0xac00 || o > 0xd7a3) { out += ch; prevV = -1; continue; }
    const k = o - 0xac00;
    let ini = Math.floor(k / 588), vow = Math.floor((k % 588) / 28), fin = k % 28;
    ini = LOOSE_INI[ini];
    if (ini === 11 && ((vow === 13 && (prevV === 8 || prevV === 13 || prevV === 12 || prevV === 17)) || (vow === 20 && prevV === 5))) continue; // 오우/우우/에이
    if (fin === 19) fin = 0; // っ
    if (fin === 21) fin = 4; // ㅇ 받침 → ㄴ
    out += String.fromCharCode(0xac00 + (ini * 21 + vow) * 28 + fin);
    prevV = vow;
  }
  return out;
}
const hasHangul = s => /[가-힣]/.test(s);

/* ================= 데이터 ================= */
let S = [];           // 곡 배열
let byNo = new Map(); // 번호 → 곡
let IDX = null;       // 검색 색인
let META = { updated: '', count: 0 };
let todayStr = '';

function splitTitle(t) {
  const m = t.match(/^(.*?)\s*([(（].*)$/);
  return m && m[1] ? [m[1], m[2]] : [t, ''];
}
function buildIndex() {
  const n = S.length;
  IDX = { t: new Array(n), tx: new Array(n), s: new Array(n), sx: new Array(n), w: new Array(n), ct: new Array(n), cs: new Array(n), lj: new Array(n), noS: new Array(n) };
  for (let i = 0; i < n; i++) {
    const r = S[i];
    const t = norm(r[F.t]), s = norm(r[F.s]);
    IDX.t[i] = t; IDX.s[i] = s;
    IDX.tx[i] = r[F.tx] ? norm(r[F.tx]) : '';
    IDX.sx[i] = r[F.sx] ? norm(r[F.sx]) : '';
    IDX.w[i] = norm((r[F.w] || '') + ' ' + (r[F.c] || ''));
    IDX.ct[i] = hasHangul(t) ? cho(t) : '';
    IDX.cs[i] = hasHangul(s) ? cho(s) : '';
    IDX.lj[i] = r[F.n] === 'J' ? loose(norm(r[F.tr] || '') + '|' + IDX.tx[i] + '|' + IDX.sx[i]) : '';
    IDX.noS[i] = String(r[F.no]);
  }
}

async function fetchWithProgress(url, onProgress) {
  const res = await fetch(url);
  if (!res.ok) throw new Error('HTTP ' + res.status);
  const total = +res.headers.get('content-length') || 0;
  if (!res.body || !window.TextDecoder) return res.json();
  const reader = res.body.getReader();
  const chunks = []; let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value); got += value.length;
    onProgress(got, total);
  }
  const all = new Uint8Array(got); let p = 0;
  for (const c of chunks) { all.set(c, p); p += c.length; }
  return JSON.parse(new TextDecoder().decode(all));
}

async function loadData(force) {
  let ver = '';
  try {
    const m = await fetch('data/meta.json', { cache: 'no-store' }).then(r => r.json());
    ver = m.version || '';
    try { localStorage.setItem('tjbook.ver', ver); } catch (e) {}
  } catch (e) {
    try { ver = localStorage.getItem('tjbook.ver') || ''; } catch (e2) {}
  }
  const url = 'data/songs.json' + (ver ? '?v=' + ver : '') + (force ? (ver ? '&' : '?') + 'r=' + Date.now() : '');
  const prog = (got, total) => {
    const mb = (got / 1e6).toFixed(1);
    $('#loadtxt').textContent = `곡 목록 내려받는 중… ${mb}MB` + (total ? ` / ${(total / 1e6).toFixed(1)}MB` : '');
    $('#loadbar').style.width = (total ? Math.min(100, got / total * 100) : Math.min(95, got / 7e6 * 100)) + '%';
  };
  let data;
  try { data = await fetchWithProgress(url, prog); }
  catch (e) { data = await fetchWithProgress('data/songs.json', prog); } // 주소 뒤 ?v= 를 못 받는 곳 대비
  S = data.songs;
  META = { updated: data.updated, count: data.count };
  byNo = new Map(S.map(r => [r[F.no], r]));
  $('#loadtxt').textContent = '검색 준비 중…';
  await new Promise(r => setTimeout(r, 20));
  buildIndex();
}

/* ================= 곡 한 줄 그리기 ================= */
function rowHTML(r, opts = {}) {
  const no = r[F.no];
  const [main, rest] = splitTitle(r[F.t]);
  const flags = r[F.f] || 0;
  const memo = store.memos[no];
  const tags = [];
  if (opts.showNat) tags.push(`<i class="tag">${NAT_NAME[r[F.n]]}</i>`);
  if (flags & FLAG_ANI) tags.push('<i class="tag a">애니</i>');
  if (flags & FLAG_60) tags.push('<i class="tag" title="60시리즈 이상 반주기 전용곡">60</i>');
  if (flags & FLAG_MV) tags.push('<i class="tag">MV</i>');
  if (memo && memo.key) tags.push(`<i class="tag key">키 ${memo.key > 0 ? '+' : ''}${memo.key}</i>`);
  if (memo && memo.note) tags.push(`<i class="tag key">${esc(memo.note.slice(0, 14))}</i>`);
  if (opts.future) tags.push('<i class="tag new">예정</i>');
  const singer = esc(r[F.s]) + (r[F.sa] ? ` · ${esc(r[F.sa])}` : '');
  const fav = inList('fav', no);
  const right = opts.removeFrom
    ? `<button class="rm" data-rm="${no}" aria-label="목록에서 빼기">−</button>`
    : `<button class="star" data-star="${no}" aria-pressed="${fav}" aria-label="즐겨찾기">${fav ? '★' : '☆'}</button>`;
  return `<li class="row" data-n="${r[F.n]}"><button class="rowmain" data-open="${no}">
<span class="no">${no}</span><span class="body"><span class="t">${esc(main)}${rest ? `<small>${esc(rest)}</small>` : ''}</span>
${r[F.ko] ? `<span class="ko">${esc(r[F.ko])}</span>` : ''}<span class="sub">${singer}</span>${r[F.tr] ? `<span class="rd">${esc(r[F.tr])}</span>` : ''}${tags.length ? `<span class="tags">${tags.join('')}</span>` : ''}</span></button>${right}</li>`;
}

/* ================= 검색 ================= */
const state = { view: 'search', nat: 'all', days: 7, list: 'fav', big: false };
let lastResults = [], shown = 0;

function natOk(r, nat) {
  if (nat === 'all') return true;
  if (nat === 'A') return !!((r[F.f] || 0) & FLAG_ANI);
  return r[F.n] === nat;
}
function jamoRange(j) {
  const i = CHO.indexOf(j);
  if (i < 0) return null;
  const a = 0xac00 + i * 588;
  return `[${j}${String.fromCharCode(a)}-${String.fromCharCode(a + 587)}]`;
}
function makeMatcher(raw) {
  const q = norm(raw);
  if (!q) return null;
  if (/^[ㄱ-ㅎ]+$/.test(q)) return { kind: 'cho', q };
  const m = q.match(/^(.*[가-힣])([ㄱ-ㅎ])$/);
  if (m) {
    const rng = jamoRange(m[2]);
    if (rng) return { kind: 're', q: m[1], re: new RegExp(m[1].replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + rng) };
  }
  return { kind: 'str', q, lq: hasHangul(q) ? loose(q) : '' };
}
function hit(str, M) {
  if (!str) return -1;
  if (M.kind === 'str') return str.indexOf(M.q);
  if (M.kind === 're') { const m = M.re.exec(str); return m ? m.index : -1; }
  return -1;
}
function tokenHit(i, m, field) {
  const T = field === 'all' || field === 't', Sg = field === 'all' || field === 's';
  if (m.kind === 'cho') return (T && IDX.ct[i].includes(m.q)) || (Sg && IDX.cs[i].includes(m.q));
  if (T && (hit(IDX.t[i], m) >= 0 || hit(IDX.tx[i], m) >= 0)) return true;
  if (Sg && (hit(IDX.s[i], m) >= 0 || hit(IDX.sx[i], m) >= 0)) return true;
  if (field === 'w' && hit(IDX.w[i], m) >= 0) return true;
  if (m.lq && IDX.lj[i] && IDX.lj[i].includes(m.lq)) return true;
  return false;
}
function search(raw, field, nat) {
  const M = makeMatcher(raw);
  if (!M) return [];
  const digits = /^\d+$/.test(raw.trim()) ? raw.trim() : '';
  const TM = raw.trim().split(/\s+/).map(makeMatcher).filter(Boolean);
  const out = [];
  const n = S.length;
  for (let i = 0; i < n; i++) {
    const r = S[i];
    if (!natOk(r, nat)) continue;
    let score = 99;
    if (digits && (field === 'all' || field === 'no')) {
      if (IDX.noS[i] === digits) score = -10;
      else if (IDX.noS[i].startsWith(digits)) score = -5;
    }
    if (field === 'no') { if (score < 99) out.push([score, i]); continue; }
    if (M.kind === 'cho') {
      if ((field === 'all' || field === 't') && IDX.ct[i]) { const p = IDX.ct[i].indexOf(M.q); if (p === 0) score = Math.min(score, 1); else if (p > 0) score = Math.min(score, 2); }
      if ((field === 'all' || field === 's') && IDX.cs[i]) { const p = IDX.cs[i].indexOf(M.q); if (p >= 0) score = Math.min(score, p === 0 ? 3 : 4); }
    } else {
      if (field === 'all' || field === 't') {
        const p = hit(IDX.t[i], M);
        if (p === 0) score = Math.min(score, IDX.t[i].length === M.q.length ? 0 : 1);
        else if (p > 0) score = Math.min(score, 2);
        else if (hit(IDX.tx[i], M) >= 0) score = Math.min(score, 2.5);
      }
      if (field === 'all' || field === 's') {
        const p = hit(IDX.s[i], M);
        if (p >= 0) score = Math.min(score, IDX.s[i].length === M.q.length ? 1.5 : 3);
        else if (hit(IDX.sx[i], M) >= 0) score = Math.min(score, 3.5);
      }
      if (field === 'all' || field === 'w') {
        if (hit(IDX.w[i], M) >= 0) score = Math.min(score, field === 'w' ? 1 : 6);
      }
      if (score === 99 && M.lq && IDX.lj[i] && field !== 'w' && IDX.lj[i].indexOf(M.lq) >= 0) score = 5;
    }
    // 띄어 쓴 여러 단어: 각 단어가 제목·가수 어딘가에 다 들어 있으면 (예: "요네즈 lemon")
    if (score === 99 && TM.length > 1 && field !== 'no' && TM.every(m => tokenHit(i, m, field))) score = 4.5 + Math.min(r[F.t].length, 200) / 1000; // 짧은 제목(원곡)이 먼저
    if (score < 99) out.push([score, i]);
  }
  out.sort((a, b) => a[0] - b[0] || ((S[b[1]][F.d] || '') > (S[a[1]][F.d] || '') ? 1 : (S[b[1]][F.d] || '') < (S[a[1]][F.d] || '') ? -1 : 0) || S[b[1]][F.no] - S[a[1]][F.no]);
  return out.map(x => S[x[1]]);
}

function renderSearch() {
  const raw = $('#q').value;
  $('#field').classList.toggle('has', !!raw);
  const tips = $('#tips'), st = $('#searchStatus'), list = $('#searchList'), more = $('#searchMore');
  if (!raw.trim()) {
    tips.hidden = false; st.hidden = true; list.innerHTML = ''; more.hidden = true;
    renderRecent();
    return;
  }
  tips.hidden = true;
  const t0 = performance.now();
  lastResults = search(raw, $('#fieldSel').value, state.nat);
  const ms = Math.round(performance.now() - t0);
  st.hidden = false;
  st.innerHTML = `<span>${lastResults.length.toLocaleString()}곡</span><span>${ms}ms</span>`;
  shown = 0; list.innerHTML = '';
  if (!lastResults.length) {
    list.innerHTML = `<li class="empty"><b>못 찾았어</b>띄어쓰기 없이, 초성으로, 또는 일본곡은 한글 발음·로마자로 다시 쳐 봐.${state.nat !== 'all' ? '<br>위쪽 분류를 전체로 바꿔 보는 것도 방법.' : ''}</li>`;
    more.hidden = true; return;
  }
  showMoreSearch();
}
function showMoreSearch() {
  const next = lastResults.slice(shown, shown + PAGE);
  $('#searchList').insertAdjacentHTML('beforeend', next.map(r => rowHTML(r)).join(''));
  shown += next.length;
  const left = lastResults.length - shown;
  const more = $('#searchMore');
  more.hidden = left <= 0;
  more.textContent = `${Math.min(left, PAGE)}곡 더 보기 (남은 ${left.toLocaleString()}곡)`;
}
function rememberQuery(q) {
  q = q.trim(); if (!q || q.length < 2) return;
  store.recent = [q, ...store.recent.filter(x => x !== q)].slice(0, 10);
  saveStore();
}
function renderRecent() {
  const wrap = $('#recentWrap');
  wrap.hidden = !store.recent.length;
  $('#recent').innerHTML = store.recent.map(q => `<button class="chip" data-q="${esc(q)}">${esc(q)}</button>`).join('');
}

/* ================= 신곡 ================= */
let newRows = [], newShown = 0;
function dateLabel(d) {
  const [y, m, dd] = d.split('-').map(Number);
  const dt = new Date(y, m - 1, dd);
  return `${m}월 ${dd}일 (${'일월화수목금토'[dt.getDay()]})`;
}
function renderNew() {
  const days = state.days;
  const now = new Date();
  const from = new Date(now.getFullYear(), now.getMonth(), now.getDate() - (days - 1));
  const fromStr = `${from.getFullYear()}-${String(from.getMonth() + 1).padStart(2, '0')}-${String(from.getDate()).padStart(2, '0')}`;
  newRows = S.filter(r => r[F.d] && r[F.d] >= fromStr && natOk(r, state.nat))
    .sort((a, b) => (b[F.d] > a[F.d] ? 1 : b[F.d] < a[F.d] ? -1 : b[F.no] - a[F.no]));
  const counts = { K: 0, E: 0, J: 0, A: 0 };
  for (const r of S) if (r[F.d] && r[F.d] >= fromStr) { counts[r[F.n]] = (counts[r[F.n]] || 0) + 1; if ((r[F.f] || 0) & FLAG_ANI) counts.A++; }
  $('#newStatus').innerHTML = `<span>최근 ${days === 7 ? '1주' : '1달'} 새로 들어온 곡 <b>${newRows.length}</b></span><span>가요 ${counts.K} · POP ${counts.E} · J-POP ${counts.J}</span>`;
  $('#newList').innerHTML = '';
  newShown = 0;
  if (!newRows.length) {
    $('#newList').innerHTML = `<div class="empty"><b>이 기간엔 신곡이 없어</b>기간을 1달로 늘리거나 분류를 전체로 바꿔 봐.<br>목록 기준: ${esc(META.updated)}</div>`;
    $('#newMore').hidden = true; return;
  }
  showMoreNew();
}
function showMoreNew() {
  const part = newRows.slice(newShown, newShown + PAGE * 2);
  let html = '', cur = newShown ? newRows[newShown - 1][F.d] : '';
  let ul = false;
  for (const r of part) {
    if (r[F.d] !== cur) {
      if (ul) html += '</ul>';
      cur = r[F.d];
      const cnt = newRows.filter(x => x[F.d] === cur).length;
      html += `<div class="datehead"><span>${dateLabel(cur)}</span><span>${cnt}곡</span></div><ul class="list">`;
      ul = true;
    } else if (!ul) { html += '<ul class="list">'; ul = true; }
    html += rowHTML(r, { showNat: state.nat === 'all', future: r[F.d] > todayStr });
  }
  if (ul) html += '</ul>';
  $('#newList').insertAdjacentHTML('beforeend', html);
  newShown += part.length;
  const left = newRows.length - newShown;
  $('#newMore').hidden = left <= 0;
  $('#newMore').textContent = `더 보기 (남은 ${left}곡)`;
}

/* ================= 내 목록 ================= */
function renderListChips() {
  const html = store.lists.map(l => `<button type="button" class="chip" data-list="${esc(l.id)}" aria-pressed="${l.id === state.list}">${l.id === 'fav' ? '★ ' : ''}${esc(l.name)}<span class="n">${l.items.length}</span></button>`).join('')
    + '<button type="button" class="chip" data-newlist="1">＋ 새 목록</button>';
  $('#listChips').innerHTML = html;
}
function sortedItems(l) {
  const items = l.items.map(it => ({ it, r: byNo.get(it.no) })).filter(x => x.r);
  const how = $('#listSort').value;
  const coll = new Intl.Collator('ko');
  if (how === 'added') items.sort((a, b) => b.it.at - a.it.at);
  if (how === 'no') items.sort((a, b) => a.r[F.no] - b.r[F.no]);
  if (how === 'title') items.sort((a, b) => coll.compare(a.r[F.t], b.r[F.t]));
  if (how === 'singer') items.sort((a, b) => coll.compare(a.r[F.s], b.r[F.s]) || coll.compare(a.r[F.t], b.r[F.t]));
  return items.map(x => x.r);
}
function renderLists() {
  if (!listById(state.list)) state.list = 'fav';
  renderListChips();
  const l = listById(state.list);
  const rows = sortedItems(l);
  $('#bigToggle').setAttribute('aria-pressed', state.big);
  const body = $('#listBody');
  if (!rows.length) {
    body.innerHTML = `<div class="empty"><b>${esc(l.name)}이(가) 비어 있어</b>검색에서 ☆를 누르거나 곡을 눌러 “목록에 담기”를 해 봐.</div>`;
    return;
  }
  if (state.big) {
    body.innerHTML = `<div class="bigs">${rows.map(r => {
      const m = store.memos[r[F.no]];
      return `<button class="big" data-open="${r[F.no]}"><span class="led">${r[F.no]}</span><span class="bt">${esc(splitTitle(r[F.t])[0])}</span><span class="bk">${esc(r[F.sa] || r[F.s])}${m && m.key ? ` · 키 ${m.key > 0 ? '+' : ''}${m.key}` : ''}</span></button>`;
    }).join('')}</div>`;
  } else {
    body.innerHTML = `<ul class="list">${rows.map(r => rowHTML(r, { removeFrom: l.id !== 'fav' ? l.id : '' })).join('')}</ul>`;
  }
}

/* ================= 작은 확인창 ================= */
function ask(html, onOk) {
  const d = $('#ask');
  $('#askBody').innerHTML = `<div class="grab"></div>${html}<div class="acts"><button class="btn" data-ask="no">취소</button><button class="btn primary" data-ask="ok">확인</button></div>`;
  const input = $('input', d);
  d.onclick = e => {
    const b = e.target.closest('[data-ask]');
    if (e.target === d) { d.close(); return; }
    if (!b) return;
    if (b.dataset.ask === 'ok') { if (onOk(input ? input.value : true) === false) return; }
    d.close();
  };
  d.showModal();
  if (input) setTimeout(() => input.focus(), 50);
}
function newListFlow(after) {
  ask(`<h3>새 목록 이름</h3><input class="memo" maxlength="30" placeholder="예: 혼코노, 친구들이랑, 회식용">`, name => {
    name = (name || '').trim();
    if (!name) { toast('이름을 적어 줘'); return false; }
    const id = 'l' + Date.now().toString(36);
    store.lists.push({ id, name, items: [] });
    saveStore();
    after && after(id);
  });
}

/* ================= 곡 상세 ================= */
let sheetNo = 0;
function openSheet(no) {
  const r = byNo.get(no); if (!r) return;
  sheetNo = no;
  const [main, rest] = splitTitle(r[F.t]);
  const flags = r[F.f] || 0;
  const memo = store.memos[no] || {};
  const fav = inList('fav', no);
  const q = `${main} ${r[F.s]}`;
  const facts = [];
  facts.push(['분류', NAT_NAME[r[F.n]] + (flags & FLAG_ANI ? ' · 애니' : '')]);
  if (r[F.w]) facts.push(['작사', r[F.w]]);
  if (r[F.c]) facts.push(['작곡', r[F.c]]);
  facts.push(['수록일', r[F.d] ? r[F.d].replace(/-/g, '.') + (r[F.d] > todayStr ? ' (예정)' : '') : '오래된 곡 (날짜 정보 없음)']);
  if (flags & FLAG_60) facts.push(['반주기', '60시리즈 이상 전용곡']);
  if (flags & FLAG_MV) facts.push(['영상', '뮤직비디오 반주']);
  const others = store.lists.filter(l => l.id !== 'fav');
  $('#sheetBody').innerHTML = `<div class="grab"></div>
<div class="ledpanel"><span class="led">${no}</span><span class="lbl"><b>TJ 번호</b>리모컨에 이대로</span></div>
<div class="st">${esc(main)}${rest ? `<small>${esc(rest)}</small>` : ''}</div>
${r[F.ko] ? `<div class="sko">${esc(r[F.ko])}</div>` : ''}
${r[F.tr] ? `<div class="srd">${esc(r[F.tr])}</div>` : ''}
<div class="ssg">${esc(r[F.s])}${r[F.sa] ? ` <span>· ${esc(r[F.sa])}</span>` : ''}</div>
<dl class="facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
<div class="acts">
  <button class="btn ${fav ? 'primary' : ''}" data-sfav>${fav ? '★ 즐겨찾기됨' : '☆ 즐겨찾기'}</button>
  <button class="btn" data-spick>＋ 목록에 담기</button>
</div>
<div id="pickBox" hidden>
  <div class="pick">${others.length ? others.map(l => `<label><input type="checkbox" data-pl="${esc(l.id)}" ${inList(l.id, no) ? 'checked' : ''}>${esc(l.name)}</label>`).join('') : '<p style="color:var(--mute);margin:4px 0">아직 만든 목록이 없어.</p>'}</div>
  <button class="btn ghost" data-snew>＋ 새 목록 만들고 담기</button>
</div>
<div class="keybox"><span class="lab">내 키</span>
  <span class="stepper"><button data-key="-1" aria-label="키 내리기">−</button><output id="keyOut">${memo.key ? (memo.key > 0 ? '+' : '') + memo.key : '0'}</output><button data-key="1" aria-label="키 올리기">＋</button></span>
  <button class="btn ghost" data-key="0">원키</button>
</div>
<input class="memo" id="noteIn" maxlength="60" placeholder="한 줄 메모 (예: 2절 랩 주의, 남키)" value="${esc(memo.note || '')}">
<div class="listen">
  <a href="https://www.youtube.com/results?search_query=${encodeURIComponent(q)}" target="_blank" rel="noopener">▶ 유튜브</a>
  <a class="ytm" href="https://music.youtube.com/search?q=${encodeURIComponent(q)}" target="_blank" rel="noopener">♪ 유튜브 뮤직</a>
  <a class="mr" href="https://www.youtube.com/results?search_query=${encodeURIComponent(q + ' TJ 노래방')}" target="_blank" rel="noopener">TJ 노래방 반주 영상 찾기</a>
</div>`;
  $('#sheet').showModal();
}
function setMemo(no, patch) {
  const m = Object.assign({}, store.memos[no] || {}, patch);
  if (!m.key) delete m.key;
  if (!m.note) delete m.note;
  if (Object.keys(m).length) store.memos[no] = m; else delete store.memos[no];
  saveStore();
}
function refreshCurrent() {
  if (state.view === 'search') {
    // 별표만 다시 그림 (스크롤 유지)
    for (const b of $$('#searchList [data-star]')) {
      const on = inList('fav', +b.dataset.star);
      b.setAttribute('aria-pressed', on); b.textContent = on ? '★' : '☆';
    }
  } else if (state.view === 'lists') renderLists();
  else if (state.view === 'new') {
    for (const b of $$('#newList [data-star]')) {
      const on = inList('fav', +b.dataset.star);
      b.setAttribute('aria-pressed', on); b.textContent = on ? '★' : '☆';
    }
  }
}

/* ================= 설정 / 백업 ================= */
function renderSettings() {
  const c = { K: 0, E: 0, J: 0, X: 0, A: 0 };
  for (const r of S) { c[r[F.n]]++; if ((r[F.f] || 0) & FLAG_ANI) c.A++; }
  $('#stats').innerHTML = [['전체', S.length], ['가요', c.K], ['POP', c.E], ['J-POP', c.J], ['애니', c.A], ['기타 외국곡', c.X]]
    .map(([k, v]) => `<div class="stat"><b>${v.toLocaleString()}</b><span>${k}</span></div>`).join('');
  $('#dataInfo').textContent = `목록 기준 ${META.updated}. 저장된 내 목록 ${store.lists.length}개, 키·메모 ${Object.keys(store.memos).length}곡.`;
}
function backupJSON() {
  return JSON.stringify({ app: 'tj-songbook', v: 1, saved: new Date().toISOString(), lists: store.lists, memos: store.memos }, null, 1);
}
function importBackup(text) {
  let d;
  try { d = JSON.parse(text); } catch (e) { toast('백업 내용이 올바르지 않아'); return; }
  if (!d || !Array.isArray(d.lists)) { toast('목록이 들어 있는 백업이 아니야'); return; }
  let added = 0;
  for (const l of d.lists) {
    if (!l || !Array.isArray(l.items)) continue;
    let mine = l.id === 'fav' ? listById('fav') : store.lists.find(x => x.name === l.name);
    if (!mine) { mine = { id: 'l' + Math.random().toString(36).slice(2, 9), name: String(l.name || '목록').slice(0, 30), items: [] }; store.lists.push(mine); }
    for (const it of l.items) {
      const no = +(it && it.no);
      if (no && !mine.items.some(x => x.no === no)) { mine.items.push({ no, at: +it.at || Date.now() }); added++; }
    }
  }
  if (d.memos && typeof d.memos === 'object') {
    for (const [k, v] of Object.entries(d.memos)) {
      if (!v || typeof v !== 'object') continue;
      const m = {};
      if (Number.isFinite(+v.key) && +v.key) m.key = Math.max(-12, Math.min(12, Math.round(+v.key)));
      if (v.note) m.note = String(v.note).slice(0, 60);
      if (Object.keys(m).length) store.memos[+k] = m;
    }
  }
  saveStore();
  toast(`불러왔어 (곡 ${added}개 추가)`);
  renderSettings();
}

/* ================= 다크 모드 ================= */
const viewerTheme = document.documentElement.dataset.themeSrc === 'app' ? null : document.documentElement.getAttribute('data-theme'); // 페이지를 띄운 곳(예: Claude 앱)이 정해 준 값
const mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
function effectiveDark() {
  const t = store.ui.theme || 'system';
  if (t === 'dark') return true;
  if (t === 'light') return false;
  if (viewerTheme === 'dark') return true;
  if (viewerTheme === 'light') return false;
  return !!(mq && mq.matches);
}
function applyTheme() {
  const t = store.ui.theme || 'system';
  const root = document.documentElement;
  if (t === 'dark' || t === 'light') root.setAttribute('data-theme', t);
  else if (viewerTheme) root.setAttribute('data-theme', viewerTheme);
  else root.removeAttribute('data-theme');
  const dark = effectiveDark();
  root.classList.toggle('is-dark', dark);
  const meta = document.getElementById('themeColor');
  if (meta) meta.setAttribute('content', dark ? '#121316' : '#ffffff');
  for (const b of $$('[data-theme-set]')) b.setAttribute('aria-pressed', b.dataset.themeSet === t);
  const btn = $('#themeBtn');
  if (btn) btn.setAttribute('aria-label', dark ? '밝은 화면으로' : '다크 모드로');
}
function setTheme(t) { store.ui.theme = t; saveStore(); applyTheme(); }

/* ================= 화면 전환 ================= */
function setView(v) {
  state.view = v;
  for (const b of $$('.nav button')) { if (b.dataset.view === v) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); }
  for (const sec of $$('main > section')) sec.hidden = sec.id !== 'view-' + v;
  for (const el of $$('[data-for]')) el.hidden = !el.dataset.for.split(' ').includes(v);
  if (v === 'search') renderSearch();
  if (v === 'new') renderNew();
  if (v === 'lists') renderLists();
  if (v === 'settings') renderSettings();
  try { store.ui.view = v; saveStore(); } catch (e) {}
  window.scrollTo({ top: 0 });
  const stick = $('.top').offsetHeight;
  document.documentElement.style.setProperty('--stick', stick + 'px');
}

/* ================= 이벤트 ================= */
function bind() {
  let deb;
  $('#q').addEventListener('input', () => { clearTimeout(deb); deb = setTimeout(renderSearch, 140); });
  $('#searchForm').addEventListener('submit', e => { e.preventDefault(); $('#q').blur(); rememberQuery($('#q').value); renderSearch(); });
  $('#q').addEventListener('change', () => rememberQuery($('#q').value));
  $('#fieldSel').addEventListener('change', renderSearch);
  $('#clear').addEventListener('click', () => { $('#q').value = ''; renderSearch(); $('#q').focus(); });
  $('#searchMore').addEventListener('click', showMoreSearch);
  $('#newMore').addEventListener('click', showMoreNew);

  $('#natChips').addEventListener('click', e => {
    const b = e.target.closest('[data-nat]'); if (!b) return;
    state.nat = b.dataset.nat;
    for (const c of $$('#natChips [data-nat]')) c.setAttribute('aria-pressed', c === b);
    if (state.view === 'search') renderSearch(); else renderNew();
  });
  $$('.seg [data-days]').forEach(b => b.addEventListener('click', () => {
    state.days = +b.dataset.days;
    $$('.seg [data-days]').forEach(x => x.setAttribute('aria-pressed', x === b));
    renderNew();
  }));
  $$('.nav button').forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));

  document.addEventListener('click', e => {
    const q = e.target.closest('[data-q]');
    if (q && !e.target.closest('dialog')) { $('#q').value = q.dataset.q; setView('search'); renderSearch(); return; }
    const star = e.target.closest('[data-star]');
    if (star) {
      const no = +star.dataset.star;
      const on = toggleInList('fav', no);
      star.setAttribute('aria-pressed', on); star.textContent = on ? '★' : '☆';
      toast(on ? '즐겨찾기에 담았어' : '즐겨찾기에서 뺐어');
      return;
    }
    const rm = e.target.closest('[data-rm]');
    if (rm) { toggleInList(state.list, +rm.dataset.rm, false); renderLists(); toast('목록에서 뺐어'); return; }
    const open = e.target.closest('[data-open]');
    if (open && !e.target.closest('dialog')) { openSheet(+open.dataset.open); return; }
    const lc = e.target.closest('[data-list]');
    if (lc) { state.list = lc.dataset.list; renderLists(); return; }
    if (e.target.closest('[data-newlist]')) { newListFlow(id => { state.list = id; renderLists(); }); }
  });

  $('#themeBtn').addEventListener('click', () => { setTheme(effectiveDark() ? 'light' : 'dark'); toast(effectiveDark() ? '다크 모드' : '밝은 화면'); });
  $$('[data-theme-set]').forEach(b => b.addEventListener('click', () => setTheme(b.dataset.themeSet)));
  if (mq) (mq.addEventListener ? mq.addEventListener('change', applyTheme) : mq.addListener(applyTheme));
  $('#listSort').addEventListener('change', renderLists);
  $('#bigToggle').addEventListener('click', () => { state.big = !state.big; renderLists(); });
  $('#listMenu').addEventListener('click', () => {
    const l = listById(state.list);
    if (l.id === 'fav') {
      ask(`<h3>즐겨찾기 관리</h3><p style="color:var(--mute)">즐겨찾기는 이름을 바꾸거나 지울 수 없어. 새 목록은 위쪽 “＋ 새 목록”으로 만들어.</p>`, () => {});
      return;
    }
    ask(`<h3>“${esc(l.name)}” 관리</h3><p style="color:var(--mute);margin:0 0 6px">이름을 바꾸거나, 칸을 비우고 확인하면 목록을 지울지 물어볼게.</p><input class="memo" maxlength="30" value="${esc(l.name)}">`, name => {
      name = (name || '').trim();
      if (name) { l.name = name; saveStore(); renderLists(); return; }
      setTimeout(() => ask(`<h3>“${esc(l.name)}” 목록을 지울까?</h3><p style="color:var(--mute)">담긴 ${l.items.length}곡이 목록에서 사라져. 키 메모는 남아.</p>`, () => {
        store.lists = store.lists.filter(x => x.id !== l.id); state.list = 'fav'; saveStore(); renderLists();
      }), 60);
    });
  });

  const sheet = $('#sheet');
  sheet.addEventListener('click', e => {
    if (e.target === sheet) { sheet.close(); return; }
    const no = sheetNo;
    if (e.target.closest('[data-sfav]')) {
      const on = toggleInList('fav', no);
      const b = e.target.closest('[data-sfav]');
      b.classList.toggle('primary', on); b.textContent = on ? '★ 즐겨찾기됨' : '☆ 즐겨찾기';
      refreshCurrent(); return;
    }
    if (e.target.closest('[data-spick]')) { $('#pickBox').hidden = !$('#pickBox').hidden; return; }
    if (e.target.closest('[data-snew]')) {
      newListFlow(id => { toggleInList(id, no, true); openSheet(no); $('#pickBox').hidden = false; toast('새 목록에 담았어'); });
      return;
    }
    const k = e.target.closest('[data-key]');
    if (k) {
      const cur = (store.memos[no] && store.memos[no].key) || 0;
      const d = +k.dataset.key;
      const nv = d === 0 ? 0 : Math.max(-12, Math.min(12, cur + d));
      setMemo(no, { key: nv });
      $('#keyOut').textContent = nv ? (nv > 0 ? '+' : '') + nv : '0';
      refreshCurrent(); return;
    }
  });
  sheet.addEventListener('change', e => {
    const pl = e.target.closest('[data-pl]');
    if (pl) { toggleInList(pl.dataset.pl, sheetNo, pl.checked); toast(pl.checked ? '담았어' : '뺐어'); refreshCurrent(); }
  });
  sheet.addEventListener('input', e => {
    if (e.target.id === 'noteIn') { setMemo(sheetNo, { note: e.target.value.trim() }); }
  });
  sheet.addEventListener('close', () => { if (state.view === 'lists') renderLists(); else refreshCurrent(); });

  $('#exportBtn').addEventListener('click', () => {
    const text = backupJSON();
    $('#backupText').value = text;
    try {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
      a.download = `TJ목록집_백업_${todayStr}.json`;
      document.body.appendChild(a); a.click(); a.remove();
      toast('백업 파일을 내려받았어 (안 되면 아래 내용을 복사해 둬)');
    } catch (e) { toast('아래 칸의 내용을 복사해서 보관해 줘'); }
  });
  $('#copyBtn').addEventListener('click', async () => {
    const text = backupJSON();
    $('#backupText').value = text;
    try { await navigator.clipboard.writeText(text); toast('복사했어. 메모장이나 카톡 나와의 채팅에 붙여 둬'); }
    catch (e) { $('#backupText').select(); toast('아래 칸을 길게 눌러 복사해 줘'); }
  });
  $('#importFile').addEventListener('change', async e => {
    const f = e.target.files[0]; if (!f) return;
    importBackup(await f.text()); e.target.value = '';
  });
  $('#importText').addEventListener('click', () => importBackup($('#backupText').value));
  $('#refreshData').addEventListener('click', async () => {
    toast('새 데이터 확인 중…');
    try { await loadData(true); renderSettings(); $('#updated').textContent = `${META.updated} 기준 · ${S.length.toLocaleString()}곡`; toast('최신 목록으로 맞췄어'); }
    catch (e) { toast('지금은 인터넷이 안 돼서 확인을 못 했어'); }
  });
}

/* ================= 시작 ================= */
async function start() {
  loadStore();
  applyTheme();
  const now = new Date();
  todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  bind();
  try {
    await loadData(false);
  } catch (e) {
    $('#loadtxt').textContent = '곡 목록을 못 불러왔어. 인터넷 연결을 확인하고 새로고침해 줘.';
    return;
  }
  $('#loading').hidden = true;
  $('#updated').textContent = `${META.updated} 기준 · ${S.length.toLocaleString()}곡`;
  setView(['search', 'new', 'lists', 'settings'].includes(store.ui.view) ? store.ui.view : 'search');
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  }
}
start();
}
