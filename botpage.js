/* botpage.js: the "last run" facts on a bot's status page.

   Reads the bot's newest GitHub Actions run of its sending workflow from
   the public GitHub API (no token, so it works for anyone who opens the
   page) and fills in the elements the page marks with data-run:

     <dd data-run="time">—</dd>       when it ran, and how long ago
     <dd><span class="tag" data-run="state">Đang tải…</span></dd>
     <dd data-run="event">—</dd>      theo lịch / chạy tay

     <script src="../emailer-dashboard/botpage.js"></script>
     <script>BotPage.mount({repo: 'gold-price-emailer', workflow: 'send-gold-price.yml'});</script>

   Unauthenticated calls are limited to 60 an hour per visitor, which a
   status page never comes near. */
(function(){
  const p2 = (n) => String(n).padStart(2, '0');

  function timeAgo(d){
    const m = Math.floor((Date.now() - d.getTime()) / 60000);
    if(m < 1) return 'vừa xong';
    if(m < 60) return `${m} phút trước`;
    const h = Math.floor(m / 60);
    if(h < 24) return `${h} giờ trước`;
    return `${Math.floor(h / 24)} ngày trước`;
  }

  function when(iso){
    const d = new Date(iso);
    if(isNaN(d)) return '—';
    return `${p2(d.getHours())}:${p2(d.getMinutes())} ${p2(d.getDate())}/${p2(d.getMonth() + 1)} · ${timeAgo(d)}`;
  }

  // [label, tag class] for a run, in the dashboard's words.
  function state(run){
    if(!run) return ['Chưa chạy lần nào', ''];
    if(run.status !== 'completed') return ['Đang chạy', 'warning'];
    if(run.conclusion === 'success') return ['Thành công', 'success'];
    if(run.conclusion === 'cancelled' || run.conclusion === 'skipped') return ['Đã hủy', ''];
    return ['Lỗi', 'failure'];
  }

  const EVENTS = {schedule: 'Theo lịch', workflow_dispatch: 'Chạy tay', push: 'Khi có mã mới'};

  function fill(name, text, cls){
    document.querySelectorAll(`[data-run="${name}"]`).forEach(el => {
      el.textContent = text;
      if(cls !== undefined) el.className = `tag ${cls}`.trim();
    });
  }

  async function mount(opts){
    const url = `https://api.github.com/repos/tuongphanbase/${opts.repo}/actions/workflows/${opts.workflow}/runs?per_page=1`;
    let run = null, ok = false;
    try{
      const res = await fetch(url, {headers: {'Accept': 'application/vnd.github+json'}});
      if(res.ok){ run = ((await res.json()).workflow_runs || [])[0] || null; ok = true; }
    }catch(e){}
    if(!ok){
      fill('state', 'Không tải được', '');
      return;
    }
    const [label, cls] = state(run);
    fill('state', label, cls);
    fill('time', run ? when(run.run_started_at || run.created_at) : '—');
    fill('event', run ? (EVENTS[run.event] || run.event) : '—');
  }

  window.BotPage = {mount, state, when};
})();
