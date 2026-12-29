/* StudyPin 화면 로직 */
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => window.escapeHtml(s == null ? '' : String(s));

// ------------------------------------------------------------------ 아이콘
const ICONS = {
  back: '<path d="M19 12H5M12 19l-7-7 7-7"/>',
  chevLeft: '<path d="M15 18l-6-6 6-6"/>',
  chevRight: '<path d="M9 18l6-6-6-6"/>',
  arrowUp: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor" stroke="none"/>',
  check: '<path d="M20 6L9 17l-5-5"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6"/>',
  settings: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/>',
  expand: '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>',
  fitPage: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 9h8M8 12h8M8 15h5"/>',
  fitWidth: '<path d="M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
  folderPlus: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M12 10.5v5M9.5 13h5"/>',
  filePlus: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 11.5v5M9.5 14h5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  more: '<circle cx="5" cy="12" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><circle cx="19" cy="12" r="1.4" fill="currentColor"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  note: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  close: '<path d="M18 6L6 18M6 6l12 12"/>',
  pinOn: '<path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M9.9 5.2A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3 3.8M6.3 6.4A16.5 16.5 0 0 0 2 12s3.6 7 10 7a10 10 0 0 0 5-1.4M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="M3 3l18 18"/>',
  memo: '<path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19z"/><path d="M14.5 6.5l3 3"/>',
  memoOff: '<path d="M4 20l1-4 5.2-5.2M13 8l3.5-3.5a2.1 2.1 0 0 1 3 3L16 11M13.2 13.8L8 19l-4 1"/><path d="M3 3l18 18"/>',
  pinOff: '<path d="M8.2 4.6A6.5 6.5 0 0 1 18.5 10c0 1.9-.8 3.8-1.8 5.4M14.6 18.4C13.2 20 12 21 12 21s-6.5-5.6-6.5-11c0-.9.2-1.8.5-2.6"/><path d="M3 3l18 18"/>',
};

function icon(name) {
  return `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
}

function hydrateIcons(root = document) {
  root.querySelectorAll('[data-icon]').forEach((el) => {
    if (el.dataset.iconDone) return;
    el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon));
    el.dataset.iconDone = '1';
  });
}

// ------------------------------------------------------------------ 상태
const S = {
  token: '',
  state: {},
  settings: {},
  native: false,
  view: '',
  docs: [],
  folders: [], // [{path, name, parent, pdfs, pins_open}]
  folder: '', // 지금 보고 있는 과목 폴더 ('' = 맨 위)
  libRoot: '',
  libError: null,
  search: '',
  notes: [], // 지금 문서의 요약 노트 목록 (본문 제외)
  noteMode: false, // 오른쪽 대화창이 요약 노트 화면인지
  noteView: null, // 보고 있는 노트 (null이면 만드는 중인 노트)
  summaryJob: {}, // docId -> 요약 노트 작업 jobId
  noteErrors: {}, // docId -> 요약 노트 오류
  reviewJob: {}, // docId -> 로컬 답 검토 작업 jobId
  doc: null,
  page: 0,
  pins: [],
  selected: null,
  thread: null,
  jobs: {}, // jobId -> {pinId, text, note, status}
  pinJob: {}, // pinId -> jobId
  errors: {}, // pinId -> 마지막 오류
  onlyOpen: false,
  fit: 'page',
  split: 0.8,
  panelHidden: false,
  pinsHidden: false, // 페이지 위의 핀 숨기기 (고른 핀만 보여요)
  pinMode: 'question', // 페이지를 클릭하면 찍는 핀: 'question' | 'memo'
  memoEd: null, // 열려 있는 메모 편집 창 {docId, page, x, y, id, text, saved, …}
  draft: null,
  pageSrc: '',
  cmpTier: 'auto', // 핀 질문 창에서 고른 단계 (보내고 나면 다시 자동)
  thTier: 'auto', // 대화창 입력칸에서 고른 단계
};

// ------------------------------------------------------------------ 질문 수준별 모델
const TIER_CHIPS = [
  ['auto', '자동', '질문을 보고 알맞은 모델을 골라요'],
  ['light', '가볍게', 'Haiku · 용어, 기호처럼 짧은 질문'],
  ['normal', '보통', 'Sonnet · 대부분의 설명'],
  ['deep', '깊게', 'Opus · 증명, 유도, 단계별 풀이 (사용량이 많아요)'],
];

// 설정이 '자동'이고 Claude를 쓸 때만 단계를 골라요 (로컬 AI, '항상 같은 모델'은 아니에요)
function routingOn() {
  const s = S.settings || {};
  return s.model_mode !== 'fixed' && s.backend !== 'local';
}

function tierChipsHtml(selected) {
  if (!routingOn()) return '';
  return TIER_CHIPS.map(([v, label, tip]) =>
    `<button type="button" class="tier-chip ${v === selected ? 'on' : ''}" data-tier="${v}" title="${esc(tip)}">${label}</button>`).join('');
}

// box 안에 칩을 그리고, 누르면 onPick(단계)을 불러요
function paintTierChips(box, selected, onPick) {
  if (!box) return;
  box.innerHTML = tierChipsHtml(selected);
  box.classList.toggle('hidden', !box.innerHTML);
  box.querySelectorAll('.tier-chip').forEach((b) => {
    b.onclick = () => { onPick(b.dataset.tier); paintTierChips(box, b.dataset.tier, onPick); };
  });
}

// 'claude-sonnet-5-5' → 'Sonnet'
function modelLabel(model) {
  const low = (model || '').toLowerCase();
  const hit = ['haiku', 'sonnet', 'opus'].find((n) => low.includes(n));
  return hit ? hit[0].toUpperCase() + hit.slice(1) : (model || '');
}

// 답변 아래의 작은 글씨: "Sonnet · 자동(기본)", "Opus · 증명·유도 질문"
function tierLine(m) {
  if (!m.tier) return '';
  const name = modelLabel(m.model) || { light: '가볍게', normal: '보통', deep: '깊게' }[m.tier] || '';
  const why = !m.tier_reason || m.tier_reason === '기본' ? '자동(기본)' : m.tier_reason;
  return `${name} · ${why}`;
}

// ------------------------------------------------------------------ 서버 통신
async function api(path, opts = {}) {
  const init = { method: opts.method || 'GET', headers: { 'X-StudyPin-Token': S.token } };
  if (opts.body !== undefined) {
    init.method = opts.method || 'POST';
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(opts.body);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (e) {
    const err = new Error('앱 서버와 연결이 끊겼어요. 앱을 다시 실행해 주세요.');
    err.status = 0;
    throw err;
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* 빈 응답 */ }
  if (!res.ok) {
    const err = new Error(data.error || `오류가 났어요 (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}
const post = (path, body = {}) => api(path, { method: 'POST', body });

function pageUrl(docId, p, w) {
  return `/api/page?id=${encodeURIComponent(docId)}&p=${p}&w=${w}&t=${encodeURIComponent(S.token)}`;
}

// 끌어다 놓은 PDF 올리기 (본문이 JSON이 아니라 파일 그대로예요)
async function uploadPdf(file, folder) {
  const url = `/api/upload?folder=${encodeURIComponent(folder)}&name=${encodeURIComponent(file.name)}`;
  let res;
  try {
    res = await fetch(url, {
      method: 'POST',
      headers: { 'X-StudyPin-Token': S.token, 'Content-Type': 'application/pdf' },
      body: file,
    });
  } catch (e) {
    throw new Error('앱 서버와 연결이 끊겼어요');
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* 빈 응답 */ }
  if (!res.ok) throw new Error(data.error || `오류가 났어요 (${res.status})`);
  return data;
}

// ------------------------------------------------------------------ 공통 UI
function toast(msg, bad = false, ms = 3600, action = null) {
  const el = document.createElement('div');
  el.className = 'toast' + (bad ? ' bad' : '');
  el.textContent = msg;
  if (action) {
    const b = document.createElement('button');
    b.className = 'toast-btn';
    b.textContent = action.label;
    b.onclick = () => { el.remove(); action.onClick(); };
    el.appendChild(b);
    el.classList.add('has-action');
  }
  $('#toast-root').appendChild(el);
  setTimeout(() => el.remove(), ms);
}

function fmtDate(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getMonth() + 1}/${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function fmtSize(n) {
  if (n >= 1048576) return (n / 1048576).toFixed(1) + 'MB';
  return Math.max(1, Math.round(n / 1024)) + 'KB';
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (e) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.cssText = 'position:fixed;opacity:0;left:-9999px';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e2) { /* 무시 */ }
    ta.remove();
    return ok;
  }
}

function showView(name) {
  ['setup', 'library', 'reader'].forEach((v) => $('#view-' + v).classList.toggle('hidden', v !== name));
  S.view = name;
}

function timeAgo(ts) {
  if (!ts) return '';
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return '방금';
  if (s < 3600) return `${Math.floor(s / 60)}분 전`;
  if (s < 86400) return `${Math.floor(s / 3600)}시간 전`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}일 전`;
  const d = new Date(ts * 1000);
  return `${d.getFullYear()}.${d.getMonth() + 1}.${d.getDate()}`;
}

function openModal(html, { small = false } = {}) {
  const root = $('#modal-root');
  const back = document.createElement('div');
  back.className = 'modal-backdrop';
  back.innerHTML = html;
  if (small) back.firstElementChild.classList.add('small');
  root.appendChild(back);
  hydrateIcons(back);
  let downOnBack = false;
  back.addEventListener('pointerdown', (e) => { downOnBack = e.target === back; });
  back.addEventListener('click', (e) => { if (e.target === back && downOnBack) close(); });
  const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
  document.addEventListener('keydown', onKey, true);
  function close() {
    document.removeEventListener('keydown', onKey, true);
    back.remove();
  }
  back.close = close;
  return back;
}

function confirmDialog(message, okLabel = '확인', danger = false) {
  return new Promise((resolve) => {
    const m = openModal(`<div class="modal"><h2>확인</h2><p class="modal-sub">${esc(message)}</p>
      <div class="modal-actions"><button class="btn ghost" data-a="no">취소</button>
      <button class="btn ${danger ? 'danger' : 'primary'}" data-a="yes">${esc(okLabel)}</button></div></div>`, { small: true });
    const done = (v) => { m.close(); resolve(v); };
    m.querySelector('[data-a=no]').onclick = () => done(false);
    m.querySelector('[data-a=yes]').onclick = () => done(true);
    m.querySelector('[data-a=yes]').focus();
  });
}

function autoGrow(ta, max = 180) {
  ta.style.height = 'auto';
  ta.style.height = Math.min(max, ta.scrollHeight) + 'px';
}

// 한글 입력 중 Enter는 무시 (조합 중 전송 방지)
function isSendKey(e) {
  return e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229;
}

// ---- 수학 기호 변환: 낱말을 적고 Tab (사전과 convertSymbolAt 은 symbols.js 에 있어요)
let symbolMap = buildSymbolMap('');

function attachSymbolConvert(ta) {
  let composing = false; // 한글 조합 중인지
  let waiting = 0; // 조합이 끝나면 변환할 예약 (setTimeout id)
  let swallowUntil = 0; // 조합 중에 누른 Tab이 한 번 더 들어오면 이 시각까지는 무시해요
  let last = null; // 방금 바꾼 것 (바로 Backspace를 누르면 되돌려요)

  // 글을 바꿔요. execCommand 는 실행 취소(Ctrl+Z) 기록을 남기고 input 이벤트도 알아서 내요
  const replace = (from, to, text) => {
    ta.setSelectionRange(from, to);
    if (document.execCommand('insertText', false, text)) return;
    ta.setRangeText(text, from, to, 'end');
    ta.dispatchEvent(new Event('input', { bubbles: true }));
  };
  const convert = () => {
    if (ta.selectionStart !== ta.selectionEnd) return false;
    const r = convertSymbolAt(ta.value, ta.selectionStart, symbolMap);
    if (!r) return false;
    const word = ta.value.slice(r.from, r.to);
    replace(r.from, r.to, r.symbol);
    last = { from: r.from, to: r.from + r.symbol.length, word, value: ta.value };
    return true;
  };

  ta.addEventListener('compositionstart', () => { composing = true; });
  ta.addEventListener('compositionend', () => {
    composing = false;
    if (!waiting) return;
    clearTimeout(waiting);
    waiting = setTimeout(() => {
      waiting = 0;
      if (convert()) swallowUntil = performance.now() + 150;
    }, 0);
  });
  ta.addEventListener('keydown', (e) => {
    const undo = last;
    // 조합 중에는 key 가 'Process' 로 오기도 해서 code 도 봐요
    const isTab = (e.key === 'Tab' || e.code === 'Tab') && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey;
    if (isTab && performance.now() < swallowUntil) { e.preventDefault(); return; }
    last = null;
    if (isTab) {
      if (composing) {
        // 조합이 끝난 뒤에 바꿔요. 맥(WebKit)은 조합을 먼저 끝내고 Tab을 보내서 여기로 오지 않고 바로 아래로 가요
        e.preventDefault();
        clearTimeout(waiting);
        waiting = setTimeout(() => { waiting = 0; }, 500);
        return;
      }
      clearTimeout(waiting);
      waiting = 0;
      if (convert()) e.preventDefault(); // 못 찾으면 막지 않아요 (다음 칸으로 이동)
      return;
    }
    if (e.key === 'Backspace' && undo && !e.isComposing && ta.value === undo.value
        && ta.selectionStart === undo.to && ta.selectionEnd === undo.to) {
      e.preventDefault();
      replace(undo.from, undo.to, undo.word);
    }
  });
}

function applySettings(s) {
  S.settings = s;
  S.fit = s.fit_mode || 'page';
  S.split = s.split || 0.8;
  S.panelHidden = !!s.panel_hidden;
  S.pinsHidden = !!s.pins_hidden;
  S.pinMode = s.pin_mode === 'memo' ? 'memo' : 'question';
  symbolMap = buildSymbolMap(s.symbol_map);
}

function saveSettingsQuiet(changes) {
  post('/api/settings', changes).then((r) => { S.settings = r.settings; }).catch(() => {});
}

// ------------------------------------------------------------------ 처음 설정
function showSetup(message) {
  showView('setup');
  const inp = $('#setup-path');
  inp.value = S.settings.library_dir || S.state.suggested_library || '';
  $('#setup-error').textContent = message || '';
  setTimeout(() => inp.focus(), 50);
}

async function chooseFolder(initial) {
  try {
    const r = await post('/api/choose_folder', { initial });
    return r.path || null;
  } catch (e) {
    toast(e.message, true);
    return null;
  }
}

async function setupGo() {
  const path = $('#setup-path').value.trim();
  if (!path) { $('#setup-error').textContent = '폴더 경로를 입력해 주세요.'; return; }
  $('#setup-go').disabled = true;
  try {
    const r = await post('/api/settings', { library_dir: path, create_dir: true });
    applySettings(r.settings);
    S.state.claude_detected = r.claude_detected;
    S.docs = [];
    await showLibrary();
  } catch (e) {
    $('#setup-error').textContent = e.message;
  } finally {
    $('#setup-go').disabled = false;
  }
}

// ------------------------------------------------------------------ 서재
async function showLibrary() {
  flushProgress();
  closeComposer();
  closeMemoEditor();
  S.doc = null;
  S.selected = null;
  S.thread = null;
  showView('library');
  renderLibrary();
  await loadLibrary();
}

async function loadLibrary() {
  try {
    const r = await api('/api/library');
    S.docs = r.docs || [];
    S.folders = r.folders || [];
    S.libRoot = r.root || '';
    S.libError = r.ok ? null : r.error;
    // 보던 폴더가 지워졌으면 남아 있는 가장 가까운 상위 폴더로 가요
    while (S.folder && !S.folders.some((f) => f.path === S.folder)) S.folder = parentOf(S.folder);
  } catch (e) {
    S.libError = e.message;
  }
  if (S.view === 'library') renderLibrary();
}

// ---- 폴더 도우미 (경로는 서재 기준 상대경로, '/' 구분, 맨 위 = '')
const byName = (a, b) => a.localeCompare(b, 'ko', { numeric: true });
const parentOf = (path) => (path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '');
const folderName = (path) => (path ? path.slice(path.lastIndexOf('/') + 1) : '모든 교안');
const folderTrail = (path) => ['모든 교안'].concat(path ? path.split('/') : []).join(' › ');
const childFolders = (path) => S.folders.filter((f) => f.parent === path).sort((a, b) => byName(a.name, b.name));

function enterFolder(path) {
  closeMenu();
  S.folder = path;
  if (S.search) { S.search = ''; $('#lib-search').value = ''; }
  renderLibrary();
  $('#lib-main').scrollTop = 0;
}

function folderUp() {
  if (S.folder) enterFolder(parentOf(S.folder));
}

function folderOptions(selected) {
  const list = [{ path: '', label: '폴더 밖 (맨 위)' }].concat(
    S.folders.slice().sort((a, b) => byName(a.path, b.path)).map((f) => ({ path: f.path, label: f.path.split('/').join(' › ') })));
  return list.map((o) => `<option value="${esc(o.path)}" ${o.path === selected ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
}

