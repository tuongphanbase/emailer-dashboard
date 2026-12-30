/* di-dau.js: "Tháng này đi đâu": khí hậu trung bình, mùa bão, mùa đông khách và giá vé của một tháng. */
(function () {
  'use strict';
  var L = window.VeLib;
  var cards = document.getElementById('cards');
  var monthSel = document.getElementById('month');
  var sortSel = document.getElementById('sort');
  var state = { group: 'all', month: null };
  var data = {};

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function num(v, unit) { return v == null ? '—' : String(v).replace('.', ',') + unit; }

  function months() {
    if (data.prices && data.prices.months) return data.prices.months;
    var t = new Date();
    return L.nextMonths(t.getFullYear(), t.getMonth() + 1);
  }

  function fillMonths() {
    var list = months();
    monthSel.innerHTML = list.map(function (m) { return '<option value="' + m + '">' + L.monthLabel(m) + '</option>'; }).join('');
    state.month = list[0];
  }

  function draw() {
    var key = state.month, m = +key.split('-')[1];
    var items = data.dests.filter(function (d) { return state.group === 'all' || d.group === state.group; }).map(function (d) {
      return { d: d, fare: L.fareFor(data.prices, d.code, key), wx: L.climateFor(data.climate, d.code, m) };
    });
    var by = sortSel.value;
    var big = 1e15;
    items.sort(function (a, b) {
      if (by === 'dry') return ((a.wx && a.wx.mua_mm != null) ? a.wx.mua_mm : big) - ((b.wx && b.wx.mua_mm != null) ? b.wx.mua_mm : big);
      if (by === 'warm') return ((b.wx && b.wx.cao) || -99) - ((a.wx && a.wx.cao) || -99);
      if (by === 'cool') return ((a.wx && a.wx.cao != null) ? a.wx.cao : 99) - ((b.wx && b.wx.cao != null) ? b.wx.cao : 99);
      return (a.fare ? a.fare.price : big) - (b.fare ? b.fare.price : big);
    });
    cards.innerHTML = items.map(function (x) {
      var d = x.d, f = x.fare, wx = x.wx;
      var tags = (d.mua_bao.indexOf(m) >= 0 ? '<span class="tag warn">Mùa bão</span>' : '') +
        (d.dong_khach.indexOf(m) >= 0 ? '<span class="tag busy">Đông khách</span>' : '');
      var price = f ? '<div><span class="price">' + esc(L.vnd(f.price)) + '</span> <span class="muted small">' + esc(L.KIND[f.kind]) + '</span></div>' +
        '<div class="line">' + esc([f.airline, L.stops(f), 'đi ' + f.depart.split('-').reverse().join('/')].filter(Boolean).join(' · ')) + '</div>'
        : '<div class="line">Chưa có giá vé cho tháng này.</div>';
      var weather = wx ? '<div class="wx">' +
        '<div>Cao<b>' + num(wx.cao, '°') + '</b></div><div>Thấp<b>' + num(wx.thap, '°') + '</b></div>' +
        '<div>Mưa<b>' + num(wx.mua_mm, ' mm') + '</b></div><div>Nắng<b>' + num(wx.nang_gio, ' giờ') + '</b></div></div>' +
        '<div class="line small">' + num(wx.ngay_mua, '') + ' ngày mưa trong tháng; nắng là số giờ mỗi ngày.</div>'
        : '<div class="line small">Chưa có số liệu khí hậu.</div>';
      return '<article class="card"><h3>' + esc(d.name) + ' <span class="muted small">' + esc(d.country) + '</span></h3>' +
        (tags ? '<div>' + tags + '</div>' : '') + price + weather + '<div class="line small">' + esc(d.ghi_chu) + '</div></article>';
    }).join('');
  }

  function buttons() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-group]'), function (b) {
      b.addEventListener('click', function () {
        state.group = b.getAttribute('data-group');
        Array.prototype.forEach.call(document.querySelectorAll('[data-group]'), function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        draw();
      });
    });
    monthSel.addEventListener('change', function () { state.month = monthSel.value; draw(); });
    sortSel.addEventListener('change', draw);
  }

  Promise.all([L.load('diem-den.json'), L.load('khi-hau.json'), L.load('prices.json')]).then(function (r) {
    if (!r[0]) { cards.innerHTML = '<p class="wait">Không tải được danh sách điểm đến.</p>'; return; }
    data = { dests: r[0].destinations, climate: r[1], prices: r[2] && r[2].destinations ? r[2] : null };
    fillMonths();
    buttons();
    draw();
  });
})();
