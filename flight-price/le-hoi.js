/* le-hoi.js: lễ hội theo lịch âm (le-hoi.json), đổi sang ngày dương lần tới, kèm giá vé tháng đó. */
(function () {
  'use strict';
  var L = window.VeLib, A = window.AmLich;
  var list = document.getElementById('list');
  var filter = 'all';
  var rows = [];

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function draw() {
    var shown = rows.filter(function (r) {
      if (filter === 'fly') return !!r.f.airport;
      if (filter === 'road') return !r.f.airport && !r.f.nationwide;
      if (filter === 'nation') return r.f.nationwide;
      return true;
    });
    list.innerHTML = shown.map(function (r) {
      var f = r.f, o = r.o;
      var same = o.start.join() === o.end.join();
      var when = '<b>' + L.dateText(o.start) + '</b>' + (same ? '' : '<span class="small muted">đến ' + L.dateText(o.end) + '</span>') +
        '<div class="small muted">' + (o.ongoing ? '<span class="tag ok">Đang diễn ra</span>' : 'còn ' + o.inDays + ' ngày') + '</div>';
      var fare;
      if (f.nationwide) fare = '<span class="muted">Cả nước</span>';
      else if (!f.airport) fare = '<span class="muted">Đi đường bộ từ Hà Nội</span>';
      else {
        var month = L.monthKey(o.start[2], o.start[1]);
        var x = L.fareFor(r.prices, f.airport, month);
        var place = r.names[f.airport] || f.airport;
        fare = 'Bay tới ' + esc(place) + ' (' + esc(f.airport) + ')<br>' + (x ? '<b>' + esc(L.vnd(x.price)) + '</b> <span class="small muted">' + esc(L.KIND[x.kind]) + ', rẻ nhất ' + esc(L.monthLabel(month).toLowerCase()) + '</span>'
          : '<span class="small muted">Chưa có giá ' + esc(L.monthLabel(month).toLowerCase()) + '</span>');
      }
      var src = f.checked ? '<a class="small muted" href="' + esc(f.source) + '">nguồn</a>' : '<span class="tag warn">chưa kiểm</span>';
      return '<div class="row"><div class="when">' + when + '</div><div><h3>' + esc(f.name) + '</h3>' +
        '<div class="small muted">' + esc(f.place) + ' · âm lịch: ' + esc(L.lunarText(f)) + ' · ' + src + '</div>' +
        (f.note ? '<div class="small">' + esc(f.note) + '</div>' : '') + '</div><div class="fare">' + fare + '</div></div>';
    }).join('') || '<p class="wait" style="padding:12px 16px">Không có lễ hội nào.</p>';
  }

  Array.prototype.forEach.call(document.querySelectorAll('[data-filter]'), function (b) {
    b.addEventListener('click', function () {
      filter = b.getAttribute('data-filter');
      Array.prototype.forEach.call(document.querySelectorAll('[data-filter]'), function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      draw();
    });
  });

  Promise.all([L.load('le-hoi.json'), L.load('prices.json'), L.load('diem-den.json')]).then(function (r) {
    if (!r[0]) { list.innerHTML = '<p class="wait" style="padding:12px 16px">Không tải được danh sách lễ hội.</p>'; return; }
    var prices = r[1] && r[1].destinations ? r[1] : null;
    var names = {};
    ((r[2] && r[2].destinations) || []).forEach(function (d) { names[d.code] = d.name; });
    var t = new Date();
    var today = [t.getDate(), t.getMonth() + 1, t.getFullYear()];
    rows = r[0].festivals.map(function (f) { return { f: f, o: L.nextOccurrence(A, f, today), prices: prices, names: names }; })
      .filter(function (x) { return x.o; })
      .sort(function (a, b) { return (b.o.ongoing - a.o.ongoing) || (a.o.startJd - b.o.startJd); });
    draw();
  });
})();