function docCard(d, showFolder = false) {
  const pages = d.pages || 0;
  const pct = d.opened_at && pages ? Math.min(100, Math.round(((d.max_page || 0) + 1) / pages * 100)) : 0;
  const thumb = d.error
    ? `<div class="thumb err" title="${esc(d.error)}">열 수 없는 PDF예요<br>(암호가 걸렸거나 손상된 파일)</div>`
    : `<div class="thumb"><img loading="lazy" draggable="false" src="${pageUrl(d.id, 0, 480)}" alt=""></div>`;
  const foot = d.opened_at
    ? `${(d.last_page || 0) + 1}쪽부터 이어 보기 · ${timeAgo(d.opened_at)}`
    : '아직 열어 보지 않았어요';
  const where = showFolder && d.folder
    ? `<div class="doc-folder">${icon('folder')}<span>${esc(d.folder.split('/').join(' › '))}</span></div>` : '';
  return `<div class="doc-card" role="button" tabindex="0" draggable="true" data-id="${esc(d.id)}"
    title="${esc(d.file)} · 폴더로 끌어다 놓으면 옮겨져요">${thumb}
    <button class="card-menu" data-menu="${esc(d.id)}" title="더 보기" aria-label="더 보기">${icon('more')}</button>
    <div class="doc-info">${where}
      <div class="doc-title">${esc(d.name)}</div>
      <div class="doc-meta"><span>${pages}쪽</span>${d.pins ? `<span>· 핀 ${d.pins}개</span>` : ''}
        ${d.pins_open ? `<span class="badge">미해결 ${d.pins_open}</span>` : ''}</div>
      <div class="progress"><div style="width:${pct}%"></div></div>
      <div class="doc-foot">${foot}</div>
    </div></div>`;
}

function libSection(title, docs, showFolder = false) {
  return `<div class="lib-section"><h2>${esc(title)}<span class="count">${docs.length}</span></h2>
    <div class="doc-grid">${docs.map((d) => docCard(d, showFolder)).join('')}</div></div>`;
}

function folderCard(f) {
  return `<button class="folder-card" data-folder="${esc(f.path)}" title="${esc(f.path.split('/').join(' › '))}">
    <span class="folder-ic">${icon('folder')}</span>
    <span class="folder-info"><span class="folder-name">${esc(f.name)}</span>
      <span class="folder-meta">PDF ${f.pdfs}개${f.pins_open ? ` <span class="badge">미해결 ${f.pins_open}</span>` : ''}</span></span>
  </button>`;
}

function folderSection(title, list) {
  return `<div class="lib-section"><h2>${esc(title)}<span class="count">${list.length}</span></h2>
    <div class="folder-grid">${list.map(folderCard).join('')}
      <button class="folder-card new" data-act="new-folder">${icon('plus')}<span>새 폴더</span></button></div></div>`;
}

function crumbsHtml() {
  let acc = '';
  const parts = S.folder.split('/');
  let html = `<nav class="crumbs"><button class="icon-btn" data-act="up" title="상위 폴더로 (Backspace)">${icon('back')}</button>
    <button class="crumb" data-crumb="">모든 교안</button>`;
  parts.forEach((p, i) => {
    acc = acc ? acc + '/' + p : p;
    html += '<span class="crumb-sep">›</span>' + (i === parts.length - 1
      ? `<span class="crumb cur">${esc(p)}</span>`
      : `<button class="crumb" data-crumb="${esc(acc)}">${esc(p)}</button>`);
  });
  return html + '</nav>';
}

function renderLibrary() {
  closeMenu();
  const root = S.libRoot || S.settings.library_dir || '';
  $('#lib-path').innerHTML = icon('folder') + `<span>${esc(root)}${S.folder ? ' › ' + esc(S.folder.split('/').join(' › ')) : ''}</span>`;
  const main = $('#lib-main');
  if (S.libError) {
    main.innerHTML = `<div class="empty"><img class="empty-ill" src="/static/icon.svg" alt="">
      <div class="big">PDF 폴더를 열 수 없어요</div><div>${esc(S.libError)}</div>
      <button class="btn primary" id="lib-fix">폴더 다시 고르기</button></div>`;
    $('#lib-fix').onclick = () => showSetup();
    return;
  }
  const q = S.search.trim().toLowerCase();
  if (q) { // 검색은 폴더 구분 없이 전체 교안에서 찾아요
    const docs = S.docs.filter((d) => (d.name + ' ' + d.folder).toLowerCase().includes(q)).sort((a, b) => byName(a.name, b.name));
    main.innerHTML = docs.length ? libSection('검색 결과', docs, true)
      : '<div class="empty"><div class="big">검색 결과가 없어요</div></div>';
    return;
  }
  if (!S.docs.length && !S.folders.length) {
    main.innerHTML = `<div class="empty"><img class="empty-ill" src="/static/icon.svg" alt="">
      <div class="big">아직 교안이 없어요</div>
      <div>과목 폴더를 만들고 PDF를 추가해 보세요.<br>PDF 파일을 이 화면에 끌어다 놓아도 돼요.</div>
      <div class="empty-actions"><button class="btn" data-act="new-folder">${icon('folderPlus')} 새 폴더</button>
        <button class="btn primary" data-act="add-pdf">${icon('filePlus')} PDF 추가</button></div></div>`;
    return;
  }
  const subs = childFolders(S.folder);
  const here = S.docs.filter((d) => (d.folder || '') === S.folder).sort((a, b) => byName(a.name, b.name));
  let html = '';
  if (!S.folder) {
    const recent = S.docs.filter((d) => d.opened_at).sort((a, b) => b.opened_at - a.opened_at).slice(0, 4);
    if (recent.length) html += libSection('최근 본 교안', recent, true);
    html += folderSection('과목 폴더', subs);
    if (here.length) html += libSection('폴더 밖 교안', here);
  } else {
    html += crumbsHtml();
    if (subs.length) html += folderSection('하위 폴더', subs);
    if (here.length) html += libSection('교안', here);
    else if (!subs.length) {
      html += `<div class="empty folder-empty"><div class="big">아직 교안이 없어요</div>
        <div>오른쪽 위 [PDF 추가]로 넣어 보세요. PDF 파일을 끌어다 놓아도 돼요.</div>
        <button class="btn primary" data-act="add-pdf">${icon('filePlus')} PDF 추가</button></div>`;
    }
  }
  main.innerHTML = html;
}

// ---- 교안 카드의 ⋯ 메뉴
function closeMenu() {
  const m = $('#pop-menu');
  if (m) m.remove();
}

function openCardMenu(btn) {
  closeMenu();
  const d = S.docs.find((x) => x.id === btn.dataset.menu);
  if (!d) return;
  const r = btn.getBoundingClientRect();
  const m = document.createElement('div');
  m.id = 'pop-menu';
  m.className = 'pop-menu';
  m.innerHTML = `<button data-a="move">${icon('folder')} 다른 폴더로 이동</button>`;
  document.body.appendChild(m);
  m.style.top = (r.bottom + 4) + 'px';
  m.style.left = Math.max(8, r.right - m.offsetWidth) + 'px';
  m.querySelector('[data-a=move]').onclick = () => { closeMenu(); moveDocDialog(d); };
}

function moveDocDialog(d) {
  const m = openModal(`<div class="modal"><h2>다른 폴더로 이동</h2>
    <p class="modal-sub">${esc(d.file)}</p>
    <label class="field-label" for="mv-folder">옮길 폴더</label>
    <select class="input" id="mv-folder">${folderOptions(d.folder || '')}</select>
    <p class="hint">핀, 대화, 진도는 그대로 남아요.</p>
    <p class="form-error" id="mv-err"></p>
    <div class="modal-actions"><button class="btn ghost" data-a="no">취소</button>
      <button class="btn primary" data-a="yes">옮기기</button></div></div>`, { small: true });
  const ok = m.querySelector('[data-a=yes]');
  m.querySelector('[data-a=no]').onclick = () => m.close();
  ok.onclick = async () => {
    const folder = m.querySelector('#mv-folder').value;
    if (folder === (d.folder || '')) { m.close(); return; }
    ok.disabled = true;
    try {
      await moveDoc(d, folder);
      m.close();
    } catch (e) {
      m.querySelector('#mv-err').textContent = e.message;
    } finally {
      ok.disabled = false;
    }
  };
  m.querySelector('#mv-folder').focus();
}

async function moveDoc(d, folder) {
  await post('/api/move_doc', { id: d.id, folder });
  toast(`${d.name}을(를) ${folder ? folderName(folder) + ' 폴더' : '맨 위 폴더'}로 옮겼어요`);
  await loadLibrary();
}

// ---- 교안 카드를 폴더 타일(또는 위쪽 경로)에 끌어다 놓아 옮기기
const DOC_DRAG = 'application/x-studypin-doc';

function bindCardDrag() {
  const main = $('#lib-main');
  // 놓을 수 있는 곳: 폴더 타일, 위쪽 경로(모든 교안 › …), 상위 폴더 버튼
  const targetOf = (el) => {
    const t = el.closest('.folder-card[data-folder], .crumb[data-crumb], [data-act=up]');
    if (!t) return null;
    const folder = t.dataset.folder != null ? t.dataset.folder : t.dataset.crumb != null ? t.dataset.crumb : parentOf(S.folder);
    return { el: t, folder };
  };
  const clear = () => main.querySelectorAll('.drop-target').forEach((x) => x.classList.remove('drop-target'));
  main.addEventListener('dragstart', (e) => {
    const card = e.target.closest && e.target.closest('.doc-card');
    if (!card) return;
    closeMenu();
    e.dataTransfer.setData(DOC_DRAG, card.dataset.id);
    e.dataTransfer.effectAllowed = 'move';
    card.classList.add('dragging');
    main.classList.add('doc-dragging');
  });
  main.addEventListener('dragend', () => {
    clear();
    main.classList.remove('doc-dragging');
    main.querySelectorAll('.dragging').forEach((x) => x.classList.remove('dragging'));
  });
  main.addEventListener('dragover', (e) => {
    if (!Array.from(e.dataTransfer.types || []).includes(DOC_DRAG)) return;
    const t = targetOf(e.target);
    clear();
    if (!t) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    t.el.classList.add('drop-target');
  });
  main.addEventListener('drop', async (e) => {
    const id = e.dataTransfer.getData(DOC_DRAG);
    const t = id && targetOf(e.target);
    clear();
    if (!t) return;
    e.preventDefault();
    const d = S.docs.find((x) => x.id === id);
    if (!d || (d.folder || '') === t.folder) return;
    try { await moveDoc(d, t.folder); } catch (err) { toast(err.message, true); }
  });
}

// ---- 새 폴더
function newFolderDialog() {
  const parent = S.folder;
  const m = openModal(`<div class="modal"><h2>새 과목 폴더</h2>
    <label class="field-label" for="nf-name">폴더 이름</label>
    <input class="input" id="nf-name" maxlength="60" autocomplete="off" spellcheck="false" placeholder="예: 제어공학">
    <p class="hint">만들 위치: ${esc(folderTrail(parent))}</p>
    <p class="form-error" id="nf-err"></p>
    <div class="modal-actions"><button class="btn ghost" data-a="no">취소</button>
      <button class="btn primary" data-a="yes">만들기</button></div></div>`, { small: true });
  const inp = m.querySelector('#nf-name');
  const err = m.querySelector('#nf-err');
  const ok = m.querySelector('[data-a=yes]');
  const submit = async () => {
    const name = inp.value.trim();
    if (!name) { err.textContent = '폴더 이름을 입력해 주세요.'; inp.focus(); return; }
    if (ok.disabled) return;
    ok.disabled = true;
    try {
      const r = await post('/api/folders', { name, parent });
      m.close();
      toast(`${folderName(r.path)} 폴더를 만들었어요`);
      await loadLibrary();
    } catch (e) {
      err.textContent = e.message;
      inp.focus();
    } finally {
      ok.disabled = false;
    }
  };
  inp.addEventListener('keydown', (e) => { if (isSendKey(e)) { e.preventDefault(); submit(); } });
  inp.addEventListener('input', () => { err.textContent = ''; });
  m.querySelector('[data-a=no]').onclick = () => m.close();
  ok.onclick = submit;
  setTimeout(() => inp.focus(), 30);
}

// ---- PDF 추가 (파일 선택 → 폴더 고르기 → 복사)
function reportAdded(added, skipped, folder) {
  let msg = added.length ? `PDF ${added.length}개를 ${folderName(folder)}에 추가했어요` : '추가한 PDF가 없어요';
  if (skipped.length) msg += '\n' + skipped.map((s) => `건너뜀: ${s.name} (${s.reason})`).join('\n');
  toast(msg, !added.length, skipped.length ? 8000 : 3600);
}

async function addPdfs() {
  let r;
  try {
    r = await post('/api/choose_pdfs');
  } catch (e) {
    toast(e.message, true);
    return;
  }
  if (r.files && r.files.length) importDialog(r.files);
}

function importDialog(files) {
  const m = openModal(`<div class="modal"><h2>어느 폴더에 넣을까요?</h2>
    <p class="modal-sub">PDF ${files.length}개를 골랐어요. 원본 파일은 그대로 두고 복사해서 넣어요.</p>
    <div class="file-list">${files.map((f) => `<div class="file-row"><span class="file-name" title="${esc(f.path)}">${esc(f.name)}</span>
      <span class="file-size">${fmtSize(f.size)}</span></div>`).join('')}</div>
    <label class="field-label" for="im-folder">넣을 폴더</label>
    <select class="input" id="im-folder">${folderOptions(S.folder)}</select>
    <label class="field-label" for="im-new">새 폴더 만들어서 넣기 (선택)</label>
    <input class="input" id="im-new" maxlength="60" autocomplete="off" spellcheck="false"
      placeholder="새 폴더 이름 (위에서 고른 폴더 안에 만들어요)">
    <p class="form-error" id="im-err"></p>
    <div class="modal-actions"><button class="btn ghost" data-a="no">취소</button>
      <button class="btn primary" data-a="yes">추가하기</button></div></div>`);
  const ok = m.querySelector('[data-a=yes]');
  const submit = async () => {
    if (ok.disabled) return;
    ok.disabled = true;
    ok.textContent = '추가하는 중…';
    try {
      const r = await post('/api/import', {
        files: files.map((f) => f.path),
        folder: m.querySelector('#im-folder').value,
        new_folder: m.querySelector('#im-new').value.trim(),
      });
      m.close();
      reportAdded(r.added || [], r.skipped || [], r.folder || '');
      S.folder = r.folder || '';
      if (S.search) { S.search = ''; $('#lib-search').value = ''; }
      await loadLibrary();
      $('#lib-main').scrollTop = 0;
    } catch (e) {
      m.querySelector('#im-err').textContent = e.message;
      ok.disabled = false;
      ok.textContent = '추가하기';
    }
  };
  m.querySelector('#im-new').addEventListener('keydown', (e) => { if (isSendKey(e)) { e.preventDefault(); submit(); } });
  m.querySelector('[data-a=no]').onclick = () => m.close();
  ok.onclick = submit;
  ok.focus();
}

// ---- 끌어다 놓기
async function uploadFiles(files) {
  const folder = S.folder;
  const skipped = [];
  let pdfs = files.filter((f) => {
    if (/\.pdf$/i.test(f.name)) return true;
    skipped.push({ name: f.name, reason: 'PDF 파일이 아니에요' });
    return false;
  });
  if (pdfs.length > 50) {
    pdfs.slice(50).forEach((f) => skipped.push({ name: f.name, reason: '한 번에 50개까지 추가할 수 있어요' }));
    pdfs = pdfs.slice(0, 50);
  }
  if (!pdfs.length) { reportAdded([], skipped, folder); return; }
  toast(`PDF ${pdfs.length}개를 추가하는 중…`, false, 1800);
  const added = [];
  for (const f of pdfs) {
    if (f.size > 300 * 1024 * 1024) { skipped.push({ name: f.name, reason: '300MB보다 큰 파일이에요' }); continue; }
    try {
      const r = await uploadPdf(f, folder);
      added.push(r.name);
    } catch (e) {
      skipped.push({ name: f.name, reason: e.message });
    }
  }
  reportAdded(added, skipped, folder);
  await loadLibrary();
}

