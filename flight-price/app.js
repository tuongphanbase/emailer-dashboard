/* app.js: bảng giá rẻ nhất mỗi tháng (flight-price/prices.json, do bot lưu mỗi sáng). */
(function () {
  'use strict';
  var L = window.VeLib;
  var grid = document.getElementById('grid');
  var group = 'all';
  var prices = null;

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function draw() {
    if (!prices) {
      grid.innerHTML = '<p class="wait" style="padding:12px 16px">Chưa có bảng giá: bot chưa chạy lần nào, hoặc chưa có khóa Travelpayouts.</p>';
      return;
    }
    var months = prices.months;
    var head = '<tr><th>Điểm đến</th>' + months.map(function (m) {
      var p = m.split('-'); return '<th>' + (+p[1]) + '/' + p[0].slice(2) + '</th>';
    }).join('') + '</tr>';
    var rows = prices.destinations.filter(function (d) { return group === 'all' || d.group === group; }).map(function (d) {
      var vals = months.map(function (m) { return d.months[m] ? d.months[m].price : null; }).filter(function (v) { return v != null; });
      var best = vals.length ? Math.min.apply(null, vals) : null;
      var cells = months.map(function (m) {
        var f = d.months[m];
        if (!f) return '<td class="none">—</td>';
        var ch = L.change(f);
        var arrow = ch == null || Math.abs(ch) < 1 ? '' : ' <span class="' + (ch < 0 ? 'down' : 'up') + ' small">' + (ch < 0 ? '▼' : '▲') + '</span>';
        var label = esc(L.short(f.price)) + (f.kind === 'khu-hoi' ? '<sup class="muted">KH</sup>' : '');
        var tip = L.fareText(f) + (ch != null ? '; ' + (ch > 0 ? '+' : '') + String(ch).replace('.', ',') + '% so với ' + f.week_ago_date : '') +
          (f.lowest && f.lowest < f.price ? '; thấp nhất từng thấy ' + L.vnd(f.lowest) : '');
        var inner = f.link ? '<a href="' + esc(f.link) + '" rel="noopener" target="_blank">' + label + '</a>' : label;
        return '<td class="' + (f.price === best ? 'best' : '') + '" title="' + esc(tip) + '">' + inner + arrow + '</td>';
      }).join('');
      var err = d.error ? ' <span class="tag warn" title="' + esc(d.error) + '">!</span>' : '';
      return '<tr><td><span class="dest-name">' + esc(d.name) + err + '</span><span class="dest-country">' + esc(d.country) + ' · ' + esc(d.code) + '</span></td>' + cells + '</tr>';
    }).join('');
    grid.innerHTML = '<table class="grid"><thead>' + head + '</thead><tbody>' + rows + '</tbody></table>' +
      '<p class="foot">KH: giá khứ hồi; còn lại là một chiều. ▼▲: giá giảm hay tăng so với khoảng một tuần trước. Bấm vào giá để mở tìm kiếm đó trên Aviasales.</p>';
  }

  Array.prototype.forEach.call(document.querySelectorAll('[data-group]'), function (b) {
    b.addEventListener('click', function () {
      group = b.getAttribute('data-group');
      Array.prototype.forEach.call(document.querySelectorAll('[data-group]'), function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      draw();
    });
  });

  L.load('prices.json').then(function (p) {
    prices = p && p.destinations ? p : null;
    var asOf = document.getElementById('as-of');
    if (asOf && prices) asOf.textContent = prices.date.split('-').reverse().join('/');
    draw();
  });
})();
