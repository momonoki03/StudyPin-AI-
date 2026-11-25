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
  libRoot: '',
  libError: null,
  search: '',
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
  draft: null,
  pageSrc: '',
};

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

// ------------------------------------------------------------------ 공통 UI
function toast(msg, bad = false, ms = 3600) {
  const el = document.createElement('div');
  el.className = 'toast' + (bad ? ' bad' : '');
  el.textContent = msg;
  $('#toast-root').appendChild(el);
  setTimeout(() => el.remove(), ms);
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

function applySettings(s) {
  S.settings = s;
  S.fit = s.fit_mode || 'page';
  S.split = s.split || 0.8;
  S.panelHidden = !!s.panel_hidden;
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
    S.libRoot = r.root || '';
    S.libError = r.ok ? null : r.error;
  } catch (e) {
    S.libError = e.message;
  }
  if (S.view === 'library') renderLibrary();
}

function docCard(d) {
  const pages = d.pages || 0;
  const pct = d.opened_at && pages ? Math.min(100, Math.round(((d.max_page || 0) + 1) / pages * 100)) : 0;
  const thumb = d.error
    ? `<div class="thumb err" title="${esc(d.error)}">열 수 없는 PDF예요<br>(암호가 걸렸거나 손상된 파일)</div>`
    : `<div class="thumb"><img loading="lazy" src="${pageUrl(d.id, 0, 480)}" alt=""></div>`;
  const foot = d.opened_at
    ? `${(d.last_page || 0) + 1}쪽부터 이어 보기 · ${timeAgo(d.opened_at)}`
    : '아직 열어 보지 않았어요';
  return `<button class="doc-card" data-id="${esc(d.id)}" title="${esc(d.file)}">${thumb}
    <div class="doc-info">
      <div class="doc-title">${esc(d.name)}</div>
      <div class="doc-meta"><span>${pages}쪽</span>${d.pins ? `<span>· 핀 ${d.pins}개</span>` : ''}
        ${d.pins_open ? `<span class="badge">미해결 ${d.pins_open}</span>` : ''}</div>
      <div class="progress"><div style="width:${pct}%"></div></div>
      <div class="doc-foot">${foot}</div>
    </div></button>`;
}

function libSection(title, docs) {
  return `<div class="lib-section"><h2>${esc(title)}<span class="count">${docs.length}</span></h2>
    <div class="doc-grid">${docs.map(docCard).join('')}</div></div>`;
}

function renderLibrary() {
  const root = S.libRoot || S.settings.library_dir || '';
  $('#lib-path').innerHTML = icon('folder') + `<span>${esc(root)}</span>`;
  const main = $('#lib-main');
  if (S.libError) {
    main.innerHTML = `<div class="empty"><img class="empty-ill" src="/static/icon.svg" alt="">
      <div class="big">PDF 폴더를 열 수 없어요</div><div>${esc(S.libError)}</div>
      <button class="btn primary" id="lib-fix">폴더 다시 고르기</button></div>`;
    $('#lib-fix').onclick = () => showSetup();
    return;
  }
  if (!S.docs.length) {
    main.innerHTML = `<div class="empty"><img class="empty-ill" src="/static/icon.svg" alt="">
      <div class="big">아직 PDF가 없어요</div>
      <div>아래 폴더에 교안 PDF를 넣으면 여기에 자동으로 나타나요.<br><b>${esc(root)}</b></div>
      <button class="btn primary" id="lib-open-empty">${icon('folder')} 폴더 열기</button></div>`;
    $('#lib-open-empty').onclick = () => post('/api/open_folder', { which: 'library' }).catch((e) => toast(e.message, true));
    return;
  }
  const q = S.search.trim().toLowerCase();
  const docs = q ? S.docs.filter((d) => (d.name + ' ' + d.folder).toLowerCase().includes(q)) : S.docs;
  let html = '';
  if (!q) {
    const recent = S.docs.filter((d) => d.opened_at).sort((a, b) => b.opened_at - a.opened_at).slice(0, 4);
    if (recent.length) html += libSection('최근 본 교안', recent);
  }
  const groups = new Map();
  docs.forEach((d) => {
    const k = d.folder || '';
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(d);
  });
  const keys = [...groups.keys()].sort((a, b) => (a === '' ? -1 : b === '' ? 1 : a.localeCompare(b, 'ko', { numeric: true })));
  keys.forEach((k) => {
    const list = groups.get(k).sort((a, b) => a.name.localeCompare(b.name, 'ko', { numeric: true }));
    html += libSection(k || (keys.length > 1 ? '폴더 바로 아래' : '모든 교안'), list);
  });
  if (!docs.length) html = '<div class="empty"><div class="big">검색 결과가 없어요</div></div>';
  main.innerHTML = html;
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
  S.page = Math.min(r.last_page || 0, r.pages.length - 1);
  S.pins.forEach((p) => { if (p.running && p.job_id) trackJob(p.job_id, p.id); });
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
}

