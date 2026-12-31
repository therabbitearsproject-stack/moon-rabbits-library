// Storage, links and barcode lookup for the site.
// A library is opened by the secret key in its link (#k=...). This device remembers
// the keys it has opened. Nothing here can list or guess other libraries.
{
const { url, key: apiKey } = window.MOON, STORE = 'moonlib:keys', HEX = /^[0-9a-f]{32}$/;
const libs = new Map();            // id -> {key, rev, edit, view, name, members, created, items}
const listeners = { libraries: [], items: [] };
let keys = [], loaded = false, notice = null;
try { keys = JSON.parse(localStorage.getItem(STORE) || '[]').filter(k => HEX.test(k)) } catch {}
const remember = () => { try { localStorage.setItem(STORE, JSON.stringify(keys)) } catch {} };

async function rpc(fn, args) {
  let r;
  try {
    r = await fetch(`${url}/rest/v1/rpc/${fn}`, { method: 'POST', headers: { apikey: apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify(args), signal: AbortSignal.timeout(20000) });
  } catch { throw { code: 'unavailable' } }
  if (r.ok) return r.status === 204 ? null : r.json();
  const e = await r.json().catch(() => ({}));
  throw { code: e.code === '54000' ? 'quota_exceeded' : r.status >= 500 || r.status === 429 ? 'unavailable' : 'refused', message: e.message };
}
// One change at a time, so a refresh never undoes a change that is still on its way
let chain = Promise.resolve();
const lock = f => { const p = chain.then(f); chain = p.catch(() => {}); return p };

const snap = docs => ({ docs: docs.map(([id, b]) => ({ id, exists: true, data: () => b })), metadata: { fromCache: !loaded } });
function emit(k) {
  const s = k === 'libraries'
    ? snap([...libs].map(([id, l]) => [id, { name: l.name, members: l.members, created: l.created, readOnly: !l.edit }]))
    : snap([...libs].flatMap(([id, l]) => Object.entries(l.items).map(([i, d]) => [i, { ...d, lib: id }])));
  listeners[k].forEach(f => f(s));
}
const emitAll = () => { emit('libraries'); emit('items') };

async function open(key) {
  const old = [...libs.values()].find(l => l.key === key);
  const r = await rpc('open_library', { p_key: key, p_rev: old?.rev || 0 });
  if (!r) return false;
  const twin = libs.get(r.id);
  if (twin && twin.key !== key) {          // two links to one library: keep the one that can edit
    const drop = r.edit && !twin.edit ? twin.key : key;
    keys = keys.filter(k => k !== drop); remember();
    if (drop === key) return true;
  }
  if (old && !r.items && old.rev === r.rev) return true;
  libs.set(r.id, { key, rev: r.rev, edit: r.edit, view: r.view_key || key, name: r.name, members: r.members, created: r.created, items: r.items || old?.items || {} });
  return true;
}
const refresh = () => lock(async () => {
  let ok = true;
  for (const k of [...keys]) try {
    if (!await open(k)) {
      const l = [...libs].find(([, l]) => l.key === k);
      if (l) libs.delete(l[0]);
      keys = keys.filter(x => x !== k); remember();
      notice?.(l ? `The link to ${l[1].name} has been replaced. Ask for the new one.` : 'That library link does not work. It may have been replaced, or part of it is missing.');
    }
  } catch { ok = false }
  if (ok) loaded = true;
  emitAll();
});
function fromAddress() {
  const m = location.hash.match(/^#k=(.*)$/);
  if (!m) return false;
  const k = m[1].trim().toLowerCase();
  if (!HEX.test(k)) { setTimeout(() => notice?.('That library link is incomplete. Copy the whole link and try again.')); return false }
  if (keys.includes(k)) return false;
  keys.push(k); remember(); return true;
}
const holder = id => [...libs.values()].find(l => id in l.items);
const canEdit = l => { if (!l?.edit) throw { code: 'refused' }; return l };

const items = {
  doc: (id = crypto.randomUUID()) => ({
    id,
    set: b => lock(() => put({ [id]: b })),
    update: b => lock(async () => {
      const l = holder(id); if (!l) throw { code: 'refused' };
      await put({ [id]: { lib: idOf(l), ...l.items[id], ...b } });
    }),
    delete: () => lock(async () => {
      const l = holder(id); if (!l) return;
      await rpc('delete_item', { p_key: canEdit(l).key, p_id: id }); delete l.items[id]; emit('items');
    })
  })
};
const idOf = l => [...libs].find(([, x]) => x === l)[0];
async function put(all) {
  const by = new Map();
  for (const [id, b] of Object.entries(all)) { const { lib, ...d } = b, l = canEdit(libs.get(lib)); if (!by.has(l)) by.set(l, {}); by.get(l)[id] = d }
  for (const [l, set] of by) {
    await rpc('put_items', { p_key: l.key, p_items: set });
    for (const id in set) {                // moved here from another library
      const from = [...libs.values()].find(x => x !== l && id in x.items);
      if (from) { await rpc('delete_item', { p_key: canEdit(from).key, p_id: id }); delete from.items[id] }
    }
    Object.assign(l.items, set);
  }
  emit('items');
}
const libraries = {
  doc: id => ({
    set: b => lock(async () => {
      const l = libs.get(id);
      if (l) { await rpc('save_library', { p_key: canEdit(l).key, p_name: b.name, p_members: b.members }); l.name = b.name; l.members = b.members }
      else { const key = await rpc('create_library', { p_id: id, p_name: b.name, p_members: b.members }); keys.push(key); remember(); await open(key) }
      emitAll();
    }),
    delete: () => lock(async () => { const l = canEdit(libs.get(id)); await rpc('delete_library', { p_key: l.key }); forget(id) })
  })
};
function forget(id) { const l = libs.get(id); keys = keys.filter(k => k !== l.key); remember(); libs.delete(id); emitAll() }
const link = k => location.origin + location.pathname + '#k=' + k;

/* ---------- barcode lookup ---------- */
const CONSOLES = [['Nintendo Switch 2', /\b(nintendo )?switch ?2\b/i], ['Nintendo Switch', /\b(nintendo )?switch\b/i], ['Wii U', /\b(nintendo )?wii ?u\b/i], ['Wii', /\b(nintendo )?wii\b/i], ['GameCube', /\b(nintendo )?game ?cube\b/i], ['Nintendo 64', /\b(nintendo ?64|n64)\b/i], ['Super Nintendo', /\b(super nintendo( entertainment system)?|snes)\b/i], ['Nintendo 3DS', /\b(nintendo )?3ds\b/i], ['Nintendo DS', /\b(nintendo (ds|dsi)|nds)\b/i], ['Game Boy Advance', /\b(game ?boy advance|gba)\b/i], ['Game Boy Color', /\b(game ?boy colou?r|gbc)\b/i], ['Game Boy', /\b(nintendo )?game ?boy\b/i], ['PlayStation 5', /\b((sony )?play ?station ?5|ps5)\b/i], ['PlayStation 4', /\b((sony )?play ?station ?4|ps4)\b/i], ['PlayStation 3', /\b((sony )?play ?station ?3|ps3)\b/i], ['PlayStation 2', /\b((sony )?play ?station ?2|ps2)\b/i], ['PS Vita', /\b((play ?station|ps) ?vita)\b/i], ['PSP', /\b(psp|play ?station portable)\b/i], ['PlayStation', /\b((sony )?play ?station|ps1|psx)\b/i], ['Xbox Series X/S', /\bxbox series ?[xs]?( ?[/|] ?(series )?s)?\b/i], ['Xbox One', /\b(microsoft )?xbox one\b/i], ['Xbox 360', /\b(microsoft )?xbox 360\b/i], ['Xbox', /\b(microsoft )?xbox\b/i], ['Sega Genesis', /\bsega genesis\b/i], ['Sega Dreamcast', /\b(sega )?dreamcast\b/i], ['Sega Saturn', /\bsega saturn\b/i]];
const FORMATS = [['4K Ultra HD', /\b4k( ultra hd| uhd)?\b/i], ['Blu-ray', /\bblu-?ray\b/i], ['DVD', /\bdvd\b/i], ['VHS', /\bvhs\b/i], ['Vinyl', /\b(vinyl|lp)\b/i], ['CD', /\b(cd|compact disc)\b/i]];
// Turns a shop listing such as "Zelda BOTW - Nintendo Switch (NEW)" into a title, type and console
function readListing({ raw = '', category = '' }) {
  const con = CONSOLES.find(([, re]) => re.test(raw)), fmt = FORMATS.find(([, re]) => re.test(raw)), c = category.toLowerCase();
  const type = /video game|game software/.test(c) || (con && !/dvd|video|music/.test(c)) ? 'game' : /dvds? (&|and) video|movies|video/.test(c) ? 'movie' : /music/.test(c) ? 'music' : /book/.test(c) ? 'book' : fmt ? (/vinyl|cd/i.test(fmt[0]) ? 'music' : 'movie') : 'other';
  let t = raw;
  if (type === 'game') {
    // Anything in brackets that names a console goes, then console names after the title's first word
    t = t.replace(/[([{][^)\]}]*[)\]}]/g, m => CONSOLES.some(([, re]) => re.test(m)) ? ' ' : m).replace(/^(sony|microsoft)\s+(?!play|xbox)/i, '');
    CONSOLES.forEach(([, re]) => { t = t.replace(new RegExp(re.source, 'gi'), (m, ...a) => a.find(x => typeof x === 'number') ? ' ' : m) });
  }
  if (type === 'movie' || type === 'music') FORMATS.forEach(([, re]) => { t = t.replace(new RegExp(re.source, 'gi'), ' ') });
  t = t.replace(/\b(brand new|factory sealed|new sealed|sealed|video ?game|standard edition|physical( edition| copy)?|(us|usa|na) version|pre-?owned|used|refurbished|widescreen|full ?screen)\b/gi, ' ').replace(/\bNEW\b/g, ' ')
    .replace(/[([{][^\p{L}\p{N}]*[)\]}]/gu, ' ').replace(/\s*[+/|,]\s*(?=$|[-–)])/g, ' ').replace(/\s+(for|on)\s*$/i, ' ').replace(/\s*[-–:|,]\s*(?=[-–:|,]|$)/g, ' ').replace(/^[\s\-–:|,]+|[\s\-–:|,]+$/g, '').replace(/\s+/g, ' ');
  return { title: t, type, platform: type === 'game' && con ? con[0] : '', format: type !== 'game' && fmt ? fmt[0] : '', creator: '' };
}
const get = async u => { const r = await fetch(u, { signal: AbortSignal.timeout(9000) }); if (!r.ok) throw r.status; return r.json() };
const year = s => (String(s || '').match(/\b(1[5-9]|20)\d\d\b/) || [''])[0];
async function book(code) {
  try {
    const b = (await get(`https://openlibrary.org/api/books?bibkeys=ISBN:${code}&format=json&jscmd=data`))['ISBN:' + code];
    if (b?.title) return { title: b.title + (b.subtitle ? ': ' + b.subtitle : ''), creator: (b.authors || []).map(a => a.name).join(', '), type: 'book', year: year(b.publish_date), source: b.url };
  } catch {}
  try {
    const b = (await get(`https://www.googleapis.com/books/v1/volumes?q=isbn:${code}&maxResults=1`)).items?.[0]?.volumeInfo;
    if (b?.title && (b.industryIdentifiers || []).some(i => i.identifier === code)) return { title: b.title + (b.subtitle ? ': ' + b.subtitle : ''), creator: (b.authors || []).join(', '), type: 'book', year: year(b.publishedDate), source: b.infoLink };
  } catch {}
}
async function album(code) {
  try {
    const r = (await get(`https://musicbrainz.org/ws/2/release/?query=barcode:${code}&fmt=json&limit=1`)).releases?.[0];
    if (r && String(r.barcode).replace(/^0+/, '') === code.replace(/^0+/, '')) return { title: r.title, creator: (r['artist-credit'] || []).map(a => a.name + (a.joinphrase || '')).join(''), type: 'music', format: r.media?.[0]?.format?.includes('Vinyl') ? 'Vinyl' : r.media?.[0]?.format || '', year: year(r.date), source: 'https://musicbrainz.org/release/' + r.id };
  } catch {}
}
async function lookup(code) {
  const any = [...libs.values()].sort((a, b) => b.edit - a.edit)[0];
  const known = any && await rpc('lookup_barcode', { p_key: any.key, p_code: code }).catch(() => ({ busy: true }));
  if (known?.from === 'people') return { found: true, confidence: 'high', ...known };
  if (/^97[89]/.test(code)) { const b = await book(code); return b ? { found: true, confidence: 'high', ...b } : { found: false } }
  const l = known?.raw ? readListing(known) : null;
  if (!l || l.type === 'music' || l.type === 'other') { const a = await album(code); if (a) return { found: true, confidence: 'high', ...a } }
  // Shop listings are messy, so a person confirms them once and the site remembers
  return l?.title ? { found: true, confidence: 'low', ...l } : { found: false, busy: !!known?.busy };
}