function bindDrop() {
  const view = $('#view-library');
  const overlay = $('#drop-overlay');
  let depth = 0;
  const hasFiles = (e) => !!e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files');
  const show = (on) => {
    overlay.classList.toggle('hidden', !on);
    if (on) $('#drop-where').textContent = folderName(S.folder);
  };
  // 창 아무 곳에나 파일을 놓아도 PDF가 브라우저로 열리지 않게 막아요
  window.addEventListener('dragover', (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener('drop', (e) => { if (hasFiles(e)) e.preventDefault(); });
  view.addEventListener('dragenter', (e) => {
    if (!hasFiles(e) || S.libError || $('#modal-root').children.length) return;
    depth++;
    show(true);
  });
  view.addEventListener('dragleave', (e) => {
    if (!hasFiles(e)) return;
    depth = Math.max(0, depth - 1);
    if (!depth) show(false);
  });
  view.addEventListener('drop', (e) => {
    const on = depth > 0;
    depth = 0;
    show(false);
    if (!hasFiles(e) || !on) return;
    e.preventDefault();
    uploadFiles(Array.from(e.dataTransfer.files || []));
  });
}

// ------------------------------------------------------------------ 읽기 화면
async function openDoc(id) {
  let r;
  try {
    r = await api('/api/doc?id=' + encodeURIComponent(id));
  } catch (e) {
    toast(e.message, true);
    return;
  }
  if (!r.pages || !r.pages.length) { toast('페이지가 없는 PDF예요.', true); return; }
  S.doc = { id: r.id, title: r.title, file: r.file, pages: r.pages };
  S.pins = r.pins || [];
  S.selected = null;
  S.thread = null;
  S.draft = null;
  S.notes = [];
  S.noteMode = false;
  S.noteView = null;
  S.page = Math.min(r.last_page || 0, r.pages.length - 1);
  S.pins.forEach((p) => { if (p.running && p.job_id) trackJob(p.job_id, p.id); });
  if (r.review_job && r.review_job.status === 'running' && !S.jobs[r.review_job.id]) trackReview(r.review_job.id, r.id, r.review_job);
  const img = $('#page-img');
  img.removeAttribute('src');
  img.dataset.src = '';
  showView('reader');
  $('#rd-title').textContent = r.title;
  $('#rd-title').title = r.file;
  $('#rd-page-total').textContent = r.pages.length;
  applyReaderPrefs();
  renderPanel();
  showPage(0);
  loadNotes();
}

function applyReaderPrefs() {
  const view = $('#view-reader');
  view.style.setProperty('--split', (S.split * 100).toFixed(2) + '%');
  view.classList.toggle('panel-hidden', S.panelHidden);
  $('#rd-panel').classList.toggle('on', !S.panelHidden);
  const stage = $('#stage');
  stage.classList.toggle('fit-page', S.fit === 'page');
  stage.classList.toggle('fit-width', S.fit === 'width');
  const pinBtn = $('#rd-pins');
  const memoMode = S.pinMode === 'memo';
  pinBtn.innerHTML = icon(memoMode ? (S.pinsHidden ? 'memoOff' : 'memo') : (S.pinsHidden ? 'pinOff' : 'pinOn'));
  pinBtn.classList.toggle('on', S.pinsHidden);
  pinBtn.title = `핀: ${memoMode ? '메모' : '질문'} 모드${S.pinsHidden ? ', 숨김' : ''} (M으로 바꾸기, P로 ${S.pinsHidden ? '보이기' : '숨기기'})`;
  // 버튼을 따로 두는 방식: 질문 핀 | 메모 핀 | 숨기기
  const split = S.settings.pin_buttons !== 'menu';
  pinBtn.classList.toggle('hidden', split);
  $('#rd-pin-tools').classList.toggle('hidden', !split);
  [['#rd-pin-q', !memoMode, '질문 핀: 페이지를 클릭하면 AI에게 질문해요'],
    ['#rd-pin-m', memoMode, '메모 핀: 페이지를 클릭하면 메모를 적어요']].forEach(([sel, on, tip]) => {
    const b = $(sel);
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on);
    b.title = `${tip} (M으로 바꾸기)`;
  });
  const hideBtn = $('#rd-pin-hide');
  hideBtn.innerHTML = icon(S.pinsHidden ? 'eyeOff' : 'eye');
  hideBtn.classList.toggle('on', S.pinsHidden);
  hideBtn.title = S.pinsHidden ? '핀이 숨겨져 있어요. 누르면 다시 보여요 (P)' : '페이지의 핀 숨기기 (P)';
  const fitBtn = $('#rd-fit');
  fitBtn.innerHTML = icon(S.fit === 'page' ? 'fitPage' : 'fitWidth');
  fitBtn.title = S.fit === 'page' ? '지금: 쪽 맞춤 (클릭하면 폭 맞춤)' : '지금: 폭 맞춤 (클릭하면 쪽 맞춤)';
}

let progTimer = null;
let progPending = null;
function scheduleProgress() {
  if (!S.doc) return;
  progPending = { id: S.doc.id, page: S.page };
  clearTimeout(progTimer);
  progTimer = setTimeout(flushProgress, 500);
}
function flushProgress() {
  clearTimeout(progTimer);
  if (progPending) {
    post('/api/progress', progPending).catch(() => {});
    progPending = null;
  }
}

function showPage(dir) {
  if (!S.doc) return;
  closeComposer();
  closeMemoEditor();
  const n = S.doc.pages.length;
  $('#rd-page-input').value = S.page + 1;
  $('#rd-progress-bar').style.width = ((S.page + 1) / n * 100) + '%';
  const first = S.page <= 0, last = S.page >= n - 1;
  $('#rd-prev').disabled = first;
  $('#edge-prev').disabled = first;
  $('#rd-next').disabled = last;
  $('#edge-next').disabled = last;
  if (S.fit === 'width') $('#stage').scrollTop = 0;
  layoutPage(dir);
  renderPins();
  if (!S.selected && !S.noteMode) renderPanel();
  scheduleProgress();
}

let imgToken = 0;
const preloads = [];
function layoutPage(dir = 0) {
  if (!S.doc) return;
  const stage = $('#stage');
  const wrap = $('#page-wrap');
  const img = $('#page-img');
  const [pw, ph] = S.doc.pages[S.page] || [842, 595];
  const W = stage.clientWidth;
  const H = stage.clientHeight;
  let scale = S.fit === 'width' ? (W - 64) / pw : Math.min((W - 56) / pw, (H - 36) / ph);
  scale = Math.max(scale, 0.1);
  const dw = Math.round(pw * scale);
  const dh = Math.round(ph * scale);
  wrap.style.width = dw + 'px';
  wrap.style.height = dh + 'px';
  const dpr = window.devicePixelRatio || 1;
  const want = Math.min(4000, Math.max(400, Math.ceil((dw * dpr) / 200) * 200));
  const src = pageUrl(S.doc.id, S.page, want);
  S.pageSrc = src;
  if (img.dataset.src === src) return;
  const my = ++imgToken;
  const spin = setTimeout(() => { if (my === imgToken) wrap.classList.add('loading'); }, 150);
  const pre = new Image();
  pre.onload = () => {
    clearTimeout(spin);
    if (my !== imgToken) return;
    img.src = src;
    img.dataset.src = src;
    wrap.classList.remove('loading');
    if (dir) {
      wrap.classList.remove('flip-next', 'flip-prev');
      void wrap.offsetWidth;
      wrap.classList.add(dir > 0 ? 'flip-next' : 'flip-prev');
    }
    preloadAround(want);
  };
  pre.onerror = () => {
    clearTimeout(spin);
    if (my !== imgToken) return;
    wrap.classList.remove('loading');
    toast('페이지를 그리지 못했어요. PDF 파일을 확인해 주세요.', true);
  };
  pre.src = src;
}

function preloadAround(w) {
  if (!S.doc) return;
  [S.page + 1, S.page - 1, S.page + 2].forEach((p) => {
    if (p < 0 || p >= S.doc.pages.length) return;
    const im = new Image();
    im.src = pageUrl(S.doc.id, p, w);
    preloads.push(im);
  });
  while (preloads.length > 9) preloads.shift();
}

function goTo(n) {
  if (!S.doc) return;
  n = Math.max(0, Math.min(S.doc.pages.length - 1, n));
  if (n === S.page) return;
  const dir = n > S.page ? 1 : -1;
  S.page = n;
  showPage(dir);
}
const nextPage = () => goTo(S.page + 1);
const prevPage = () => goTo(S.page - 1);

function isRunning(pinId) { return !!S.pinJob[pinId]; }

function renderPins() {
  const layer = $('#pin-layer');
  if (!S.doc) { layer.innerHTML = ''; return; }
  // 핀을 숨겨도 지금 고른 핀은 보여요 (어디에 대한 대화인지 알 수 있게)
  const ed = S.memoEd;
  const shown = (p) => !S.pinsHidden || p.id === S.selected || (ed && p.id === ed.id);
  let html = S.pins.filter((p) => p.page === S.page && shown(p)).map((p) => {
    if (p.kind === 'memo') {
      const memo = p.memo || '빈 메모';
      return `<button class="pin memo${ed && p.id === ed.id ? ' selected' : ''}" data-pin="${p.id}"
        style="left:${p.x * 100}%;top:${p.y * 100}%" title="${esc(memo.length > 80 ? memo.slice(0, 80) + '…' : memo)}"
        >${icon('memo')}<i class="pin-num">${p.num}</i></button>`;
    }
    const cls = ['pin'];
    if (p.status === 'resolved') cls.push('resolved');
    if (p.flag) cls.push('flagged');
    if (p.id === S.selected) cls.push('selected');
    if (isRunning(p.id)) cls.push('running');
    const tip = p.flag ? `확인 필요: Claude가 고칠 부분을 찾았어요\n${p.title}` : p.title;
    return `<button class="${cls.join(' ')}" data-pin="${p.id}" style="left:${p.x * 100}%;top:${p.y * 100}%"
      title="${esc(tip)}">${p.num}${p.flag ? '<i class="pin-bang">!</i>' : ''}</button>`;
  }).join('');
  if (S.draft && S.draft.page === S.page) {
    html += `<div class="pin draft" style="left:${S.draft.x * 100}%;top:${S.draft.y * 100}%"></div>`;
  }
  if (ed && !ed.id && ed.page === S.page) {
    html += `<div class="pin memo draft" style="left:${ed.x * 100}%;top:${ed.y * 100}%">${icon('memo')}</div>`;
  }
  layer.innerHTML = html;
}

// 핀 위치 주변을 잘라 보여주는 미리보기
function setCrop(el, page, x, y) {
  if (!S.doc || !el) return;
  const [pw, ph] = S.doc.pages[page] || [842, 595];
  const boxW = el.clientWidth || 320;
  const boxH = el.clientHeight || 150;
  let bgW = boxW / 0.55;
  let bgH = (bgW * ph) / pw;
  if (bgH < boxH) { bgH = boxH; bgW = (bgH * pw) / ph; }
  let bx = boxW / 2 - x * bgW;
  let by = boxH / 2 - y * bgH;
  bx = Math.min(0, Math.max(boxW - bgW, bx));
  by = Math.min(0, Math.max(boxH - bgH, by));
  const src = page === S.page && S.pageSrc ? S.pageSrc : pageUrl(S.doc.id, page, 1400);
  el.style.backgroundImage = `url("${src}")`;
  el.style.backgroundSize = `${bgW}px ${bgH}px`;
  el.style.backgroundPosition = `${bx}px ${by}px`;
  const dot = el.querySelector('.crop-dot');
  if (dot) {
    dot.style.left = (x * bgW + bx) + 'px';
    dot.style.top = (y * bgH + by) + 'px';
  }
}

// ------------------------------------------------------------------ 핀 질문 창
// 창(c)을 클릭한 곳(cx, cy) 옆에, 화면 밖으로 나가지 않게 놓아요
function placeCard(c, cx, cy) {
  const stageRect = $('#stage').getBoundingClientRect();
  const w = c.offsetWidth || 350;
  const h = c.offsetHeight || 300;
  let left = cx + 18;
  if (left + w > stageRect.right - 10) left = cx - w - 18;
  left = Math.max(stageRect.left + 10, left);
  let top = cy - 40;
  top = Math.min(top, window.innerHeight - h - 12);
  top = Math.max(stageRect.top + 8, top);
  c.style.left = left + 'px';
  c.style.top = top + 'px';
}

function openComposer(x, y, cx, cy) {
  closeMemoEditor();
  S.draft = { page: S.page, x, y };
  renderPins();
  const c = $('#composer');
  c.classList.remove('hidden');
  paintTierChips($('#cmp-tiers'), S.cmpTier, (t) => { S.cmpTier = t; $('#cmp-text').focus(); });
  $('#cmp-page').textContent = S.page + 1;
  placeCard(c, cx, cy);
  setCrop($('#cmp-crop'), S.page, x, y);
  const ta = $('#cmp-text');
  autoGrow(ta, 200);
  ta.focus();
  updateComposerSend();
}

function closeComposer(clear = false) {
  if (clear) $('#cmp-text').value = '';
  const c = $('#composer');
  if (!S.draft && c.classList.contains('hidden')) return;
  S.draft = null;
  c.classList.add('hidden');
  renderPins();
}

function updateComposerSend() {
  $('#cmp-send').disabled = !$('#cmp-text').value.trim();
}

async function sendComposer() {
  const ta = $('#cmp-text');
  const q = ta.value.trim();
  if (!q || !S.draft || !S.doc) return;
  const d = S.draft;
  $('#cmp-send').disabled = true;
  try {
    const r = await post('/api/pins', { doc_id: S.doc.id, page: d.page, x: d.x, y: d.y, question: q,
      tier: routingOn() ? S.cmpTier : 'auto' });
    S.cmpTier = 'auto';
    ta.value = '';
    S.draft = null;
    $('#composer').classList.add('hidden');
    S.pins.push(r.pin);
    trackJob(r.job_id, r.pin.id);
    S.noteMode = false;
    if (S.panelHidden) setPanelHidden(false);
    S.selected = r.pin.id;
    S.thread = { pin: r.pin, messages: [r.message] };
    renderPins();
    renderPanel();
  } catch (e) {
    toast(e.message, true);
  } finally {
    updateComposerSend();
  }
}

// ------------------------------------------------------------------ 메모 핀
// 편집 창을 열 때마다 새 객체(m)를 만들어요. 창을 닫은 뒤에도 남은 저장은 그 객체로 끝까지 해요.
function openMemoEditor(x, y, cx, cy, pin = null) {
  closeComposer();
  closeMemoEditor();
  const text = pin ? pin.memo || '' : '';
  S.memoEd = { docId: S.doc.id, page: S.page, x, y, id: pin ? pin.id : null, text, saved: text,
    timer: null, work: null, gone: false };
  const ta = $('#memo-text');
  ta.value = text;
  $('#memo-page').textContent = `${S.page + 1}쪽 메모`;
  $('#memo-delete').classList.toggle('hidden', !pin);
  memoStatus(S.memoEd, pin ? '저장됨' : '');
  const c = $('#memo-editor');
  c.classList.remove('hidden');
  autoGrow(ta, 320);
  placeCard(c, cx, cy);
  renderPins();
  ta.focus();
  ta.setSelectionRange(text.length, text.length);
}

function openMemoPin(pin) {
  closeMemoEditor();
  if (pin.page !== S.page) {
    const dir = pin.page > S.page ? 1 : -1;
    S.page = pin.page;
    showPage(dir);
  }
  const wrap = $('#page-wrap');
  const stage = $('#stage');
  if (S.fit === 'width') { // 핀이 스크롤 밖에 있으면 보이게 해요
    const y = wrap.getBoundingClientRect().top + pin.y * wrap.offsetHeight - stage.getBoundingClientRect().top;
    if (y < 20 || y > stage.clientHeight - 20) stage.scrollTop += y - stage.clientHeight / 2;
  }
  const rect = wrap.getBoundingClientRect();
  const fresh = S.pins.find((p) => p.id === pin.id) || pin;
  openMemoEditor(pin.x, pin.y, rect.left + pin.x * rect.width, rect.top + pin.y * rect.height, fresh);
}

function memoStatus(m, text, bad = false) {
  if (S.memoEd !== m) return;
  const el = $('#memo-status');
  el.textContent = text;
  el.classList.toggle('bad', bad);
}

function onMemoInput() {
  const m = S.memoEd;
  if (!m) return;
  const ta = $('#memo-text');
  autoGrow(ta, 320);
  m.text = ta.value;
  clearTimeout(m.timer);
  m.timer = setTimeout(() => saveMemo(m), 800);
}

const memoDirty = (m) => !m.gone && m.text !== m.saved && !!(m.id || m.text.trim());

// 바뀐 내용을 저장해요. 저장하는 동안 더 바뀌면 끝난 뒤에 마지막 내용만 한 번 더 보내요
function saveMemo(m) {
  clearTimeout(m.timer);
  if (!m.work && memoDirty(m)) m.work = runMemoSave(m).finally(() => { m.work = null; });
  return m.work || Promise.resolve();
}

async function runMemoSave(m) {
  while (memoDirty(m)) {
    const text = m.text;
    memoStatus(m, '저장 중…');
    try {
      const r = m.id
        ? await post(`/api/pins/${m.id}/memo`, { memo: text })
        : await post('/api/memos', { doc_id: m.docId, page: m.page, x: m.x, y: m.y, memo: text });
      m.id = r.pin.id;
      m.saved = text;
      memoStatus(m, '저장됨');
      if (S.memoEd === m) $('#memo-delete').classList.remove('hidden');
      if (!m.gone && S.doc && S.doc.id === m.docId) {
        if (S.pins.some((p) => p.id === m.id)) replacePin(r.pin); else S.pins.push(r.pin);
        renderPins();
        if (!S.selected && !S.noteMode) renderPanel();
      }
    } catch (e) {
      if (e.status === 404 && m.id && text.trim()) { m.id = null; continue; } // 다른 기기에서 지운 핀이면 새 핀으로 남겨요
      memoStatus(m, '저장 실패', true);
      if (S.memoEd !== m) toast(`메모를 저장하지 못했어요. ${e.message}`, true, 15000, { label: '다시 저장', onClick: () => saveMemo(m) });
      return;
    }
  }
}

// 창을 닫고, 아직 저장하지 않은 내용은 바로 저장해요
function closeMemoEditor() {
  const m = S.memoEd;
  if (!m) return Promise.resolve();
  const ta = $('#memo-text');
  ta.blur(); // 조합 중인 한글을 확정해요
  m.text = ta.value;
  S.memoEd = null;
  $('#memo-editor').classList.add('hidden');
  renderPins();
  return saveMemo(m);
}

async function deleteMemo() {
  const m = S.memoEd;
  if (!m || !m.id) return;
  const ok = await confirmDialog('이 메모 핀을 지울까요? 되돌릴 수 없어요.', '삭제', true);
  if (!ok) return;
  clearTimeout(m.timer);
  m.gone = true; // 더 저장하지 않아요
  if (m.work) await m.work;
  try {
    await post(`/api/pins/${m.id}/delete`);
  } catch (e) {
    if (e.status !== 404) {
      m.gone = false;
      toast(e.message, true);
      return;
    }
  }
  S.pins = S.pins.filter((p) => p.id !== m.id);
  if (S.memoEd === m) closeMemoEditor();
  renderPins();
  if (!S.selected && !S.noteMode) renderPanel();
}

// 다른 기기에서 바뀐 메모를 열린 창에 반영해요. 쓰는 중이면 건드리지 않아요
async function refreshMemoEditor() {
  const m = S.memoEd;
  if (!m || !m.id) return;
  try {
    const { pin } = await api('/api/pins/' + m.id);
    if (S.memoEd !== m || m.work || m.text !== m.saved || pin.memo === m.saved.trim()) return;
    m.text = m.saved = $('#memo-text').value = pin.memo;
    autoGrow($('#memo-text'), 320);
  } catch (e) {
    // 쓰던 내용이 있으면 그대로 둬요 (저장할 때 새 핀으로 남아요)
    if (e.status !== 404 || S.memoEd !== m || m.text !== m.saved) return;
    m.gone = true;
    closeMemoEditor();
    toast('다른 기기에서 삭제된 핀이에요.');
  }
}

function setPinMode(mode) {
  S.pinMode = mode;
  applyReaderPrefs();
  saveSettingsQuiet({ pin_mode: mode });
  toast(mode === 'memo' ? '메모 핀 모드: 페이지를 클릭하면 메모를 적어요' : '질문 핀 모드: 페이지를 클릭하면 AI에게 질문해요', false, 1800);
}

function openPinMenu() {
  if ($('#pop-menu')) { closeMenu(); return; }
  const r = $('#rd-pins').getBoundingClientRect();
  const m = document.createElement('div');
  m.id = 'pop-menu';
  m.className = 'pop-menu pin-menu';
  m.setAttribute('role', 'menu');
  const mode = (v, label, sub) => `<button data-mode="${v}" role="menuitemradio" aria-checked="${S.pinMode === v}">
    <span class="pm-dot">${S.pinMode === v ? '●' : '○'}</span><span>${label}</span><span class="pm-sub">${sub}</span></button>`;
  m.innerHTML = `${mode('question', '질문 핀', '클릭하면 AI에게 질문')}${mode('memo', '메모 핀', '클릭하면 메모 작성')}
    <hr><button data-a="hide" role="menuitem">${icon(S.pinsHidden ? 'pinOn' : 'pinOff')}<span>${S.pinsHidden ? '핀 보이기' : '핀 숨기기'}</span>
    <span class="pm-sub">P</span></button>`;
  document.body.appendChild(m);
  m.style.top = (r.bottom + 4) + 'px';
  m.style.left = Math.max(8, r.right - m.offsetWidth) + 'px';
  m.querySelectorAll('[data-mode]').forEach((b) => {
    b.onclick = () => { closeMenu(); if (b.dataset.mode !== S.pinMode) setPinMode(b.dataset.mode); };
  });
  m.querySelector('[data-a=hide]').onclick = () => { closeMenu(); togglePins(); };
}

// ------------------------------------------------------------------ 오른쪽 대화창
function renderPanel() {
  if (S.view !== 'reader') return;
  const panel = $('#panel');
  if (S.noteMode && S.doc) renderNote(panel);
  else if (S.selected && S.thread) renderThread(panel);
  else renderPinList(panel);
}

function pinMeta(p) {
  if (p.kind === 'memo') {
    const lines = p.memo ? p.memo.split('\n').length : 0;
    return `메모 · ${lines ? lines + '줄' : '비어 있음'} · ${timeAgo(p.updated_at)} 고침`;
  }
  if (isRunning(p.id)) return '<span class="live">답변 작성 중…</span>';
  const parts = [];
  if (S.errors[p.id]) parts.push('<span class="warn">답변 실패</span>');
  else if (!p.answered) parts.push('<span class="warn">답변 없음</span>');
  else parts.push(`질문 ${Math.max(1, p.q_count || Math.ceil(p.msg_count / 2))}개`);
  if (p.flag) parts.push('<span class="warn">⚠ 확인 필요</span>');
  else if (p.unreviewed) parts.push('<span class="muted-tag">검토 전 로컬 답</span>');
  if (p.status === 'resolved') parts.push('해결됨');
  return parts.join(' · ');
}

function renderPinList(panel) {
  const all = S.pins;
  const memos = all.filter((p) => p.kind === 'memo').length;
  const pins = S.onlyOpen ? all.filter((p) => p.kind === 'memo' || p.status !== 'resolved') : all;
  let body;
  if (!all.length) {
    body = `<div class="panel-empty"><span class="pin-demo"></span>
      <div><b>궁금한 곳을 클릭해 보세요</b></div>
      <div>PDF의 아무 곳이나 클릭하면 핀이 생기고, 그 자리에 대해 바로 질문할 수 있어요.</div>
      <div style="margin-top:14px;font-size:12.5px;color:var(--ink-3)">← → 키나 마우스 휠로 페이지를 넘겨요</div></div>`;
  } else if (!pins.length) {
    body = '<div class="panel-empty">미해결 핀이 없어요. 모두 해결했어요!</div>';
  } else {
    const byPage = new Map();
    pins.slice().sort((a, b) => a.page - b.page || a.num - b.num).forEach((p) => {
      if (!byPage.has(p.page)) byPage.set(p.page, []);
      byPage.get(p.page).push(p);
    });
    body = '';
    byPage.forEach((list, page) => {
      const cur = page === S.page;
      body += `<div class="pin-group" data-page="${page}"><div class="pin-group-title ${cur ? 'current' : ''}">
        ${page + 1}쪽${cur ? ' · 지금 보는 페이지' : ''}</div>` +
        list.map((p) => `<button class="pin-item ${p.status === 'resolved' ? 'resolved' : ''} ${p.flag ? 'flagged' : ''}" data-pin="${p.id}">
          <span class="pin-badge${p.kind === 'memo' ? ' memo' : ''}">${p.kind === 'memo' ? icon('memo') : p.num}</span>
          <span class="pin-item-main"><span class="pin-item-title">${esc(p.title)}</span>
          <span class="pin-item-meta">${pinMeta(p)}</span></span></button>`).join('') + '</div>';
    });
  }
  panel.innerHTML = `<div class="panel-head"><div class="panel-title">핀<span class="count">${all.length}</span>
      ${all.length ? `<span class="pin-counts">질문 ${all.length - memos} · 메모 ${memos}</span>` : ''}</div>
    <span class="spacer"></span>
    ${all.length ? `<label class="filter"><input type="checkbox" id="flt-open" ${S.onlyOpen ? 'checked' : ''}>미해결만</label>` : ''}
    </div>${reviewBarHtml()}<div class="panel-body"><div class="pin-list">${body}</div></div>${noteFootHtml()}`;
  const rvStart = $('#rv-start');
  if (rvStart) rvStart.onclick = startReview;
  const rvStop = $('#rv-stop');
  if (rvStop) rvStop.onclick = stopReview;
  const rvNext = $('#rv-next');
  if (rvNext) rvNext.onclick = () => { const f = S.pins.find((p) => p.flag); if (f) selectPin(f.id); };
  const flt = $('#flt-open');
  if (flt) flt.onchange = () => { S.onlyOpen = flt.checked; renderPanel(); };
  panel.querySelectorAll('.pin-item').forEach((b) => { b.onclick = () => selectPin(+b.dataset.pin); });
  const mk = $('#note-make');
  if (mk) { mk.onclick = makeSummary; $('#note-make-label').onclick = makeSummary; }
  const last = $('#note-last');
  if (last) last.onclick = () => openNote(S.notes[0].id);
  const curGroup = panel.querySelector(`.pin-group[data-page="${S.page}"]`);
  if (curGroup) curGroup.scrollIntoView({ block: 'nearest' });
}

async function selectPin(id) {
  const pin = S.pins.find((p) => p.id === id);
  if (!pin) return;
  if (pin.kind === 'memo') { openMemoPin(pin); return; } // 대화창 대신 그 자리에서 메모장을 열어요
  closeComposer();
  closeMemoEditor();
  S.noteMode = false;
  S.selected = id;
  S.thread = { pin, messages: null };
  if (pin.page !== S.page) {
    const dir = pin.page > S.page ? 1 : -1;
    S.page = pin.page;
    showPage(dir);
  } else {
    renderPins();
  }
  if (S.panelHidden) setPanelHidden(false);
  renderPanel();
  await loadThread(id);
}

function backToList() {
  S.selected = null;
  S.thread = null;
  S.noteMode = false;
  S.noteView = null;
  renderPins();
  renderPanel();
}

// ------------------------------------------------------------------ 질문 요약 노트
function noteFootHtml() {
  if (!S.doc) return '';
  const running = !!S.summaryJob[S.doc.id];
  const can = S.pins.some((p) => (p.answer_count || 0) > 0);
  const disabled = !running && !can;
  const tip = running ? '요약 노트를 만드는 중이에요' : can ? '질문 요약 노트 생성' : '답을 받은 질문이 있어야 만들 수 있어요';
  const last = S.notes[0];
  return `<div class="panel-foot note-cta${running ? ' busy' : ''}">
    <span class="tip-wrap" data-tip="${esc(tip)}"><button class="round-plus" id="note-make" aria-label="${esc(tip)}"
      ${disabled ? 'disabled' : ''}>${running ? '<span class="spinner"></span>' : icon('plus')}</button></span>
    <div class="note-cta-text">
      <button class="note-cta-label" id="note-make-label" ${disabled ? 'disabled' : ''}>${running
        ? '요약 노트를 만드는 중…' : '질문을 모아서 요약 노트 만들기'}</button>
      ${last ? `<button class="note-cta-sub" id="note-last">지난 노트 보기 · ${fmtDate(last.created_at)}</button>` : ''}
    </div></div>`;
}

async function loadNotes() {
  if (!S.doc) return;
  const docId = S.doc.id;
  try {
    const r = await api(`/api/docs/${docId}/notes`);
    if (!S.doc || S.doc.id !== docId) return;
    S.notes = r.notes || [];
    if (r.job && r.job.status === 'running' && !S.summaryJob[docId]) trackSummary(r.job.id, docId, r.job);
    if (!S.selected) renderPanel();
  } catch (e) { /* 노트 목록은 다음에 다시 */ }
}

// 쪽 표시([[p.12]])는 누르면 그 페이지로 가는 링크로, 체크박스는 기호로 바꿔요
function noteHtml(md) {
  return renderMarkdown(md || '')
    .replace(/\[\[\s*p\.?\s*(\d+)(?:\s*[-~–]\s*(\d+))?\s*\]\]/gi, (_, a, b) =>
      `<button class="page-link" data-page="${a}" title="${a}쪽으로 이동">p.${a}${b ? '–' + b : ''}</button>`)
    .replace(/<li>\[( |x|X)\]\s*/g, (_, c) => `<li class="task">${c.trim() ? '☑' : '☐'} `);
}

function noteLiveHtml(job) {
  const text = (job && job.text) || '';
  const note = (job && job.note) || (text ? '' : '요약 노트를 준비하는 중…');
  return `<div class="note-meta">질문을 모아서 요약 노트를 만드는 중이에요. 다른 핀이나 페이지를 봐도 계속 만들어요.</div>
    <div class="md note-md" id="nt-live-md">${text ? withCaret(noteHtml(text)) : ''}</div>
    <div class="live-note" id="nt-live-note" ${note ? '' : 'style="display:none"'}><span class="dots"><i></i><i></i><i></i></span>
    <span id="nt-live-note-text">${esc(note)}</span></div>`;
}

function renderNote(panel) {
  const docId = S.doc.id;
  const jobId = S.summaryJob[docId];
  const v = S.noteView;
  const ready = !!(v && v.content != null);
  let body;
  if (v && !ready) {
    body = '<div class="live-note"><span class="dots"><i></i><i></i><i></i></span> 불러오는 중…</div>';
  } else if (ready) {
    body = `<div class="note-meta">${fmtDate(v.created_at)} · 핀 ${v.pin_count}개 · 질문 ${v.q_count}개${v.memo_count ? ` · 메모 ${v.memo_count}개` : ''} 기준</div>
      <div class="md note-md">${noteHtml(v.content)}</div>`;
  } else if (jobId) {
    body = noteLiveHtml(S.jobs[jobId]);
  } else if (S.noteErrors[docId]) {
    body = `<div class="msg-error">${esc(S.noteErrors[docId])}<div><button class="btn" id="nt-retry">${icon('refresh')} 다시 시도</button></div></div>`;
  } else {
    body = '<div class="panel-empty">아직 만든 요약 노트가 없어요.</div>';
  }
  const key = ready ? 'n' + v.id : jobId ? 'live' : '';
  const prev = $('#nt-body');
  const keepScroll = prev && panel.dataset.noteKey === key ? prev.scrollTop : 0;
  const rows = (jobId ? `<div class="hist-row live${v ? '' : ' on'}"><button class="hist-open" data-live="1">
      <span class="spinner small"></span><span>지금 만드는 중…</span></button></div>` : '') +
    S.notes.map((n) => `<div class="hist-row${v && v.id === n.id ? ' on' : ''}">
      <button class="hist-open" data-note="${n.id}">${icon('note')}<span>${fmtDate(n.created_at)} · 질문 ${n.q_count}개 기준</span></button>
      <button class="icon-btn hist-del" data-del="${n.id}" title="이 노트 삭제">${icon('trash')}</button></div>`).join('');
  panel.innerHTML = `
    <div class="panel-head thread-head">
      <button class="icon-btn" id="nt-back" title="핀 목록으로 (Esc)">${icon('chevLeft')}</button>
      <div class="panel-title">요약 노트</div>
      <span class="spacer"></span>
      <button class="icon-btn" id="nt-big" title="크게 보기" ${ready ? '' : 'disabled'}>${icon('expand')}</button>
      <button class="icon-btn" id="nt-copy" title="복사 (마크다운)" ${ready ? '' : 'disabled'}>${icon('copy')}</button>
      <button class="icon-btn" id="nt-save" title="md로 저장" ${ready ? '' : 'disabled'}>${icon('download')}</button>
      <button class="icon-btn" id="nt-redo" title="다시 만들기" ${jobId ? 'disabled' : ''}>${icon('refresh')}</button>
    </div>
    <div class="panel-body note-body" id="nt-body">${body}</div>
    ${rows ? `<div class="panel-foot note-history"><div class="note-history-title">지난 노트<span class="count">${S.notes.length}</span></div>
      <div class="note-history-list">${rows}</div></div>` : ''}`;
  panel.dataset.noteKey = key;
  $('#nt-body').scrollTop = keepScroll;
  $('#nt-back').onclick = backToList;
  $('#nt-redo').onclick = makeSummary;
  if (ready) {
    $('#nt-big').onclick = () => openNoteModal(v);
    $('#nt-copy').onclick = async () => toast((await copyText(v.content)) ? '노트를 복사했어요.' : '복사하지 못했어요.', false, 1800);
    $('#nt-save').onclick = () => exportNote(v.id);
  }
  const retry = $('#nt-retry');
  if (retry) retry.onclick = makeSummary;
  panel.querySelectorAll('[data-note]').forEach((b) => { b.onclick = () => openNote(+b.dataset.note); });
  panel.querySelectorAll('[data-del]').forEach((b) => { b.onclick = () => deleteNote(+b.dataset.del); });
  const liveRow = panel.querySelector('[data-live]');
  if (liveRow) liveRow.onclick = () => { S.noteView = null; renderPanel(); };
}

function enterNoteMode() {
  closeComposer();
  S.selected = null;
  S.thread = null;
  S.noteMode = true;
  if (S.panelHidden) setPanelHidden(false);
  renderPins();
}

async function makeSummary() {
  if (!S.doc) return;
  const docId = S.doc.id;
  if (!S.summaryJob[docId]) {
    try {
      const r = await post(`/api/docs/${docId}/summary`);
      delete S.noteErrors[docId];
      trackSummary(r.job_id, docId);
    } catch (e) {
      toast(e.message, true);
      return;
    }
  }
  if (!S.doc || S.doc.id !== docId) return;
  enterNoteMode();
  S.noteView = null;
  renderPanel();
}

async function openNote(id) {
  if (!S.doc) return;
  enterNoteMode();
  S.noteView = { id };
  renderPanel();
  try {
    const n = await api(`/api/notes/${id}`);
    if (!S.noteMode || !S.noteView || S.noteView.id !== id) return;
    S.noteView = n;
    renderPanel();
  } catch (e) {
    toast(e.message, true);
    S.notes = S.notes.filter((x) => x.id !== id);
    backToList();
  }
}

function openNoteModal(n) {
  const m = openModal(`<div class="modal note-modal">
    <div class="note-modal-head"><h2>요약 노트</h2>
      <span class="note-meta">${fmtDate(n.created_at)} · 질문 ${n.q_count}개 기준</span><span class="spacer"></span>
      <button class="btn" data-a="copy">${icon('copy')} 복사</button>
      <button class="btn" data-a="save">${icon('download')} md로 저장</button>
      <button class="icon-btn" data-a="close" title="닫기 (Esc)">${icon('close')}</button></div>
    <div class="md note-md note-big">${noteHtml(n.content)}</div></div>`);
  m.querySelector('[data-a=copy]').onclick = async () =>
    toast((await copyText(n.content)) ? '노트를 복사했어요.' : '복사하지 못했어요.', false, 1800);
  m.querySelector('[data-a=save]').onclick = () => exportNote(n.id);
  m.querySelector('[data-a=close]').onclick = () => m.close();
  m.addEventListener('click', (e) => {
    const pl = e.target.closest('.page-link');
    if (pl) { m.close(); goTo(+pl.dataset.page - 1); }
  });
}

async function exportNote(id) {
  try {
    const r = await post(`/api/notes/${id}/export`);
    toast('요약노트 폴더에 저장했어요', false, 7000, {
      label: '폴더 열기',
      onClick: () => post('/api/open_folder', { which: 'library', sub: r.folder }).catch((e) => toast(e.message, true)),
    });
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteNote(id) {
  const ok = await confirmDialog('이 요약 노트를 지울까요? md로 저장해 둔 파일은 지워지지 않아요.', '삭제', true);
  if (!ok) return;
  try {
    await post(`/api/notes/${id}/delete`);
  } catch (e) {
    toast(e.message, true);
    return;
  }
  S.notes = S.notes.filter((n) => n.id !== id);
  if (S.noteMode && S.noteView && S.noteView.id === id) {
    if (S.doc && S.summaryJob[S.doc.id]) S.noteView = null;
    else if (S.notes.length) { openNote(S.notes[0].id); return; } else { backToList(); return; }
  }
  renderPanel();
}

function trackSummary(jobId, docId, snap) {
  if (!jobId) return;
  S.jobs[jobId] = { kind: 'summary', docId, text: (snap && snap.text) || '', note: (snap && snap.note) || '', status: 'running' };
  S.summaryJob[docId] = jobId;
  if (!pollTimer) pollTimer = setInterval(pollJobs, 300);
}

function updateNoteLive(docId) {
  if (S.view !== 'reader' || !S.doc || S.doc.id !== docId || !S.noteMode || S.noteView) return;
  const job = S.jobs[S.summaryJob[docId]];
  if (!job) return;
  const md = $('#nt-live-md');
  if (!md) { renderPanel(); return; }
  const body = $('#nt-body');
  const nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 120;
  if (md.dataset.text !== job.text) {
    md.innerHTML = job.text ? withCaret(noteHtml(job.text)) : '';
    md.dataset.text = job.text;
  }
  const note = job.note || (job.text ? '' : '요약 노트를 준비하는 중…');
  $('#nt-live-note').style.display = note ? '' : 'none';
  $('#nt-live-note-text').textContent = note;
  if (nearBottom) body.scrollTop = body.scrollHeight;
}

async function finishSummary(jobId, snap) {
  const rec = S.jobs[jobId];
  if (!rec) return;
  delete S.jobs[jobId];
  const docId = rec.docId;
  if (S.summaryJob[docId] === jobId) delete S.summaryJob[docId];
  const here = () => S.view === 'reader' && S.doc && S.doc.id === docId;
  const watching = here() && S.noteMode && !S.noteView;
  if (snap.status === 'done' && snap.note_id) {
    delete S.noteErrors[docId];
    if (here()) {
      try {
        const r = await api(`/api/docs/${docId}/notes`);
        if (here()) S.notes = r.notes || [];
      } catch (e) { /* 무시 */ }
    }
    if (watching && here() && S.noteMode && !S.noteView) { openNote(snap.note_id); return; }
    toast('요약 노트를 만들었어요. 핀 목록 아래 [지난 노트 보기]에서 볼 수 있어요.', false, 5000);
  } else if (snap.status === 'error') {
    S.noteErrors[docId] = snap.error || '요약 노트를 만들지 못했어요.';
    if (!watching) toast(S.noteErrors[docId], true, 6000);
  }
  if (here() && !S.selected) renderPanel();
}

async function loadThread(id) {
  try {
    const r = await api('/api/pins/' + id);
    if (S.selected !== id) return;
    S.thread = { pin: r.pin, messages: r.messages };
    replacePin(r.pin);
    if (r.job && r.job.status === 'running' && !S.jobs[r.job.id]) trackJob(r.job.id, id, r.job);
    renderPins();
    renderPanel();
  } catch (e) {
    toast(e.message, true);
    if (e.status === 404) {
      S.pins = S.pins.filter((p) => p.id !== id);
      backToList();
    }
  }
}

function replacePin(pin) {
  const i = S.pins.findIndex((p) => p.id === pin.id);
  if (i >= 0) S.pins[i] = Object.assign({}, S.pins[i], pin);
}

function withCaret(html) {
  const caret = '<span class="caret"></span>';
  return html.endsWith('</p>') ? html.slice(0, -4) + caret + '</p>' : html + caret;
}

function liveHtml(job) {
  const text = (job && job.text) || '';
  const note = (job && job.note) || (text ? '' : '답변을 기다리는 중…');
  return `<div class="msg ai live" id="live-msg"><div class="md" id="live-md">${text ? withCaret(renderMarkdown(text)) : ''}</div>
    <div class="live-note" id="live-note" ${note ? '' : 'style="display:none"'}><span class="dots"><i></i><i></i><i></i></span>
    <span id="live-note-text">${esc(note)}</span></div></div>`;
}

function messagesHtml() {
  const t = S.thread;
  const p = t.pin;
  if (!t.messages) return '<div class="live-note"><span class="dots"><i></i><i></i><i></i></span> 불러오는 중…</div>';
  const reviews = new Map();
  t.messages.forEach((m) => { if (m.kind === 'review' && m.review_of) reviews.set(m.review_of, m); });
  let html = t.messages.map((m) => {
    if (m.kind === 'deeper') return '<div class="msg-note">🔍 더 깊게 다시 요청했어요</div>';
    if (m.role === 'user') return `<div class="msg user"><div class="bubble">${esc(m.content)}</div></div>`;
    if (m.kind === 'review') {
      if (m.verdict !== 'bad') return '';  // 괜찮음은 원래 답의 꼬리표로만 보여요
      return `<div class="msg review-box"><div class="review-head">⚠️ Claude 검토: 고칠 부분이 있어요
        ${m.ai ? `<span class="ai-tag">${esc(aiLabel(m.ai))}</span>` : ''}</div>
        <div class="md">${renderMarkdown(m.content)}</div></div>`;
    }
    return `<div class="msg ai"><div class="md">${renderMarkdown(m.content)}</div>${aiTagsHtml(m, reviews.get(m.uid))}</div>`;
  }).join('');
  const jobId = S.pinJob[p.id];
  if (jobId) {
    html += liveHtml(S.jobs[jobId]);
  } else if (t.messages.length && t.messages[t.messages.length - 1].role === 'user') {
    const err = S.errors[p.id] || '이 질문에 대한 답변을 받지 못했어요.';
    html += `<div class="msg-error">${esc(err)}<div><button class="btn" id="th-retry">${icon('refresh')} 다시 시도</button></div></div>`;
  } else if (routingOn()) {
    // 마지막 답이 끝난 뒤에만, 아직 '깊게'로 답하지 않았을 때 보여요
    const answers = t.messages.filter((m) => m.kind !== 'review');
    const last = answers[answers.length - 1];
    if (last && last.role === 'assistant' && last.tier !== 'deep') {
      html += `<div class="deeper-row"><button class="btn" id="th-deeper"
        title="Opus로 더 자세히, 단계별로 다시 답해요. 이 핀은 해결로 표시할 때까지 계속 깊게 답해요 (사용량이 많아요)">🔍 더 깊게 다시 답하기</button></div>`;
    }
  }
  if (p.flag) {
    html += `<div class="flag-note"><div>⚠️ Claude가 이 핀의 답에서 고칠 부분을 찾았어요. 위의 검토 내용을 읽어 보고 확인을 눌러 주세요.</div>
      <button class="btn" id="th-flag-ok">${icon('check')} 확인했어요</button></div>`;
  }
  if (p.status === 'resolved' && !jobId) {
    html += `<div class="resolved-note">${icon('check')} 해결한 핀이에요. 이어서 물어보면 다시 미해결이 돼요.</div>`;
  }
  return html;
}

function renderThread(panel) {
  const p = S.thread.pin;
  const resolved = p.status === 'resolved';
  panel.innerHTML = `
    <div class="panel-head thread-head">
      <button class="icon-btn" id="th-back" title="핀 목록으로">${icon('chevLeft')}</button>
      <div class="panel-title">핀 ${p.num} · ${p.page + 1}쪽</div>
      <span class="spacer"></span>
      <button class="icon-btn ${resolved ? 'on' : ''}" id="th-resolve" title="${resolved ? '미해결로 되돌리기' : '해결됨으로 표시'}">${icon('check')}</button>
      <button class="icon-btn" id="th-delete" title="핀 삭제">${icon('trash')}</button>
    </div>
    <div class="panel-body thread" id="th-body">
      <div class="crop thread-crop" id="th-crop" title="이 위치 보기"><span class="crop-dot"></span></div>
      <div class="msgs" id="msgs">${messagesHtml()}</div>
    </div>
    <div class="panel-input">
      <div class="input-box">
        <textarea id="th-text" rows="1" placeholder="이 핀에 이어서 질문하기…"></textarea>
        <button class="send-btn" id="th-send"></button>
      </div>
      <div class="tier-chips" id="th-tiers"></div>
    </div>`;
  paintTierChips($('#th-tiers'), S.thTier, (t) => { S.thTier = t; $('#th-text').focus(); });
  setCrop($('#th-crop'), p.page, p.x, p.y);
  $('#th-back').onclick = backToList;
  $('#th-resolve').onclick = toggleResolved;
  $('#th-delete').onclick = deletePin;
  $('#th-crop').onclick = () => { if (S.page !== p.page) goTo(p.page); };
  const ta = $('#th-text');
  attachSymbolConvert(ta);
  ta.addEventListener('input', () => { autoGrow(ta); updateSendButton(); });
  ta.addEventListener('keydown', (e) => {
    if (isSendKey(e)) {
      e.preventDefault();
      if (!S.pinJob[p.id]) sendFollowup();
    }
  });
  $('#th-send').onclick = () => (S.pinJob[p.id] ? stopJob(p.id) : sendFollowup());
  bindMessageButtons();
  updateSendButton();
  const body = $('#th-body');
  body.scrollTop = body.scrollHeight;
}

function bindMessageButtons() {
  const retry = $('#th-retry');
  if (retry) retry.onclick = retryPin;
  const ok = $('#th-flag-ok');
  if (ok) ok.onclick = clearFlag;
  const deeper = $('#th-deeper');
  if (deeper) deeper.onclick = askDeeper;
}

// [더 깊게 다시 답하기]: 마지막 답을 '깊게' 단계로 다시 받아요
async function askDeeper() {
  const p = S.thread && S.thread.pin;
  if (!p || S.pinJob[p.id]) return;
  const btn = $('#th-deeper');
  if (btn) btn.disabled = true;
  try {
    const r = await post(`/api/pins/${p.id}/deeper`);
    if (S.thread && S.thread.pin.id === p.id && S.thread.messages) S.thread.messages.push(r.message);
    delete S.errors[p.id];
    p.status = 'open';
    p.deep_sticky = 1;
    replacePin({ id: p.id, status: 'open', answered: false, deep_sticky: 1, msg_count: (p.msg_count || 0) + 1 });
    trackJob(r.job_id, p.id);
    renderPins();
    rerenderMessages(true);
  } catch (e) {
    toast(e.message, true);
    if (btn) btn.disabled = false;
  }
}

// "local:gemma-4-e4b" → "로컬 · gemma-4-e4b"
function aiLabel(ai) {
  if (!ai) return '';
  const i = ai.indexOf(':');
  const kind = i < 0 ? ai : ai.slice(0, i);
  const model = i < 0 ? '' : ai.slice(i + 1);
  const name = { local: '로컬', claude_code: 'Claude Code', api: 'Claude API' }[kind] || kind;
  return model ? `${name} · ${model}` : name;
}

function aiTagsHtml(m, review) {
  const kind = m.ai ? m.ai.split(':')[0] : '';
  let html = m.ai
    ? `<span class="ai-tag ${kind === 'local' ? 'local' : 'claude'}">${kind === 'local' ? '🖥' : '✳'} ${esc(aiLabel(m.ai))}</span>`
    : '<span class="ai-tag none" title="이 답은 어떤 AI가 했는지 기록하기 전에 받은 답이에요">AI 기록 없음</span>';
  if (review && review.verdict === 'bad') html += '<span class="rv-tag bad">⚠ 검토: 고칠 부분 있음</span>';
  else if (review) html += `<span class="rv-tag ok" title="${esc(review.content)}">✓ Claude 검토: 괜찮음</span>`;
  else if (kind === 'local' && m.uid) html += '<span class="rv-tag wait">검토 전</span>';
  const tl = tierLine(m);
  if (tl) html += `<span class="tier-tag" title="이 답에 쓴 모델과 고른 이유예요">${esc(tl)}</span>`;
  return `<div class="ai-tags">${html}</div>`;
}

async function clearFlag() {
  const p = S.thread && S.thread.pin;
  if (!p) return;
  try {
    await post(`/api/pins/${p.id}/flag`, { flag: 0 });
    p.flag = 0;
    replacePin({ id: p.id, flag: 0 });
    renderPins();
    rerenderMessages(false);
    toast('확인했어요. 핀을 원래 색으로 돌렸어요.');
  } catch (e) {
    toast(e.message, true);
  }
}

function rerenderMessages(scrollToBottom = true) {
  const box = $('#msgs');
  if (!box || !S.thread) return;
  const body = $('#th-body');
  const nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 120;
  box.innerHTML = messagesHtml();
  bindMessageButtons();
  updateSendButton();
  const p = S.thread.pin;
  const res = $('#th-resolve');
  if (res) {
    res.classList.toggle('on', p.status === 'resolved');
    res.title = p.status === 'resolved' ? '미해결로 되돌리기' : '해결됨으로 표시';
  }
  if (scrollToBottom || nearBottom) body.scrollTop = body.scrollHeight;
}

function updateSendButton() {
  const b = $('#th-send');
  if (!b || !S.thread) return;
  const running = !!S.pinJob[S.thread.pin.id];
  b.classList.toggle('stop', running);
  b.innerHTML = icon(running ? 'stop' : 'arrowUp');
  b.title = running ? '답변 멈추기' : '보내기 (Enter)';
  b.disabled = !running && !$('#th-text').value.trim();
}

async function sendFollowup() {
  const ta = $('#th-text');
  const q = ta.value.trim();
  const p = S.thread && S.thread.pin;
  if (!q || !p || S.pinJob[p.id]) return;
  $('#th-send').disabled = true;
  try {
    const r = await post(`/api/pins/${p.id}/ask`, { question: q, tier: routingOn() ? S.thTier : 'auto' });
    S.thTier = 'auto';
    paintTierChips($('#th-tiers'), S.thTier, (t) => { S.thTier = t; $('#th-text').focus(); });
    ta.value = '';
    autoGrow(ta);
    if (S.thread && S.thread.pin.id === p.id && S.thread.messages) S.thread.messages.push(r.message);
    delete S.errors[p.id];
    p.status = 'open';
    replacePin({ id: p.id, status: 'open', answered: false, msg_count: (p.msg_count || 0) + 1, q_count: (p.q_count || 0) + 1 });
    trackJob(r.job_id, p.id);
    renderPins();
    rerenderMessages(true);
  } catch (e) {
    toast(e.message, true);
  } finally {
    updateSendButton();
  }
}

async function retryPin() {
  const p = S.thread && S.thread.pin;
  if (!p) return;
  try {
    const r = await post(`/api/pins/${p.id}/retry`);
    delete S.errors[p.id];
    trackJob(r.job_id, p.id);
    renderPins();
    rerenderMessages(true);
  } catch (e) {
    toast(e.message, true);
  }
}

async function stopJob(pinId) {
  const jobId = S.pinJob[pinId];
  if (!jobId) return;
  try { await post(`/api/jobs/${jobId}/cancel`); } catch (e) { /* 이미 끝났을 수 있어요 */ }
}

async function toggleResolved() {
  const p = S.thread && S.thread.pin;
  if (!p) return;
  const status = p.status === 'resolved' ? 'open' : 'resolved';
  try {
    await post(`/api/pins/${p.id}/status`, { status });
    p.status = status;
    replacePin({ id: p.id, status });
    renderPins();
    rerenderMessages(false);
    if (status === 'resolved') toast('해결한 핀으로 표시했어요.');
  } catch (e) {
    toast(e.message, true);
  }
}

async function deletePin() {
  const p = S.thread && S.thread.pin;
  if (!p) return;
  const ok = await confirmDialog(`핀 ${p.num}과 이 핀의 대화를 모두 지울까요? 되돌릴 수 없어요.`, '삭제', true);
  if (!ok) return;
  try {
    await post(`/api/pins/${p.id}/delete`);
    S.pins = S.pins.filter((x) => x.id !== p.id);
    const jobId = S.pinJob[p.id];
    if (jobId) { delete S.jobs[jobId]; delete S.pinJob[p.id]; }
    backToList();
  } catch (e) {
    toast(e.message, true);
  }
}

// ------------------------------------------------------------------ 답변 작업 추적
let pollTimer = null;
let pollBusy = false;

function trackJob(jobId, pinId, snap) {
  if (!jobId) return;
  S.jobs[jobId] = { pinId, text: (snap && snap.text) || '', note: (snap && snap.note) || '', status: 'running' };
  S.pinJob[pinId] = jobId;
  if (!pollTimer) pollTimer = setInterval(pollJobs, 300);
}

async function pollJobs() {
  const ids = Object.keys(S.jobs);
  if (!ids.length) {
    clearInterval(pollTimer);
    pollTimer = null;
    return;
  }
  if (pollBusy) return;
  pollBusy = true;
  try {
    await Promise.all(ids.map(async (id) => {
      let j;
      const end = (snap) => {
        const kind = S.jobs[id] && S.jobs[id].kind;
        if (kind === 'summary') return finishSummary(id, snap);
        if (kind === 'review') return finishReview(id, snap);
        return finishJob(id, snap);
      };
      try {
        j = await api('/api/jobs/' + id);
      } catch (e) {
        if (e.status === 404 || e.status === 0) end({ status: 'error', error: e.message });
        return;
      }
      const rec = S.jobs[id];
      if (!rec) return;
      rec.text = j.text || '';
      rec.note = j.note || '';
      if (j.status !== 'running') end(j);
      else if (rec.kind === 'review') updateReview(id, j);
      else if (rec.kind === 'summary') updateNoteLive(rec.docId);
      else updateLive(rec.pinId);
    }));
  } finally {
    pollBusy = false;
  }
}

function updateLive(pinId) {
  if (!S.thread || S.selected !== pinId || !S.thread.messages) return;
  const job = S.jobs[S.pinJob[pinId]];
  if (!job) return;
  const md = $('#live-md');
  if (!md) { rerenderMessages(false); return; }
  const body = $('#th-body');
  const nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 120;
  if (md.dataset.text !== job.text) {
    md.innerHTML = job.text ? withCaret(renderMarkdown(job.text)) : '';
    md.dataset.text = job.text;
  }
  const note = job.note || (job.text ? '' : '답변을 기다리는 중…');
  $('#live-note').style.display = note ? '' : 'none';
  $('#live-note-text').textContent = note;
  if (nearBottom) body.scrollTop = body.scrollHeight;
}

async function finishJob(jobId, snap) {
  const rec = S.jobs[jobId];
  if (!rec) return;
  delete S.jobs[jobId];
  if (S.pinJob[rec.pinId] === jobId) delete S.pinJob[rec.pinId];
  const pinId = rec.pinId;
  if (snap.status === 'error') S.errors[pinId] = snap.error || '답변을 받지 못했어요.';
  else delete S.errors[pinId];
  if (snap.status === 'done' && snap.message_id && S.thread && S.thread.pin.id === pinId && S.thread.messages) {
    if (!S.thread.messages.some((m) => m.id === snap.message_id)) {
      S.thread.messages.push({ id: snap.message_id, role: 'assistant', content: snap.text, ai: snap.ai,
        model: snap.model, tier: snap.tier, tier_reason: snap.tier_reason });
    }
  }
  if (S.doc) await refreshPins();
  if (S.thread && S.thread.pin.id === pinId) rerenderMessages(false);
}

async function refreshPins() {
  if (!S.doc) return;
  try {
    const r = await api(`/api/doc?id=${encodeURIComponent(S.doc.id)}&pins_only=1`);
    if (!S.doc) return;
    S.pins = r.pins || [];
    const rj = r.review_job;
    if (rj && rj.status === 'running' && !S.jobs[rj.id]) trackReview(rj.id, S.doc.id, rj);
    if (S.thread) {
      const p = S.pins.find((x) => x.id === S.thread.pin.id);
      if (p) S.thread.pin = Object.assign(S.thread.pin, p);
    }
    renderPins();
    if (!S.selected && !S.noteMode) renderPanel();
  } catch (e) { /* 다음에 다시 */ }
}

// ------------------------------------------------------------------ 로컬 AI 답 검토
function reviewBarHtml() {
  if (!S.doc) return '';
  const jobId = S.reviewJob[S.doc.id];
  const n = S.pins.reduce((a, p) => a + (p.unreviewed || 0), 0);
  const flagged = S.pins.filter((p) => p.flag).length;
  if (!jobId && !n && !flagged) return '';
  let row = '';
  if (jobId) {
    const j = S.jobs[jobId] || {};
    const prog = j.total ? ` (${Math.min((j.done || 0) + 1, j.total)}/${j.total})` : '';
    row = `<span class="spinner small"></span><span class="rv-text">Claude가 검토하는 중…${prog}</span>
      <button class="btn ghost" id="rv-stop">멈추기</button>`;
  } else if (n) {
    row = `<span class="rv-text">검토 전 로컬 AI 답 <b>${n}개</b></span>
      <button class="btn" id="rv-start" title="이 PDF의 로컬 AI 답을 Claude가 하나씩 확인해요">Claude로 검토</button>`;
  }
  const fl = flagged ? `<button class="rv-flag" id="rv-next" title="빨간 핀으로 가기">⚠ 확인이 필요한 핀 ${flagged}개</button>` : '';
  return `<div class="review-bar">${row ? `<div class="rv-row">${row}</div>` : ''}${fl}</div>`;
}

async function startReview() {
  if (!S.doc) return;
  const docId = S.doc.id;
  const n = S.pins.reduce((a, p) => a + (p.unreviewed || 0), 0);
  const ok = await confirmDialog(`이 PDF의 로컬 AI 답 ${n}개를 Claude가 검토할까요? 답 하나마다 Claude를 한 번씩 써요.`, '검토 시작');
  if (!ok) return;
  try {
    const r = await post(`/api/docs/${docId}/review`);
    trackReview(r.job_id, docId);
    if (S.doc && S.doc.id === docId && !S.selected && !S.noteMode) renderPanel();
  } catch (e) {
    toast(e.message, true);
  }
}

async function stopReview() {
  const jobId = S.doc && S.reviewJob[S.doc.id];
  if (!jobId) return;
  try { await post(`/api/jobs/${jobId}/cancel`); } catch (e) { /* 이미 끝났을 수 있어요 */ }
}

function trackReview(jobId, docId, snap) {
  if (!jobId) return;
  S.jobs[jobId] = { kind: 'review', docId, text: '', note: '', status: 'running',
    total: (snap && snap.total) || 0, done: (snap && snap.done) || 0, bad: (snap && snap.bad) || 0 };
  S.reviewJob[docId] = jobId;
  if (!pollTimer) pollTimer = setInterval(pollJobs, 300);
}

// 검토가 하나 끝날 때마다 핀 색과 대화를 새로 고쳐요
function updateReview(jobId, j) {
  const rec = S.jobs[jobId];
  if (!rec) return;
  const changed = rec.total !== j.total || rec.done !== j.done;
  const moreDone = j.done !== rec.done;
  rec.total = j.total; rec.done = j.done; rec.bad = j.bad;
  if (!changed || !S.doc || S.doc.id !== rec.docId) return;
  if (moreDone) { refreshPins(); refreshThread(); }
  if (!S.selected && !S.noteMode) renderPanel();
}

async function refreshThread() {
  if (!S.thread) return;
  const id = S.thread.pin.id;
  try {
    const r = await api('/api/pins/' + id);
    if (!S.thread || S.thread.pin.id !== id) return;
    S.thread.messages = r.messages;
    Object.assign(S.thread.pin, r.pin);
    replacePin(r.pin);
    renderPins();
    rerenderMessages(false);
  } catch (e) { /* 다음에 다시 */ }
}

async function finishReview(jobId, snap) {
  const rec = S.jobs[jobId];
  if (!rec) return;
  delete S.jobs[jobId];
  if (S.reviewJob[rec.docId] === jobId) delete S.reviewJob[rec.docId];
  const done = snap.done || 0;
  const bad = snap.bad || 0;
  if (snap.status === 'done') {
    toast(bad ? `검토를 마쳤어요. ${done}개 중 ${bad}개에서 고칠 부분을 찾았어요. 빨간 핀을 확인해 주세요.`
      : `검토를 마쳤어요. ${done}개 모두 괜찮아요.`, false, 6000);
  } else if (snap.status === 'cancelled') {
    toast(`검토를 멈췄어요. ${done}개는 저장했어요.`, false, 4000);
  } else if (snap.status === 'error') {
    toast(snap.error || '검토하지 못했어요.', true, 9000);
  }
  if (S.doc && S.doc.id === rec.docId) {
    await refreshPins();
    await refreshThread();
    if (!S.selected && !S.noteMode) renderPanel();
  }
}

// ------------------------------------------------------------------ 화면 조작
function setPanelHidden(hidden) {
  S.panelHidden = hidden;
  applyReaderPrefs();
  layoutPage(0);
  saveSettingsQuiet({ panel_hidden: hidden });
  if (!hidden) renderPanel();
}

function togglePins() {
  S.pinsHidden = !S.pinsHidden;
  applyReaderPrefs();
  renderPins();
  saveSettingsQuiet({ pins_hidden: S.pinsHidden });
  toast(S.pinsHidden ? '페이지의 핀을 숨겼어요. P를 누르면 다시 보여요.' : '핀을 다시 보여 줘요.', false, 1800);
}

function toggleFit() {
  S.fit = S.fit === 'page' ? 'width' : 'page';
  applyReaderPrefs();
  layoutPage(0);
  saveSettingsQuiet({ fit_mode: S.fit });
}

async function toggleFullscreen() {
  if (S.native) {
    try {
      const r = await post('/api/fullscreen');
      if (r.ok) return;
    } catch (e) { /* 아래 방법으로 */ }
  }
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  else document.documentElement.requestFullscreen().catch(() => toast('전체 화면으로 바꿀 수 없어요.', true));
}

function bindReader() {
  $('#rd-back').onclick = showLibrary;
  $('#rd-prev').onclick = prevPage;
  $('#rd-next').onclick = nextPage;
  $('#edge-prev').onclick = prevPage;
  $('#edge-next').onclick = nextPage;
  $('#rd-fit').onclick = toggleFit;
  $('#rd-pins').onclick = openPinMenu;
  $('#rd-pin-q').onclick = () => { if (S.pinMode !== 'question') setPinMode('question'); };
  $('#rd-pin-m').onclick = () => { if (S.pinMode !== 'memo') setPinMode('memo'); };
  $('#rd-pin-hide').onclick = togglePins;
  $('#rd-full').onclick = toggleFullscreen;
  $('#rd-panel').onclick = () => setPanelHidden(!S.panelHidden);
  $('#rd-settings').onclick = openSettings;
  const pin = $('#rd-page-input');
  const jump = () => {
    const n = parseInt(pin.value, 10);
    if (!isNaN(n)) goTo(n - 1);
    pin.value = S.page + 1;
  };
  pin.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { jump(); pin.blur(); }
    if (e.key === 'Escape') { pin.value = S.page + 1; pin.blur(); }
  });
  pin.addEventListener('blur', jump);
  pin.addEventListener('focus', () => pin.select());

  // 페이지 클릭 = 핀 찍기, 터치 스와이프 = 페이지 넘기기
  const stage = $('#stage');
  let down = null;
  stage.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    down = { x: e.clientX, y: e.clientY, t: performance.now(), type: e.pointerType, target: e.target, memoOpen: !!S.memoEd };
  });
  window.addEventListener('pointerup', (e) => {
    const d = down;
    down = null;
    if (!d || S.view !== 'reader') return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (d.type !== 'mouse' && Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.3 && S.fit === 'page') {
      if (dx < 0) nextPage(); else prevPage();
      return;
    }
    if (Math.hypot(dx, dy) > 6 || performance.now() - d.t > 900) return;
    const t = d.target;
    if (t.closest('.edge-nav')) return;
    const pinEl = t.closest('.pin[data-pin]');
    if (pinEl) { selectPin(+pinEl.dataset.pin); return; }
    if (!t.closest('#page-wrap')) { closeComposer(); closeMemoEditor(); return; }
    if (d.memoOpen) { closeMemoEditor(); return; } // 메모장 밖을 클릭하면 닫기만 해요
    const rect = $('#page-wrap').getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    if (S.pinMode === 'memo') openMemoEditor(x, y, e.clientX, e.clientY);
    else openComposer(x, y, e.clientX, e.clientY);
  });

  // 마우스 휠 / 트랙패드: 한 번의 제스처에 한 페이지
  const wheel = { acc: 0, last: 0, flipped: 0 };
  stage.addEventListener('wheel', (e) => {
    if (S.fit !== 'page' || e.ctrlKey) return;
    e.preventDefault();
    const now = performance.now();
    if (now - wheel.last > 180) { wheel.acc = 0; wheel.flipped = 0; }
    wheel.last = now;
    if (wheel.flipped && now - wheel.flipped < 900) return;
    wheel.acc += Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
    if (Math.abs(wheel.acc) >= 50) {
      if (wheel.acc > 0) nextPage(); else prevPage();
      wheel.acc = 0;
      wheel.flipped = now;
    }
  }, { passive: false });

  // 대화창 크기 조절
  const divider = $('#divider');
  let dragging = false;
  divider.addEventListener('pointerdown', (e) => {
    dragging = true;
    divider.setPointerCapture(e.pointerId);
    document.body.classList.add('resizing');
    e.preventDefault();
  });
  divider.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const rect = $('#view-reader').getBoundingClientRect();
    S.split = Math.min(0.92, Math.max(0.5, (e.clientX - rect.left) / rect.width));
    $('#view-reader').style.setProperty('--split', (S.split * 100).toFixed(2) + '%');
    requestLayout();
  });
  const stopDrag = () => {
    if (!dragging) return;
    dragging = false;
    document.body.classList.remove('resizing');
    saveSettingsQuiet({ split: S.split });
    if (S.thread) setCrop($('#th-crop'), S.thread.pin.page, S.thread.pin.x, S.thread.pin.y);
  };
  divider.addEventListener('pointerup', stopDrag);
  divider.addEventListener('pointercancel', stopDrag);

  // 질문 창
  const cmp = $('#cmp-text');
  attachSymbolConvert(cmp);
  cmp.addEventListener('input', () => { autoGrow(cmp, 200); updateComposerSend(); });
  cmp.addEventListener('keydown', (e) => {
    if (isSendKey(e)) { e.preventDefault(); sendComposer(); }
  });
  $('#cmp-send').onclick = sendComposer;
  $('#cmp-cancel').onclick = () => closeComposer(true);

  // 메모 편집 창
  const memo = $('#memo-text');
  attachSymbolConvert(memo);
  memo.addEventListener('input', onMemoInput);
  $('#memo-close').onclick = closeMemoEditor;
  $('#memo-delete').onclick = deleteMemo;
}

