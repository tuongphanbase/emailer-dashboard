// Kiểm tra lib.js: định dạng giá, đổi ngày lễ hội âm lịch sang dương, dữ liệu tĩnh.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const A = require('../amlich.js');
const L = require('../lib.js');
const docs = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, '..', f), 'utf8'));

test('giá', () => {
  assert.equal(L.vnd(1850000), '1.850.000 đ');
  assert.equal(L.short(1850000), '1,85 tr');
  assert.equal(L.short(850000), '850 k');
  assert.equal(L.vnd(null), '—');
  assert.equal(L.change({ price: 900, week_ago: 1000 }), -10);
  assert.equal(L.change({ price: 900 }), null);
});

test('mười hai tháng', () => {
  const m = L.nextMonths(2026, 12);
  assert.equal(m.length, 12);
  assert.equal(m[0], '2026-12');
  assert.equal(m[1], '2027-01');
  assert.equal(L.monthLabel('2027-01'), 'Tháng 1/2027');
});

test('Tết Đinh Mùi là 6/2/2027', () => {
  const tet = { from: [1, 1], to: [5, 1] };
  const o = L.nextOccurrence(A, tet, [30, 12, 2026]);
  assert.deepEqual(o.start, [6, 2, 2027]);
  assert.deepEqual(o.end, [10, 2, 2027]);
  assert.equal(o.inDays, 38);
  assert.equal(o.ongoing, false);
});

test('lễ hội đang diễn ra, và đã qua thì sang năm sau', () => {
  const huong = { from: [6, 1], to: [30, 3] };
  // 1/3/2027 là trong mùa chùa Hương 2027.
  const o = L.nextOccurrence(A, huong, [1, 3, 2027]);
  assert.equal(o.ongoing, true);
  assert.equal(o.lunarYear, 2027);
  // Cuối tháng Ba âm 2027 là ngày trước mùng 1 tháng Tư.
  const m4 = A.lunarToSolar(1, 4, 2027, false);
  assert.equal(A.jdFromDate(o.end[0], o.end[1], o.end[2]), A.jdFromDate(m4[0], m4[1], m4[2]) - 1);
  // Trung thu 2026 (25/9/2026) đã qua vào 30/12/2026 -> Trung thu 2027.
  const tt = L.nextOccurrence(A, { from: [14, 8], to: [15, 8] }, [30, 12, 2026]);
  assert.equal(tt.lunarYear, 2027);
  assert.deepEqual(tt.end, A.lunarToSolar(15, 8, 2027, false));
});

test('chữ ngày âm', () => {
  assert.equal(L.lunarText({ from: [6, 1], to: [30, 3] }), 'mùng 6 tháng 1 đến cuối tháng 3');
  assert.equal(L.lunarText({ from: [15, 10], to: [15, 10] }), 'rằm tháng 10');
  assert.equal(L.lunarText({ from: [23, 4], to: [25, 4] }), '23 đến 25 tháng 4');
  assert.equal(L.lunarText({ from: [1, 3], to: [30, 3] }), 'cả tháng 3');
});

test('dữ liệu lễ hội và điểm đến khớp nhau', () => {
  const dests = docs('diem-den.json').destinations.map((d) => d.code);
  const fests = docs('le-hoi.json').festivals;
  assert.ok(fests.length >= 30);
  for (const f of fests) {
    assert.ok(f.name && f.place, f.name);
    for (const p of [f.from, f.to]) assert.ok(p[0] >= 1 && p[0] <= 30 && p[1] >= 1 && p[1] <= 12, f.name);
    if (f.airport) assert.ok(dests.includes(f.airport), f.name + ' ' + f.airport);
    if (f.checked) assert.match(f.source, /^https:\/\//, f.name);
    assert.ok(L.nextOccurrence(A, f, [30, 12, 2026]), f.name);
  }
});

test('giá vé theo chặng và tháng', () => {
  const prices = { destinations: [{ code: 'BKK', months: { '2027-01': { price: 2150000, kind: 'mot-chieu', airline: 'VJ', transfers: 0, depart: '2027-01-12', return: '' } } }] };
  assert.equal(L.fareFor(prices, 'BKK', '2027-01').price, 2150000);
  assert.equal(L.fareFor(prices, 'BKK', '2027-02'), null);
  assert.equal(L.fareFor(prices, 'XXX', '2027-01'), null);
  assert.equal(L.fareText(prices.destinations[0].months['2027-01']), '2.150.000 đ, một chiều, VJ, bay thẳng (đi 2027-01-12)');
});