function applyReaderPrefs() {
  const view = $('#view-reader');
  view.style.setProperty('--split', (S.split * 100).toFixed(2) + '%');
  view.classList.toggle('panel-hidden', S.panelHidden);
  $('#rd-panel').classList.toggle('on', !S.panelHidden);
  const stage = $('#stage');
  stage.classList.toggle('fit-page', S.fit === 'page');
  stage.classList.toggle('fit-width', S.fit === 'width');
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
  if (!S.selected) renderPanel();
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
  let html = S.pins.filter((p) => p.page === S.page).map((p) => {
    const cls = ['pin'];
    if (p.status === 'resolved') cls.push('resolved');
    if (p.id === S.selected) cls.push('selected');
    if (isRunning(p.id)) cls.push('running');
    return `<button class="${cls.join(' ')}" data-pin="${p.id}" style="left:${p.x * 100}%;top:${p.y * 100}%"
      title="${esc(p.title)}">${p.num}</button>`;
  }).join('');
  if (S.draft && S.draft.page === S.page) {
    html += `<div class="pin draft" style="left:${S.draft.x * 100}%;top:${S.draft.y * 100}%"></div>`;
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
function openComposer(x, y, cx, cy) {
  S.draft = { page: S.page, x, y };
  renderPins();
  const c = $('#composer');
  c.classList.remove('hidden');
  $('#cmp-page').textContent = S.page + 1;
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
    const r = await post('/api/pins', { doc_id: S.doc.id, page: d.page, x: d.x, y: d.y, question: q });
    ta.value = '';
    S.draft = null;
    $('#composer').classList.add('hidden');
    S.pins.push(r.pin);
    trackJob(r.job_id, r.pin.id);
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

// ------------------------------------------------------------------ 오른쪽 대화창
function renderPanel() {
  if (S.view !== 'reader') return;
  const panel = $('#panel');
  if (S.selected && S.thread) renderThread(panel);
  else renderPinList(panel);
}

function pinMeta(p) {
  if (isRunning(p.id)) return '<span class="live">답변 작성 중…</span>';
  const parts = [];
  if (S.errors[p.id]) parts.push('<span class="warn">답변 실패</span>');
  else if (!p.answered) parts.push('<span class="warn">답변 없음</span>');
  else parts.push(`질문 ${Math.max(1, Math.ceil(p.msg_count / 2))}개`);
  if (p.status === 'resolved') parts.push('해결됨');
  return parts.join(' · ');
}

function renderPinList(panel) {
  const all = S.pins;
  const pins = S.onlyOpen ? all.filter((p) => p.status !== 'resolved') : all;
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
        list.map((p) => `<button class="pin-item ${p.status === 'resolved' ? 'resolved' : ''}" data-pin="${p.id}">
          <span class="pin-badge">${p.num}</span>
          <span class="pin-item-main"><span class="pin-item-title">${esc(p.title)}</span>
          <span class="pin-item-meta">${pinMeta(p)}</span></span></button>`).join('') + '</div>';
    });
  }
  panel.innerHTML = `<div class="panel-head"><div class="panel-title">질문 핀<span class="count">${all.length}</span></div>
    <span class="spacer"></span>
    ${all.length ? `<label class="filter"><input type="checkbox" id="flt-open" ${S.onlyOpen ? 'checked' : ''}>미해결만</label>` : ''}
    </div><div class="panel-body"><div class="pin-list">${body}</div></div>`;
  const flt = $('#flt-open');
  if (flt) flt.onchange = () => { S.onlyOpen = flt.checked; renderPanel(); };
  panel.querySelectorAll('.pin-item').forEach((b) => { b.onclick = () => selectPin(+b.dataset.pin); });
  const curGroup = panel.querySelector(`.pin-group[data-page="${S.page}"]`);
  if (curGroup) curGroup.scrollIntoView({ block: 'nearest' });
}