let layoutQueued = false;
function requestLayout() {
  if (layoutQueued) return;
  layoutQueued = true;
  requestAnimationFrame(() => {
    layoutQueued = false;
    if (S.view === 'reader') layoutPage(0);
  });
}

function onKeyDown(e) {
  if (e.key === 'Escape' && $('#pop-menu')) { closeMenu(); return; }
  if ($('#modal-root').children.length) return;
  const tag = (e.target.tagName || '').toLowerCase();
  const typing = tag === 'textarea' || tag === 'input' || tag === 'select' || e.target.isContentEditable;
  if (S.view !== 'reader') {
    if (S.view !== 'library' || typing) return;
    if (e.key === '/') { e.preventDefault(); $('#lib-search').focus(); return; }
    const up = (e.key === 'Backspace' && !e.altKey && !e.ctrlKey && !e.metaKey) || (e.altKey && e.key === 'ArrowLeft');
    if (up && S.folder && !S.search.trim()) { e.preventDefault(); folderUp(); }
    return;
  }
  if (e.key === 'Escape') {
    if (S.memoEd) { closeMemoEditor(); return; }
    if (!$('#composer').classList.contains('hidden')) { closeComposer(); return; }
    if (typing) { e.target.blur(); return; }
    if (S.selected || S.noteMode) { backToList(); return; }
    return;
  }
  if (e.key === 'F11' && S.native) { e.preventDefault(); toggleFullscreen(); return; }
  if (typing || e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.code === 'KeyP') { e.preventDefault(); closeMenu(); togglePins(); return; } // 한글 입력 상태에서도 동작
  if (e.code === 'KeyM') { e.preventDefault(); closeMenu(); setPinMode(S.pinMode === 'memo' ? 'question' : 'memo'); return; }
  const pageMode = S.fit === 'page';
  switch (e.key) {
    case 'ArrowRight': nextPage(); break;
    case 'ArrowLeft': prevPage(); break;
    case 'ArrowDown': case 'PageDown': case ' ':
      if (!pageMode) return; // 폭 맞춤에서는 스크롤
      nextPage(); break;
    case 'ArrowUp': case 'PageUp':
      if (!pageMode) return;
      prevPage(); break;
    case 'Home': goTo(0); break;
    case 'End': goTo(S.doc ? S.doc.pages.length - 1 : 0); break;
    default: return;
  }
  e.preventDefault();
}

