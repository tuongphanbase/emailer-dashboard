/* lib.js: phần tính toán dùng chung cho ba trang (bảng giá, Tháng này đi đâu,
 * Lịch lễ hội). Không đụng tới trang, nên test Node chạy được (test/*.test.js).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.VeLib = factory();
}(this, function () {
  'use strict';
  // Tạm đặt trong repo emailer-dashboard, thư mục flight-price/.
  var REPO = 'emailer-dashboard';
  var RAW = 'https://raw.githubusercontent.com/tuongphanbase/' + REPO + '/main/flight-price/';
  var KIND = { 'mot-chieu': 'một chiều', 'khu-hoi': 'khứ hồi' };

  function group3(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.'); }

  // 1850000 -> "1.850.000 đ"
  function vnd(n) { return n == null ? '—' : group3(n) + ' đ'; }

  // 1850000 -> "1,85 tr"; 850000 -> "850 k"
  function short(n) {
    if (n == null) return '—';
    if (n >= 1e6) {
      var t = Math.round(n / 1e4) / 100;
      return String(t).replace('.', ',') + ' tr';
    }
    return Math.round(n / 1000) + ' k';
  }

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function monthKey(y, m) { return y + '-' + pad(m); }
  function monthLabel(key) { var p = key.split('-'); return 'Tháng ' + (+p[1]) + '/' + p[0]; }

  // Twelve month keys from today's month.
  function nextMonths(y, m, n) {
    var out = [];
    for (var i = 0; i < (n || 12); i++) {
      out.push(monthKey(y, m));
      m++; if (m === 13) { m = 1; y++; }
    }
    return out;
  }

  function stops(f) { return f.transfers ? f.transfers + ' điểm dừng' : 'bay thẳng'; }

  // A fare in words, for a tooltip or a line.
  function fareText(f) {
    var parts = [vnd(f.price), KIND[f.kind] || f.kind, f.airline, stops(f)];
    var when = 'đi ' + f.depart + (f['return'] ? ', về ' + f['return'] : '');
    return parts.filter(Boolean).join(', ') + ' (' + when + ')';
  }

  function destination(prices, code) {
    if (!prices || !code) return null;
    for (var i = 0; i < prices.destinations.length; i++) if (prices.destinations[i].code === code) return prices.destinations[i];
    return null;
  }

  function fareFor(prices, code, month) {
    var d = destination(prices, code);
    return d && d.months ? d.months[month] || null : null;
  }

  // Change against a week ago, as a signed percent (one decimal), or null.
  function change(f) {
    if (!f || !f.week_ago) return null;
    return Math.round((f.price - f.week_ago) / f.week_ago * 1000) / 10;
  }

  // --- Lễ hội ---------------------------------------------------------------

  // Solar [d, m, y] of a lunar day; day 30 means the month's last day.
  function lunarDay(A, d, m, y) {
    if (d < 30) return A.lunarToSolar(d, m, y, false);
    var next = m === 12 ? A.lunarToSolar(1, 1, y + 1, false) : A.lunarToSolar(1, m + 1, y, false);
    return A.jdToDate(A.jdFromDate(next[0], next[1], next[2]) - 1);
  }

  // The festival's next dates that have not ended yet, from today [d, m, y].
  function nextOccurrence(A, fest, today) {
    var tJd = A.jdFromDate(today[0], today[1], today[2]);
    var ly = A.solarToLunar(today[0], today[1], today[2]).year;
    for (var y = ly - 1; y <= ly + 1; y++) {
      var a = lunarDay(A, fest.from[0], fest.from[1], y);
      var b = lunarDay(A, fest.to[0], fest.to[1], y);
      var aJd = A.jdFromDate(a[0], a[1], a[2]);
      var bJd = A.jdFromDate(b[0], b[1], b[2]);
      if (bJd >= tJd) {
        return { start: a, end: b, lunarYear: y, inDays: Math.max(0, aJd - tJd), ongoing: aJd <= tJd,
                 startJd: aJd, endJd: bJd };
      }
    }
    return null;
  }

  function lunarText(fest) {
    function one(p) { return (p[0] === 30 ? 'cuối' : p[0] === 15 ? 'rằm' : p[0] <= 10 ? 'mùng ' + p[0] : 'ngày ' + p[0]) + ' tháng ' + p[1]; }
    var a = fest.from, b = fest.to;
    if (a[0] === 1 && b[0] === 30 && a[1] === b[1]) return 'cả tháng ' + a[1];
    if (a[0] === b[0] && a[1] === b[1]) return one(a);
    if (a[1] === b[1]) return a[0] + ' đến ' + b[0] + ' tháng ' + a[1];
    return one(a) + ' đến ' + one(b);
  }

  function dateText(p) { return pad(p[0]) + '/' + pad(p[1]) + '/' + p[2]; }

  // --- Khí hậu -------------------------------------------------------------------

  function climateFor(climate, code, month) {
    var rows = climate && climate.places && climate.places[code];
    return rows ? rows[month - 1] || null : null;
  }

  // Fetch a data file: the newest copy from the repo (the bot commits with
  // [skip ci], which does not redeploy Pages), else the deployed copy.
  function load(name) {
    var urls = [RAW + name + '?_=' + Date.now(), name];
    var i = 0;
    function next() {
      if (i >= urls.length) return Promise.resolve(null);
      var url = urls[i++];
      return fetch(url, { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : next(); }, next);
    }
    return next();
  }

  return { REPO: REPO, KIND: KIND, vnd: vnd, short: short, monthKey: monthKey, monthLabel: monthLabel,
    nextMonths: nextMonths, stops: stops, fareText: fareText, destination: destination, fareFor: fareFor,
    change: change, lunarDay: lunarDay, nextOccurrence: nextOccurrence, lunarText: lunarText,
    dateText: dateText, climateFor: climateFor, load: load };
}));