window.moon = {
  db: { collection: k => ({ ...(k === 'items' ? items : libraries), onSnapshot(f) { listeners[k].push(f); if (loaded) emit(k) } }), putMany: all => lock(() => put(all)) },
  lookup, readListing, newId: () => crypto.randomUUID(),
  learn: v => { const l = [...libs.values()].find(l => l.edit); if (l && v.code && v.title) rpc('remember_barcode', { p_key: l.key, p_code: v.code, p_data: v }).catch(() => {}) },
  editLink: id => link(libs.get(id).key), viewLink: id => link(libs.get(id).view),
  replaceLinks: id => lock(async () => { const l = canEdit(libs.get(id)), k = await rpc('replace_links', { p_key: l.key }); keys = keys.map(x => x === l.key ? k : x); l.key = k; l.view = k; l.rev = 0; remember(); await open(k); emitAll() }),
  forget,
  openLink: s => { const m = String(s).match(/[0-9a-f]{32}(?![0-9a-f])/i); if (!m) return false; const k = m[0].toLowerCase(); if (!keys.includes(k)) { keys.push(k); remember() } refresh(); return true },
  // Keeps the open library's link in the address bar, so a bookmark or Home Screen icon opens it
  show: id => { const l = libs.get(id) || [...libs.values()][0]; const h = l ? '#k=' + l.key : ''; if (location.hash !== h) history.replaceState(null, '', location.pathname + h) },
  start(onNotice) {
    notice = onNotice; fromAddress(); refresh();
    addEventListener('hashchange', () => fromAddress() && refresh());
    setInterval(() => document.visibilityState === 'visible' && refresh(), 20000);
    document.addEventListener('visibilitychange', () => document.visibilityState === 'visible' && refresh());
  }
};
}