// ------------------------------------------------------------------ 설정
function openSettings() {
  const s = S.settings;
  const st = S.state;
  const detected = st.claude_detected;
  const m = openModal(`<div class="modal">
    <h2>설정</h2>
    <label class="field-label" for="set-lib">PDF 폴더</label>
    <div class="field-row"><input class="input" id="set-lib" value="${esc(s.library_dir || '')}" spellcheck="false">
      <button class="btn" id="set-lib-browse">찾아보기</button></div>

    <label class="field-label">AI 연결 방식</label>
    <div class="seg" id="set-backend">
      <label data-v="claude_code"><input type="radio" name="backend" value="claude_code">
        <span class="t">Claude Code (구독)</span><span class="d">지금 쓰는 Claude 구독으로 답해요. 따로 결제하지 않아요.</span></label>
      <label data-v="api"><input type="radio" name="backend" value="api">
        <span class="t">API 키</span><span class="d">Claude Console의 API 키로 답해요. 쓴 만큼 따로 결제돼요.</span></label>
      <label data-v="local"><input type="radio" name="backend" value="local">
        <span class="t">로컬 AI</span><span class="d">LM Studio 같은 내 컴퓨터의 AI로 답해요. 무료지만 덜 정확할 수 있어요.</span></label>
    </div>

    <div class="sub-fields" id="set-local">
      <label class="field-label" for="set-local-url">서버 주소</label>
      <input class="input" id="set-local-url" value="${esc(s.local_url || '')}" spellcheck="false"
        placeholder="http://localhost:1234/v1">
      <p class="hint">LM Studio는 http://localhost:1234/v1, Ollama는 http://localhost:11434/v1 이에요.</p>
      <label class="field-label" for="set-local-model">모델 (선택)</label>
      <input class="input" id="set-local-model" value="${esc(s.local_model || '')}" spellcheck="false"
        placeholder="비워 두면 불러온 모델을 자동으로 써요 (예: google/gemma-4-e4b)">
    </div>

    <div class="sub-fields" id="set-cc">
      <label class="field-label" for="set-cc-path">Claude Code 실행 파일</label>
      <input class="input" id="set-cc-path" value="${esc(s.claude_path || '')}" spellcheck="false"
        placeholder="${esc(detected ? '자동으로 찾았어요: ' + detected : '찾지 못했어요. 경로를 직접 입력해 주세요')}">
      <p class="hint">${detected ? '비워 두면 자동으로 찾은 경로를 써요.' : 'Claude Code를 설치한 뒤 앱을 다시 켜거나, claude.exe 경로를 입력해 주세요.'}</p>
      <div id="set-cc-fixed">
      <label class="field-label" for="set-cc-model">모델</label>
      <select class="input" id="set-cc-model">${(st.claude_models || ['']).map((v) =>
        `<option value="${esc(v)}" ${s.claude_model === v ? 'selected' : ''}>${v ? esc(v) : 'Claude Code 기본값'}</option>`).join('')}</select>
      </div>
    </div>

    <div class="sub-fields" id="set-api">
      <label class="field-label" for="set-api-key">API 키</label>
      <input class="input" id="set-api-key" type="password" autocomplete="off" spellcheck="false"
        placeholder="${s.api_key_set ? '저장된 키가 있어요 (' + esc(s.api_key_hint) + '). 바꾸려면 새로 입력' : 'sk-ant-로 시작하는 키'}">
      ${s.api_key_set ? '<button class="btn ghost" id="set-api-clear" style="margin-top:6px">저장된 키 지우기</button>' : ''}
      <p class="hint">키는 이 컴퓨터의 데이터 폴더에만 저장돼요.</p>
      <div id="set-api-fixed">
      <label class="field-label" for="set-api-model">모델</label>
      <input class="input" id="set-api-model" list="api-models" value="${esc(s.api_model || '')}" spellcheck="false">
      </div>
      <datalist id="api-models">${(st.api_models || []).map((v) => `<option value="${esc(v)}">`).join('')}</datalist>
    </div>

    <div id="set-mode-wrap">
      <label class="field-label">모델 선택</label>
      <div class="seg" id="set-mode">
        <label data-v="auto"><span class="t">자동 (질문 수준에 따라)</span>
          <span class="d">짧은 질문은 가벼운 모델로, 증명이나 유도는 깊은 모델로 답해서 사용량을 아껴요.</span></label>
        <label data-v="fixed"><span class="t">항상 같은 모델</span>
          <span class="d">모든 질문에 위에서 고른 모델 하나만 써요.</span></label>
      </div>
      <div class="sub-fields" id="set-tiers">
        ${['cc', 'api'].map((kind) => `<div class="tier-fields" id="set-tiers-${kind}">
          ${[['light', '가볍게'], ['normal', '보통'], ['deep', '깊게']].map(([t, label]) => `<label>${label}
            <input class="input" id="set-${kind}-model-${t}" value="${esc(s[`${kind}_model_${t}`] || '')}" spellcheck="false"
              ${kind === 'api' ? 'list="api-models"' : ''}></label>`).join('')}</div>`).join('')}
        <label class="field-label" for="set-summary-tier">요약 노트에 쓸 단계</label>
        <select class="input" id="set-summary-tier">${[['light', '가볍게'], ['normal', '보통'], ['deep', '깊게']].map(([t, label]) =>
          `<option value="${t}" ${(s.summary_tier || 'normal') === t ? 'selected' : ''}>${label}</option>`).join('')}</select>
        <p class="hint">대부분의 질문은 '보통'으로 답해요. 답이 부족하면 답변 아래 [더 깊게]를 누르세요.</p>
        <p class="hint" id="set-usage"></p>
      </div>
    </div>

    <label class="field-label" for="set-custom">답변 스타일 추가 지시 (선택)</label>
    <textarea class="input" id="set-custom" rows="3"
      placeholder="예: 비유를 많이 들어 주세요. 시험에 나올 만한 포인트도 짚어 주세요.">${esc(s.custom_instructions || '')}</textarea>

    <label class="field-label">위쪽 핀 버튼</label>
    <div class="seg" id="set-pin-buttons">
      <label data-v="split"><span class="t">따로 두기</span>
        <span class="d">질문 핀, 메모 핀, 숨기기 버튼이 나란히 있어요.</span></label>
      <label data-v="menu"><span class="t">하나로 모으기</span>
        <span class="d">버튼 하나를 누르면 메뉴가 나와요.</span></label>
    </div>

    <label class="field-label" for="set-symbols">수학 기호 바꾸기 (선택)</label>
    <textarea class="input" id="set-symbols" rows="3" maxlength="4000" spellcheck="false"
      placeholder="한 줄에 하나씩 적어요. 예: 고윳값=λ">${esc(s.symbol_map || '')}</textarea>
    <p class="hint">메모나 질문에 낱말을 적고 Tab을 누르면 기호로 바뀌어요. 여기 적은 낱말이 기본 목록보다 먼저예요.</p>
    <details class="symbol-list"><summary>기본 목록 보기</summary><div>${Object.entries(DEFAULT_SYMBOLS).map(([w, sym]) =>
      `<span>${esc(w)} <b>${esc(sym)}</b></span>`).join('')}</div></details>

    <div class="field-row" style="margin-top:16px;align-items:center">
      <button class="btn" id="set-test">저장하고 연결 테스트</button>
      <span class="hint" style="margin:0">짧은 답이 오면 연결된 거예요.</span>
    </div>
    <div class="test-result hidden" id="set-test-result"></div>

    ${syncSectionHtml()}

    <div class="data-row">핀·대화·진도 저장 위치: ${esc(st.data_dir || '')}
      <button class="btn ghost" id="set-open-data">열기</button></div>
    <div class="modal-actions"><button class="btn ghost" id="set-cancel">닫기</button>
      <button class="btn primary" id="set-save">저장</button></div>
  </div>`);

  let backend = s.backend || 'claude_code';
  let mode = s.model_mode === 'fixed' ? 'fixed' : 'auto';
  let pinButtons = s.pin_buttons === 'menu' ? 'menu' : 'split';
  let clearKey = false;
  const seg = m.querySelector('#set-backend');
  const modeSeg = m.querySelector('#set-mode');
  const pinSeg = m.querySelector('#set-pin-buttons');
  const paintPinSeg = () => pinSeg.querySelectorAll('label').forEach((l) => l.classList.toggle('on', l.dataset.v === pinButtons));
  pinSeg.querySelectorAll('label').forEach((l) => { l.onclick = (e) => { e.preventDefault(); pinButtons = l.dataset.v; paintPinSeg(); }; });
  paintPinSeg();
  const paint = () => {
    seg.querySelectorAll('label').forEach((l) => l.classList.toggle('on', l.dataset.v === backend));
    m.querySelector('#set-cc').classList.toggle('hidden', backend !== 'claude_code');
    m.querySelector('#set-api').classList.toggle('hidden', backend !== 'api');
    m.querySelector('#set-local').classList.toggle('hidden', backend !== 'local');
    // 모델 선택: 로컬 AI에는 없어요. 자동이면 단계별 모델을, 아니면 원래 있던 모델 칸을 보여 줘요
    const auto = mode === 'auto';
    modeSeg.querySelectorAll('label').forEach((l) => l.classList.toggle('on', l.dataset.v === mode));
    m.querySelector('#set-mode-wrap').classList.toggle('hidden', backend === 'local');
    m.querySelector('#set-tiers').classList.toggle('hidden', !auto);
    m.querySelector('#set-tiers-cc').classList.toggle('hidden', backend !== 'claude_code');
    m.querySelector('#set-tiers-api').classList.toggle('hidden', backend !== 'api');
    m.querySelector('#set-cc-fixed').classList.toggle('hidden', auto);
    m.querySelector('#set-api-fixed').classList.toggle('hidden', auto);
  };
  seg.querySelectorAll('label').forEach((l) => { l.onclick = (e) => { e.preventDefault(); backend = l.dataset.v; paint(); }; });
  modeSeg.querySelectorAll('label').forEach((l) => { l.onclick = (e) => { e.preventDefault(); mode = l.dataset.v; paint(); }; });
  paint();
  api('/api/usage').then((u) => {
    const el = m.querySelector('#set-usage');
    if (el) el.textContent = `이번 달 답변: 가볍게 ${u.tiers.light} · 보통 ${u.tiers.normal} · 깊게 ${u.tiers.deep}`;
  }).catch(() => {});

  m.querySelector('#set-lib-browse').onclick = async () => {
    const p = await chooseFolder(m.querySelector('#set-lib').value);
    if (p) m.querySelector('#set-lib').value = p;
  };
  const clr = m.querySelector('#set-api-clear');
  if (clr) clr.onclick = () => { clearKey = true; clr.textContent = '저장하면 키가 지워져요'; clr.disabled = true; };
  m.querySelector('#set-open-data').onclick = () => post('/api/open_folder', { which: 'data' }).catch((e) => toast(e.message, true));
  m.querySelector('#set-cancel').onclick = () => m.close();
  const syncUi = bindSyncSection(m);

  const save = async () => {
    const payload = {
      backend,
      claude_path: m.querySelector('#set-cc-path').value.trim(),
      claude_model: m.querySelector('#set-cc-model').value,
      api_model: m.querySelector('#set-api-model').value.trim(),
      local_url: m.querySelector('#set-local-url').value.trim(),
      local_model: m.querySelector('#set-local-model').value.trim(),
      custom_instructions: m.querySelector('#set-custom').value,
      pin_buttons: pinButtons,
      symbol_map: m.querySelector('#set-symbols').value,
      model_mode: mode,
      summary_tier: m.querySelector('#set-summary-tier').value,
      ...syncUi.payload(),
    };
    ['cc', 'api'].forEach((kind) => ['light', 'normal', 'deep'].forEach((t) => {
      payload[`${kind}_model_${t}`] = m.querySelector(`#set-${kind}-model-${t}`).value.trim();
    }));
    const lib = m.querySelector('#set-lib').value.trim();
    const libChanged = lib && lib !== (s.library_dir || '');
    if (libChanged) payload.library_dir = lib;
    const key = m.querySelector('#set-api-key').value.trim();
    if (key) payload.api_key = key;
    else if (clearKey) payload.clear_api_key = true;
    const r = await post('/api/settings', payload);
    applySettings(r.settings);
    S.state.claude_detected = r.claude_detected;
    if (libChanged && S.view === 'library') { S.docs = []; loadLibrary(); }
    // 모델 선택을 바꾸면 단계 칩과 [더 깊게] 버튼이 보이는지도 바뀌어요
    if (S.view === 'reader') {
      applyReaderPrefs();
      renderPanel();
      if (S.draft) paintTierChips($('#cmp-tiers'), S.cmpTier, (t) => { S.cmpTier = t; });
    }
    syncUi.saved();
    checkSync();
    return r;
  };
  syncUi.setSave(save);

  m.querySelector('#set-save').onclick = async () => {
    try {
      await save();
      m.close();
      toast('설정을 저장했어요.');
    } catch (e) {
      toast(e.message, true);
    }
  };
  m.querySelector('#set-test').onclick = async () => {
    const out = m.querySelector('#set-test-result');
    const btn = m.querySelector('#set-test');
    out.className = 'test-result';
    out.textContent = '연결을 확인하는 중이에요… (최대 1분 정도 걸릴 수 있어요)';
    btn.disabled = true;
    try {
      await save();
      const r = await post('/api/test_ai');
      out.className = 'test-result ' + (r.ok ? 'ok' : 'bad');
      out.textContent = r.message;
    } catch (e) {
      out.className = 'test-result bad';
      out.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  };
}

// ------------------------------------------------------------------ 기기 간 동기화
let syncModalPaint = null; // 설정 창이 열려 있으면 동기화 상태를 새로 그려요

function syncLevel(st) {
  if (!st || !st.role || st.role === 'off') return null;
  if (['auth', 'clock', 'error'].includes(st.state)) return 'bad';
  if (st.last_sync && Date.now() / 1000 - st.last_sync < 300 && st.state !== 'offline') return 'ok';
  return 'idle';
}

function syncLine(st) {
  if (!st || st.role === 'off') return '';
  const bad = ['auth', 'clock', 'error', 'setup'].includes(st.state);
  if (st.syncing) return st.message && st.message.startsWith('교안') ? st.message : '동기화하는 중이에요…';
  if (bad) return st.message || '동기화하지 못했어요.';
  const last = st.last_sync ? `마지막 동기화: ${timeAgo(st.last_sync)}` : '';
  if (st.role === 'host') {
    return last ? `${last}${st.peer_name ? ' · ' + st.peer_name : ''}` : (st.message || '다른 기기가 접속하기를 기다리는 중이에요.');
  }
  if (st.state === 'offline') return [st.peer_name ? `${st.peer_name}에 연결되지 않음` : '기준 컴퓨터에 연결되지 않음', last].filter(Boolean).join(' · ');
  if (!last) return st.message || '아직 동기화하지 않았어요.';
  const files = (st.files_recv || st.files_sent) ? ` · 교안 받음 ${st.files_recv || 0} · 보냄 ${st.files_sent || 0}` : '';
  return `${last} · 받은 변경 ${st.recv || 0} · 보낸 변경 ${st.sent || 0}${files}${st.message ? ' · ' + st.message : ''}`;
}

function paintSyncDots() {
  const st = S.sync;
  const level = syncLevel(st);
  document.querySelectorAll('.sync-dot').forEach((el) => {
    el.classList.toggle('hidden', !level);
    el.classList.remove('ok', 'idle', 'bad');
    if (level) el.classList.add(level);
    el.classList.toggle('busy', !!(st && st.syncing));
    el.title = level ? `기기 간 동기화 (${st.role === 'host' ? '기준 컴퓨터' : '맞추기'})\n${syncLine(st)}` : '';
  });
}

async function checkSync() {
  try {
    applySyncStatus(await api('/api/sync/status'));
  } catch (e) { /* 다음에 다시 */ }
}

function applySyncStatus(st) {
  S.sync = st;
  paintSyncDots();
  if (syncModalPaint) syncModalPaint();
  if (S.dataVersion == null) S.dataVersion = st.data_version;
  else if (st.data_version !== S.dataVersion) {
    S.dataVersion = st.data_version;
    onRemoteChanges();
  }
}

// 다른 기기에서 받은 변경을 화면에 반영해요. 입력 중인 글자는 건드리지 않아요.
async function onRemoteChanges() {
  if (S.view === 'library') { loadLibrary(); return; }
  if (S.view !== 'reader' || !S.doc) return;
  await refreshPins();
  refreshMemoEditor();
  if (S.thread) {
    const id = S.thread.pin.id;
    if (!S.pins.some((p) => p.id === id)) {
      toast('다른 기기에서 삭제된 핀이에요.');
      backToList();
    } else {
      try {
        const r = await api('/api/pins/' + id);
        if (S.thread && S.thread.pin.id === id) {
          S.thread.messages = r.messages;
          S.thread.pin = Object.assign(S.thread.pin, r.pin);
          rerenderMessages(false);
        }
      } catch (e) {
        if (e.status === 404 && S.thread && S.thread.pin.id === id) {
          toast('다른 기기에서 삭제된 핀이에요.');
          backToList();
        }
      }
    }
  }
  if (S.noteMode) loadNotes();
}

function syncSectionHtml() {
  const s = S.settings;
  const st = S.sync || {};
  return `<div class="sync-sec">
    <label class="field-label">기기 간 동기화</label>
    <p class="hint" style="margin:-2px 0 10px">진도·핀·대화·요약 노트를 같은 와이파이의 두 컴퓨터끼리 맞춰요. 교안 PDF는 OneDrive로 맞춰 주세요.</p>
    <div class="seg seg3" id="set-sync-role">
      <label data-v="off"><span class="t">끄기</span><span class="d">이 컴퓨터만 써요.</span></label>
      <label data-v="host"><span class="t">이 컴퓨터가 기준 (맥미니)</span><span class="d">켜 두는 컴퓨터예요. 다른 기기의 접속을 받아요.</span></label>
      <label data-v="client"><span class="t">기준 컴퓨터와 맞추기 (그램)</span><span class="d">기준 컴퓨터가 보이면 자동으로 맞춰요.</span></label>
    </div>
    <div class="sub-fields hidden" id="set-sync-common">
      <label class="field-label" for="set-sync-name">이 기기 이름</label>
      <input class="input" id="set-sync-name" maxlength="40" value="${esc(s.device_name || '')}" placeholder="${esc(st.device_name || '')}">
    </div>
    <div class="sub-fields hidden" id="set-sync-host">
      <label class="field-label">이 컴퓨터의 주소</label>
      <div class="sync-addrs" id="sync-addrs"></div>
      <label class="field-label" for="set-sync-port">포트</label>
      <input class="input" id="set-sync-port" inputmode="numeric" style="width:120px" value="${esc(s.sync_port || 47321)}">
      <label class="field-label">동기화 키</label>
      <div class="field-row"><input class="input mono" id="sync-key-view" readonly>
        <button class="btn" id="sync-key-show">보기</button><button class="btn" id="sync-key-copy">복사</button>
        <button class="btn" id="sync-key-new">새로 만들기</button></div>
      <p class="hint">맞출 컴퓨터(그램)의 설정에 위 주소와 이 키를 입력하면 짝이 맺어져요.</p>
      <label class="field-label">연결된 기기</label>
      <div class="sync-peers" id="sync-peers"></div>
    </div>
    <div class="sub-fields hidden" id="set-sync-client">
      <label class="field-label" for="set-sync-addr">기준 컴퓨터 주소</label>
      <input class="input" id="set-sync-addr" spellcheck="false" autocomplete="off" value="${esc(s.sync_host || '')}"
        placeholder="예: 192.168.0.23 또는 맥미니이름.local">
      <label class="field-label" for="set-sync-key">동기화 키</label>
      <input class="input mono" id="set-sync-key" type="password" autocomplete="off" spellcheck="false"
        placeholder="${s.sync_key_set ? '저장된 키가 있어요. 바꾸려면 새로 입력' : '기준 컴퓨터 화면의 숫자 12자리 (예: 4829-1375-0614)'}">
      <div class="field-row" style="margin-top:12px">
        <button class="btn" id="sync-test">연결 테스트</button><button class="btn" id="sync-now">지금 동기화</button></div>
      <div class="test-result hidden" id="sync-test-result"></div>
    </div>
    <p class="sync-line" id="sync-line"></p>
  </div>`;
}

function bindSyncSection(m) {
  const q = (sel) => m.querySelector(sel);
  let role = S.settings.sync_role || 'off';
  let keyShown = false;
  let hostKey = '';
  let saveFn = null;

  const paintStatus = () => {
    if (!document.body.contains(m)) { syncModalPaint = null; return; }
    const st = S.sync || {};
    const line = q('#sync-line');
    line.textContent = st.role === role ? syncLine(st) : '';
    line.className = 'sync-line ' + (st.role === role ? (syncLevel(st) || '') : '');
    if (role !== 'host' || st.role !== 'host') return;
    const port = st.port || S.settings.sync_port || 47321;
    const list = (st.addresses || []).map((a) => `${a}:${port}`).concat(st.hostname ? [`${st.hostname}:${port}`] : []);
    q('#sync-addrs').innerHTML = list.length
      ? list.map((a) => `<div class="sync-addr"><code>${esc(a)}</code>
          <button class="btn ghost" data-copy="${esc(a)}">${icon('copy')} 복사</button></div>`).join('')
      : '<p class="hint" style="margin:0">주소를 찾지 못했어요. 와이파이에 연결되어 있는지 확인해 주세요.</p>';
    q('#sync-addrs').querySelectorAll('[data-copy]').forEach((b) => {
      b.onclick = async () => toast((await copyText(b.dataset.copy)) ? '주소를 복사했어요.' : '복사하지 못했어요.', false, 1600);
    });
    const peers = st.peers || [];
    q('#sync-peers').innerHTML = peers.length
      ? peers.map((p) => `<div class="sync-peer"><span>${esc(p.name)}</span>
          <span class="when">${p.last_sync ? '마지막 동기화 ' + timeAgo(p.last_sync) : '아직 동기화 안 함'}</span></div>`).join('')
      : '<p class="hint" style="margin:0">아직 연결된 기기가 없어요.</p>';
    q('#sync-key-view').value = keyShown ? hostKey : (st.key_set ? '••••-••••-••••-••••-••••' : '');
  };
  const paint = () => {
    q('#set-sync-role').querySelectorAll('label').forEach((l) => l.classList.toggle('on', l.dataset.v === role));
    q('#set-sync-common').classList.toggle('hidden', role === 'off');
    q('#set-sync-host').classList.toggle('hidden', role !== 'host');
    q('#set-sync-client').classList.toggle('hidden', role !== 'client');
    paintStatus();
  };
  syncModalPaint = paintStatus;

  // 역할은 고르는 즉시 저장해서 동기화 서버/루프를 바로 켜고 꺼요
  q('#set-sync-role').querySelectorAll('label').forEach((l) => {
    l.onclick = async (e) => {
      e.preventDefault();
      if (l.dataset.v === role) return;
      role = l.dataset.v;
      paint();
      try {
        const r = await post('/api/settings', { sync_role: role });
        S.settings = r.settings;
        if (role === 'host' && !r.settings.sync_key_set) {
          hostKey = (await post('/api/sync/new_key')).key;
          S.settings.sync_key_set = true;
        }
        await checkSync();
        paint();
      } catch (err) {
        toast(err.message, true);
      }
    };
  });

  const fetchKey = async () => {
    if (!hostKey) hostKey = (await api('/api/sync/key')).key || '';
    return hostKey;
  };
  q('#sync-key-show').onclick = async () => {
    keyShown = !keyShown;
    if (keyShown) await fetchKey().catch(() => '');
    q('#sync-key-show').textContent = keyShown ? '숨기기' : '보기';
    paintStatus();
  };
  q('#sync-key-copy').onclick = async () => {
    const k = await fetchKey().catch(() => '');
    const ok = !!k && (await copyText(k));
    toast(ok ? '동기화 키를 복사했어요.' : '복사하지 못했어요.', !ok, 1800);
  };
  q('#sync-key-new').onclick = async () => {
    const ok = await confirmDialog('새 키를 만들면 지금 연결된 기기는 새 키를 입력할 때까지 동기화되지 않아요. 새로 만들까요?',
      '새로 만들기', true);
    if (!ok) return;
    try {
      hostKey = (await post('/api/sync/new_key')).key;
      keyShown = true;
      q('#sync-key-show').textContent = '숨기기';
      await checkSync();
      paintStatus();
      toast('새 동기화 키를 만들었어요.');
    } catch (e) {
      toast(e.message, true);
    }
  };

  const result = (cls, text) => {
    const out = q('#sync-test-result');
    out.className = 'test-result ' + cls;
    out.textContent = text;
  };
  q('#sync-test').onclick = async () => {
    const btn = q('#sync-test');
    btn.disabled = true;
    result('', '연결을 확인하는 중이에요…');
    const body = { host: q('#set-sync-addr').value.trim() };
    const k = q('#set-sync-key').value.trim();
    if (k) body.key = k;
    try {
      const r = await post('/api/sync/test', body);
      result(r.ok ? 'ok' : 'bad', r.message);
    } catch (e) {
      result('bad', e.message);
    } finally {
      btn.disabled = false;
    }
  };
  q('#sync-now').onclick = async () => {
    const btn = q('#sync-now');
    btn.disabled = true;
    result('', '동기화하는 중이에요… (처음에는 조금 걸릴 수 있어요)');
    try {
      if (saveFn) await saveFn();
      S.sync = Object.assign({}, S.sync, { syncing: true });
      paintSyncDots();
      const r = await post('/api/sync/now');
      const res = r.result || {};
      applySyncStatus(r);
      if (res.ok) result(res.files_note ? 'bad' : 'ok', `${res.peer_name || '기준 컴퓨터'}와 맞췄어요. 받은 변경 ${res.recv} · 보낸 변경 ${res.sent}`
        + ` · 교안 받음 ${res.files_recv || 0} · 보냄 ${res.files_sent || 0}${res.files_note ? ' (' + res.files_note + ')' : ''}`);
      else result('bad', res.message || '동기화하지 못했어요.');
    } catch (e) {
      result('bad', e.message);
      checkSync();
    } finally {
      btn.disabled = false;
    }
  };

  paint();
  checkSync();
  return {
    payload() {
      const p = { device_name: q('#set-sync-name').value.trim() };
      if (role === 'host') p.sync_port = parseInt(q('#set-sync-port').value, 10) || 47321;
      if (role === 'client') {
        p.sync_host = q('#set-sync-addr').value.trim();
        const k = q('#set-sync-key').value.trim();
        if (k) p.sync_key = k;
      }
      return p;
    },
    saved() {
      const k = q('#set-sync-key');
      if (k.value) { k.value = ''; k.placeholder = '저장된 키가 있어요. 바꾸려면 새로 입력'; }
    },
    setSave(fn) { saveFn = fn; },
  };
}

// ------------------------------------------------------------------ 시작
function bindGlobal() {
  hydrateIcons();
  $('#setup-browse').onclick = async () => {
    const p = await chooseFolder($('#setup-path').value);
    if (p) $('#setup-path').value = p;
  };
  $('#setup-go').onclick = setupGo;
  $('#setup-path').addEventListener('keydown', (e) => { if (e.key === 'Enter') setupGo(); });

  $('#lib-main').addEventListener('click', (e) => {
    const t = e.target;
    const menu = t.closest('.card-menu');
    if (menu) { openCardMenu(menu); return; }
    const act = t.closest('[data-act]');
    if (act) {
      if (act.dataset.act === 'new-folder') newFolderDialog();
      else if (act.dataset.act === 'add-pdf') addPdfs();
      else if (act.dataset.act === 'up') folderUp();
      return;
    }
    const crumb = t.closest('[data-crumb]');
    if (crumb) { enterFolder(crumb.dataset.crumb); return; }
    const fc = t.closest('.folder-card[data-folder]');
    if (fc) { enterFolder(fc.dataset.folder); return; }
    const card = t.closest('.doc-card');
    if (card) openDoc(card.dataset.id);
  });
  $('#lib-main').addEventListener('keydown', (e) => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.classList.contains('doc-card')) {
      e.preventDefault();
      openDoc(e.target.dataset.id);
    }
  });
  $('#lib-main').addEventListener('scroll', closeMenu);
  document.addEventListener('pointerdown', (e) => {
    if (!e.target.closest('#pop-menu') && !e.target.closest('.card-menu') && !e.target.closest('#rd-pins')) closeMenu();
    // 메모장 밖을 누르면 닫아요. 페이지 위(#stage)는 bindReader 에서 처리해요
    if (S.memoEd && !e.target.closest('#memo-editor, #modal-root, #toast-root, #stage')) closeMemoEditor();
  }, true);
  $('#lib-search').addEventListener('input', (e) => { S.search = e.target.value; renderLibrary(); });
  $('#lib-new-folder').onclick = newFolderDialog;
  $('#lib-add-pdf').onclick = addPdfs;
  $('#lib-refresh').onclick = () => { loadLibrary(); toast('목록을 새로 불러왔어요.', false, 1600); };
  $('#lib-settings').onclick = openSettings;
  $('#lib-path').onclick = () => post('/api/open_folder', { which: 'library', sub: S.folder }).catch((e) => toast(e.message, true));
  bindDrop();
  bindCardDrag();

  // 요약 노트 안의 쪽 표시를 누르면 그 페이지로 가요
  $('#panel').addEventListener('click', (e) => {
    const pl = e.target.closest('.page-link');
    if (pl) goTo(+pl.dataset.page - 1);
  });

  bindReader();
  document.addEventListener('keydown', onKeyDown);
  window.addEventListener('resize', () => {
    requestLayout();
    if (S.thread) setCrop($('#th-crop'), S.thread.pin.page, S.thread.pin.x, S.thread.pin.y);
  });
  window.addEventListener('focus', () => {
    if (S.view === 'library') loadLibrary();
    checkSync();
  });
  document.querySelectorAll('.sync-dot').forEach((el) => { el.onclick = openSettings; });
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href]');
    if (!a) return;
    e.preventDefault();
    if (/^https?:/.test(a.getAttribute('href'))) post('/api/open_url', { url: a.getAttribute('href') }).catch(() => {});
  });
  window.addEventListener('blur', () => { if (S.memoEd) saveMemo(S.memoEd); });
  window.addEventListener('beforeunload', () => { flushProgress(); closeMemoEditor(); });
}

