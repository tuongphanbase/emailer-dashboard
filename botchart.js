/* botchart.js: the "Những ngày qua" chart on a bot's status page.

   The page side of botchart.py. A bot writes docs/chart.json with
   botchart.save_page() (the same panels as the chart in its email, with
   the words already written), and its page shows it with:

     <section id="history"></section>
     <script src="../emailer-dashboard/botchart.js"></script>
     <script>BotChart.mount(document.getElementById('history'), {repo: 'fuel-price-emailer'});</script>

   One row per panel, as in the email: name, value and change on the left,
   the line on the right. Each row has its own scale (from chart.json), so
   two series never share an axis. Colours come from theme.css, so the
   chart follows the light and dark themes. No library, no network call but
   chart.json. */
(function(){
  const NS = 'http://www.w3.org/2000/svg';
  const CSS = `
.bc{margin-top:24px;}
.bc h2{font-size:16px;font-weight:600;margin:0 0 12px;}
.bc-list{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius-lg,10px);}
.bc-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:16px;align-items:center;padding:12px 16px;border-top:1px solid var(--border);}
.bc-row:first-child{border-top:none;}
.bc-name{font-weight:600;font-size:14px;overflow-wrap:anywhere;}
.bc-detail{font-weight:400;color:var(--text-secondary);font-size:12px;}
.bc-value{font-size:15px;font-weight:600;font-variant-numeric:tabular-nums;margin-top:2px;}
.bc-change{font-size:13px;margin-top:2px;color:var(--text-secondary);}
.bc-change .good{color:var(--success);font-weight:600;}
.bc-change .bad{color:var(--danger);font-weight:600;}
.bc-range{font-size:12px;color:var(--text-secondary);margin-top:2px;font-variant-numeric:tabular-nums;}
.bc svg{display:block;width:100%;height:64px;overflow:visible;}
.bc svg .line{fill:none;stroke:var(--brand,#3B5BDB);stroke-width:1.8;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke;}
.bc svg .base{stroke:var(--border);stroke-width:1;vector-effect:non-scaling-stroke;}
.bc-dates{display:flex;justify-content:space-between;font-size:11px;color:var(--text-secondary);margin-top:2px;}
.bc-note{margin:10px 0 0;font-size:12px;color:var(--text-secondary);line-height:1.5;}
@media (max-width:640px){.bc-row{grid-template-columns:1fr;gap:6px;}}`;

  function node(tag, cls, text){
    const n = document.createElement(tag);
    if(cls) n.className = cls;
    if(text != null) n.textContent = text;
    return n;
  }

  const dayMs = 86400000;
  const toTime = (iso) => Date.parse(`${iso}T00:00:00Z`);
  const dm = (iso) => `${Number(iso.slice(8, 10))}/${Number(iso.slice(5, 7))}`;

  // The line as an SVG path in a 0..W x 0..H box. A step series holds its
  // value until the next point; any series breaks over a gap of a week.
  function path(p, W, H){
    const pts = p.points;
    const t0 = toTime(pts[0][0]), t1 = toTime(pts[pts.length - 1][0]);
    const [bottom, top] = p.scale;
    const x = (iso) => (toTime(iso) - t0) / ((t1 - t0) || dayMs) * W;
    const y = (v) => (1 - (v - bottom) / ((top - bottom) || 1)) * H;
    let d = '', prev = null;
    pts.forEach(([iso, v]) => {
      const gap = prev && !p.step && toTime(iso) - toTime(prev[0]) > 7 * dayMs;
      if(!prev || gap) d += `M${x(iso).toFixed(2)},${y(v).toFixed(2)}`;
      else if(p.step) d += `H${x(iso).toFixed(2)}V${y(v).toFixed(2)}`;
      else d += `L${x(iso).toFixed(2)},${y(v).toFixed(2)}`;
      prev = [iso, v];
    });
    return d;
  }

  function row(p){
    const r = node('div', 'bc-row');
    const left = node('div');
    const name = node('div', 'bc-name', p.title);
    if(p.detail) name.append(' ', node('span', 'bc-detail', p.detail));
    left.append(name, node('div', 'bc-value', p.value));
    const change = node('div', 'bc-change');
    if(p.change) change.append(node('span', p.tone, p.change), ' ');
    change.append(p.since);
    left.appendChild(change);
    if(p.low) left.appendChild(node('div', 'bc-range', `${p.low_word} ${p.low} · ${p.high_word} ${p.high}`));

    const right = node('div');
    const W = 300, H = 64;
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', p.summary || p.title);
    const base = document.createElementNS(NS, 'line');
    base.setAttribute('class', 'base');
    base.setAttribute('x1', 0); base.setAttribute('x2', W);
    base.setAttribute('y1', H); base.setAttribute('y2', H);
    const line = document.createElementNS(NS, 'path');
    line.setAttribute('class', 'line');
    line.setAttribute('d', path(p, W, H - 2));
    svg.append(base, line);
    const dates = node('div', 'bc-dates');
    dates.append(node('span', '', dm(p.points[0][0])), node('span', '', dm(p.points[p.points.length - 1][0])));
    right.append(svg, dates);
    r.append(left, right);
    return r;
  }

  function render(target, data, title){
    target.replaceChildren();
    target.classList.add('bc');
    target.appendChild(node('h2', '', title));
    if(!data.panels || !data.panels.length){
      target.appendChild(node('p', 'bc-note', data.empty || 'Chưa có dữ liệu.'));
      return;
    }
    const list = node('div', 'bc-list');
    data.panels.forEach(p => list.appendChild(row(p)));
    target.appendChild(list);
    if(data.caption) target.appendChild(node('p', 'bc-note', data.caption));
  }

  async function mount(target, opts){
    opts = opts || {};
    if(!target) return;
    if(!document.getElementById('bc-style')){
      const style = node('style');
      style.id = 'bc-style';
      style.textContent = CSS;
      document.head.appendChild(style);
    }
    // With opts.repo, the newest chart.json comes straight from the repo (a
    // bot commits it with [skip ci], which does not redeploy Pages), and the
    // deployed copy is the fallback.
    const urls = opts.url ? [opts.url] : [];
    if(!opts.url && opts.repo){
      urls.push(`https://raw.githubusercontent.com/tuongphanbase/${opts.repo}/main/${opts.path || 'docs/chart.json'}?_=${Date.now()}`);
    }
    if(!opts.url) urls.push('chart.json');
    let data = null;
    for(const url of urls){
      try{
        const res = await fetch(url, {cache: 'no-store'});
        if(res.ok){ data = await res.json(); break; }
      }catch(e){}
    }
    // No chart.json yet (the bot has not run since): keep what the page put
    // there, such as a line saying when the chart comes, or else hide it.
    if(!data){ if(!target.children.length) target.hidden = true; return; }
    target.hidden = false;
    render(target, data, opts.title || 'Những ngày qua');
  }

  window.BotChart = {mount, render, path};
})();
