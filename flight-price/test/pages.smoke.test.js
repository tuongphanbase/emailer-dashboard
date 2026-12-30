// Chạy ba trang với một DOM giả và dữ liệu mẫu, để bắt lỗi khi chạy (không cần trình duyệt).
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const DOCS = path.join(__dirname, '..');
const read = (f) => fs.readFileSync(path.join(DOCS, f), 'utf8');

const PRICES = {
  date: '2026-12-30', months: ['2026-12', '2027-01', '2027-02', '2027-03', '2027-04', '2027-05', '2027-06', '2027-07', '2027-08', '2027-09', '2027-10', '2027-11'],
  destinations: [
    { code: 'DAD', name: 'Đà Nẵng', country: 'Việt Nam', group: 'vn', error: '', months: {
      '2027-03': { price: 990000, kind: 'mot-chieu', airline: 'VJ', transfers: 0, depart: '2027-03-09', return: '', week_ago: 1200000, week_ago_date: '2026-12-23', lowest: 990000 } } },
    { code: 'BKK', name: 'Bangkok', country: 'Thái Lan', group: 'intl', error: 'lỗi: <b>x</b>', months: {
      '2027-01': { price: 2150000, kind: 'khu-hoi', airline: 'VN', transfers: 1, depart: '2027-01-12', return: '2027-01-19', link: 'https://www.aviasales.com/search/x', lowest: 2000000 } } },
  ],
};

function element() {
  return { innerHTML: '', textContent: '', value: 'price', listeners: {}, attrs: {},
    addEventListener(t, f) { this.listeners[t] = f; }, getAttribute(k) { return this.attrs[k]; }, setAttribute(k, v) { this.attrs[k] = v; } };
}

async function run(scripts, files, ids) {
  const els = {};
  for (const id of ids) els[id] = element();
  const ctx = {
    document: { getElementById: (id) => els[id] || null, querySelectorAll: () => [] },
    fetch: async (url) => {
      const name = String(url).split('?')[0].split('/').pop();
      return name in files ? { ok: true, json: async () => JSON.parse(JSON.stringify(files[name])) } : { ok: false };
    },
    Promise, Date, Math, JSON, String, Array, Object,
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  for (const s of scripts) vm.runInContext(read(s), ctx, { filename: s });
  for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r));
  return els;
}

test('bảng giá', async () => {
  const els = await run(['lib.js', 'app.js'], { 'prices.json': PRICES }, ['grid', 'as-of']);
  assert.match(els.grid.innerHTML, /Đà Nẵng/);
  assert.match(els.grid.innerHTML, /990 k/);
  assert.match(els.grid.innerHTML, /class="best"/);
  assert.match(els.grid.innerHTML, /▼/);
  assert.doesNotMatch(els.grid.innerHTML, /<b>x<\/b>/); // lỗi được thoát HTML
  assert.equal(els['as-of'].textContent, '30/12/2026');
});

test('bảng giá khi bot chưa chạy', async () => {
  const els = await run(['lib.js', 'app.js'], {}, ['grid']);
  assert.match(els.grid.innerHTML, /Chưa có bảng giá/);
});

test('tháng này đi đâu', async () => {
  const climate = { places: { DAD: Array.from({ length: 12 }, (_, i) => ({ thang: i + 1, cao: 30.1, thap: 22, mua_mm: 50, ngay_mua: 6.5, nang_gio: 7.2 })) } };
  const els = await run(['lib.js', 'di-dau.js'], { 'diem-den.json': JSON.parse(read('diem-den.json')), 'khi-hau.json': climate, 'prices.json': PRICES },
    ['cards', 'month', 'sort']);
  assert.match(els.month.innerHTML, /Tháng 12\/2026/);
  assert.match(els.cards.innerHTML, /Bangkok/);
  assert.match(els.cards.innerHTML, /30,1°/);
  assert.match(els.cards.innerHTML, /Chưa có số liệu khí hậu/);
});

test('lịch lễ hội', async () => {
  const els = await run(['amlich.js', 'lib.js', 'le-hoi.js'], { 'le-hoi.json': JSON.parse(read('le-hoi.json')), 'prices.json': PRICES, 'diem-den.json': JSON.parse(read('diem-den.json')) }, ['list']);
  assert.match(els.list.innerHTML, /Tết Nguyên đán/);
  assert.match(els.list.innerHTML, /Đi đường bộ từ Hà Nội/);
  assert.match(els.list.innerHTML, /Bay tới Huế \(HUI\)/);
  assert.match(els.list.innerHTML, /chưa kiểm/);
});