// ------------------------------------------------------------------ 업데이트 알림
const UPD = { info: null, dismissed: '', phase: '', note: '' }; // phase: '' | 'pulling' | 'restarting'

async function checkUpdate() {
  try {
    UPD.info = await api('/api/update');
    paintUpdate();
  } catch (e) { /* 다음에 다시 */ }
}

function updKey(i) {
  return [i.latest || '', i.behind || 0, i.peer_version || '', i.updated ? 'u' : ''].join(':');
}

function paintUpdate() {
  let card = $('#update-card');
  const i = UPD.info;
  const want = i && (UPD.phase || ((i.updated || i.available || i.peer_version) && UPD.dismissed !== updKey(i)));
  if (!want) { if (card) card.remove(); return; }
  if (!card) {
    card = document.createElement('div');
    card.id = 'update-card';
    card.className = 'update-card';
    document.body.appendChild(card);
  }
  let title;
  let text;
  let btns = '';
  if (UPD.phase === 'pulling') {
    title = '업데이트를 받는 중…';
    text = '잠시만 기다려 주세요.';
  } else if (UPD.phase === 'restarting') {
    title = '다시 켜는 중…';
    text = '곧 새 버전으로 다시 열려요.';
  } else if (i.updated) {
    title = '업데이트를 받았어요';
    if (i.native) {
      text = UPD.note || '앱을 다시 켜면 새 버전이 적용돼요.';
      btns = '<button class="btn primary" id="upd-restart">지금 다시 켜기</button><button class="btn ghost" id="upd-later">나중에</button>';
    } else {
      text = '앱을 닫고 다시 켜면 새 버전이 적용돼요.';
      btns = '<button class="btn ghost" id="upd-later">닫기</button>';
    }
  } else if (i.available) {
    title = '새 버전이 있어요' + (i.latest && i.latest !== i.current ? ` (${i.current} → ${i.latest})` : '');
    text = i.can_update
      ? '[업데이트]를 누르면 GitHub에서 받아요. 핀과 대화는 그대로예요.'
      : 'git으로 설치하지 않아서 자동 업데이트는 안 돼요. GitHub에서 새 파일을 받아 주세요.';
    if (i.can_update) btns = '<button class="btn primary" id="upd-go">업데이트</button>';
    btns += '<button class="btn ghost" id="upd-later">나중에</button>';
  } else {
    title = `${i.peer_name || '다른 컴퓨터'}에 새 버전이 있어요`;
    text = `${i.peer_name || '다른 컴퓨터'}: ${i.peer_version}, 이 컴퓨터: ${i.current}. GitHub에 올라왔는지 확인해 볼까요?\n0.4.x에서는 메모 핀이 질문 없는 핀으로 보여요. 두 컴퓨터를 모두 새 버전으로 올려 주세요.`;
    btns = '<button class="btn" id="upd-check">확인</button><button class="btn ghost" id="upd-later">나중에</button>';
  }
  const busy = UPD.phase ? '<span class="spinner small"></span>' : '';
  card.innerHTML = `<div class="upd-title">${busy}${esc(title)}</div><div class="upd-text">${esc(text)}</div>
    ${btns ? `<div class="upd-btns">${btns}</div>` : ''}`;
  const on = (id, fn) => { const b = $('#' + id); if (b) b.onclick = fn; };
  on('upd-go', startUpdate);
  on('upd-restart', restartApp);
  on('upd-later', () => { UPD.dismissed = updKey(i); paintUpdate(); });
  on('upd-check', async () => {
    try { UPD.info = await post('/api/update/check'); } catch (e) { toast(e.message, true); }
    if (UPD.info && !UPD.info.available && !UPD.info.updated) {
      toast(UPD.info.error ? UPD.info.error : '아직 GitHub에는 새 버전이 없어요. 그 컴퓨터에서 먼저 올려야 해요.', !!UPD.info.error, 6000);
      UPD.dismissed = updKey(UPD.info);
    }
    paintUpdate();
  });
}