async function selectPin(id) {
  const pin = S.pins.find((p) => p.id === id);
  if (!pin) return;
  closeComposer();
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
  renderPins();
  renderPanel();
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
  let html = t.messages.map((m) => (m.role === 'user'
    ? `<div class="msg user"><div class="bubble">${esc(m.content)}</div></div>`
    : `<div class="msg ai"><div class="md">${renderMarkdown(m.content)}</div></div>`)).join('');
  const jobId = S.pinJob[p.id];
  if (jobId) {
    html += liveHtml(S.jobs[jobId]);
  } else if (t.messages.length && t.messages[t.messages.length - 1].role === 'user') {
    const err = S.errors[p.id] || '이 질문에 대한 답변을 받지 못했어요.';
    html += `<div class="msg-error">${esc(err)}<div><button class="btn" id="th-retry">${icon('refresh')} 다시 시도</button></div></div>`;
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
    </div>`;
  setCrop($('#th-crop'), p.page, p.x, p.y);
  $('#th-back').onclick = backToList;
  $('#th-resolve').onclick = toggleResolved;
  $('#th-delete').onclick = deletePin;
  $('#th-crop').onclick = () => { if (S.page !== p.page) goTo(p.page); };
  const ta = $('#th-text');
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
    const r = await post(`/api/pins/${p.id}/ask`, { question: q });
    ta.value = '';
    autoGrow(ta);
    if (S.thread && S.thread.pin.id === p.id && S.thread.messages) S.thread.messages.push(r.message);
    delete S.errors[p.id];
    p.status = 'open';
    replacePin({ id: p.id, status: 'open', answered: false, msg_count: (p.msg_count || 0) + 1 });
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
      try {
        j = await api('/api/jobs/' + id);
      } catch (e) {
        if (e.status === 404 || e.status === 0) finishJob(id, { status: 'error', error: e.message });
        return;
      }
      const rec = S.jobs[id];
      if (!rec) return;
      rec.text = j.text || '';
      rec.note = j.note || '';
      if (j.status === 'running') updateLive(rec.pinId);
      else finishJob(id, j);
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
      S.thread.messages.push({ id: snap.message_id, role: 'assistant', content: snap.text });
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
    if (S.thread) {
      const p = S.pins.find((x) => x.id === S.thread.pin.id);
      if (p) S.thread.pin = Object.assign(S.thread.pin, p);
    }
    renderPins();
    if (!S.selected) renderPanel();
  } catch (e) { /* 다음에 다시 */ }
}

// ------------------------------------------------------------------ 화면 조작
function setPanelHidden(hidden) {
  S.panelHidden = hidden;
  applyReaderPrefs();
  layoutPage(0);
  saveSettingsQuiet({ panel_hidden: hidden });
  if (!hidden) renderPanel();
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
    down = { x: e.clientX, y: e.clientY, t: performance.now(), type: e.pointerType, target: e.target };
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
    if (!t.closest('#page-wrap')) { closeComposer(); return; }
    const rect = $('#page-wrap').getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    openComposer(x, y, e.clientX, e.clientY);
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
  cmp.addEventListener('input', () => { autoGrow(cmp, 200); updateComposerSend(); });
  cmp.addEventListener('keydown', (e) => {
    if (isSendKey(e)) { e.preventDefault(); sendComposer(); }
  });
  $('#cmp-send').onclick = sendComposer;
  $('#cmp-cancel').onclick = () => closeComposer(true);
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
  if ($('#modal-root').children.length) return;
  const tag = (e.target.tagName || '').toLowerCase();
  const typing = tag === 'textarea' || tag === 'input' || tag === 'select' || e.target.isContentEditable;
  if (S.view !== 'reader') {
    if (e.key === '/' && !typing && S.view === 'library') { e.preventDefault(); $('#lib-search').focus(); }
    return;
  }
  if (e.key === 'Escape') {
    if (!$('#composer').classList.contains('hidden')) { closeComposer(); return; }
    if (typing) { e.target.blur(); return; }
    if (S.selected) { backToList(); return; }
    return;
  }
  if (e.key === 'F11' && S.native) { e.preventDefault(); toggleFullscreen(); return; }
  if (typing || e.altKey || e.ctrlKey || e.metaKey) return;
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
    </div>

    <div class="sub-fields" id="set-cc">
      <label class="field-label" for="set-cc-path">Claude Code 실행 파일</label>
      <input class="input" id="set-cc-path" value="${esc(s.claude_path || '')}" spellcheck="false"
        placeholder="${esc(detected ? '자동으로 찾았어요: ' + detected : '찾지 못했어요. 경로를 직접 입력해 주세요')}">
      <p class="hint">${detected ? '비워 두면 자동으로 찾은 경로를 써요.' : 'Claude Code를 설치한 뒤 앱을 다시 켜거나, claude.exe 경로를 입력해 주세요.'}</p>
      <label class="field-label" for="set-cc-model">모델</label>
      <select class="input" id="set-cc-model">${(st.claude_models || ['']).map((v) =>
        `<option value="${esc(v)}" ${s.claude_model === v ? 'selected' : ''}>${v ? esc(v) : 'Claude Code 기본값'}</option>`).join('')}</select>
    </div>

    <div class="sub-fields" id="set-api">
      <label class="field-label" for="set-api-key">API 키</label>
      <input class="input" id="set-api-key" type="password" autocomplete="off" spellcheck="false"
        placeholder="${s.api_key_set ? '저장된 키가 있어요 (' + esc(s.api_key_hint) + '). 바꾸려면 새로 입력' : 'sk-ant-로 시작하는 키'}">
      ${s.api_key_set ? '<button class="btn ghost" id="set-api-clear" style="margin-top:6px">저장된 키 지우기</button>' : ''}
      <p class="hint">키는 이 컴퓨터의 데이터 폴더에만 저장돼요.</p>
      <label class="field-label" for="set-api-model">모델</label>
      <input class="input" id="set-api-model" list="api-models" value="${esc(s.api_model || '')}" spellcheck="false">
      <datalist id="api-models">${(st.api_models || []).map((v) => `<option value="${esc(v)}">`).join('')}</datalist>
    </div>

    <label class="field-label" for="set-custom">답변 스타일 추가 지시 (선택)</label>
    <textarea class="input" id="set-custom" rows="3"
      placeholder="예: 비유를 많이 들어 주세요. 시험에 나올 만한 포인트도 짚어 주세요.">${esc(s.custom_instructions || '')}</textarea>

    <div class="field-row" style="margin-top:16px;align-items:center">
      <button class="btn" id="set-test">저장하고 연결 테스트</button>
      <span class="hint" style="margin:0">짧은 답이 오면 연결된 거예요.</span>
    </div>
    <div class="test-result hidden" id="set-test-result"></div>
    <div class="data-row">핀·대화·진도 저장 위치: ${esc(st.data_dir || '')}
      <button class="btn ghost" id="set-open-data">열기</button></div>
    <div class="modal-actions"><button class="btn ghost" id="set-cancel">닫기</button>
      <button class="btn primary" id="set-save">저장</button></div>
  </div>`);

  let backend = s.backend || 'claude_code';
  let clearKey = false;
  const seg = m.querySelector('#set-backend');
  const paint = () => {
    seg.querySelectorAll('label').forEach((l) => l.classList.toggle('on', l.dataset.v === backend));
    m.querySelector('#set-cc').classList.toggle('hidden', backend !== 'claude_code');
    m.querySelector('#set-api').classList.toggle('hidden', backend !== 'api');
  };
  seg.querySelectorAll('label').forEach((l) => { l.onclick = (e) => { e.preventDefault(); backend = l.dataset.v; paint(); }; });
  paint();

  m.querySelector('#set-lib-browse').onclick = async () => {
    const p = await chooseFolder(m.querySelector('#set-lib').value);
    if (p) m.querySelector('#set-lib').value = p;
  };
  const clr = m.querySelector('#set-api-clear');
  if (clr) clr.onclick = () => { clearKey = true; clr.textContent = '저장하면 키가 지워져요'; clr.disabled = true; };
  m.querySelector('#set-open-data').onclick = () => post('/api/open_folder', { which: 'data' }).catch((e) => toast(e.message, true));
  m.querySelector('#set-cancel').onclick = () => m.close();

  const save = async () => {
    const payload = {
      backend,
      claude_path: m.querySelector('#set-cc-path').value.trim(),
      claude_model: m.querySelector('#set-cc-model').value,
      api_model: m.querySelector('#set-api-model').value.trim(),
      custom_instructions: m.querySelector('#set-custom').value,
    };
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
    return r;
  };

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
    const card = e.target.closest('.doc-card');
    if (card) openDoc(card.dataset.id);
  });
  $('#lib-search').addEventListener('input', (e) => { S.search = e.target.value; renderLibrary(); });
  $('#lib-refresh').onclick = () => { loadLibrary(); toast('목록을 새로 불러왔어요.', false, 1600); };
  $('#lib-settings').onclick = openSettings;
  $('#lib-path').onclick = () => post('/api/open_folder', { which: 'library' }).catch((e) => toast(e.message, true));

  bindReader();
  document.addEventListener('keydown', onKeyDown);
  window.addEventListener('resize', () => {
    requestLayout();
    if (S.thread) setCrop($('#th-crop'), S.thread.pin.page, S.thread.pin.x, S.thread.pin.y);
  });
  window.addEventListener('focus', () => { if (S.view === 'library') loadLibrary(); });
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href]');
    if (!a) return;
    e.preventDefault();
    if (/^https?:/.test(a.getAttribute('href'))) post('/api/open_url', { url: a.getAttribute('href') }).catch(() => {});
  });
  window.addEventListener('beforeunload', flushProgress);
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
  if (S.state.needs_setup) showSetup();
  else showLibrary();
}

boot();