async function startUpdate() {
  UPD.phase = 'pulling';
  paintUpdate();
  try {
    const r = await post('/api/update/apply');
    if (!r.ok) toast(r.message, true, 10000);
    else UPD.note = r.message;
    UPD.info = await api('/api/update');
  } catch (e) {
    toast(e.message, true);
  }
  UPD.phase = '';
  paintUpdate();
}

async function restartApp() {
  if (Object.keys(S.jobs).length) {
    const ok = await confirmDialog('아직 진행 중인 답변이나 검토가 있어요. 다시 켜면 멈춰요. 그래도 다시 켤까요?', '다시 켜기');
    if (!ok) return;
  }
  await closeMemoEditor();
  UPD.phase = 'restarting';
  paintUpdate();
  try {
    const r = await post('/api/update/restart');
    if (!r.ok) { UPD.phase = ''; toast(r.message, true, 6000); paintUpdate(); }
  } catch (e) { /* 창이 닫히는 중이에요 */ }
}

async function boot() {
  const params = new URLSearchParams(location.search);
  const t = params.get('t');
  if (t) {
    S.token = t;
    try { sessionStorage.setItem('sp_token', t); } catch (e) { /* 무시 */ }
    history.replaceState(null, '', '/');
  } else {
    try { S.token = sessionStorage.getItem('sp_token') || ''; } catch (e) { S.token = ''; }
  }
  bindGlobal();
  try {
    S.state = await api('/api/state');
  } catch (e) {
    document.body.innerHTML = `<div class="empty" style="margin-top:20vh"><div class="big">앱을 시작하지 못했어요</div>
      <div>${esc(e.message)}</div><div class="hint">앱을 닫고 다시 실행해 주세요.</div></div>`;
    return;
  }
  applySettings(S.state.settings);
  S.native = !!S.state.native;
  if (!S.native) {
    const beat = () => post('/api/heartbeat').catch(() => {});
    beat();
    setInterval(beat, 10000);
  }
  // 다른 기기에서 받은 변경이 있는지 15초마다 확인해요
  S.dataVersion = S.state.data_version;
  checkSync();
  setInterval(checkSync, 15000);
  // 새 버전이 있는지 (서버가 GitHub를 확인한 결과를) 가끔 물어봐요
  setTimeout(checkUpdate, 8000);
  setTimeout(checkUpdate, 30000);
  setInterval(checkUpdate, 10 * 60 * 1000);
  if (S.state.needs_setup) showSetup();
  else showLibrary();
}

boot();
