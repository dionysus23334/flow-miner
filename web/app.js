(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const TYPE = { official: "官方", media: "媒体", community: "社区", research: "研究" };
  const TYPE_COLOR = { official: "var(--c1)", media: "var(--c3)", community: "var(--c2)", research: "var(--c4)" };
  const CAT_COLOR = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)", "var(--c7)"];
  const WEEK = ["日", "一", "二", "三", "四", "五", "六"];
  const VIEWS = ["overview", "events", "gallery", "github", "demands", "flows", "matrix", "data", "feed", "sources"];
  const mobile = () => matchMedia("(max-width: 600px)").matches;
  /* 每页放多少项，按内容区真实宽度算「列数 × 行数」，保证最后一行是满的（超宽屏不再只剩零星几张卡） */
  const stageW = () => {
    const s = document.querySelector(".stage"), cs = getComputedStyle(s), w = s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (w > 300) return w;
    /* 首次渲染时舞台还没显示（宽度为 0）：按窗口宽度估算，规则与样式表一致 */
    const iw = innerWidth, side = iw <= 900 ? 0 : (localStorage.getItem("aidaily-side") === "1" ? 76 : 236);
    return Math.min(iw - side, Math.max(1180, Math.min(iw * 0.72, 1960))) - 2 * Math.min(40, Math.max(16, iw * 0.03));
  };
  const gridCols = (min, gap) => Math.max(1, Math.floor((stageW() + gap) / (min + gap)));
  /* 搜索：多个关键词用空格分开，必须同时命中（不分大小写）；字段可以是字符串、数组或空 */
  const Q = (k) => (state[k] || "").trim();
  const matchQ = (k, ...fields) => {
    const q = Q(k).toLowerCase(); if (!q) return true;
    const blob = fields.flat(3).filter((x) => x != null && x !== false).join(" ").toLowerCase();
    return q.split(/\s+/).every((w) => blob.includes(w));
  };
  const noMatch = (k, what) => Q(k)
    ? `<div class="none">没有匹配「${esc(Q(k))}」的${what}。<button class="btn ghost sm" data-sq-clear="${k}" style="margin-left:10px">清除搜索</button></div>`
    : `<div class="none">没有符合条件的${what}</div>`;
  const ROWS = { sqMatrix: "#mxTable", sqSources: "#sources", sqEngine: "#engine" };   // 表格类页面：直接按行显示 / 隐藏
  function applyRows(k) {
    const box = $(ROWS[k]); if (!box) return;
    const rows = $$("tbody tr", box); let shown = 0;
    rows.forEach((tr) => { const ok = matchQ(k, tr.textContent); tr.classList.toggle("sq-hide", !ok); if (ok) shown++; });
    $$(".sq-none", box).forEach((n) => n.remove());
    if (Q(k) && rows.length && !shown) box.insertAdjacentHTML("beforeend", `<div class="none sq-none">没有匹配「${esc(Q(k))}」的行。<button class="btn ghost sm" data-sq-clear="${k}" style="margin-left:10px">清除搜索</button></div>`);
  }
  const pageSizes = () => ({
    gallery: mobile() ? 4 : gridCols(260, 18) * 2,
    github: mobile() ? 4 : Math.max(4, gridCols(400, 20) * 3),
    feed: mobile() ? 6 : (stageW() >= 1500 ? 2 : 1) * 8,
  });
  const state = { report: null, reports: [], view: "overview", mode: "day", gPage: 1, fPage: 1, ePage: 1, ghPage: 1, dataTab: "news", ghFilter: "all", ghSort: "rate", cat: "all", entity: null, q: "", nav: [], cur: -1, font: 17, byId: {} };
  const fixHy = (t) => String(t || "").replace(/[‐‑]/g, "-");
  const title = (i) => fixHy(i.title_zh || i.title);
  const summary = (i) => fixHy(i.summary_zh || i.summary || "");
  const hm = (iso) => iso.slice(11, 16);
  const md = (iso) => `${+iso.slice(5, 7)}月${+iso.slice(8, 10)}日`;
  const pct = (n, t) => (t ? Math.round((n / t) * 100) : 0);

  /* ---------- 图片兜底：加载失败就换成文字版式 ---------- */
  window.__imgFail = (el) => {
    const card = el.closest("[data-open]"); const i = card && state.byId[card.dataset.open];
    const box = el.parentElement;
    if (!i) return el.remove();
    if (box.classList.contains("gimg")) { box.classList.add("typo", "t" + (+card.dataset.n % 3)); box.innerHTML = `<span>${esc(title(i))}</span>`; }
    else if (box.classList.contains("th")) box.innerHTML = esc(i.source.name.slice(0, 4));
    else if (box.classList.contains("cover-card")) { box.classList.add("typo"); el.remove(); }
    else el.remove();
  };
  const imgTag = (i) => i.image ? `<img src="${esc(i.image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="window.__imgFail(this)">` : "";

  /* ---------- 主题 / 加载 / 提示 ---------- */
  const setTheme = (t) => {
    document.documentElement.dataset.theme = t; localStorage.setItem("aidaily-theme", t);
    $("#themeBtn [data-icon]").dataset.icon = t === "dark" ? "sun" : "moon"; paintIcons($("#themeBtn"));
  };
  setTheme(localStorage.getItem("aidaily-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  paintIcons();
  const loaderCube = new DotCube($("#loaderCube"), { size: 180 }).start();
  new DotCube($("#logoCube"), { size: 34, glow: false, dot: 0.1, twistMs: 900, pauseMs: 1500, spin: 0.0004 }).start();
  const loader = {
    show(text, soft) { $("#loaderText").textContent = text || "正在汇集今日 AI 动态"; $("#loader").classList.toggle("soft", !!soft); $("#loader").classList.remove("hide"); loaderCube.start(); },
    hide() { $("#loader").classList.add("hide"); setTimeout(() => loaderCube.stop(), 800); },
  };
  const toast = (msg, ms = 2600) => { const t = $("#toast"); t.textContent = msg; t.classList.add("on"); clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("on"), ms); };
  const api = async (url, opt) => { const r = await fetch(url, opt); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.status); return r.json(); };

  $$(".menu").forEach((m) => $("[data-menu]", m).addEventListener("click", (e) => { e.stopPropagation(); $$(".menu").forEach((x) => x !== m && x.classList.remove("open")); m.classList.toggle("open"); }));
  document.addEventListener("click", () => $$(".menu").forEach((m) => m.classList.remove("open")));

  /* ---------- 侧边栏：宽屏可收起，窄屏是抽屉 ---------- */
  const narrow = () => matchMedia("(max-width: 900px)").matches;
  function applySide() {
    const collapsed = !narrow() && localStorage.getItem("aidaily-side") === "1";
    $(".shell").classList.toggle("collapsed", collapsed);
    $("#sideToggleLbl").textContent = collapsed ? "展开" : "收起";
    $("#sideToggle").title = collapsed ? "展开侧边栏 ( [ )" : "收起侧边栏 ( [ )";
  }
  const setDrawer = (on) => { $(".shell").classList.toggle("drawer", on); $("#scrim").classList.toggle("on", on); };
  applySide();
  addEventListener("resize", () => { applySide(); if (!narrow()) setDrawer(false); relayout(); });
  /* 窗口宽度变化后，每页数量变了就重新分页（去抖） */
  let relayoutT, lastSizes = "";
  function relayout() {
    clearTimeout(relayoutT);
    relayoutT = setTimeout(() => {
      if (!state.report) return;
      const k = JSON.stringify(pageSizes());
      if (k === lastSizes) return;
      lastSizes = k;
      renderGallery(); renderGithub(); renderFeed();   // 三处都重排：切到别的页时也是按新宽度分好的
    }, 150);
  }
  $("#sideToggle").onclick = () => { localStorage.setItem("aidaily-side", $(".shell").classList.contains("collapsed") ? "0" : "1"); applySide(); setTimeout(relayout, 520); };
  $("#menuBtn").onclick = () => setDrawer(!$(".shell").classList.contains("drawer"));

  /* ---------- 视图切换 ---------- */
  function setView(v, push = true) {
    if (!VIEWS.includes(v)) v = "overview";
    state.view = v; setDrawer(false);
    $("#mbarTitle").textContent = ({ overview: "总览", events: "事件", gallery: "画廊", github: "技术池", demands: "需求", flows: "生产流", matrix: "匹配", data: "数据", feed: "资讯", sources: "信源" })[v];
    $$(".view").forEach((s) => s.classList.toggle("on", s.id === "v-" + v));
    // 需求库、生产流库、匹配矩阵是不随日期变化的库：不显示日期与范围栏，免得和页内的筛选混在一起
    const lib = ["demands", "flows", "matrix"].includes(v); $("#dateline").hidden = lib; $("#rangeBar").hidden = lib;
    $$("#tabs button").forEach((b) => { const on = b.dataset.view === v; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
    if (v === "data") animateCharts();
    if (v === "flows" && !state.flows) loadFlows();
    if ((v === "flows" || v === "demands") && !state.demands) loadDemands();
    else if (v === "demands") renderDemands();   // 数据可能是在别的页面里预加载的，切过来时要重新画，否则列表是空白
    if (v === "sources") loadEngine();
    if (v === "matrix") loadMatrix();
    window.scrollTo({ top: 0 });
    if (push && state.report) history.replaceState(null, "", `#${state.mode === "day" ? state.report.date : state.mode}/${v}`);
  }
  $$("#tabs button").forEach((b) => (b.onclick = () => setView(b.dataset.view)));

  /* ---------- 分页器 ---------- */
  function pagerHTML(page, pages) {
    if (pages <= 1) return "";
    const nums = [];
    for (let p = 1; p <= pages; p++) if (p === 1 || p === pages || Math.abs(p - page) <= 1) nums.push(p);
    let h = `<button data-p="${page - 1}" ${page === 1 ? "disabled" : ""} aria-label="上一页">${icon("left", 16)}</button>`, last = 0;
    for (const p of nums) { if (p - last > 1) h += `<span class="gap">…</span>`; h += `<button data-p="${p}" class="${p === page ? "on" : ""}">${p}</button>`; last = p; }
    return h + `<button data-p="${page + 1}" ${page === pages ? "disabled" : ""} aria-label="下一页">${icon("right", 16)}</button>`;
  }
  const bindPager = (el, fn) => $$("button[data-p]", el).forEach((b) => (b.onclick = () => { fn(+b.dataset.p); el.closest(".view").scrollIntoView({ block: "start" }); }));

  /* ---------- 总览 ---------- */
  function pickCover(r) {
    const top = (r.events || [])[0];
    if (top) {
      const ms = top.item_ids.map((id) => state.byId[id]).filter(Boolean);
      const photo = ms.find((i) => i.image && !/\.png(\?|$)/i.test(i.image)) || ms.find((i) => i.image);
      if (photo) return photo;
    }
    const tops = r.summary.top_story_ids.map((id) => state.byId[id]).filter(Boolean);
    const photo = (i) => i.image && !/\.png(\?|$)/i.test(i.image);
    return tops.find(photo) || tops.find((i) => i.image) || tops[0] || r.items[0];
  }
  function renderOverview(r) {
    setTimeout(loadOvActions, 0);
    const s = r.summary, a = r.analysis, llm = a.llm || {}, cover = pickCover(r);
    const topCat = a.by_category[0], topEnt = a.entities[0];
    const points = llm.status === "ok" ? llm.key_points : [];
    $("#v-overview").innerHTML = `<div class="ov">
      <article class="cover-card ${cover.image ? "" : "typo"}" data-open="${cover.id}">
        ${imgTag(cover)}
        <div class="in"><span class="eyebrow">今日封面</span><h1>${esc(title(cover))}</h1>
          <div class="meta"><span class="type ${cover.source.type}">${TYPE[cover.source.type]}</span>${esc(cover.source.name)} · ${md(cover.published_at)} ${hm(cover.published_at)}</div></div>
      </article>
      <p class="digest"><span class="eyebrow">本期概览</span>
        ${r.range ? r.range.label : `过去 ${r.window.hours} 小时`}共收录 <b>${s.total_items}</b> 篇 AI 资讯，来自 ${s.sources_total} 个信源中的 <b class="b">${s.sources_contributing}</b> 个。${topCat?.count ? `<b class="b">${esc(topCat.name)}</b>篇数最多（${topCat.count} 篇，占 ${pct(topCat.count, s.total_items)}%）` : ""}${topEnt ? `，被提及最多的是 <b>${esc(topEnt.name)}</b>（${topEnt.count} 篇）` : ""}。${(r.events || []).length ? `其中 <b class="b">${r.events.length}</b> 个事件被多家信源同时报道，热度最高的是「${esc(r.events[0].title)}」（${r.events[0].source_count} 家）。` : ""}${(r.github?.repos || []).length ? `GitHub 趋势里日均增星最快的是 <b>${esc(r.github.repos[0].full_name)}</b>（约 +${r.github.repos[0].daily_rate.toLocaleString()} 星/天）。` : ""}官方渠道 ${a.by_source_type.official || 0} 篇、媒体 ${a.by_source_type.media || 0} 篇、社区 ${a.by_source_type.community || 0} 篇、研究 ${a.by_source_type.research || 0} 篇。</p>
      <div class="digest" id="ovActions" hidden></div>
      <aside class="brief glass">
        <span class="eyebrow">今日综述${llm.status === "ok" ? ` · ${esc(llm.provider || "")}` : ""}</span>
        <h3>${esc(fixHy(s.headline))}</h3>
        <p class="lead">${esc(llm.status === "ok" ? llm.overview : s.insights.slice(0, 2).join(" "))}</p>
        ${points.length ? `<ol class="points">${points.map((p) => `<li data-open="${p.refs[0]}">${esc(p.text)}<span class="refs">${p.refs.slice(0, 2).map((id) => state.byId[id] ? esc(state.byId[id].source.name) : "").filter(Boolean).join(" · ")}</span></li>`).join("")}</ol>`
          : `<ol class="points">${s.insights.map((x) => `<li>${esc(x)}</li>`).join("")}</ol>`}
        ${llm.status === "ok" && llm.outlook ? `<p class="outlook"><b>观察</b>${esc(llm.outlook)}</p>` : ""}
      </aside>
    </div>`;
  }

  /* 总览里的「今天该做什么」：服务端按规则算出待办，前端补上本机未保存的草稿 */
  const DRAFT_LABEL = (k) => k === "flow:new" ? "新建生产流" : k === "demand:new" ? "新建需求" : k === "research" ? "需求调研的方向" : k === "clues" ? "导入线索的内容" : k.startsWith("flow:") ? "编辑 " + k.slice(5) : k.startsWith("demand:") ? "编辑 " + k.slice(7) : k.startsWith("trial:") ? "记录一次验证 · " + k.slice(6) : k.startsWith("daily:") ? "每日记录 · " + k.split(":")[1] : k;
  async function goTodo(go) {
    if (go.act === "refresh") { $("#refreshBtn").click(); return; }
    if (go.act === "draft") {
      const k = go.key;
      if (k === "research") { setView("demands"); await loadDemands(); openResearch(); return; }
      if (k === "clues") { setView("demands"); await loadDemands(); openClues(); return; }
      if (k.startsWith("demand:")) { setView("demands"); await loadDemands(k === "demand:new" ? undefined : k.slice(7)); const d = (state.demands || []).find((x) => x.id === k.slice(7)); openDemandEditor(k === "demand:new" ? null : d || null); return; }
      if (k.startsWith("flow:")) { setView("flows"); await loadFlows(k === "flow:new" ? undefined : k.slice(5)); const f = (state.flows || []).find((x) => x.id === k.slice(5)); openFlowEditor(k === "flow:new" ? null : f || null); return; }
      const fid = k.startsWith("trial:") ? k.slice(6) : k.split(":")[1]; state.flTab = "trial"; setView("flows"); await loadFlows(fid); toast("在「验证记录」里点「记录一次验证 / 记录一天」，会提示恢复草稿"); return;
    }
    if (go.view === "flows") { state.flTab = go.tab || "diagram"; setView("flows"); await loadFlows(go.flow); }
    if (go.view === "demands") { state.dmTab = go.tab || state.dmTab; setView("demands"); await loadDemands(go.demand); }
  }
  async function loadOvActions() {
    const box = $("#ovActions"); if (!box) return;
    try {
      const todo = (await api("/api/todos")).items.map((x) => ({ ...x, level: x.level }));
      DR.keys().forEach((k) => todo.unshift({ level: 0, text: `有一份没写完的草稿：${DRAFT_LABEL(k)}`, go: { act: "draft", key: k }, label: "继续写" }));
      if (!todo.length) { box.innerHTML = `<span class="eyebrow">今天该做什么</span><span class="none-v">暂时没有待办：日报是最新的，生产流与需求也没有明显的缺口。</span>`; box.hidden = false; return; }
      const open = box.dataset.open === "1", list = open ? todo : todo.slice(0, 4);
      box.hidden = false; state.todos = todo;
      box.innerHTML = `<span class="eyebrow">今天该做什么 · ${todo.length} 件</span><ul class="todo">${list.map((x) => `<li class="l${x.level}"><i></i><span>${esc(x.text)}</span><button class="btn ghost sm" type="button" data-todo="${todo.indexOf(x)}">${esc(x.label)}</button></li>`).join("")}</ul>${todo.length > 4 ? `<a class="lk" style="cursor:pointer;margin-top:6px;display:inline-block" data-todo-more>${open ? "收起" : `还有 ${todo.length - 4} 件`}</a>` : ""}<a class="lk" style="cursor:pointer;margin:6px 0 0 14px;display:inline-block" data-view-link="matrix">完整匹配矩阵 →</a>`;
    } catch (e) { box.hidden = true; }
  }
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-todo]"); if (t && state.todos) goTodo(state.todos[+t.dataset.todo].go);
    if (e.target.closest("[data-todo-more]")) { const box = $("#ovActions"); box.dataset.open = box.dataset.open === "1" ? "0" : "1"; loadOvActions(); }
  });
  document.addEventListener("click", (e) => { const l = e.target.closest("[data-view-link]"); if (l) setView(l.dataset.viewLink); });

  /* ---------- 事件 ---------- */
  function renderEvents() {
    const r = state.report, evsAll = r.events || [];
    const evs = evsAll.filter((e) => matchQ("sqEvents", e.title, e.summary, e.sources, e.entities, (e.item_ids || []).map((id) => state.byId[id] && title(state.byId[id]))));
    const size = mobile() ? 3 : 4, pages = Math.max(1, Math.ceil(evs.length / size));
    state.ePage = Math.min(state.ePage, pages);
    const covered = r.summary.events_covered || 0, total = r.summary.total_items;
    $("#eventsInfo").textContent = evs.length ? `${Q("sqEvents") ? `匹配 ${evs.length} / ${evsAll.length}` : evs.length} 个多源事件 · 涵盖 ${covered} 篇（占 ${pct(covered, total)}%）· 按信源权重排热度` : "";
    if (!evs.length) { $("#events").innerHTML = evsAll.length ? noMatch("sqEvents", "事件") : `<div class="none">本期没有被多家信源同时报道的事件。</div>`; $("#eventsPager").innerHTML = ""; return; }
    const maxHeat = Math.max(...evs.map((e) => e.heat));
    const slice = evs.slice((state.ePage - 1) * size, state.ePage * size);
    $("#events").innerHTML = slice.map((e, n) => {
      const lead = state.byId[e.lead_item_id];
      return `<article class="evcard" data-ev="${e.id}" style="animation-delay:${n * 70}ms">
        <div class="evimg ${e.image ? "has-img" : ""}" data-open="${e.lead_item_id}">${e.image ? `<img src="${esc(e.image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove();this.parentElement?.classList.remove('has-img')">` : ""}<div class="big">${e.source_count}<small>家报道</small></div></div>
        <div class="evbody">
          <div class="evmeta"><span class="evheat">热度 ${e.heat}<i><b style="width:${(e.heat / maxHeat) * 100}%"></b></i></span>${e.has_official ? '<span class="type official">官方确认</span>' : ""}<span>${e.item_count} 篇 · ${esc(catLabel(e.category))}</span><span>首发 ${md(e.first_seen)} ${hm(e.first_seen)}</span></div>
          <h3 data-open="${e.lead_item_id}">${esc(fixHy(e.title))}</h3>
          <p>${esc(fixHy(e.summary))}</p>
          <div class="evsrc"><span>报道来源</span>${e.sources.map(esc).join(" · ")}</div>
          ${e.entities.length ? `<div class="evsrc" style="margin-top:2px"><span>涉及</span>${e.entities.slice(0, 5).map(esc).join("、")}</div>` : ""}
          <button class="evtoggle" data-toggle="${e.id}">${icon("right", 14)}<span>展开 ${e.item_count} 篇报道的时间线</span></button>
          <ol class="evtl">${e.item_ids.map((id) => state.byId[id]).filter(Boolean).map((i) => `<li data-open="${i.id}"><span class="tm">${md(i.published_at)} ${hm(i.published_at)}</span><span class="sr">${esc(i.source.name)}</span><span class="tt">${esc(title(i))}</span></li>`).join("")}</ol>
        </div></article>`;
    }).join("");
    $$("#events .evtoggle").forEach((b) => (b.onclick = () => { const c = b.closest(".evcard"); c.classList.toggle("open"); b.querySelector("span").textContent = c.classList.contains("open") ? "收起时间线" : `展开 ${c.querySelectorAll(".evtl li").length} 篇报道的时间线`; }));
    const pg = $("#eventsPager"); pg.innerHTML = pagerHTML(state.ePage, pages); bindPager(pg, (p) => { state.ePage = p; renderEvents(); });
  }

  /* ---------- GitHub 技术池 ---------- */
  const LANG_COLOR = { Python: "#3572A5", TypeScript: "#3178c6", JavaScript: "#e8c84a", Rust: "#dea584", Go: "#00ADD8", "C++": "#f34b7d", C: "#888", Java: "#b07219", Swift: "#F05138", Kotlin: "#A97BFF", Ruby: "#cc342d", "C#": "#178600", Shell: "#89e051", HTML: "#e34c26", Vue: "#41b883", Zig: "#ec915c", Dart: "#00B4AB" };
  const GH_BASE_FILTERS = [["all", "全部"], ["ai", "AI 相关"], ["今日趋势", "今日趋势"], ["本周趋势", "本周趋势"], ["新项目", "新项目"], ["Show HN", "Show HN"], ["free", "许可宽松"]];
  const GH_TRACK_FILTERS = [["streak", "连续上榜"], ["fresh", "新上榜"], ["boost", "加速中"]];
  const POT = { 高: 3, 中: 2, 低: 1, 不确定: 0 };
  function sparkHTML(r) {
    const t = r.track; if (!t || t.series.length < 2) return "";
    const v = t.series.map((p) => p.stars), lo = Math.min(...v), hi = Math.max(...v), W = 120, H = 30;
    const pts = v.map((y, i) => [(i / (v.length - 1)) * (W - 6) + 3, H - 4 - (hi === lo ? 0.5 : (y - lo) / (hi - lo)) * (H - 8)]);
    return `<div class="gh-trace"><svg viewBox="0 0 ${W} ${H}"><polyline fill="none" stroke="var(--blue-ink)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" points="${pts.map((p) => p.join(",")).join(" ")}"/><circle cx="${pts.at(-1)[0]}" cy="${pts.at(-1)[1]}" r="3" fill="var(--pink-ink)"/></svg>
      <span>上榜 ${t.days_seen} 天${t.stars_delta != null ? ` · 自 ${esc(t.first_seen.slice(5))} 起 <span class="up">+${t.stars_delta.toLocaleString()} ★</span>` : ""}</span></div>`;
  }
  function renderGithub() {
    const g = (state.report || {}).github || {}, all = g.repos || [];
    if (!all.length) {
      $("#ghInfo").textContent = "";
      $("#ghFilters").innerHTML = ""; $("#ghSort").innerHTML = ""; $("#ghPager").innerHTML = "";
      $("#ghGrid").innerHTML = `<div class="none">本期没有获取到 GitHub 数据${(g.errors || []).length ? "：" + esc(g.errors[0]) : "。"}</div>`; return;
    }
    const tr = g.tracking || { snapshot_days: 1 }, tracked = tr.snapshot_days >= 2;
    const GH_FILTERS = tracked ? [...GH_BASE_FILTERS, ...GH_TRACK_FILTERS] : GH_BASE_FILTERS;
    const has = (r, b) => (r.track?.badges || []).some((x) => x === b || x.startsWith(b));
    const match = (r, f) => f === "all" || (f === "ai" ? r.ai_related : f === "free" ? r.license_info.code === "permissive" : f === "streak" ? has(r, "连续") : f === "fresh" ? has(r, "新上榜") : f === "boost" ? has(r, "加速") : r.tags.includes(f));
    $("#ghTrack").innerHTML = tracked ? `持续跟踪已累计 <b>${tr.snapshot_days}</b> 天快照（自 ${esc(tr.started)} 起），共跟踪 <b>${tr.tracked_repos}</b> 个项目。` : `持续跟踪已开启：从 <b>${esc(tr.started || (state.report || {}).date || "今天")}</b> 起每次生成都会记录快照，累计到第 2 天后会出现「连续上榜 / 新上榜 / 加速」信号与星数走势。`;
    $("#ghInfo").textContent = `${all.length} 个项目 · 今日 ${g.streams["今日趋势"]} · 本周 ${g.streams["本周趋势"]} · 新建 ${g.streams["新项目"]}${g.streams["Show HN"] ? ` · Show HN ${g.streams["Show HN"]}` : ""} · 按日均新增星数折算`;
    $("#ghFilters").innerHTML = GH_FILTERS.map(([k, n]) => `<button data-f="${k}" class="${state.ghFilter === k ? "on" : ""}">${n}<small>${all.filter((r) => match(r, k)).length}</small></button>`).join("");
    $("#ghSort").innerHTML = [["rate", "日均增星"], ["stars", "总星数"], ["potential", "变现潜力"], ...(tracked ? [["days", "上榜天数"]] : [])].map(([k, n]) => `<button data-s="${k}" class="${state.ghSort === k ? "on" : ""}">${n}</button>`).join("");
    $$("#ghFilters button").forEach((b) => (b.onclick = () => { state.ghFilter = b.dataset.f; state.ghPage = 1; renderGithub(); }));
    $$("#ghSort button").forEach((b) => (b.onclick = () => { state.ghSort = b.dataset.s; state.ghPage = 1; renderGithub(); }));
    let list = all.filter((r) => match(r, state.ghFilter) && matchQ("sqGithub", r.full_name, r.desc_zh, r.description, r.topics, r.language, r.kind, r.license_info && r.license_info.label, r.monetization && r.monetization.idea, r.tags));
    if (state.ghSort === "days") list = [...list].sort((a, b) => b.track.streak - a.track.streak || b.track.days_seen - a.track.days_seen || b.daily_rate - a.daily_rate);
    else if (state.ghSort === "stars") list = [...list].sort((a, b) => b.stars - a.stars);
    else if (state.ghSort === "potential") list = [...list].sort((a, b) => (POT[b.monetization?.potential] ?? 0) - (POT[a.monetization?.potential] ?? 0) || b.daily_rate - a.daily_rate);
    const size = pageSizes().github, pages = Math.max(1, Math.ceil(list.length / size));
    state.ghPage = Math.min(state.ghPage, pages);
    const base = (state.ghPage - 1) * size;
    $("#ghGrid").innerHTML = list.slice(base, base + size).map((r, n) => {
      const m = r.monetization, lc = LANG_COLOR[r.language] || "var(--muted)";
      const desc = r.desc_zh || r.description || "（仓库没有填写描述）";
      return `<article class="ghcard" data-peek-repo="${esc(r.full_name)}" title="点击查看完整内容" style="animation-delay:${n * 60}ms">
        <div class="gh-top"><span class="gh-rank">#${base + n + 1}${r.track?.rank_change ? `<span class="${r.track.rank_change > 0 ? "up" : ""}" style="margin-left:4px;color:${r.track.rank_change > 0 ? "var(--pink-ink)" : "var(--muted)"}">${r.track.rank_change > 0 ? "↑" : "↓"}${Math.abs(r.track.rank_change)}</span>` : ""}</span><a class="gh-name" href="${esc(r.url)}" target="_blank" rel="noopener"><span class="own">${esc(r.owner)}/</span>${esc(r.name)}</a>
          <span class="gh-badges">${(r.track?.badges || []).map((b) => `<span class="gh-badge ${b === "加速" || b === "新上榜" ? "hot" : "stay"}">${esc(b)}</span>`).join("")}</span>
          <span class="gh-tags">${r.tags.map((t) => `<span class="gh-tag ${t === "新项目" ? "new" : ""}">${esc(t)}${t === "Show HN" && r.hn_points ? ` ▲${r.hn_points}` : ""}</span>`).join("")}</span></div>
        <p class="gh-desc">${esc(desc)}</p>
        ${r.desc_zh && r.description ? `<p class="gh-orig">${esc(r.description)}</p>` : ""}
        <div class="gh-meta">
          ${r.language ? `<span class="lang"><i style="background:${lc}"></i>${esc(r.language)}</span>` : ""}
          <span>★ ${r.stars.toLocaleString()}</span><span class="rate">日均 +${r.daily_rate.toLocaleString()}</span>${r.forks ? `<span>分叉 ${r.forks.toLocaleString()}</span>` : ""}
          ${r.created_at && r.tags.includes("新项目") ? `<span>创建于 ${esc(r.created_at)}</span>` : ""}
          <span class="lic ${r.license_info.code}" title="${esc(r.license_info.note)}">${esc(r.license_info.label)}</span>
          ${r.kind ? `<span class="kind">${esc(r.kind)}</span>` : ""}
        </div>
        ${m && m.idea ? `<div class="gh-money"><div class="hd">变现思路 <em>· 推测</em><span class="pot p${esc(m.potential)}">潜力 ${esc(m.potential)}</span></div><p>${esc(m.idea)}</p>${m.caveat ? `<small>需注意：${esc(m.caveat)}</small>` : ""}</div>` : ""}
        ${sparkHTML(r)}
        <div style="display:flex;align-items:center;gap:10px"><a class="gh-open" href="${esc(r.url)}" target="_blank" rel="noopener">在 GitHub 打开 ${icon("external", 14)}</a><button class="gh-flow" data-flow="${esc(r.full_name)}">设计生产流</button></div></article>`;
    }).join("") || noMatch("sqGithub", "项目");
    const pg = $("#ghPager"); pg.innerHTML = pagerHTML(state.ghPage, pages); bindPager(pg, (p) => { state.ghPage = p; renderGithub(); });
  }

  /* ---------- 生产流库 ---------- */
  const fmtY = (n) => (n == null ? "—" : "¥" + (n >= 1 ? (+n.toFixed(2)).toLocaleString() : +n.toFixed(4)));
  const CONF = { A: "ca", B: "cb", C: "cc" };
  const TIERS = ["抱怨", "凑合", "已付费", "已成交"], tierCls = (t) => ({ 抱怨: "cc", 凑合: "cb", 已付费: "ca", 已成交: "ok" })[t] || "";
  const val = (v) => (v === "" || v == null ? `<em class="none-v">未填</em>` : esc(v));
  const kv = (rows) => `<dl class="kv">${rows.map(([k, v, raw]) => `<dt>${k}</dt><dd>${raw ? v : val(v)}</dd>`).join("")}</dl>`;
  /* 卡片是横向滚动条：新增或切换后，把选中的那张滚进可见范围，免得「加了却看不到」 */
  function revealSelected(sel) {
    const box = $(sel), on = box && $(".fl-item.on", box);
    if (!on) return;
    const b = box.getBoundingClientRect(), r = on.getBoundingClientRect();
    if (r.left < b.left || r.right > b.right) box.scrollLeft += r.left - b.left - 12;
  }
  async function loadFlows(selectId) {
    try {
      const d = await api("/api/flows");
      state.flows = d.flows; state.flTech = d.tech; state.flUsage = d.usage;
      if (selectId) { state.flSel = selectId; state.flFilterKey = "all"; }
      if (!state.flows.find((f) => f.id === state.flSel)) state.flSel = state.flows[0]?.id;
      renderFlows(); refreshCleanBtn();
    } catch (e) { $("#flDetail").innerHTML = `<div class="fl-empty">生产流库读取失败：${esc(e.message)}</div>`; }
  }
  const FL_TABS = [["diagram", "示意图"], ["money", "成本与价值"], ["biz", "变现与交付"], ["link", "需求与技术"], ["trial", "验证记录"], ["eval", "评估"]];
  function renderFlows() {
    const all = state.flows || [], F = state.flFilterKey || "all";
    const counts = { all: all.length, rec: all.filter((f) => f.eval.recommended).length, todo: all.filter((f) => !f.eval.recommended).length };
    $("#flFilter").innerHTML = [["all", "全部"], ["rec", "已推荐"], ["todo", "待补全"]].map(([k, n]) => `<button data-k="${k}" class="${F === k ? "on" : ""}">${n} ${counts[k]}</button>`).join("");
    $$("#flFilter button").forEach((b) => (b.onclick = () => { state.flFilterKey = b.dataset.k; renderFlows(); }));
    const list = all.filter((f) => (F === "all" || (F === "rec" ? f.eval.recommended : !f.eval.recommended)) && matchQ("sqFlows", f.id, f.name, f.one_liner, f.status, "置信" + f.confidence, (f.agents || []).map((a) => [a.role, a.model]), f.tech_links, f.demand_links, f.monetization && f.monetization.payer));
    if (Q("sqFlows") && list.length && !list.some((f) => f.id === state.flSel)) state.flSel = list[0].id;
    $("#flList").innerHTML = list.map((f) => `<div class="fl-item ${f.id === state.flSel ? "on" : ""}" data-fl="${f.id}">
      <div class="id">${esc(f.id)}${f.draft ? " · 模型草稿" : ""}</div><h5>${esc(f.name || "（未命名）")}</h5>
      <div class="fl-chips"><span class="chip2">${esc(f.status)}</span><span class="chip2 ${CONF[f.confidence]}">置信 ${f.confidence}</span>${f.eval.priority ? '<span class="chip2 rec">优先验证</span>' : f.eval.recommended ? '<span class="chip2 rec">推荐</span>' : ""}<span class="chip2 ${f.eval.quality ? ({ 优: "ca", 良: "cb", 中: "cc", 待改: "cc" })[f.eval.quality.grade] : ""}" style="margin-left:auto" title="质量分 = 完整度 40% + 结构与账目体检 60%">${f.eval.quality ? "质量 " + f.eval.quality.score : Math.round(f.eval.completeness * 100) + "%"}</span></div>
      <div class="fl-prog"><i style="width:${f.eval.completeness * 100}%"></i></div></div>`).join("") || noMatch("sqFlows", "生产流");
    $$("#flList .fl-item").forEach((el) => (el.onclick = () => { state.flSel = el.dataset.fl; renderFlows(); }));
    revealSelected("#flList");
    renderFlowDetail();
  }
  function renderFlowDetail() {
    const f = (state.flows || []).find((x) => x.id === state.flSel), box = $("#flDetail");
    if (!f) { box.innerHTML = `<div class="fl-empty">还没有生产流。点右上角「新建生产流」，在「需求」里点「设计生产流」，或在技术池里点某个项目的「设计生产流」。</div>`; return; }
    const e = f.eval, tab = state.flTab || "diagram";
    box.innerHTML = `<div class="fl-head"><div><div class="fl-chips"><span class="chip2">${esc(f.id)}</span><span class="chip2">${esc(f.status)}</span><span class="chip2 ${CONF[f.confidence]}">置信度 ${f.confidence}</span>${f.draft ? '<span class="chip2 cc">模型草稿</span>' : ""}<span class="chip2">完整度 ${Math.round(e.completeness * 100)}%</span><span class="chip2 ${e.quality.score >= 70 ? "ca" : e.quality.score >= 50 ? "cb" : "cc"}" title="完整度 40% + 结构与账目体检 60%，规则计算">质量 ${e.quality.score} · ${e.quality.grade}</span>${e.priority ? '<span class="chip2 rec">优先验证</span>' : e.recommended ? '<span class="chip2 rec">推荐</span>' : '<span class="chip2">待补全</span>'}</div>
        <h3>${esc(f.name)}</h3><p>${esc(f.one_liner) || '<span class="none-v">未写一句话说明</span>'}</p></div>
        <div class="fl-actions"><button class="btn sm" id="flReview">AI 评审</button><button class="btn ghost sm" id="flEdit">编辑</button><button class="btn ghost sm" id="flDel">删除</button></div></div>
      <div class="fl-tabs">${FL_TABS.map(([k, n]) => `<button data-t="${k}" class="${k === tab ? "on" : ""}">${n}${k === "eval" && e.warnings.length ? ` <small style="color:var(--pink-ink)">${e.warnings.length}</small>` : k === "trial" && f.trials?.count ? ` <small>${f.trials.count}</small>` : ""}</button>`).join("")}</div>
      <div class="fl-pane">${flowPane(f, tab)}${tab === "link" ? upgradesBlock(f) : ""}</div>`;
    if (tab === "trial") bindTrials(f, box);
    $$(".fl-tabs button", box).forEach((b) => (b.onclick = () => { state.flTab = b.dataset.t; renderFlowDetail(); }));
    $$("[data-fix]", box).forEach((b) => (b.onclick = () => { openFlowEditor(f); $(`.ftabs button[data-t="${b.dataset.fix}"]`, $("#flModal"))?.click(); }));
    $("#flReview").onclick = () => reviewFlow(f);
    $("#flEdit").onclick = () => openFlowEditor(f);
    $("#flDel").onclick = () => confirmDelete(f);
    $$("[data-dm]", box).forEach((el) => (el.onclick = () => { state.dmSel = el.dataset.dm; setView("demands"); renderDemands(); }));
    if (tab === "diagram") requestAnimationFrame(() => drawLoops(box, f));
  }
  /* 技术池里出现了同类、许可证更宽松或增长更快的项目时，提示可以替换（规则算出，不经过模型） */
  function upgradesBlock(f) {
    const u = f.upgrades || [];
    if (!u.length) return `<div class="fl-sec" style="margin-top:16px"><h4>技术升级提示</h4><p class="none-v" style="margin:0;font-size:12.5px;line-height:1.7">${f.tech_links.length || f.fit?.tech_choices?.length ? "技术池里暂时没有比现用项目更合适的同类候选。" : "这条生产流还没有写技术依赖，所以没有可比较的对象。在「技术依赖」里填上 owner/name 形式的项目，这里就会随技术池更新给出替换提示。"}</p></div>`;
    return `<div class="fl-sec" style="margin-top:16px"><h4>技术升级提示</h4>${u.map((h) => `<div class="tr-box ${h.type === "replace" ? "up" : "warn"}"><b>${h.type === "replace" ? "可考虑替换" : "依赖需要复核"}</b><p style="margin:6px 0 0">${esc(h.text)}</p>${h.url ? `<a class="lk" href="${esc(h.url)}" target="_blank" rel="noopener" style="margin-top:8px;display:inline-block">打开 ${esc(h.alt)} ↗</a>` : ""}</div>`).join("")}<p class="foot-note">提示由规则算出（同类别、许可证更宽松、日均增长明显更快），只是线索，不会自动改动生产流。</p></div>`;
  }
  const LINT_TAB = ["基本", "编排", "成本与价值", "变现与交付", "需求·技术·证据"];
  function lintBlock(f) {
    const L = f.eval.lint || [], q = f.eval.quality;
    if (!L.length) return `<div class="fl-sec" style="margin-top:14px"><h4>质量体检 · ${q.score} 分</h4><p class="none-v" style="margin:0;font-size:12.5px">编排、验收、账目和证据的自洽性检查都通过了。</p></div>`;
    return `<div class="fl-sec" style="margin-top:14px"><h4>质量体检 · ${q.score} 分（${q.grade}）<small class="muted"> 必改 ${q.must} · 建议 ${q.tip}</small></h4><ul class="lint">${L.sort((a, b) => (a.sev === "must" ? 0 : 1) - (b.sev === "must" ? 0 : 1)).map((x) => `<li class="${x.sev}"><i></i><div><b>${x.sev === "must" ? "必改" : "建议"} · ${esc(x.cat)}</b><span>${esc(x.text)}</span></div><button class="btn ghost sm" type="button" data-fix="${x.tab}">去${LINT_TAB[x.tab]}修改</button></li>`).join("")}</ul></div>`;
  }
  function flowPane(f, tab) {
    const e = f.eval, c = f.cost, m = f.monetization, p = f.productization;
    if (tab === "diagram") return `${flowDiagram(f)}${agentTable(f)}`;
    if (tab === "trial") return `<div id="trBody"><p class="muted">正在读取验证记录…</p></div>`;
    if (tab === "money") {
      const u = f.source?.type === "system" && state.flUsage ? `<p class="none-v" style="margin:10px 0 0;font-size:12.5px;line-height:1.7">本平台当日模型用量：${state.flUsage.calls} 次调用 · 输入 ${state.flUsage.prompt_tokens.toLocaleString()} · 输出 ${state.flUsage.completion_tokens.toLocaleString()} tokens${state.flUsage.cost_yuan != null ? ` · 约 ${fmtY(state.flUsage.cost_yuan)}` : "（在 config.py 填入模型单价后可折算成本）"}</p>` : "";
      return `<div class="cols2"><div class="fl-sec"><h4>成本</h4>${kv([["单次成本", fmtY(c.per_run), 1], ["每月运行", c.runs_per_month == null ? "—" : c.runs_per_month.toLocaleString() + " 次", 1], ["月度成本（机器）", fmtY(e.monthly_cost), 1], ...(e.human_cost != null ? [["人工工时", c.human_hours_per_run + " 小时/次 × ¥" + c.hourly + "/小时 = " + fmtY(e.human_cost) + "/月", 1], ["含人工的月成本", fmtY(e.total_cost), 1]] : []), ["成本假设", c.assumption]])}${u}</div>
        <div class="fl-sec"><h4>价值</h4>${kv([["估算月价值", fmtY(f.value.monthly), 1], ["价值 / 成本", e.roi == null ? "—" : "× " + e.roi, 1], ["估算方法", f.value.method]])}<h4 style="margin-top:16px">效率</h4>${kv([["端到端", f.efficiency.end_to_end], ["人工介入", f.efficiency.human_touch], ["一次通过率", f.efficiency.first_pass_rate]])}</div></div>`;
    }
    if (tab === "biz") return `<div class="cols2"><div class="fl-sec"><h4>变现</h4>${kv([["付费主体", m.payer], ["变现方式", m.model], ["报价", m.price_per_month != null ? fmtY(m.price_per_month) + " / 月" + (m.price_note ? " · " + m.price_note : "") : m.price_note], ["替代方案", m.alternatives]])}</div>
        <div class="fl-sec"><h4>交付与产品化</h4>${kv([["交付方法", f.delivery]])}<div style="margin-top:12px"><span class="dots">${[1, 2, 3, 4, 5].map((i) => `<i class="${p.difficulty && i <= p.difficulty ? "on" : ""}"></i>`).join("")}</span>${p.difficulty ? `难度 ${p.difficulty} / 5` : '<span class="none-v">未评难度</span>'}</div>${p.blockers.length ? `<ul class="bul" style="margin-top:8px">${p.blockers.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}</div></div>`;
    if (tab === "link") {
      const lic = (n) => (state.flTech || []).find((t) => t.full_name.toLowerCase() === n.toLowerCase()), fit = f.fit;
      return `${fit ? `<div class="fit"><div class="fl-chips"><b style="font-size:13px">需求满足度</b><span class="chip2 ${fit.coverage === "全部满足" ? "ca" : fit.coverage === "部分满足" ? "cb" : "cc"}">${esc(fit.coverage)}</span></div>
          <h5>选用的技术与方法（我们有什么）</h5><ul>${fit.tech_choices.map((t) => `<li><b>${esc(t.name)}</b>：${esc(t.why)}</li>`).join("")}</ul>
          ${fit.gaps.length ? `<h5>仍然满足不了的部分</h5><ul>${fit.gaps.map((g) => `<li>${esc(g)}</li>`).join("")}</ul>` : ""}<h5>最小验证方案</h5><p>${esc(fit.mvp)}</p></div>` : ""}
        <div class="cols2"><div class="fl-sec"><h4>需求挂靠（市场要什么）</h4>${e.demand_info.length ? e.demand_info.map((d) => `<div class="link-card" ${d.found ? `data-dm="${esc(d.id)}"` : ""}><span><b>${esc(d.id)}</b> ${esc(d.title) || '<span class="none-v">不在需求库里</span>'}</span>${d.found ? `<span class="chip2 ${STR_CLS[d.strength]}">强度 ${esc(d.strength)}</span>` : ""}</div>`).join("") : '<span class="lk warn">尚未挂靠需求</span> <span class="none-v" style="font-size:12.5px">去「需求」页选一条，点「设计生产流」，或编辑时填需求编号</span>'}</div>
        <div class="fl-sec"><h4>技术依赖与许可</h4><div class="pill-list">${f.tech_links.length ? f.tech_links.map((n) => { const t = lic(n); return `<span class="lk ${t ? (t.code === "permissive" ? "ok" : "warn") : ""}">${esc(n)}${t ? " · " + esc(t.license) : " · 未在技术池"}</span>`; }).join("") : '<span class="none-v">无</span>'}</div>
          <h4 style="margin-top:16px">证据</h4>${f.evidence.length ? `<ul class="bul">${f.evidence.map((x) => `<li>${esc(x.note)}${x.url ? ` <a class="lk" href="${esc(x.url)}" target="_blank" rel="noopener">链接</a>` : ""}</li>`).join("")}</ul>` : '<span class="lk warn">暂无证据</span>'}</div></div>`;
    }
    return `<div class="fl-eval">${e.recommended ? `<b class="ok">${e.priority ? "优先验证" : "推荐"}</b> ：置信度、完整度、难度、需求挂靠与许可证都达标${e.priority ? "，且挂靠了强需求，可以立刻做小成本验证" : "，可以进入小成本验证"}。` : `<b class="no">暂未推荐</b> ，还差：<ul>${e.gaps.map((g) => `<li>${esc(g)}</li>`).join("")}</ul>`}${e.warnings.length ? `<ul class="warn">${e.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}</div>
      ${lintBlock(f)}
      ${e.missing.length ? `<div class="fl-sec" style="margin-top:14px"><h4>还没填的字段</h4><div class="pill-list">${e.missing.map((m) => `<span class="lk warn">${esc(m)}</span>`).join("")}</div></div>` : ""}`;
  }


  /* ---------- 验证记录：试运行与付费验证，置信度升级的依据 ---------- */
  const rate = (v) => (v == null ? "—" : Math.round(v * 100) + "%");
  /* 验证任务单：缺口、怎么做、怎样算过；平台自己运行的生产流可从运行日志导入真实记录 */
  function planHTML(f, p) {
    const tasks = p.tasks.map((t) => { const ok = t.have >= t.need; return `<li class="vt ${ok ? "ok" : ""}"><div class="vt-h"><span class="vt-n">${Math.min(t.have, t.need)} / ${t.need}</span><b>${esc(t.title)}</b>${ok ? '<span class="chip2 cc">已达成</span>' : ""}</div><div class="vt-bar"><i style="width:${Math.min(100, (t.have / t.need) * 100)}%"></i></div>${ok ? "" : `<p>${esc(t.how)}</p><p class="none-v">怎样算过：${esc(t.done)}</p>`}</li>`; }).join("");
    const warn = (p.warn || []).map((w) => `<div class="tr-box warn"><b>先注意</b><p style="margin:6px 0 0">${esc(w)}</p></div>`).join("");
    const sys = p.system ? `<div class="tr-box"><b>平台自己在跑这条生产流</b><p style="margin:6px 0 8px">运行日志里有 ${p.runs.length} 次真实运行，${p.importable} 次还没记为试运行。只导入真实发生过的，人工介入比例没有依据，会留空。${p.price.input == null ? "模型单价还没填，导入后成本为空；填了单价再导入，会自动算出每次的实际成本。" : ""}</p>
      <div class="vt-price"><label>输入单价 <input id="vpIn" type="number" min="0" step="0.01" value="${p.price.input ?? ""}" placeholder="元/百万 tokens"></label><label>输出单价 <input id="vpOut" type="number" min="0" step="0.01" value="${p.price.output ?? ""}" placeholder="元/百万 tokens"></label><button class="btn ghost sm" id="vpSave">保存单价</button><button class="btn sm" id="vpImport" ${p.importable ? "" : "disabled"}>导入 ${p.importable} 次运行</button></div></div>` : "";
    const hourly = `<div class="tr-box"><b>人工小时费率</b><p style="margin:6px 0 8px">把工时折算成钱用的单价。${p.price.hourly == null ? `还没填，先按默认 ¥${p.default_hourly}/小时（沿用生产流价值估算所用的费率）。` : ""}</p><div class="vt-price"><label>元/小时 <input id="vpHour" type="number" min="0" step="1" value="${p.price.hourly ?? ""}" placeholder="${p.default_hourly}"></label><button class="btn ghost sm" id="vpHourSave">保存费率</button></div></div>`;
    const script = `<details class="vt-script"><summary>付费方访谈提纲（6 个问题）</summary><ol>${p.script.map((q) => `<li>${esc(q)}</li>`).join("")}</ol><p class="none-v">${esc(p.rules)}</p><button class="btn ghost sm" id="vpCopy">复制提纲</button></details>`;
    return `<div class="fl-sec vt-box"><h4>验证任务单</h4>${warn}<ul class="vt-list">${tasks}</ul>${sys}${hourly}${script}</div>`;
  }
  function bindPlan(f, body, p) {
    if (!p) return;
    const cp = $("#vpCopy", body);
    if (cp) cp.onclick = async () => { try { await navigator.clipboard.writeText(p.script.map((q, i) => `${i + 1}. ${q}`).join("\n")); toast("提纲已复制"); } catch (e) { toast("复制失败，请手动选择文字", 3000); } };
    const sv = $("#vpSave", body);
    if (sv) sv.onclick = async () => {
      try { await api("/api/price", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ input: $("#vpIn", body).value, output: $("#vpOut", body).value }) }); state.flTab = "trial"; await loadFlows(f.id); toast("单价已保存"); }
      catch (e) { toast("保存失败：" + e.message, 3500); }
    };
    const hs = $("#vpHourSave", body);
    if (hs) hs.onclick = async () => {
      try { await api("/api/price", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ hourly: $("#vpHour", body).value }) }); state.flTab = "trial"; await loadFlows(f.id); toast("费率已保存，写回生产流后生效"); }
      catch (e) { toast("保存失败：" + e.message, 3500); }
    };
    const im = $("#vpImport", body);
    if (im) im.onclick = async () => {
      im.disabled = true;
      try { const r = await api(`/api/flows/${f.id}/import-runs`, { method: "POST" }); await loadFlows(f.id); toast(`已导入 ${r.imported} 次真实运行`); }
      catch (e) { im.disabled = false; toast("导入失败：" + e.message, 3500); }
    };
  }
  /* ---------- 每日记录：试运行期间逐天填写，汇总成一条试运行记录 ---------- */
  async function loadDaily(f, body) {
    const box = $("#dlBox", body); if (!box) return;
    let d;
    try { d = await api(`/api/dailylog?flow=${f.id}`); } catch (e) { box.innerHTML = `<h4>每日记录</h4><p class="muted">读取失败：${esc(e.message)}</p>`; return; }
    const s = d.summary, all = state.dlAll === f.id, list = all ? d.entries : d.entries.slice(-7);
    const pc = (v) => (v == null ? "—" : (v * 100).toFixed(v < 0.1 ? 1 : 0) + "%");
    const sum = s.days
      ? `已记 <b>${s.days}</b> / ${s.target_days} 天，一次通过 <b>${s.first_pass_days}</b> 天；抽查 ${s.checked} 条、误报 <b>${s.false_pos}</b> 条（误报率 <b>${pc(s.fp_rate)}</b>，验收线 5%、放弃线 10%）${s.fetch_ok_rate != null ? `；抓取成功率 ${pc(s.fetch_ok_rate)}` : ""}；人工共 ${s.minutes} 分钟（平均每天 ${s.minutes_per_day} 分钟）${s.cost_days ? `；花费 ${fmtY(s.cost)}` : ""}。${s.reasons.length ? `返工原因：${s.reasons.map((r) => `${esc(r.name)} ${r.count}`).join("、")}。` : ""}`
      : "还没有记录。试运行开始后，每天花 2 分钟填一行；填满几天后可以一键汇总成「试运行」记录。";
    const alerts = (s.alerts || []).map((a) => `<div class="tr-box ${/放弃线|盖不住/.test(a) ? "warn" : ""}"><p style="margin:0">${esc(a)}</p></div>`).join("");
    const rows = list.map((e) => `<tr data-dl="${esc(e.date)}" title="点击修改这一天"><td>${esc(e.date)}</td><td><span class="st ${e.first_pass ? "" : "err"}">${e.first_pass ? "一次通过" : esc(e.reason || "需返工")}</span></td><td class="num" data-l="抽查/误报">${e.checked == null ? "—" : e.checked + " / " + (e.false_pos ?? 0)}</td><td class="num" data-l="抓取">${e.pages_total == null ? "—" : (e.pages_ok ?? 0) + "/" + e.pages_total}</td><td class="num" data-l="人工分钟">${e.minutes}</td><td class="num" data-l="花费">${fmtY(e.cost)}</td><td>${e.rolled ? `<span class="chip2 cc">已汇总 ${esc(e.rolled)}</span>` : ""}</td></tr>`).join("");
    box.innerHTML = `<div class="tr-head"><h4>每日记录</h4><span class="vt-n">${s.days} / ${s.target_days} 天</span><span style="flex:1"></span><button class="btn sm" id="dlAdd">记录一天</button>${s.unrolled ? `<button class="btn ghost sm" id="dlRoll">把未汇总的 ${s.unrolled} 天汇总成试运行记录</button>` : ""}</div>
      <div class="vt-bar" style="margin:0 0 10px"><i style="width:${Math.min(100, (s.days / s.target_days) * 100)}%"></i></div>
      <p class="tr-prose" style="margin:0 0 10px">${sum}</p>${alerts}
      ${list.length ? `<div class="tbl-wrap"><table class="tbl trs dl"><thead><tr><th>日期</th><th>结果</th><th class="num">抽查 / 误报</th><th class="num">抓取成功</th><th class="num">人工分钟</th><th class="num">花费</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>${d.entries.length > 7 ? `<button class="btn ghost sm" id="dlMore" style="margin-top:8px">${all ? "只看最近 7 天" : `展开全部 ${d.entries.length} 天`}</button>` : ""}` : ""}
      <p class="foot-note">汇总规则：一周里至少 6 天一次通过，这周才记「一次通过」；成本是每天花费的合计（每天都填了才写入）；人工工时 = 分钟合计 ÷ 60；覆盖次数 = 天数。完整口径见「验证模板」文件夹里的模板。</p>`;
    $("#dlAdd", box).onclick = () => openDailyEditor(f, d, null);
    $$("[data-dl]", box).forEach((tr) => (tr.onclick = () => openDailyEditor(f, d, d.entries.find((e) => e.date === tr.dataset.dl))));
    const more = $("#dlMore", box); if (more) more.onclick = () => { state.dlAll = all ? null : f.id; loadDaily(f, body); };
    const roll = $("#dlRoll", box);
    if (roll) roll.onclick = async () => {
      roll.disabled = true; roll.textContent = "汇总中…";
      try { const t = await api(`/api/flows/${f.id}/rollup-dailylog`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); state.flTab = "trial"; await loadFlows(f.id); toast(`已汇总为 ${t.id}，记得点「写回生产流」`, 4200); }
      catch (e) { roll.disabled = false; roll.textContent = "汇总失败，重试"; toast("汇总失败：" + e.message, 3500); }
    };
  }
  function openDailyEditor(f, d, e) {
    const M = $("#flModal"); M.hidden = false;
    const last = d.entries.at(-1), now = new Date(), nextDay = last ? new Date(new Date(last.date + "T00:00:00").getTime() + 864e5) : now;
    const pad = (n) => String(n).padStart(2, "0"), fmt = (x) => `${x.getFullYear()}-${pad(x.getMonth() + 1)}-${pad(x.getDate())}`;
    const day = e ? e.date : fmt(nextDay > now ? now : nextDay);
    const v = (k) => (e && e[k] != null ? esc(e[k]) : "");
    M.innerHTML = `<div class="dlg sm" style="width:min(600px,100%)"><div class="dlg-hd"><h3>${e ? "修改" : "记录"}一天 · ${esc(f.id)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><div class="two keep"><div class="fld"><label>日期</label><input type="date" data-d="date" value="${day}" ${e ? "disabled" : ""}></div><div class="fld"><label>当天一次通过吗<em>简报不用改一个字就能发</em></label><select data-d="first_pass"><option value="1" ${!e || e.first_pass ? "selected" : ""}>是，一次通过</option><option value="" ${e && !e.first_pass ? "selected" : ""}>否，需要返工</option></select></div></div>
        <div class="two keep"><div class="fld"><label>抓取成功页数</label><input data-d="pages_ok" inputmode="numeric" value="${v("pages_ok")}" placeholder="例如 14"></div><div class="fld"><label>总页数</label><input data-d="pages_total" inputmode="numeric" value="${v("pages_total")}" placeholder="例如 15"></div></div>
        <div class="two keep"><div class="fld"><label>变动条数</label><input data-d="changes" inputmode="numeric" value="${v("changes")}"></div><div class="fld"><label>漏报几条<em>你发现了但简报没报</em></label><input data-d="missed" inputmode="numeric" value="${v("missed")}"></div></div>
        <div class="two keep"><div class="fld"><label>抽查几条<em>每天随机核对 3 条</em></label><input data-d="checked" inputmode="numeric" value="${v("checked")}"></div><div class="fld"><label>其中误报几条</label><input data-d="false_pos" inputmode="numeric" value="${v("false_pos")}"></div></div>
        <div class="two keep"><div class="fld"><label>人工分钟<em>必填，没有就填 0</em></label><input data-d="minutes" inputmode="decimal" value="${v("minutes")}" placeholder="例如 12"></div><div class="fld"><label>当天花费（元）<em>模型 + 抓取，不含固定月费</em></label><input data-d="cost" inputmode="decimal" value="${v("cost")}" placeholder="例如 0.7"></div></div>
        <div class="fld" data-rs ${!e || e.first_pass ? "hidden" : ""}><label>返工原因</label><select data-d="reason">${d.reasons.map((r) => `<option ${e && e.reason === r ? "selected" : ""}>${esc(r)}</option>`).join("")}</select></div>
        <div class="fld"><label>说明</label><textarea data-d="note" placeholder="当天遇到的问题、做了什么">${v("note")}</textarea></div></div>
      <div class="dlg-ft"><span class="hint" id="dHint"></span>${e && !e.rolled ? '<button class="btn ghost sm" id="dlDel" type="button">删除这一天</button>' : ""}<button class="btn ghost sm" data-x type="button">取消</button><button class="btn sm" id="dlSave" type="button">保存</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    const fp = $("[data-d=first_pass]", M); fp.onchange = () => { $("[data-rs]", M).hidden = !!fp.value; };
    const hint = (t) => { $("#dHint", M).style.color = "var(--pink-ink)"; $("#dHint", M).textContent = t; };
    const refresh = async () => { closeModal(); state.flTab = "trial"; await loadFlows(f.id); };
    $("#dlSave", M).onclick = async () => {
      const o = { flow_id: f.id }; $$("[data-d]", M).forEach((el) => (o[el.dataset.d] = el.value.trim())); o.first_pass = !!o.first_pass; if (e) o.date = e.date;
      if (o.minutes === "") { hint("人工分钟必须填写，没有就填 0"); $("[data-d=minutes]", M).focus(); return; }
      const btn = $("#dlSave", M); btn.disabled = true; btn.textContent = "保存中…";
      try { await api("/api/dailylog", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }); await refresh(); toast("已记录"); }
      catch (err) { btn.disabled = false; btn.textContent = "保存"; hint("保存失败：" + err.message); }
    };
    const del = $("#dlDel", M);
    if (del) del.onclick = async () => { try { await api(`/api/dailylog/${f.id}/${e.date}`, { method: "DELETE" }); await refresh(); toast("已删除这一天"); } catch (err) { hint("删除失败：" + err.message); } };
    DR.attach(M, "daily:" + f.id + ":" + (e ? e.date : "new"));
  }
  async function bindTrials(f, box) {
    const body = $("#trBody", box); if (!body) return;
    let list = [];
    try { list = (await api(`/api/trials?flow=${f.id}`)).trials; } catch (e) { body.innerHTML = `<p class="muted">读取失败：${esc(e.message)}</p>`; return; }
    const t = f.trials || { stats: {}, suggest: {}, demand_hints: [] }, st = t.stats, sg = t.suggest;
    const prose = st.runs || st.pay_total
      ? `${st.runs ? `共 <b>${st.runs}</b> 次试运行，一次通过 <b>${st.first_pass}</b> 次（${rate(st.first_pass_rate)}）${st.avg_cost != null ? `，平均单次成本 <b>${fmtY(st.avg_cost)}</b>（${st.cost_n} 次有记录）` : "，还没有记录实际成本"}${st.avg_human_pct != null ? `，人工介入约 <b>${st.avg_human_pct}%</b>` : ""}${st.hours_per_run != null ? `，人工约 <b>${st.hours_per_run}</b> 小时/次（${st.hours_n} 条有工时）` : "，还没有记录人工工时"}。` : "还没有试运行记录。"}${st.pay_total ? ` 付费验证 <b>${st.pay_total}</b> 次：愿意付费 <b>${st.pay_yes}</b>、拒绝 <b>${st.pay_no}</b>${st.avg_price != null ? `，愿意付费的平均报价 ${fmtY(st.avg_price)}` : ""}。` : " 还没有付费验证记录。"}`
      : "还没有任何验证记录。置信度只能随实测证据上调：先真实跑几次、记下结果，再拿给潜在付费方看。";
    const sugg = sg.to
      ? `<div class="tr-box up"><b>建议把置信度从 ${esc(sg.current)} 上调为 ${esc(sg.to)}</b><ul class="bul">${sg.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul><button class="btn sm" id="trApply">写回生产流（成本、通过率、置信度）</button></div>`
      : `<div class="tr-box"><b>现在是 ${esc(sg.current || f.confidence)} 级，暂不满足上调条件</b>${sg.next?.length ? `<ul class="bul">${sg.next.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}${st.runs ? `<button class="btn ghost sm" id="trApply">只把实测成本与通过率写回生产流</button>` : ""}</div>`;
    const hints = (t.demand_hints || []).map((h) => `<div class="tr-box warn"><b>需求侧提示</b><p style="margin:6px 0 0">${esc(h.text)}。</p><button class="btn ghost sm" data-dm="${esc(h.demand_id)}" style="margin-top:8px">去看这条需求</button></div>`).join("");
    const rows = list.map((r) => r.kind === "试运行"
      ? `<tr><td>${esc(r.date)}</td><td><span class="chip2">试运行</span></td><td><span class="st ${r.first_pass ? "" : "err"}">${r.first_pass ? "一次通过" : "需返工"}</span></td><td class="num" data-l="成本">${fmtY(r.cost)}</td><td class="num" data-l="人工">${[r.human_pct == null ? "" : r.human_pct + "%", r.hours == null ? "" : r.hours + " 小时" + (r.runs_covered > 1 ? "/" + r.runs_covered + " 次" : "")].filter(Boolean).join(" · ") || "—"}</td><td class="clip2">${esc(r.note) || "—"}${r.url ? ` <a class="lk" href="${esc(r.url)}" target="_blank" rel="noopener">链接</a>` : ""}</td><td><button class="x" data-trdel="${esc(r.id)}" title="删除" aria-label="删除">${icon("close", 14)}</button></td></tr>`
      : `<tr><td>${esc(r.date)}</td><td><span class="chip2 cb">付费验证</span></td><td><span class="st ${r.reaction === "愿意付费" ? "" : r.reaction === "拒绝" ? "err" : "idle"}">${esc(r.reaction)}</span></td><td class="num" data-l="报价">${fmtY(r.price)}</td><td class="num" data-l="对象">—</td><td class="clip2">${esc(r.who)}${r.who && r.note ? "：" : ""}${esc(r.note) || (r.who ? "" : "—")}${r.url ? ` <a class="lk" href="${esc(r.url)}" target="_blank" rel="noopener">链接</a>` : ""}</td><td><button class="x" data-trdel="${esc(r.id)}" title="删除" aria-label="删除">${icon("close", 14)}</button></td></tr>`).join("");
    let plan = null;
    try { plan = await api(`/api/validation?flow=${f.id}`); } catch (e) { plan = null; }
    body.innerHTML = `${plan ? planHTML(f, plan) : ""}<div id="dlBox" class="fl-sec vt-box"><h4>每日记录</h4><p class="muted">正在读取…</p></div><p class="tr-prose">${prose}</p>${sugg}${hints}
      <div class="tr-head"><h4>记录</h4><button class="btn sm" id="trAdd">记录一次验证</button></div>
      ${list.length ? `<div class="tbl-wrap"><table class="tbl trs"><thead><tr><th>日期</th><th>类型</th><th>结果</th><th class="num">成本 / 报价</th><th class="num">人工介入</th><th>说明</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="muted" style="margin:6px 0 0">还没有记录。</p>`}`;
    $("#trAdd", body).onclick = () => openTrialEditor(f);
    bindPlan(f, body, plan);
    loadDaily(f, body);
    const ap = $("#trApply", body);
    if (ap) ap.onclick = async () => {
      ap.disabled = true; ap.textContent = "写回中…";
      try { const r = await api(`/api/flows/${f.id}/apply-trials`, { method: "POST" }); await loadFlows(f.id); toast(r.changed.length ? "已写回：" + r.changed.join("；") : "没有可写回的实测数据", 4200); }
      catch (e) { ap.disabled = false; ap.textContent = "写回失败，重试"; toast("写回失败：" + e.message, 3500); }
    };
    $$("[data-trdel]", body).forEach((b) => (b.onclick = async () => { try { await api(`/api/trials/${b.dataset.trdel}`, { method: "DELETE" }); await loadFlows(f.id); toast("已删除这条记录"); } catch (e) { toast("删除失败：" + e.message, 3500); } }));
  }
  function openTrialEditor(f) {
    const M = $("#flModal"); M.hidden = false;
    const today = new Date().toISOString().slice(0, 10);
    M.innerHTML = `<div class="dlg sm" style="width:min(560px,100%)"><div class="dlg-hd"><h3>记录一次验证 · ${esc(f.id)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><div class="two"><div class="fld"><label>类型</label><select data-t="kind"><option>试运行</option><option>付费验证</option></select></div><div class="fld"><label>日期</label><input type="date" data-t="date" value="${today}"></div></div>
        <div data-for="试运行"><div class="two"><div class="fld"><label>一次通过吗<em>无需返工即达到验收标准</em></label><select data-t="first_pass"><option value="1">是，一次通过</option><option value="">否，需要返工</option></select></div><div class="fld"><label>实际花费合计（元）<em>模型、抓取、素材的合计；覆盖多次运行时填总额</em></label><input data-t="cost" inputmode="decimal" placeholder="例如 0.8"></div></div>
          <div class="two"><div class="fld"><label>人工工时（小时）<em>你自己花的：抽检、改错、处理报错</em></label><input data-t="hours" inputmode="decimal" placeholder="例如 3"></div><div class="fld"><label>这条记录覆盖几次运行<em>跑了 2 周每天一次就填 14，默认 1</em></label><input data-t="runs_covered" inputmode="numeric" placeholder="1"></div></div>
          <div class="fld"><label>人工介入比例（%）<em>人工做了多大一部分</em></label><input data-t="human_pct" inputmode="decimal" placeholder="0–100"></div></div>
        <div data-for="付费验证" hidden><div class="two"><div class="fld"><label>对方的反应</label><select data-t="reaction"><option>愿意付费</option><option>有兴趣</option><option>拒绝</option></select></div><div class="fld"><label>报价（元 / 月，没有可空）</label><input data-t="price" inputmode="decimal"></div></div>
          <div class="fld"><label>对方是谁<em>别写真实姓名，写身份即可</em></label><input data-t="who" placeholder="例如：一家 5 人跨境电商店主"></div></div>
        <div class="fld"><label>说明</label><textarea data-t="note" placeholder="跑了什么、结果怎样、对方原话"></textarea></div><div class="fld"><label>证据链接（可空）</label><input data-t="url" placeholder="https://"></div></div>
      <div class="dlg-ft"><span class="hint" id="fHint"></span><button class="btn ghost sm" data-x type="button">取消</button><button class="btn sm" id="trSave" type="button">保存</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    const kind = $("[data-t=kind]", M), sync = () => $$("[data-for]", M).forEach((el) => (el.hidden = el.dataset.for !== kind.value)); kind.onchange = sync;
    $("#trSave", M).onclick = async () => {
      const o = { flow_id: f.id }; $$("[data-t]", M).forEach((el) => (o[el.dataset.t] = el.value.trim())); o.first_pass = !!o.first_pass;
      const btn = $("#trSave", M); btn.disabled = true; btn.textContent = "保存中…";
      try { await api("/api/trials", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }); closeModal(); state.flTab = "trial"; await loadFlows(f.id); toast("已记录"); }
      catch (e) { btn.disabled = false; btn.textContent = "保存"; $("#fHint", M).style.color = "var(--pink-ink)"; $("#fHint", M).textContent = "保存失败：" + e.message; }
    };
    DR.attach(M, "trial:" + f.id);
  }

  /* ---------- 生产流示意图 ---------- */
  const clip = (t, n) => { t = String(t || ""); return t.length > n ? t.slice(0, n) + "…" : t; };
  const KIND_CLS = { 模型: "m", 程序: "p", 人工: "h" };
  function flowDiagram(f) {
    const ag = f.agents;
    if (!ag.length) return '<span class="none-v">还没有编排智能体</span>';
    const arrow = (label) => `<div class="da"><span title="${esc(label)}">${esc(label)}</span></div>`;
    let h = `<div class="dn io" data-peek-node="in" tabindex="0" title="点击查看完整内容"><small>输入</small><b>${esc(f.input.data) || "—"}</b></div>`;
    ag.forEach((a, i) => {
      h += arrow(i === 0 ? "" : ag[i - 1].handoff);
      h += `<div class="dn ${KIND_CLS[a.kind] || "m"}" data-role="${esc(a.role)}" data-peek-node="${i}" tabindex="0" title="点击查看完整内容"><small>${esc(a.kind)}</small><b>${esc(a.role)}</b><span class="md">${esc(a.model) || "—"}</span><p>${esc(a.job)}</p></div>`;
    });
    h += arrow(ag.at(-1).handoff);
    h += `<div class="dn io out" data-peek-node="out" tabindex="0" title="点击查看完整内容"><small>输出</small><b>${esc(f.output.format) || "—"}</b></div>`;
    return `<div class="dg"><div class="dg-inner"><div class="dg-row">${h}</div><svg class="dg-loops"></svg></div></div>
      <div class="dg-legend"><span><i class="m"></i>模型</span><span><i class="p"></i>程序</span><span><i class="h"></i>人工</span><span><i class="rv"></i>虚线：验收 / 退回</span></div>`;
  }
  function agentTable(f) {
    if (!f.agents.length) return "";
    const c = (v) => `<div class="cell">${esc(v) || "—"}</div>`;
    return `<div class="tbl-wrap"><table class="tbl roles" style="margin:16px 0 0"><thead><tr><th>角色</th><th>模型 / 工具</th><th>做什么</th><th>交接物</th><th>验收者</th><th>失败时</th></tr></thead><tbody>${f.agents.map((a, i) => `<tr data-peek-role="${i}" title="点击查看完整内容"><td><b>${esc(a.role)}</b></td><td>${c(a.model)}</td><td>${c(a.job)}</td><td>${c(a.handoff)}</td><td>${c(a.review_by)}</td><td>${a.fallback ? c(a.fallback) : '<span class="none-v">未写</span>'}</td></tr>`).join("")}</tbody></table></div>`;
  }
  function drawLoops(root, f) {
    const dg = $(".dg", root), inner = $(".dg-inner", root), row = $(".dg-row", root), svg = $(".dg-loops", root);
    if (!row || !svg) return;
    const nodes = Object.fromEntries($$(".dn[data-role]", row).map((n) => [n.dataset.role, n]));
    const loops = [];
    f.agents.forEach((a) => { if (a.review_by && nodes[a.review_by] && nodes[a.role] && a.review_by !== a.role) loops.push([nodes[a.role], nodes[a.review_by]]); });
    const H = loops.length ? 30 + loops.length * 14 : 0, cx = (n) => n.offsetLeft + n.offsetWidth / 2;
    inner.style.transform = ""; inner.style.paddingBottom = H + "px";
    svg.setAttribute("width", row.offsetWidth); svg.setAttribute("height", H); svg.style.top = row.offsetHeight + 6 + "px"; svg.style.display = H ? "block" : "none";
    svg.innerHTML = `<defs><marker id="ah" viewBox="0 0 8 8" refX="6" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1l6 3-6 3z" fill="var(--pink-ink)"/></marker></defs>` + loops.map(([from, to], k) => {
      const x1 = cx(from), x2 = cx(to), d = 18 + k * 14;
      return `<path d="M${x1} 2 C ${x1} ${d + 16}, ${x2} ${d + 16}, ${x2} 2" fill="none" stroke="var(--pink-ink)" stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#ah)" marker-start="url(#ah)"/>`;
    }).join("");
    const need = inner.scrollWidth, have = dg.clientWidth, k = Math.min(1, Math.max(0.55, have / need));
    inner.style.transform = k < 1 ? `scale(${k})` : "";
    dg.style.height = Math.ceil(inner.offsetHeight * k) + "px";
    dg.style.overflowX = need * k > have + 2 ? "auto" : "hidden";
  }
  addEventListener("resize", () => { if (state.view === "flows" && state.flows && (state.flTab || "diagram") === "diagram") { const f = state.flows.find((x) => x.id === state.flSel); if (f) drawLoops($("#flDetail"), f); } });

  function draftBanner(seed, flow) {
    const t = seed.trace, fit = flow.fit;
    return `<div class="draft-box"><div class="draft-note">这是智能体引擎起草的初稿：置信度固定为 C，证据为空，金额与耗时均为估算。请逐项核对、补全后再保存。${t ? `<br>过程：查阅了 ${esc([...new Set(t.tools)].join("、") || "（未调用工具）")}；校验修复 ${t.repairs} 轮${(t.critic_changes || []).length ? `；审稿改动 ${t.critic_changes.length} 处` : ""}。` : ""}</div>
      ${fit ? `<div class="fitbox"><div class="fl-chips"><b>需求满足度</b><span class="chip2 ${fit.coverage === "全部满足" ? "ca" : fit.coverage === "部分满足" ? "cb" : "cc"}">${esc(fit.coverage)}</span></div>
        <h5>选用的技术与方法（我们有什么）</h5><ul style="margin:0;padding-left:18px">${fit.tech_choices.map((c) => `<li><b>${esc(c.name)}</b>：${esc(c.why)}</li>`).join("")}</ul>
        ${fit.gaps.length ? `<h5>仍然满足不了</h5><ul style="margin:0;padding-left:18px">${fit.gaps.map((g) => `<li>${esc(g)}</li>`).join("")}</ul>` : ""}<h5>最小验证方案</h5><div>${esc(fit.mvp)}</div></div>` : ""}</div>`;
  }

  /* ---------- 需求库 ---------- */
  const STR_CLS = { 强: "ca", 中: "cb", 弱: "cc" };
  const DM_TABS = [["overview", "概述"], ["track", "跟踪"], ["sources", "来源帖子"], ["solve", "满足方案"]];
  const TREND_CLS = { 升温: "cc", 降温: "cb", 持平: "", 信号不足: "" };
  const TREND_ICON = { 升温: "↑", 降温: "↓", 持平: "→", 信号不足: "·" };
  async function loadDemands(selectId) {
    try {
      const d = await api("/api/demands");
      state.demands = d.demands;
      if (selectId) { state.dmSel = selectId; state.dmFilterKey = "all"; }
      if (!state.demands.find((x) => x.id === state.dmSel)) state.dmSel = state.demands[0]?.id;
      if (state.view === "demands") renderDemands();
    } catch (e) { if (state.view === "demands") $("#dmDetail").innerHTML = `<div class="fl-empty">需求库读取失败：${esc(e.message)}</div>`; }
  }
  function renderDemands() {
    const all = state.demands || [], F = state.dmFilterKey || "all";
    $("#dmFilter").innerHTML = [["all", "全部"], ["强", "强"], ["中", "中"], ["弱", "弱"]].map(([k, n]) => `<button data-k="${k}" class="${F === k ? "on" : ""}">${n} ${k === "all" ? all.length : all.filter((d) => d.strength === k).length}</button>`).join("");
    $$("#dmFilter button").forEach((b) => (b.onclick = () => { state.dmFilterKey = b.dataset.k; renderDemands(); }));
    const list = all.filter((d) => (F === "all" || d.strength === F) && matchQ("sqDemands", d.id, d.title, d.problem, d.tags, d.keywords, d.status, "强度" + d.strength, (d.sources || []).map((x) => x.title || x.quote)));
    if (Q("sqDemands") && list.length && !list.some((d) => d.id === state.dmSel)) state.dmSel = list[0].id;
    $("#dmList").innerHTML = list.map((d) => `<div class="fl-item ${d.id === state.dmSel ? "on" : ""}" data-dm="${d.id}">
      <div class="id">${esc(d.id)}</div><h5>${esc(d.title)}</h5>
      <div class="fl-chips"><span class="chip2 ${STR_CLS[d.strength]}">强度 ${esc(d.strength)}</span><span class="chip2">${esc(d.status)}</span>${d.track ? `<span class="chip2 ${TREND_CLS[d.track.trend]}">${TREND_ICON[d.track.trend]} ${esc(d.track.trend)}</span>` : ""}<span class="chip2" style="margin-left:auto">${d.sources.length} 个来源</span></div></div>`).join("") || `<div class="fl-empty" style="padding:20px">没有符合条件的需求</div>`;
    $$("#dmList .fl-item").forEach((el) => (el.onclick = () => { state.dmSel = el.dataset.dm; renderDemands(); }));
    if (!list.length && all.length) $("#dmList").innerHTML = noMatch("sqDemands", "需求");
    revealSelected("#dmList");
    const d = all.find((x) => x.id === state.dmSel), box = $("#dmDetail");
    if (!d) { box.innerHTML = `<div class="fl-empty">需求库是空的。点右上角「需求调研」让智能体去社区里挖需求或找玩法，或用「导入线索」贴入你在 X、小红书上看到的原话。</div>`; return; }
    const tab = state.dmTab || "overview";
    box.innerHTML = `<div class="fl-head"><div><div class="fl-chips"><span class="chip2">${esc(d.id)}</span><span class="chip2 ${STR_CLS[d.strength]}">强度 ${esc(d.strength)}</span><span class="chip2">${esc(d.status)}</span><span class="chip2 ${d.check.verified_quotes ? "ok" : "cc"}">${d.check.verified_quotes} 条原文摘录已核对</span>${d.check.tier ? `<span class="chip2 ${tierCls(d.check.tier)}" title="来源里最高的证据档位，强度按它核定">证据 ${esc(d.check.tier)}</span>` : ""}${d.origin?.type === "research" ? '<span class="chip2">调研得来</span>' : d.origin?.type === "clues" ? '<span class="chip2">线索导入</span>' : ""}</div>
        <h3>${esc(d.title)}</h3><p>${esc(d.problem)}</p></div>
        <div class="fl-actions"><button class="btn sm" id="dmToFlow">设计生产流</button><button class="btn ghost sm" id="dmEdit">编辑</button><button class="btn ghost sm" id="dmDel">删除</button></div></div>
      <div class="fl-tabs">${DM_TABS.map(([k, n]) => `<button data-t="${k}" class="${k === tab ? "on" : ""}">${n}${k === "track" && d.track ? ` <small>${TREND_ICON[d.track.trend]}</small>` : k === "sources" ? ` <small>${d.sources.length}</small>` : k === "solve" && d.flows.length ? ` <small>${d.flows.length}</small>` : ""}</button>`).join("")}</div>
      <div class="fl-pane">${demandPane(d, tab)}</div>`;
    $$(".fl-tabs button", box).forEach((b) => (b.onclick = () => { state.dmTab = b.dataset.t; renderDemands(); }));
    $("#dmEdit").onclick = () => openDemandEditor(d);
    $("#dmDel").onclick = () => confirmDeleteDemand(d);
    $("#dmToFlow").onclick = () => demandToFlow(d);
    $$("[data-fl]", box).forEach((el) => (el.onclick = () => { state.flSel = el.dataset.fl; setView("flows"); if (state.flows) renderFlows(); }));
  }
  function trackPane(d) {
    const t = d.track;
    if (!t) return `<div class="fl-empty">还没有跟踪记录。<br><br><button class="btn" id="dmTrack">开始跟踪这条需求</button><p class="none-v" style="margin-top:14px;font-size:12.5px">系统会用需求的英文检索词，数出 Hacker News 近 6 周每周的讨论量，并找出最近的高分帖子；之后每天 8 点自动更新。</p></div>`;
    const mx = Math.max(1, ...t.series.map((x) => x.activity)), labels = ["5周前", "4周前", "3周前", "2周前", "上周", "本周"];
    const a = t.analysis && !t.analysis.error ? t.analysis : null;
    const sugg = a && a.suggest_strength !== "保持" && a.suggest_strength !== d.strength;
    return `<div class="fl-chips" style="margin-bottom:14px"><span class="chip2 ${TREND_CLS[t.trend]}" style="font-size:12.5px;padding:2px 12px">${TREND_ICON[t.trend]} ${esc(t.trend)}</span>${t.momentum != null ? `<span class="chip2">动量 ×${t.momentum}</span>` : ""}<span class="chip2">更新于 ${esc(t.date)}</span><span class="chip2">已记录 ${t.snapshots} 次</span>${(t.keywords || []).map((k) => `<span class="chip2 cb">${esc(k)}</span>`).join("")}<button class="btn ghost sm" id="dmTrack" style="margin-left:auto">立即更新</button></div>
      <div class="cols2"><div class="fl-sec"><h4>每周讨论量（Hacker News，帖子 + 评论÷4）</h4><div class="wk">${t.series.map((x, i) => `<div class="wkc"><i class="${i === 5 ? "now" : ""}" style="height:${Math.max(3, (x.activity / mx) * 100)}%" title="${labels[i]}：${x.stories} 个帖子 · ${x.comments} 条评论"></i><span>${labels[i]}</span><b>${x.activity}</b></div>`).join("")}</div>
          <p class="foot-note">${t.trend === "信号不足" ? "前四周的讨论量太少，无法判断趋势。" : `上周讨论量是前四周均值的 ${t.momentum} 倍。`}热度只反映这几个检索词在该社区的讨论，且各检索词合计可能有重叠。</p></div>
        <div class="fl-sec"><h4>${a ? "AI 对新动态的判断" : "AI 判断"}</h4>${a ? `<p style="margin:0 0 8px;line-height:1.8">${esc(a.summary)}</p><p class="none-v" style="margin:0 0 8px;font-size:12.5px;line-height:1.7">建议：${esc(a.suggest_strength)} · ${esc(a.reason)}</p>${(a.evidence || []).map((e) => `<div class="src-card" style="margin-bottom:8px"><a class="lk" href="${esc(e.url)}" target="_blank" rel="noopener">原帖 ↗</a>${e.quote ? `<blockquote style="margin-top:6px">${esc(e.quote)}</blockquote><span class="chip2 ${e.verified ? "ok" : "cc"}">${e.verified ? "摘录已核对" : "摘录未核对"}</span>` : ""}</div>`).join("")}${sugg ? `<button class="btn sm" id="dmAdopt" data-s="${esc(a.suggest_strength)}">采纳建议：改为「${esc(a.suggest_strength)}」</button>` : ""}` : `<span class="none-v">${t.analysis?.error ? "判断失败：" + esc(t.analysis.error) : "本次没有新帖子，不需要判断。"}</span>`}</div></div>
      <div class="fl-sec" style="margin-top:14px"><h4>最近的高分帖子与 Issue</h4>${t.posts.length ? t.posts.map((p) => `<div class="src-card" style="margin-bottom:8px"><div class="hd"><span class="chip2">${esc(p.platform)}</span><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title)} ↗</a><span class="none-v" style="font-size:12px">${esc(p.date)} · ${p.points ?? 0} ${p.platform === "GitHub" ? "个反应" : "分"}</span>${p.is_new ? '<span class="chip2 cc">新</span>' : ""}</div>${p.text ? `<blockquote>${esc(p.text)}</blockquote>` : ""}</div>`).join("") : '<span class="none-v">近 7 天没有高分帖子。</span>'}</div>${payBlock(t)}`;
  }
  /* 付费意愿表述：和「热度」分开数——很多人在谈，不等于有人愿意付钱 */
  function payBlock(t) {
    const p = t.pay;
    if (!p) return `<div class="fl-sec" style="margin-top:14px"><h4>付费意愿表述</h4><p class="none-v" style="margin:0;font-size:12.5px">这次更新没有取到评论数据（网络问题），更新一次即可。</p></div>`;
    const head = p.mentions
      ? `近 6 周，在 Hacker News 上有 <b>${p.mentions}</b> 条评论原样提到了这个需求的检索短语，同时谈到付费、订阅、定价或预算（该检索词下共有约 ${p.of.toLocaleString()} 条相关评论）。`
      : `近 6 周没有在 Hacker News 上发现「提到这个需求、同时谈到付费」的评论（相关评论约 ${(p.of || 0).toLocaleString()} 条）。`;
    return `<div class="fl-sec" style="margin-top:14px"><h4>付费意愿表述</h4><p style="margin:0 0 8px;line-height:1.8;font-size:13.5px">${head}</p>${(p.samples || []).map((x) => `<div class="src-card" style="margin-bottom:8px"><div class="hd"><span class="chip2">Hacker News</span><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.date)} 的评论 ↗</a></div><blockquote>…${esc(x.text)}…</blockquote></div>`).join("")}
      <p class="foot-note">这是粗略的传感器：只统计原样出现检索短语的评论，每个检索词只看前 20 条，所以数字是「至少」，没发现也不代表没有。真正的付费证据要靠「验证记录」里的付费验证。</p></div>`;
  }
  async function trackNow(d) {
    const M = $("#flModal"); M.hidden = false;
    M.innerHTML = progressHTML("更新需求跟踪", `正在统计「${d.title}」近 6 周的社区讨论量并查找新动态。通常 10–40 秒。`, "track");
    try { await runJob({ kind: "track", id: d.id }, tickUI, jobStop(), { title: "更新需求跟踪 · " + d.id, args: { id: d.id } }); closeModal(); state.dmTab = "track"; await loadDemands(d.id); toast("跟踪已更新"); }
    catch (e) { if (e.message === "__aborted") return; M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>更新失败</h3></div><div class="dlg-bd" style="color:var(--pink-ink)">${esc(e.message)}</div><div class="dlg-ft"><button class="btn sm" data-x>关闭</button></div></div>`; $("[data-x]", M).onclick = requestClose; }
  }
  document.addEventListener("click", async (e) => {
    const d = (state.demands || []).find((x) => x.id === state.dmSel);
    if (e.target.id === "dmTrack" && d) trackNow(d);
    const fx = e.target.closest("[data-dfix]");
    if (fx && d) { openDemandEditor(d); const el = $(`[data-k=${fx.dataset.dfix}]`, $("#flModal")); if (el) { el.scrollIntoView({ block: "center" }); setTimeout(() => el.focus(), 80); } else if (fx.dataset.dfix === "sources") { const ad = $("#addSrc", $("#flModal")); ad?.scrollIntoView({ block: "center" }); setTimeout(() => ad?.focus(), 120); } }
    if (e.target.id === "dmAdopt" && d) {
      const { flows, check, track, ...base } = d;
      await api(`/api/demands/${d.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...base, strength: e.target.dataset.s }) });
      await loadDemands(d.id); toast(`强度已改为「${e.target.dataset.s}」`);
    }
  });
  function demandPane(d, tab) {
    if (tab === "track") return trackPane(d);
    if (tab === "sources") return d.sources.length ? d.sources.map((s) => `<div class="src-card"><div class="hd"><span class="chip2">${esc(s.platform) || "来源"}</span>${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title) || esc(s.url)} ↗</a>` : esc(s.title)}${s.tier ? `<span class="chip2 ${tierCls(s.tier)}">${esc(s.tier)}</span>` : ""}${s.quote ? `<span class="chip2 ${s.verified ? "ok" : "cc"}">${s.verified ? "原文摘录 · 已核对" : "摘录未核对"}</span>` : ""}</div>${s.quote ? `<blockquote>${esc(s.quote)}</blockquote>` : '<span class="none-v" style="font-size:12.5px">未摘录原文</span>'}</div>`).join("") : `<div class="fl-empty">没有来源帖子，无法溯源。</div>`;
    if (tab === "solve") return `<div class="fl-sec" style="margin-bottom:14px"><h4>技术与智能体怎么满足它（调研员的推测）</h4><p style="margin:0;line-height:1.85">${esc(d.ai_approach) || '<span class="none-v">未填</span>'}</p></div>
      <div class="fl-sec" style="margin-bottom:14px"><h4>已经为它设计的生产流</h4>${d.flows.length ? d.flows.map((f) => `<div class="link-card" data-fl="${esc(f.id)}"><span><b>${esc(f.id)}</b> ${esc(f.name)}</span><span class="chip2 ${CONF[f.confidence]}">置信 ${f.confidence}</span></div>`).join("") : '<span class="none-v">还没有</span>'}</div>
      <div class="cta"><p><b>需求 → 技术 → 能做什么。</b>点右边按钮，设计师智能体会读懂这条需求，在技术池与最新资讯里盘点我们有什么技术、方法、模型，再判断我们实际能满足它的哪一部分，给出生产流初稿、缺口与最小验证方案。</p><button class="btn" id="dmToFlow2">根据这条需求设计生产流</button></div>`;
    const warn = (d.check.warnings.length ? `<div class="fl-eval" style="margin-bottom:14px"><b class="no">需要留意</b><ul class="warn">${d.check.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>` : "")
      + ((d.check.lint || []).length ? `<div class="fl-sec" style="margin-bottom:14px"><h4>需求体检<small class="muted"> ${d.check.lint.length} 条建议</small></h4><ul class="lint">${d.check.lint.map((x) => `<li class="${x.sev}"><i></i><div><b>${x.sev === "must" ? "必改" : "建议"}</b><span>${esc(x.text)}</span></div>${x.field ? `<button class="btn ghost sm" type="button" data-dfix="${x.field}">去修改</button>` : '<button class="btn ghost sm" type="button" id="dmTrack">更新跟踪</button>'}</li>`).join("")}</ul></div>` : "");
    return `${warn}<div class="cols2"><div class="fl-sec"><h4>谁、遇到什么问题</h4>${kv([["谁与场景", d.who], ["遇到的问题", d.problem], ["现在怎么解决", d.how_solved_today], ["现有方案的缺口", d.gap]])}</div>
      <div class="fl-sec"><h4>谁会为此付钱</h4>${kv([["付费主体", d.payer], ["付费意愿证据", d.willingness], ["现有付费替代品", d.paid_alternatives], ["规模线索", d.scale], ["标签", d.tags.join("、")]])}${d.notes ? `<p class="none-v" style="margin:10px 0 0;font-size:12.5px">备注：${esc(d.notes)}</p>` : ""}</div></div>`;
  }
  document.addEventListener("click", (e) => { if (e.target.id === "dmToFlow2") demandToFlow((state.demands || []).find((x) => x.id === state.dmSel)); });

  const TOOL_LABEL = { hn_search: "搜索 Hacker News", hn_thread: "阅读 Hacker News 讨论", github_issues: "搜索 GitHub Issues", se_search: "搜索 Stack Exchange", v2ex_topics: "浏览 V2EX", v2ex_thread: "阅读 V2EX 帖子", mastodon_tag: "浏览 Mastodon 话题", devto_articles: "浏览 DEV 文章", devto_comments: "阅读 DEV 评论", producthunt_launches: "查看 Product Hunt 新品", read_page: "读取网页", search_platform: "检索平台数据", list_demands: "查看已有需求", list_flows: "查看已有生产流", repo_readme: "读取项目 README", get_repo: "核对项目事实" };
  const stepText = (m) => { const [n, ...rest] = String(m).split("｜"); return TOOL_LABEL[n] ? `${TOOL_LABEL[n]}${rest.join("") ? "：" + rest.join("｜") : ""}` : m; };
  /* 后台任务：登记在本机，关掉窗口或刷新页面后仍能在右下角找回结果 */
  const BG = (() => {
    const KEY = "aidaily-bgjobs", live = new Set(), state_ = {};
    const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
    const save = (a) => localStorage.setItem(KEY, JSON.stringify(a.slice(-8)));
    return {
      live, load,
      add(rec) { save([...load().filter((x) => x.id !== rec.id), rec]); BG.render(); },
      del(id) { save(load().filter((x) => x.id !== id)); delete state_[id]; BG.render(); },
      st: state_,
    };
  })();
  async function runJob(body, onTick, stop, meta) {
    const { id } = await api("/api/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (meta) BG.add({ id, kind: body.kind, title: meta.title, args: meta.args || {}, t0: Date.now() });
    BG.live.add(id);
    let fails = 0;
    try {
      for (;;) {
        await new Promise((r) => setTimeout(r, 700));
        if (stop && stop()) throw new Error("__aborted");
        let j;
        try { j = await api(`/api/jobs/${id}`); fails = 0; }
        catch (e) { if (/not found|404/.test(e.message)) throw new Error("任务已丢失（服务可能重启过），请重新开始"); if (++fails >= 6) throw new Error("和服务的连接断了，任务可能仍在后台运行；稍后刷新页面可在右下角找回"); continue; }
        onTick(j);
        if (j.status === "done") { if ($(".stages")) await new Promise((r) => setTimeout(r, 650)); if (meta) BG.del(id); return j.result; }
        if (j.status === "error") { if (meta) BG.del(id); throw new Error(j.error || "任务失败"); }
      }
    } finally { BG.live.delete(id); }
  }
  /* ---------- 阶段进度条：圆圈 + 连线，走完的打勾，当前的脉动，时间线显示已用 / 预计 ---------- */
  const STAGES = {
    harness: { labels: ["读懂任务", "查资料与起草", "校验修复", "审稿", "JSON 复核"],
      cur: (j) => { const K = { phase: 0, think: 0, tool: 1, check: 2, repair: 2, critic: 3, jsonreview: 4 }; let m = 0; (j.steps || []).forEach((s) => { if (K[s.kind] != null) m = Math.max(m, K[s.kind]); }); return m; } },
    track: { labels: ["生成检索词", "统计讨论量", "取高分帖子", "找付费信号", "判断变化"],
      cur: (j) => { const P = [/检索词/, /讨论量/, /高分帖子/, /付费/, /对照原文|判断/]; let m = 0; (j.steps || []).forEach((s) => P.forEach((r, i) => { if (r.test(s.text || "")) m = Math.max(m, i); })); return m; } },
    refresh: { labels: ["抓取信源", "补全配图", "中文增强", "事件聚合", "技术池", "写入日报", "需求跟踪"],
      cur: (j) => { const P = [/信源抓取完成|沿用已有/, /配图完成/, /中文增强：/, /事件聚合：/, /GitHub 技术池：/, /已写入/, /需求跟踪/]; let n = 0; P.forEach((r, i) => { if ((j.steps || []).some((s) => r.test(s.text || ""))) n = Math.max(n, i + 1); }); return Math.min(n, 6); } },
  };
  const STAGE_KIND = { track: "track", refresh: "refresh" };
  const EXPECT = { research: 90, plays: 90, track: 30, demand_flow: 45, flow_draft: 40, flow_review: 25, refresh: 120, clues: 30 };
  const stagesHTML = (kind) => { const S = STAGES[STAGE_KIND[kind] || "harness"];
    return `<div class="stages" data-kind="${kind}" data-t0="${Date.now()}"><div class="stg-row"><div class="stg-line"><i class="stg-fill"></i></div><ol>${S.labels.map((l, i) => `<li data-i="${i}"><b class="stg-c">${icon("check", 13)}</b><span>${l}</span></li>`).join("")}</ol></div>
      <div class="stg-time"><div class="stg-bar"><i></i></div><span class="stg-t">刚开始</span></div></div>`; };
  function paintStages(j, scope) {
    $$(".stages", scope || document).forEach((el) => {
      const S = STAGES[STAGE_KIND[el.dataset.kind] || "harness"], n = S.labels.length, done = j.status === "done", err = j.status === "error";
      const cur = done ? n : Math.min(S.cur(j), n - 1);
      $$("li", el).forEach((li, i) => { li.classList.toggle("done", i < cur); li.classList.toggle("cur", i === cur && !done && !err); li.classList.toggle("err", i === cur && err); });
      $(".stg-fill", el).style.width = (done ? 100 : Math.min(100, (cur / (n - 1)) * 100)) + "%";
      tickStageTime(el, done);
    });
  }
  function tickStageTime(el, done) {
    const sec = (Date.now() - +el.dataset.t0) / 1000, exp = EXPECT[el.dataset.kind] || 40, bar = $(".stg-bar i", el), t = $(".stg-t", el);
    if (done || el.dataset.fin) { el.dataset.fin = "1"; bar.style.width = "100%"; t.textContent = `完成，用时 ${Math.round(sec)} 秒`; return; }
    bar.style.width = Math.min(95, (sec / exp) * 100) + "%";
    t.textContent = sec <= exp ? `已用 ${Math.round(sec)} 秒 · 预计约 ${exp} 秒` : `已用 ${Math.round(sec)} 秒 · 比预计久一点，仍在进行`;
  }
  setInterval(() => $$(".stages").forEach((el) => tickStageTime(el, false)), 1000);
  const busy = (btn, text) => { if (!btn) return () => {}; const old = btn.innerHTML; btn.classList.add("busy"); btn.disabled = true; btn.innerHTML = `<span class="spinner"></span>${esc(text)}`; return () => { btn.classList.remove("busy"); btn.disabled = false; btn.innerHTML = old; }; };

  const progressHTML = (title, note, kind = "research") => `<div class="dlg pg"><div class="dlg-hd"><h3>${esc(title)}</h3><button class="pill icon-only" data-x aria-label="关闭（任务会在后台继续）" title="关闭（任务会在后台继续，之后再打开看结果）">${icon("close", 16)}</button></div>
    <div class="dlg-bd"><p class="pg-note">${esc(note)}</p>
      ${stagesHTML(kind)}<div class="pg-bar"><span class="spinner"></span><b id="pgElapsed" data-t0="${Date.now()}">已用 0 秒</b><span id="pgStats" class="muted"></span></div>
      <ol class="plog" id="pgSteps"></ol>
      <p class="pg-foot">下面是智能体正在做的每一步，不会刷新重置。可以关闭窗口，任务会在后台继续，完成后在右下角「后台任务」里查看结果。</p></div></div>`;
  setInterval(() => { const e = $("#pgElapsed"); if (e) e.textContent = `已用 ${Math.round((Date.now() - +e.dataset.t0) / 1000)} 秒`; }, 1000);
  const KIND_LABEL = { phase: "开始", think: "思考", tool: "", check: "校验", repair: "修正", critic: "审稿", jsonreview: "JSON 复核", done: "完成", error: "出错", info: "" };
  function stepTitle(s) {
    if (s.kind === "phase") return `开始任务：${TASK_NAME[s.task] || s.task}（${AGENT_NAME[s.agent] || s.agent}）`;
    if (s.kind === "tool") return TOOL_LABEL[s.name] || s.name;
    return s.text || "";
  }
  function stepArgs(s) {
    if (s.kind !== "tool" || !s.args) return "";
    const v = Object.entries(s.args).filter(([k]) => !["kind", "sort", "site"].includes(k)).map(([, x]) => x).join(" · ");
    return v + (s.args.kind ? `（${s.args.kind === "comment" ? "评论" : "帖子"}）` : "");
  }
  function tickUI(j) {
    paintStages(j);
    const ul = $("#pgSteps"); if (!ul) return;
    const atEnd = ul.scrollTop + ul.clientHeight >= ul.scrollHeight - 40;
    let tools = 0, checks = 0;
    j.steps.forEach((s, idx) => {
      const key = s.id || "i" + idx; let li = ul.querySelector(`[data-id="${key}"]`);
      if (s.kind === "tool") tools++; if (s.kind === "repair") checks++;
      if (!li) {   // 只追加新的一行，已有的行原地更新，所以不会整块闪烁
        li = document.createElement("li"); li.dataset.id = key;
        li.innerHTML = `<i class="dot"></i><div class="pb"><div class="pt"><b></b><span class="pa"></span><em class="pm"></em></div><div class="ps-sum"></div><ul class="ps-err"></ul></div>`;
        ul.append(li);
      }
      const set = (sel, v) => { const el = $(sel, li); if (el.textContent !== v) el.textContent = v; };
      const cls = `ps ${s.status || "ok"} k-${s.kind}`; if (li.className.replace(" new", "") !== cls) li.className = cls + (li.dataset.seen ? "" : " new");
      li.dataset.seen = "1";
      set(".pt b", stepTitle(s)); set(".pa", stepArgs(s));
      set(".pm", s.dur != null ? `${(s.dur / 1000).toFixed(1)} 秒` : `+${s.t ?? 0} 秒`);
      set(".ps-sum", s.summary || (s.status === "run" ? "进行中…" : ""));
      if (s.errors && !$(".ps-err", li).children.length) $(".ps-err", li).innerHTML = s.errors.map((e) => `<li>${esc(e)}</li>`).join("");
    });
    const st = $("#pgStats"); if (st) st.textContent = `· 已调用 ${tools} 次工具${checks ? ` · 修正 ${checks} 轮` : ""}`;
    if (atEnd) ul.scrollTop = ul.scrollHeight;
  }


  async function demandToFlow(d) {
    if (!d) return;
    const M = $("#flModal"); M.hidden = false;
    M.innerHTML = progressHTML("设计生产流", `设计师智能体正在读懂「${d.title}」，盘点平台里可用的技术与模型，判断我们能满足它的哪一部分。通常 30–60 秒。`, "demand_flow");
    try {
      if (!state.flTech) await loadFlows();
      const f = await runJob({ kind: "demand_flow", id: d.id }, tickUI, jobStop(), { title: "设计生产流 · " + d.id, args: { id: d.id } });
      closeModal(); setView("flows"); openFlowEditor({ ...f, id: "" }, { draft: true, trace: f._trace });
    } catch (e) { if (e.message === "__aborted") return; M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>设计失败</h3></div><div class="dlg-bd" style="color:var(--pink-ink)">${esc(e.message)}</div><div class="dlg-ft"><button class="btn sm" data-x>关闭</button></div></div>`; $("[data-x]", M).onclick = requestClose; }
  }

  function openResearch() {
    const M = $("#flModal"); M.hidden = false;
    const topics = ["独立开发者做副业时的变现与获客难题", "电商小团队的运营与客服自动化", "内容创作者做短视频的制作效率", "中小企业的文档、报表与数据整理", "开发者使用 AI 编程工具时反复遇到的问题"];
    M.innerHTML = `<div class="dlg sm" style="width:min(600px,100%)"><div class="dlg-hd"><h3>需求调研</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd" style="padding-bottom:12px"><p style="margin:0 0 12px;color:var(--ink-2);font-size:13.5px;line-height:1.8">写一个方向，调研智能体会去 Hacker News、GitHub Issues、Stack Exchange、V2EX、Mastodon、DEV、Product Hunt 看帖子，找出大家遇到了什么问题、现在怎么解决、有没有人愿意付费。每条结论都带原帖链接和逐字摘录，并经过核对。</p>
        <div class="rs-mode" id="rsMode" role="tablist"><button type="button" data-m="demand" class="on">找需求</button><button type="button" data-m="plays">找玩法</button></div>
        <p class="none-v" id="rsModeNote" style="margin:0 0 10px;font-size:12.5px;line-height:1.7">找需求：大家遇到了什么问题、有没有人愿意付钱。</p>
        <div class="fld"><label>调研方向</label><input id="rsTopic" placeholder="例如：小型电商团队的竞品监控与价格追踪"></div>
        <div class="topic-chips" style="margin-top:12px">${topics.map((t) => `<button type="button">${esc(t)}</button>`).join("")}</div></div>
      <div class="dlg-ft"><span class="hint">约 1–2 分钟</span><button class="btn ghost sm" data-x>取消</button><button class="btn sm" id="rsGo">开始调研</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    $$(".topic-chips button", M).forEach((b) => (b.onclick = () => { $("#rsTopic").value = b.textContent; $("#rsTopic").dispatchEvent(new Event("input", { bubbles: true })); $("#rsTopic").focus(); }));
    $("#rsTopic").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#rsGo").click(); });
    $$("#rsMode button", M).forEach((b) => (b.onclick = () => {
      $$("#rsMode button", M).forEach((x) => x.classList.toggle("on", x === b));
      $("#rsModeNote", M).textContent = b.dataset.m === "plays" ? "找玩法：别人已经在做、并且有人付钱的 AI 生产流——产出什么、卖给谁、AI 和人各管哪一环。价格没有原文就不写。" : "找需求：大家遇到了什么问题、有没有人愿意付钱。";
      $("#rsGo", M).textContent = b.dataset.m === "plays" ? "开始找玩法" : "开始调研";
    }));
    $("#rsGo").onclick = async () => {
      const topic = $("#rsTopic").value.trim();
      if (topic.length < 2) { $("#rsTopic").focus(); return; }
      DR.drop("research"); busy($("#rsGo"), "开始中…");
      const plays = $("#rsMode .on", M)?.dataset.m === "plays";
      M.innerHTML = progressHTML(plays ? "玩法调研进行中" : "调研进行中", plays ? `调研智能体正在找「${topic}」方向上已经有人做、有人付钱的 AI 生产流玩法，请稍候。` : `调研智能体正在查看「${topic}」相关的帖子与讨论，请稍候。`, plays ? "plays" : "research");
      try {
        if (plays) showPlays(await runJob({ kind: "plays", topic }, tickUI, jobStop(), { title: "玩法调研 · " + topic.slice(0, 16), args: { topic } }), topic);
        else showResearch(await runJob({ kind: "research", topic }, tickUI, jobStop(), { title: "需求调研 · " + topic.slice(0, 16), args: { topic } }), topic);
      }
      catch (e) { if (e.message === "__aborted") return; M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>调研失败</h3></div><div class="dlg-bd" style="color:var(--pink-ink)">${esc(e.message)}</div><div class="dlg-ft"><button class="btn sm" data-x>关闭</button></div></div>`; $("[data-x]", M).onclick = requestClose; }
    };
    DR.attach(M, "research");
  }
  /* 导入线索：X（推特）、小红书等需要登录、有反爬，不自动抓取；使用者把原文复制进来，智能体只在这些原文里整理需求 */
  function openClues() {
    const M = $("#flModal"); M.hidden = false;
    const plats = ["X（推特）", "小红书", "微信群或朋友圈", "访谈或客户对话", "其他"];
    M.innerHTML = `<div class="dlg sm" style="width:min(680px,100%)"><div class="dlg-hd"><h3>导入线索</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd" style="padding-bottom:12px"><p style="margin:0 0 12px;color:var(--ink-2);font-size:13.5px;line-height:1.8">X 和小红书需要登录且有反爬，平台不会自动去抓。你在上面刷到有价值的帖子、评论或客户对话，把原文复制到下面，智能体只在你贴的原文里整理需求，摘录会逐字核对。<b>请先去掉真实姓名、手机号等个人信息。</b></p>
        <div class="two keep"><div class="fld"><label>来自哪里<em>这一批线索的默认来源</em></label><select data-k="platform">${plats.map((p) => `<option>${p}</option>`).join("")}</select></div>
          <div class="fld"><label>数量</label><input data-k="count" disabled value="还没有内容"></div></div>
        <div class="fld"><label>线索原文<em>多条之间用单独一行 --- 隔开；每条开头可写【小红书】【X】【访谈】指定来源，原文里带的链接会当作来源链接</em></label><textarea data-k="text" id="clText" rows="10" placeholder="例如：\n做跨境电商三年了，每天手动盯 20 个竞品的价格，漏一次就亏钱，有没有人做这个，我愿意付费 https://x.com/…\n---\n小红书笔记：…"></textarea></div></div>
      <div class="dlg-ft"><span class="hint">约 20–40 秒</span><button class="btn ghost sm" data-x>取消</button><button class="btn sm" id="clGo">开始整理</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    const parse = () => $("#clText").value.split(/\n\s*-{3,}\s*\n/).map((t) => t.trim()).filter((t) => t.length >= 10).map((t) => {
      const tag = t.match(/^[\[【](x|推特|twitter|小红书|微信[^\]】]*|访谈[^\]】]*)[\]】]\s*/i), url = (t.match(/https?:\/\/[^\s)）]+/) || [""])[0], p = $("[data-k=platform]", M).value;
      const byTag = tag ? (/x|推特|twitter/i.test(tag[1]) ? "X（推特）" : /小红书/.test(tag[1]) ? "小红书" : /微信/.test(tag[1]) ? "微信群或朋友圈" : "访谈或客户对话") : "";
      return { platform: byTag || (/x\.com|twitter\.com/.test(url) ? "X（推特）" : /xiaohongshu\.com|xhslink\.com/.test(url) ? "小红书" : p), url, text: tag ? t.slice(tag[0].length) : t };
    });
    const count = () => { $("[data-k=count]", M).value = parse().length ? `${parse().length} 条` : "还没有内容"; };
    $("#clText").addEventListener("input", count);
    $("#clGo").onclick = async () => {
      const clues = parse();
      if (!clues.length) { $("#clText").focus(); toast("先粘贴至少一条线索（每条不少于 10 个字）"); return; }
      DR.drop("clues"); busy($("#clGo"), "开始中…");
      M.innerHTML = progressHTML("整理线索", `智能体正在阅读你贴的 ${clues.length} 条线索，只在原文里整理需求，不会补充原文之外的内容。`, "clues");
      try { showResearch(await runJob({ kind: "clues", clues }, tickUI, jobStop(), { title: `整理 ${clues.length} 条线索`, args: { n: clues.length } }), `导入的 ${clues.length} 条线索`); }
      catch (e) { if (e.message === "__aborted") return; M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>整理失败</h3></div><div class="dlg-bd" style="color:var(--pink-ink)">${esc(e.message)}</div><div class="dlg-ft"><button class="btn sm" data-x>关闭</button></div></div>`; $("[data-x]", M).onclick = requestClose; }
    };
    DR.attach(M, "clues");
  }
  $("#dmClues").onclick = openClues;
  /* 玩法调研结果：每个玩法可一键存成「模型草稿」生产流（构想、置信 C），来源与原文摘录带进证据 */
  function showPlays(res, topic) {
    const M = $("#flModal"); M.hidden = false;
    M.innerHTML = `<div class="dlg"><div class="dlg-hd"><h3>玩法调研 · ${esc(topic)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><p style="margin:0 0 14px;line-height:1.85;color:var(--ink-2);font-size:13.5px">${esc(res.summary)}<br><span class="none-v">智能体做了 ${res.trace.tools.length} 次检索，校验修复 ${res.trace.repairs} 轮，用了 ${(res.trace.tokens.in + res.trace.tokens.out).toLocaleString()} tokens。玩法是别人的做法，不是我们的结论；存成草稿后请用「验证记录」自己验证。</span></p>
        ${res.plays.map((p, i) => `<div class="cand play"><div><h5>${esc(p.name)}</h5><p>${esc(p.one_liner)}</p>
          <p><b>怎么运转：</b>${esc(p.how_it_works)}</p><p><b>谁付钱：</b>${esc(p.who_pays) || "来源里没写"}　<b>价格线索：</b>${p.price_seen ? esc(p.price_seen) : '<span class="none-v">没有原文依据，不写</span>'}</p>
          <p><b>AI 管：</b>${esc(p.ai_role)}　<b>人管：</b>${esc(p.human_role) || "—"}</p><p><b>风险与不可复制处：</b>${esc(p.risk) || "—"}</p><p><b>我们能借鉴：</b>${esc(p.steal)}</p>
          <p><b>来源：</b>${p.sources.map((s) => `<a class="lk" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.platform)}${s.verified ? " ✓" : ""}</a>`).join(" ")}</p>
          <div class="play-ft"><button class="btn sm" type="button" data-playsave="${i}">存为生产流草稿</button></div></div></div>`).join("")}</div>
      <div class="dlg-ft"><span class="hint">✓ 表示原文摘录已逐字核对</span><button class="btn ghost sm" data-x>关闭</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    $$("[data-playsave]", M).forEach((b) => (b.onclick = async () => {
      const end = busy(b, "保存中…");
      try {
        const f = await api("/api/flows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...res.plays[+b.dataset.playsave].flow_seed, draft: true }) });
        state.flows = null; b.outerHTML = `<span class="chip2 ok">已存为 ${esc(f.id)}（模型草稿）</span> <a class="lk" style="cursor:pointer" data-playgo="${esc(f.id)}">去看 →</a>`;
        $$("[data-playgo]", M).forEach((a) => (a.onclick = async () => { closeModal(true); state.flTab = "diagram"; setView("flows"); await loadFlows(a.dataset.playgo); }));
      } catch (e) { end(); toast("保存失败：" + e.message, 4000); }
    }));
  }
  function showResearch(res, topic) {
    const M = $("#flModal");
    M.innerHTML = `<div class="dlg"><div class="dlg-hd"><h3>调研结果 · ${esc(topic)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><p style="margin:0 0 14px;line-height:1.85;color:var(--ink-2);font-size:13.5px">${esc(res.summary)}<br><span class="none-v">${res.demands.length ? "" : "这批线索里没有整理出明确的需求。"}智能体做了 ${res.trace.tools.length} 次检索，校验修复 ${res.trace.repairs} 轮，用了 ${(res.trace.tokens.in + res.trace.tokens.out).toLocaleString()} tokens。勾选要入库的需求：</span></p>
        ${res.demands.map((d, i) => `<label class="cand"><input type="checkbox" data-i="${i}" ${d.dup_of ? "" : "checked"}><div><h5>${esc(d.title)} <span class="chip2 ${STR_CLS[d.strength]}">强度 ${esc(d.strength)}</span>${d.dup_of ? ` <span class="chip2 cc">疑似与「${esc(d.dup_of)}」重复</span>` : ""}</h5>
          <p><b>谁：</b>${esc(d.who)}　<b>问题：</b>${esc(d.problem)}</p><p><b>现在怎么解决：</b>${esc(d.how_solved_today)}</p><p><b>付费意愿：</b>${esc(d.willingness) || "无"}</p>${d.paid_alternatives ? `<p><b>现有付费替代品：</b>${esc(d.paid_alternatives)}</p>` : ""}<p><b>来源：</b>${d.sources.map((s) => `<a class="lk" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.platform)}${s.tier ? "·" + esc(s.tier) : ""}${s.verified ? " ✓" : ""}</a>`).join(" ")}</p></div></label>`).join("")}</div>
      <div class="dlg-ft"><span class="hint">✓ 表示原文摘录已逐字核对</span><button class="btn ghost sm" data-x>放弃</button><button class="btn sm" id="rsSave">保存所选</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    $("#rsSave").onclick = async () => {
      const picks = $$(".cand input:checked", M).map((c) => res.demands[+c.dataset.i]);
      if (!picks.length) { toast("还没有勾选需求"); return; }
      const btn = $("#rsSave"); btn.disabled = true; btn.textContent = "保存中…";
      let first, n = 0;
      try {
        for (const d of picks) {
          const saved = await api("/api/demands", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) });
          first = first || saved.id; n++;
          const box = $(`.cand input[data-i="${res.demands.indexOf(d)}"]`, M); if (box) { box.checked = false; box.disabled = true; }   // 已存的不再重复存
        }
      } catch (e) {
        btn.disabled = false; btn.textContent = "保存所选";
        toast(`${n ? `已存 ${n} 条，` : ""}第 ${n + 1} 条保存失败：${e.message}。已存的不会重复保存，可以再点一次`, 5000);
        if (n) { state.demands = null; }
        return;
      }
      closeModal(); state.demands = null; setView("demands"); await loadDemands(first); toast(`已保存 ${picks.length} 条需求`);
    };
  }

  function openDemandEditor(d) {
    const isNew = !d, x = JSON.parse(JSON.stringify(d || { title: "", sources: [], tags: [], strength: "弱", status: "待验证" }));
    const M = $("#flModal"); M.hidden = false;
    const fld = (label, key, o = {}) => `<div class="fld"><label>${label}${o.hint ? `<em>${esc(o.hint)}</em>` : ""}</label>${o.sel ? `<select data-k="${key}">${o.sel.map((v) => `<option ${v === x[key] ? "selected" : ""}>${v}</option>`).join("")}</select>` : o.area ? `<textarea data-k="${key}">${esc(Array.isArray(x[key]) ? x[key].join("，") : x[key] || "")}</textarea>` : `<input data-k="${key}" value="${esc(Array.isArray(x[key]) ? x[key].join("，") : x[key] || "")}">`}</div>`;
    const srcRow = (s = {}) => `<div class="rowbox" data-src data-v="${s.verified ? 1 : 0}" data-q="${esc(s.quote || "")}"><button class="x" type="button" title="删除">${icon("close", 14)}</button><div class="two"><div class="fld"><label>平台</label><input data-s="platform" value="${esc(s.platform || "")}"></div><div class="fld"><label>标题</label><input data-s="title" value="${esc(s.title || "")}"></div></div><div class="fld"><label>证据档位<em>抱怨＜凑合＜已付费＜已成交，强度按最高档位定</em></label><select data-s="tier"><option value="">未标</option>${TIERS.map((t) => `<option ${s.tier === t ? "selected" : ""}>${t}</option>`).join("")}</select></div><div class="fld"><label>链接</label><input data-s="url" value="${esc(s.url || "")}"></div><div class="fld"><label>原文摘录<em>改动后会变为「未核对」</em></label><textarea data-s="quote">${esc(s.quote || "")}</textarea></div></div>`;
    M.innerHTML = `<div class="dlg tall"><div class="dlg-hd"><h3>${isNew ? "新建需求" : "编辑 " + esc(x.id)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><div class="pane on" style="padding-top:6px">${fld("一句话需求", "title")}<div class="two">${fld("强度", "strength", { sel: ["强", "中", "弱"], hint: "强：有付费主体且有付费证据" })}${fld("状态", "status", { sel: ["待验证", "验证中", "已验证", "放弃"] })}</div>
        <div class="two">${fld("谁、在什么场景", "who", { area: 1 })}${fld("遇到了什么问题", "problem", { area: 1 })}</div><div class="two">${fld("现在怎么解决", "how_solved_today", { area: 1 })}${fld("现有方案的缺口", "gap", { area: 1 })}</div>
        <div class="two">${fld("付费主体", "payer")}${fld("规模线索", "scale")}</div>${fld("付费意愿证据", "willingness", { area: 1, hint: "没有就写「无」" })}${fld("现有付费替代品与价格", "paid_alternatives", { area: 1, hint: "竞品定价、淘宝闲鱼上的代做标价、卖模板的店……只写看得到的；没有就留空" })}${fld("技术或智能体怎么满足", "ai_approach", { area: 1 })}<div class="two">${fld("标签", "tags", { hint: "逗号分隔" })}${fld("备注", "notes")}</div>
        <div class="fld"><label>来源帖子</label><div class="rows" id="srcRows">${x.sources.map(srcRow).join("")}</div><button class="btn ghost sm" type="button" id="addSrc" style="justify-self:start;margin-top:8px">添加来源</button></div></div></div>
      <div class="dlg-ft"><span class="hint" id="fHint"></span><button class="btn ghost sm" data-x type="button">取消</button><button class="btn sm" id="fSave" type="button">保存</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    const dels = () => $$(".rowbox .x", M).forEach((b) => (b.onclick = () => b.closest(".rowbox").remove())); dels();
    $("#addSrc", M).onclick = () => { $("#srcRows", M).insertAdjacentHTML("beforeend", srcRow()); dels(); };
    $("#fSave", M).onclick = async () => {
      const o = JSON.parse(JSON.stringify(x));
      $$("[data-k]", M).forEach((el) => { o[el.dataset.k] = el.dataset.k === "tags" ? el.value.split(/[,，]/).map((t) => t.trim()).filter(Boolean) : el.value.trim(); });
      o.sources = $$("[data-src]", M).map((r) => { const g = (k) => $(`[data-s=${k}]`, r).value.trim(); return { platform: g("platform"), title: g("title"), url: g("url"), tier: g("tier"), quote: g("quote"), verified: r.dataset.v === "1" && g("quote") === r.dataset.q }; }).filter((s) => s.url || s.title);
      const hint = $("#fHint", M), btn = $("#fSave", M), t = $("[data-k=title]", M);
      if (!o.title) { hint.textContent = "请先写「一句话需求」，这是唯一必填项"; hint.style.color = "var(--pink-ink)"; t.classList.add("bad"); t.focus(); t.scrollIntoView({ block: "center" }); return; }
      btn.disabled = true; btn.textContent = "保存中…"; hint.style.color = ""; hint.textContent = "";
      try { const saved = await api(isNew ? "/api/demands" : `/api/demands/${x.id}`, { method: isNew ? "POST" : "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }); closeModal(); state.flows = null; await loadDemands(saved.id); toast(isNew ? `已添加 ${saved.id}` : "已保存"); }
      catch (e) { btn.disabled = false; btn.textContent = "保存"; hint.style.color = "var(--pink-ink)"; hint.textContent = "保存失败：" + e.message + "（内容还在，可以再点一次保存）"; }
    };
    $("[data-k=title]", M).addEventListener("input", (ev) => { ev.target.classList.remove("bad"); });
    $(".dlg", M).addEventListener("keydown", (ev) => { if (ev.target.matches("input[data-k]") && ev.key === "Enter" && !ev.isComposing) { ev.preventDefault(); $("#fSave", M).click(); } if (ev.key === "Enter" && (ev.metaKey || ev.ctrlKey)) { ev.preventDefault(); $("#fSave", M).click(); } });
    DR.attach(M, isNew ? "demand:new" : "demand:" + x.id);
  }
  function confirmDeleteDemand(d) {
    const M = $("#flModal"); M.hidden = false;
    M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>删除这条需求？</h3></div><div class="dlg-bd" style="padding-bottom:14px"><p style="margin:0;line-height:1.8;color:var(--ink-2)"><b>${esc(d.id)} · ${esc(d.title)}</b><br>删除后无法恢复${d.flows.length ? `；已有 ${d.flows.length} 条生产流挂靠它，它们会显示「不在需求库里」` : ""}。</p></div><div class="dlg-ft"><button class="btn ghost sm" data-x>取消</button><button class="btn danger sm" id="dmDoDel">删除</button></div></div>`;
    $("[data-x]", M).onclick = requestClose;
    $("#dmDoDel").onclick = async () => { try { await api(`/api/demands/${d.id}`, { method: "DELETE" }); closeModal(); state.dmSel = null; state.flows = null; await loadDemands(); toast("已删除"); } catch (e) { toast("删除失败：" + e.message, 3500); } };
  }
  $("#dmResearch").onclick = openResearch;
  $("#dmNew").onclick = () => openDemandEditor(null);

  /* ---------- 周报 ---------- */
  function mdLite(md) {
    const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    const out = []; let list = null, tbl = null;
    const close = () => { if (list) { out.push(`</${list}>`); list = null; } if (tbl) { out.push("</tbody></table></div>"); tbl = null; } };
    for (const line of md.split("\n")) {
      let m;
      if ((m = line.match(/^(#{1,3}) (.*)/))) { close(); out.push(`<h${m[1].length + 1}>${inline(m[2])}</h${m[1].length + 1}>`); }
      else if (line.startsWith("> ")) { close(); out.push(`<p class="muted">${inline(line.slice(2))}</p>`); }
      else if (line.startsWith("|")) {
        const cells = line.split("|").slice(1, -1).map((c) => c.trim());
        if (cells.every((c) => /^:?-+:?$/.test(c))) continue;
        if (!tbl) { close(); tbl = 1; out.push(`<div class="tbl-wrap"><table class="tbl"><thead><tr>${cells.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>`); }
        else out.push(`<tr>${cells.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`);
      } else if ((m = line.match(/^(\s*)(- |\d+\. )(.*)/))) {
        const t = m[2] === "- " ? "ul" : "ol";
        if (list !== t) { close(); list = t; out.push(`<${t}>`); }
        out.push(`<li style="margin-left:${m[1].length * 6}px">${inline(m[3])}</li>`);
      } else if (line.trim()) { close(); out.push(`<p>${inline(line)}</p>`); } else close();
    }
    close(); return out.join("");
  }
  async function loadWeekly(period) {
    period = period || state.wkPeriod || "week"; state.wkPeriod = period;
    const box = $("#dataWeekly"); box.innerHTML = '<p class="muted">正在汇总…</p>';
    try {
      const w = await api("/api/weekly" + (period === "month" ? "?period=month" : "")), nm = period === "month" ? "月报" : "周报";
      box.innerHTML = `<div class="wk-actions"><div class="seg" role="group" aria-label="报告周期"><button class="${period === "week" ? "on" : ""}" data-p="week">周报</button><button class="${period === "month" ? "on" : ""}" data-p="month">月报</button></div><button class="btn ghost sm" id="wkDl">下载 Markdown</button></div><article class="wk-doc">${mdLite(w.markdown)}</article>`;
      $$(".wk-actions .seg button", box).forEach((b) => (b.onclick = () => loadWeekly(b.dataset.p)));
      $("#wkDl").onclick = () => { const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([w.markdown], { type: "text/markdown" })), download: `${nm}-${w.week}.md` }); a.click(); toast(`已下载${nm}`); };
    } catch (e) { box.innerHTML = `<div class="fl-empty">周报生成失败：${esc(e.message)}</div>`; }
  }

  /* ---------- 匹配矩阵 ---------- */
  const NEXT_CLS = { validate: "ca", design: "cc", fill: "cb", watch: "" };
  async function loadMatrix() {
    try {
      const m = await api("/api/matrix"), s = m.summary;
      $("#mxText").innerHTML = s.demands ? `需求库里共 <b>${s.demands}</b> 条需求，其中 <b class="b">${s.covered}</b> 条已有对应的生产流；<b>${s.validate}</b> 条已经可以做小成本验证，<b>${s.design}</b> 条有一定强度却还没有方案${s.orphans ? `；另有 <b class="b">${s.orphans}</b> 条生产流还没挂靠任何需求（技术先行，按公约先不投入）` : ""}。下一步按《项目公约》5.2 的决策规则自动给出，不依赖模型。` : "需求库还是空的，先去「需求」页做一次需求调研。";
      $("#mxTable").innerHTML = m.rows.length ? `<div class="tbl-wrap"><table class="tbl mx"><thead><tr><th>需求（市场要什么）</th><th>强度</th><th>趋势</th><th>对应生产流（我们能提供什么）</th><th class="num">置信</th><th class="num">难度</th><th class="num">单次成本</th><th>满足度</th><th>下一步</th></tr></thead><tbody>${m.rows.map((r) => { const d = r.demand, f = r.flow; return `<tr>
        <td><a class="lk" data-goto-dm="${esc(d.id)}" style="cursor:pointer">${esc(d.id)}</a> ${esc(d.title)}</td><td><span class="chip2 ${STR_CLS[d.strength]}">${esc(d.strength)}</span></td><td>${r.trend ? `${TREND_ICON[r.trend]} ${esc(r.trend)}` : '<span class="none-v">未跟踪</span>'}</td>
        <td>${f ? `<a class="lk" data-goto-fl="${esc(f.id)}" style="cursor:pointer">${esc(f.id)}</a> ${esc(f.name)}${f.count > 1 ? ` <span class="none-v">等 ${f.count} 条</span>` : ""}${f.license_risk ? ' <span class="chip2 cc">许可待核实</span>' : ""}` : '<span class="none-v">还没有</span>'}</td>
        <td class="num" data-l="置信">${f ? esc(f.confidence) : "—"}</td><td class="num" data-l="难度">${f?.difficulty ?? "—"}</td><td class="num" data-l="成本">${f ? fmtY(f.per_run) : "—"}</td><td>${f?.coverage ? esc(f.coverage) : "—"}</td>
        <td><span class="chip2 ${NEXT_CLS[r.next.code]}" style="white-space:normal">${esc(r.next.text)}</span>${r.next.code === "design" ? ` <button class="btn sm" data-design="${esc(d.id)}">设计生产流</button>` : ""}</td></tr>`; }).join("")}</tbody></table></div>` : "";
      $("#mxOrphans").innerHTML = m.orphans.length ? `<div class="fl-sec" style="margin-top:6px"><h4>没有需求挂靠的生产流</h4>${m.orphans.map((o) => `<div class="link-card" data-goto-fl="${esc(o.id)}"><span><b>${esc(o.id)}</b> ${esc(o.name)}</span><span class="chip2 ${CONF[o.confidence]}">置信 ${o.confidence}</span></div>`).join("")}<p class="none-v" style="font-size:12.5px;margin:6px 0 0">技术有了却找不到需求：公约规定先不投入，等出现需求信号再说。</p></div>` : "";
      applyRows("sqMatrix");
    } catch (e) { $("#mxTable").innerHTML = `<div class="fl-empty">矩阵读取失败：${esc(e.message)}</div>`; }
  }
  document.addEventListener("click", (e) => {
    const g = e.target.closest("[data-goto-dm],[data-goto-fl],[data-design]"); if (!g) return;
    if (g.dataset.gotoDm) { state.dmSel = g.dataset.gotoDm; setView("demands"); if (state.demands) renderDemands(); }
    else if (g.dataset.gotoFl) { state.flSel = g.dataset.gotoFl; setView("flows"); if (state.flows) renderFlows(); }
    else if (g.dataset.design) { const d = (state.demands || []).find((x) => x.id === g.dataset.design); if (d) demandToFlow(d); else loadDemands().then(() => demandToFlow(state.demands.find((x) => x.id === g.dataset.design))); }
  });

  /* ---------- AI 引擎运行记录 ---------- */
  const TASK_NAME = { translate: "翻译摘要", brief: "当日综述", cluster_events: "事件归并", analyse_repos: "项目分析", draft_flow: "生产流起草", review_flow: "生产流评审", research_demands: "需求调研", flow_from_demand: "需求设计生产流", demand_keywords: "需求检索词", demand_signal: "需求信号判断", extract_clues: "线索整理", research_plays: "玩法调研" };
  const AGENT_NAME = { editor: "编辑", analyst: "分析师", designer: "设计师", reviewer: "评审", researcher: "调研员" };
  const stepHTML = (s) => `<li class="ps ${s.status || "ok"} k-${s.kind}"><i class="dot"></i><div class="pb"><div class="pt"><b>${esc(stepTitle(s))}</b><span class="pa">${esc(stepArgs(s))}</span><em class="pm">${s.dur != null ? (s.dur / 1000).toFixed(1) + " 秒" : "+" + (s.t ?? 0) + " 秒"}</em></div><div class="ps-sum">${esc(s.summary || "")}</div>${s.errors && s.errors.length ? `<ul class="ps-err">${s.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}</div></li>`;
  function peekRun(r) {
    const tk = r.tokens || {}, nTool = (r.tool_calls || []).length, ch = r.critic ? r.critic.changes.length : 0;
    const steps = r.steps || [];
    const head = peekKv([["任务", `${TASK_NAME[r.task] || r.task}（${AGENT_NAME[r.agent] || r.agent || ""}）`], ["对象", r.input || ""], ["开始于", r.ts.replace("T", " ").slice(0, 19)], ["结果", r.ok ? "完成" : "失败"], ["尝试次数", String(r.attempts)], ["工具调用", `${nTool} 次`], ["JSON 复核", r.json_review ? (r.json_review.llm ? `校对员介入 ${r.json_review.llm} 次` : "程序自动处理，未调用校对员") + (r.json_review.clean ? `；收尾清理 ${r.json_review.clean} 处` : "") : "（这次运行没有记录）"], ["审稿改动", r.critic ? (ch ? `${ch} 处：${r.critic.changes.join("；")}` : "无改动") : "未审稿"], ["tokens", `输入 ${(tk.in || 0).toLocaleString()} · 输出 ${(tk.out || 0).toLocaleString()}`], ["耗时", `${(r.ms / 1000).toFixed(1)} 秒`], [r.ok ? "过程中发现的问题" : "未解决的问题", (r.issues || []).join("；") || "无"]]);
    const log = steps.length ? `<h4 class="peek-h">执行步骤（${steps.length}）</h4><ol class="plog static">${steps.map(stepHTML).join("")}</ol>` : `<p class="muted" style="margin-top:14px">这次运行发生在步骤记录功能上线之前，没有保存步骤。之后的运行都会保存。</p>`;
    openPeek(r.ok ? "运行记录" : "运行记录 · 失败", TASK_NAME[r.task] || r.task, head + log);
  }
  async function loadBackups() {
    const box = $("#backupBox"); if (!box) return;
    try {
      const b = await api("/api/backups");
      box.innerHTML = `<p class="muted" style="margin:0 0 10px;line-height:1.8">日报、需求、生产流、验证记录和跟踪历史都在 <code>data/</code> 里，它不进版本快照，所以单独备份：每天 8 点抓取后自动备一份，保留最近 ${b.keep} 份，存放在 <code>${esc(b.dir)}</code>，<b>不含 .env 密钥</b>。</p>
        <div class="tr-head" style="margin:0 0 6px"><span class="muted">${b.backups.length ? `最近一份：${esc(b.backups[0].at.replace("T", " "))} · ${b.backups[0].kb} KB` : "还没有备份"}</span><button class="btn ghost sm" id="bkNow">现在备份一次</button></div>
        ${b.backups.length ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>文件</th><th>时间</th><th class="num">大小</th></tr></thead><tbody>${b.backups.slice(0, 6).map((x) => `<tr><td>${esc(x.file)}</td><td>${esc(x.at.replace("T", " "))}</td><td class="num" data-l="大小">${x.kb} KB</td></tr>`).join("")}</tbody></table></div>` : ""}`;
      $("#bkNow", box).onclick = async (ev) => { ev.target.disabled = true; ev.target.textContent = "备份中…"; try { const r = await api("/api/backups", { method: "POST" }); toast(`已备份 ${r.files} 个文件（${r.kb} KB）`); } catch (e) { toast("备份失败：" + e.message, 3500); } loadBackups(); };
    } catch (e) { box.innerHTML = `<p class="muted">备份信息读取失败：${esc(e.message)}</p>`; }
  }
  async function loadEngine() {
    loadBackups();
    try {
      const d = await api("/api/harness");
      const t = d.tasks, runs = d.runs;
      $("#engInfo").textContent = runs.length ? `最近 ${runs.length} 次运行 · 所有 AI 任务都经过引擎：角色 → 工具 → 校验与修复 → 审稿` : "还没有运行记录";
      if (!runs.length) { $("#engine").innerHTML = `<p class="muted">刷新一次日报或起草一条生产流后，这里会出现记录。</p>`; return; }
      $("#engine").innerHTML = `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>任务</th><th>智能体</th><th class="num">运行</th><th class="num">修复轮次</th><th class="num">工具调用</th><th class="num">审稿改动</th><th class="num">平均耗时</th><th class="num">tokens</th></tr></thead><tbody>${t.map((x) => `<tr><td>${esc(TASK_NAME[x.task] || x.task)}</td><td>${esc(AGENT_NAME[x.agent] || x.agent)}</td><td class="num" data-l="运行">${x.ok}/${x.runs}</td><td class="num" data-l="修复">${x.repairs}</td><td class="num" data-l="工具">${x.tools}</td><td class="num" data-l="审稿改动">${x.critic_changes}</td><td class="num" data-l="平均">${(x.avg_ms / 1000).toFixed(1)}s</td><td class="num" data-l="tokens">${x.tokens.toLocaleString()}</td></tr>`).join("")}</tbody></table></div>
        <p class="muted" style="margin:14px 0 6px;font-size:13px">点任意一行，在右侧展开这次运行的完整步骤。</p>
        <div class="tbl-wrap"><table class="tbl runs"><thead><tr><th>时间</th><th>任务</th><th>对象</th><th>结果</th><th class="num">尝试</th><th>工具</th><th>审稿</th><th class="num">耗时</th></tr></thead><tbody>${runs.slice(0, 20).map((r, i) => `<tr data-run="${i}" tabindex="0" title="${esc((r.issues || []).join("；") || "点击查看完整步骤")}"><td>${esc(r.ts.slice(5, 16).replace("T", " "))}</td><td>${esc(TASK_NAME[r.task] || r.task)}</td><td class="clip" data-l="对象">${esc(r.input || "—")}</td><td><span class="st ${r.ok ? "" : "err"}">${r.ok ? "完成" : "失败"}</span></td><td class="num" data-l="尝试">${r.attempts}</td><td data-l="工具">${r.tool_calls.length ? esc([...new Set(r.tool_calls.map((c) => c.name))].map((n) => TOOL_LABEL[n] || n).join("、")) : "—"}</td><td data-l="审稿">${r.critic ? (r.critic.changes.length ? `改了 ${r.critic.changes.length} 处` : "无改动") : "—"}</td><td class="num" data-l="耗时">${(r.ms / 1000).toFixed(1)}s</td></tr>`).join("")}</tbody></table></div>`;
      const openRun = (tr) => peekRun(runs[+tr.dataset.run]);
      $$("#engine tr[data-run]").forEach((tr) => { tr.onclick = () => openRun(tr); tr.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openRun(tr); } }; });
      applyRows("sqEngine");
    } catch (e) { $("#engine").innerHTML = `<p class="muted">引擎记录读取失败：${esc(e.message)}</p>`; }
  }

  /* AI 评审 */
  async function reviewFlow(f) {
    const M = $("#flModal"); M.hidden = false;
    M.innerHTML = progressHTML("AI 评审", `评审智能体正在对照《项目公约》检查「${f.name}」，必要时会去核实依赖项目的许可证与相关资料。通常 5–20 秒。`, "flow_review");
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    try {
      const r = await runJob({ kind: "flow_review", id: f.id }, tickUI, jobStop(), { title: "AI 评审 · " + f.id, args: { id: f.id, name: f.name } });
      showReview(f, r);
    } catch (e) {
      if (e.message === "__aborted") return;
      M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>评审失败</h3></div><div class="dlg-bd" style="color:var(--pink-ink)">${esc(e.message)}</div><div class="dlg-ft"><button class="btn sm" data-x>关闭</button></div></div>`;
      $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    }
  }
  function showReview(f, r) {
    const M = $("#flModal"); M.hidden = false;
    const ul = (a) => (a.length ? `<ul class="bul">${a.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : '<span class="none-v">无</span>');
    M.innerHTML = `<div class="dlg"><div class="dlg-hd"><h3>AI 评审 · ${esc(f.id)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><div class="fl-chips" style="margin-bottom:10px"><span class="chip2 ${r.verdict === "可推进" ? "ca" : r.verdict === "需补强" ? "cb" : "cc"}">${esc(r.verdict)}</span><span class="chip2">${esc(f.name)}</span></div>
        <p style="margin:0 0 14px;line-height:1.85">${esc(r.summary)}</p>
        <div class="fl-grid"><div class="fl-sec"><h4>优点</h4>${ul(r.strengths)}</div><div class="fl-sec"><h4>风险</h4>${ul(r.risks)}</div><div class="fl-sec"><h4>改进建议</h4>${ul(r.suggestions)}</div><div class="fl-sec"><h4>还需要向现实验证的问题</h4>${ul(r.questions)}</div></div></div>
      <div class="dlg-ft"><span class="hint">这是模型意见，不是事实。${r._trace?.tools?.length ? "评审时查阅了：" + esc([...new Set(r._trace.tools)].join("、")) + "。" : ""}</span><button class="btn sm" data-x>知道了</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
  }


  /* 自绘确认框 */
  function confirmDelete(f) {
    const M = $("#flModal"); M.hidden = false;
    M.innerHTML = `<div class="dlg sm"><div class="dlg-hd"><h3>删除这条生产流？</h3></div><div class="dlg-bd" style="padding-bottom:14px"><p style="margin:0;line-height:1.8;color:var(--ink-2)"><b>${esc(f.id)} · ${esc(f.name)}</b><br>删除后无法恢复。如果只是不再使用，建议把状态改成「停用」。</p></div>
      <div class="dlg-ft"><button class="btn ghost sm" data-x>取消</button><button class="btn danger sm" id="flDoDel">删除</button></div></div>`;
    $("[data-x]", M).onclick = requestClose;
    $("#flDoDel").onclick = async () => { try { await api(`/api/flows/${f.id}`, { method: "DELETE" }); closeModal(); state.flSel = null; await loadFlows(); toast("已删除"); } catch (e) { toast("删除失败：" + e.message, 3500); } };
  }
  /* ---------- 草稿：编辑到一半关掉、刷新、断网，下次打开都还在 ----------
   思路：每个编辑器登记一个 key；输入时 350ms 后把全部字段（含动态增减的行）存进 localStorage；
   保存成功才删除；重新打开同一个编辑器时，顶上出现「恢复 / 丢弃」条。 */
  const DR = (() => {
    const P = "aidaily-draft:", TTL = 30 * 864e5;
    const FIELD = ["p", "k", "d", "t"].flatMap((a) => ["input", "textarea", "select"].map((t) => `${t}[data-${a}]`)).concat(["#dText", "#dQ", "#rsTopic"]).join(",");
    const ROWS = [["agent", "[data-agent]", "[data-a]", "a", "#addAgent"], ["ev", "[data-ev]", "[data-e]", "e", "#addEv"], ["src", "[data-src]", "[data-s]", "s", "#addSrc"]];
    const fkey = (el) => { for (const a of ["p", "k", "d", "t"]) if (el.dataset[a] != null) return a + ":" + el.dataset[a]; return "#" + el.id; };
    const sig = (c) => JSON.stringify([c.f, c.r]);
    const get = (k) => { try { const e = JSON.parse(localStorage.getItem(P + k)); if (e && Date.now() - e.t < TTL) return e; } catch (_) { /* 坏数据当作没有 */ } localStorage.removeItem(P + k); return null; };
    const del = (k) => { localStorage.removeItem(P + k); mark(); };
    const capture = (M) => {
      const f = {}; $$(FIELD, M).forEach((el) => { if (el.type !== "hidden" && el.type !== "file") f[fkey(el)] = el.value; });
      const r = {}; ROWS.forEach(([n, rs, cs, a]) => { r[n] = $$(rs, M).map((row) => ({ f: Object.fromEntries($$(cs, row).map((i) => [i.dataset[a], i.value])), v: row.dataset.v, q: row.dataset.q })); });
      return { f, r, tab: $(".ftabs button.on", M)?.dataset.t };
    };
    const apply = (M, c) => {
      ROWS.forEach(([n, rs, cs, a, add]) => {
        const want = c.r?.[n] || []; let rows = $$(rs, M);
        if (!rows.length && !$(add, M)) return;
        while (rows.length > want.length) { rows.at(-1).remove(); rows = $$(rs, M); }
        while (rows.length < want.length && $(add, M)) { $(add, M).click(); rows = $$(rs, M); }
        rows.forEach((row, i) => { const w = want[i]; if (!w) return; $$(cs, row).forEach((inp) => { if (w.f[inp.dataset[a]] != null) inp.value = w.f[inp.dataset[a]]; }); if (w.v != null) row.dataset.v = w.v; if (w.q != null) row.dataset.q = w.q; });
      });
      $$(FIELD, M).forEach((el) => { const k = fkey(el); if (c.f[k] != null && !el.disabled && el.type !== "hidden" && el.type !== "file") { el.value = c.f[k]; el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true })); } });
      if (c.tab != null) $(`.ftabs button[data-t="${c.tab}"]`, M)?.click();
    };
    const save = (M) => {
      const k = M.dataset.dk, d = M._dr; if (!k || !d) return;
      const c = capture(M);
      if (!d.force && sig(c) === d.init) { localStorage.removeItem(P + k); mark(); return; }
      let meta = null; try { meta = d.meta ? d.meta() : null; } catch (_) { meta = null; }
      try { localStorage.setItem(P + k, JSON.stringify({ t: Date.now(), c, meta })); } catch (_) { toast("草稿没存上（浏览器存储空间不足）", 3500); return; }
      mark();
    };
    const touch = (M) => { if (!M.dataset.dk) return; clearTimeout(M._drT); M._drT = setTimeout(() => save(M), 350); };
    const ago = (t) => { const s = Math.max(1, Math.round((Date.now() - t) / 1000)); return s < 60 ? "刚刚" : s < 3600 ? Math.round(s / 60) + " 分钟前" : s < 86400 ? Math.round(s / 3600) + " 小时前" : Math.round(s / 86400) + " 天前"; };
    const attach = (M, key, o = {}) => {
      M.dataset.dk = key; M._dr = { init: sig(capture(M)), force: !!o.force, meta: o.meta, anchor: $(".dlg", M) };
      const old = o.force ? null : get(key);
      if (o.force) save(M);
      else if (old && sig(old.c) === M._dr.init) localStorage.removeItem(P + key);
      else if (old) {
        $(".dlg-hd", M).insertAdjacentHTML("afterend", `<div class="draft-resume">${icon("draft", 16)}<span>找到 <b>${ago(old.t)}</b> 留下的未保存草稿</span><button class="btn ghost sm" type="button" data-dr="drop">丢弃草稿</button><button class="btn sm" type="button" data-dr="use">恢复</button></div>`);
        $("[data-dr=drop]", M).onclick = () => { localStorage.removeItem(P + key); mark(); $(".draft-resume", M)?.remove(); };
        $("[data-dr=use]", M).onclick = () => {
          if (old.meta && o.reopen) o.reopen(old.meta);
          M.dataset.restored = "1"; apply(M, old.c); M.dataset.dirty = "1"; $(".draft-resume", M)?.remove();
          if (M.dataset.dk) { M._dr.init = M._dr.init; save(M); } toast("已恢复草稿");
        };
      }
      mark();
    };
    const drop = (k) => del(k);
    const keys = () => Object.keys(localStorage).filter((k) => k.startsWith(P)).map((k) => k.slice(P.length)).filter((k) => get(k));
    function mark() {
      const ks = keys(), has = (p) => ks.some((k) => k === p || k.startsWith(p + ":"));
      [["#flNew", "flow:new"], ["#dmNew", "demand:new"], ["#dmResearch", "research"], ["#dmClues", "clues"]].forEach(([sel, k]) => { const b = $(sel); if (b) { b.classList.toggle("has-draft", ks.includes(k)); b.title = ks.includes(k) ? "有一份未保存的草稿，点开会提示恢复" : ""; } });
    }
    addEventListener("pagehide", () => { const M = $("#flModal"); if (M && !M.hidden) { clearTimeout(M._drT); save(M); } });
    return { attach, touch, save, drop, mark, keys };
  })();
  DR.mark();
  const closeModal = (keep) => {
    const M = $("#flModal"); clearTimeout(M._drT);
    if (!keep && M.dataset.dk) DR.drop(M.dataset.dk);
    M.hidden = true; M.innerHTML = ""; delete M.dataset.dirty; delete M.dataset.draft; delete M.dataset.dk; delete M.dataset.restored; M._dr = null;
  };

  function requestClose() {
    const M = $("#flModal"); if (M.hidden) return;
    if (M.dataset.dirty === "1" && M.dataset.dk) {              // 有改动：不直接丢，也不直接关，让用户选
      if (!$(".dirty-bar", M)) {
        $(".dlg", M).insertAdjacentHTML("beforeend", `<div class="dirty-bar"><span>还没保存。可以存成草稿，下次打开会提示恢复。</span><button class="btn ghost sm" id="dirtyKeep" type="button">继续编辑</button><button class="btn sm" id="dirtyStash" type="button">存为草稿并关闭</button><button class="btn danger sm" id="dirtyDrop" type="button">丢弃</button></div>`);
        $("#dirtyKeep", M).onclick = () => $(".dirty-bar", M)?.remove();
        $("#dirtyStash", M).onclick = () => { DR.save(M); closeModal(true); toast("已存为草稿，下次打开会提示恢复"); };
        $("#dirtyDrop", M).onclick = () => closeModal(false);
      }
      return;
    }
    closeModal(true);                                           // 没有改动：关掉即可，已有的旧草稿原样保留
  }

  /* ---------- 后台任务托盘（右下角） ---------- */
  const BG_DONE = {
    research: (r, a) => showResearch(r, a.topic || ""),
    clues: (r, a) => showResearch(r, `导入的 ${a.n || ""} 条线索`),
    plays: (r, a) => showPlays(r, a.topic || ""),
    track: async (r, a) => { state.dmTab = "track"; setView("demands"); await loadDemands(a.id); toast("跟踪已更新"); },
    demand_flow: async (r) => { if (!state.flTech) await loadFlows(); setView("flows"); openFlowEditor({ ...r, id: "" }, { draft: true, trace: r._trace }); },
    flow_review: (r, a) => showReview({ id: a.id, name: a.name || a.id }, r),
  };
  BG.render = function () {
    let box = $("#bgTray");
    const items = BG.load().filter((x) => !BG.live.has(x.id));
    if (!items.length) { box?.remove(); return; }
    const sig = JSON.stringify(items.map((x) => [x.id, (BG.st[x.id] || {}).status])) + Math.floor(Date.now() / 5000);
    if (box && box.dataset.sig === sig) return;
    if (!box) { box = document.createElement("div"); box.id = "bgTray"; document.body.appendChild(box); box.addEventListener("click", bgClick); }
    const ST = BG.st, nrun = items.filter((x) => !ST[x.id] || ST[x.id].status === "running").length;
    box.innerHTML = `<div class="bg-hd">${nrun ? '<span class="spinner"></span>' : icon("check", 14)}<b>后台任务</b><small>${nrun ? `${nrun} 个进行中` : "已完成，等你查看"}</small></div>` + items.map((x) => {
      const s = ST[x.id] || { status: "running" }, sec = Math.round((Date.now() - x.t0) / 1000);
      const last = (s.steps || []).slice(-1)[0], hint = last ? stepText(last.text || last.name || "") : "";
      return `<div class="bg-row ${s.status}"><div class="bg-t"><b>${esc(x.title)}</b><span>${s.status === "done" ? "已完成" : s.status === "error" ? "失败：" + esc(s.error || "") : `进行中 · 已用 ${sec} 秒${hint ? " · " + esc(hint.slice(0, 28)) : ""}`}</span></div>${s.status === "done" ? `<button class="btn sm" data-bgopen="${x.id}">查看结果</button>` : ""}${s.status !== "running" ? `<button class="btn ghost sm" data-bgdrop="${x.id}">知道了</button>` : ""}</div>`;
    }).join("");
    box.dataset.sig = sig;
  };
  function bgClick(e) {
    const o = e.target.closest("[data-bgopen]"), d = e.target.closest("[data-bgdrop]");
    if (d) BG.del(d.dataset.bgdrop);
    if (o) {
      const rec = BG.load().find((x) => x.id === o.dataset.bgopen), s = BG.st[o.dataset.bgopen];
      if (!rec || !s) return;
      if (!$("#flModal").hidden) { toast("请先关闭当前打开的窗口，再查看结果"); return; }
      Promise.resolve().then(() => BG_DONE[rec.kind]?.(s.result, rec.args || {})).then(() => BG.del(rec.id)).catch((err) => toast("打开结果失败：" + err.message + "（任务记录仍保留，可再点一次）", 4500));
    }
  }
  async function bgPoll() {
    for (const x of BG.load()) {
      if (BG.live.has(x.id)) continue;
      const prev = BG.st[x.id];
      if (prev && prev.status !== "running") continue;
      try { const j = await api(`/api/jobs/${x.id}`); const was = prev && prev.status; BG.st[x.id] = j; if (j.status !== "running" && was !== j.status) { BG.render(); if (j.status === "done") toast(`${x.title} 已完成，点右下角查看`); } }
      catch (e) { if (/not found|404/.test(e.message)) { BG.del(x.id); toast(`${x.title} 的任务已丢失（服务重启过），请重新开始`); } }
    }
    BG.render();
  }
  setInterval(bgPoll, 2500); setInterval(() => { if ($("#bgTray")) BG.render(); }, 5000);
  setTimeout(bgPoll, 800);
  const jobStop = (() => { let seq = 0; return () => { const t = ++seq; return () => t !== seq || $("#flModal").hidden || !$("#pgSteps"); }; })();
  (() => {
    const M = $("#flModal"); let downOnBackdrop = false;
    M.addEventListener("mousedown", (e) => { downOnBackdrop = e.target.id === "flModal"; });   // 必须在背板上按下并松开才算点背板，拖选文字拖出框外不会误关
    M.addEventListener("click", (e) => { if (downOnBackdrop && e.target.id === "flModal") requestClose(); downOnBackdrop = false; if (e.target.closest("[data-x]")) requestClose(); });
    M.addEventListener("input", () => { M.dataset.dirty = "1"; DR.touch(M); });
    M.addEventListener("change", () => { M.dataset.dirty = "1"; DR.touch(M); });
    new MutationObserver(() => {
      document.body.classList.toggle("modal-open", !M.hidden);
      if (M._dr && M._dr.anchor !== $(".dlg", M)) { delete M.dataset.dk; M._dr = null; }   // 编辑器换成了进度页/结果页：不再绑定草稿                                  // 弹窗开着时背后的页面不再滚动
      if (!M.hidden && M.firstElementChild && !M.dataset.focused) {
        M.dataset.focused = "1"; M.dataset.dirty = (M.dataset.draft || M.dataset.restored) ? "1" : "";
        setTimeout(() => { delete M.dataset.focused; $("#dText, #rsTopic, .pane.on input", M)?.focus({ preventScroll: true }); }, 60);
      }
    }).observe(M, { childList: true, attributes: true, attributeFilter: ["hidden"] });
  })();
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#flModal").hidden) requestClose(); });

  /* 编辑器：五个分页，所有字段都在 DOM 里，保存时统一收集 */
  const EMPTY_FLOW = () => ({ name: "", one_liner: "", status: "构想", confidence: "C", input: {}, output: {}, agents: [{ role: "", kind: "模型", job: "", model: "", handoff: "", review_by: "", fallback: "" }], cost: {}, monetization: {}, value: {}, productization: { blockers: [] }, delivery: "", demand_links: [], tech_links: [], evidence: [], efficiency: {} });
  function openFlowEditor(flow, seed) {
    const isNew = !flow, f = JSON.parse(JSON.stringify(flow || EMPTY_FLOW()));
    const M = $("#flModal"); M.hidden = false;
    const fld = (label, path, o = {}) => {
      const v = path.split(".").reduce((x, k) => (x == null ? x : x[k]), f);
      const hint = o.hint ? `<em>${esc(o.hint)}</em>` : "";
      const common = `data-p="${path}" ${o.ph ? `placeholder="${esc(o.ph)}"` : ""}`;
      let input;
      if (o.t === "area") input = `<textarea ${common}>${esc(Array.isArray(v) ? v.join("\n") : v ?? "")}</textarea>`;
      else if (o.t === "num") input = `<input type="number" step="any" ${common} value="${v ?? ""}">`;
      else if (o.t === "sel") input = `<select ${common}>${o.opts.map((x) => `<option ${x == v ? "selected" : ""}>${x}</option>`).join("")}</select>`;
      else if (o.t === "csv") input = `<input type="text" ${common} ${o.list ? `list="${o.list === 1 ? "techList" : o.list}"` : ""} value="${esc((v || []).join("，"))}">`;
      else input = `<input type="text" ${common} value="${esc(v ?? "")}">`;
      return `<div class="fld"><label>${label}${hint}</label>${input}</div>`;
    };
    const agentRow = (a = {}) => `<div class="rowbox" data-agent><button class="x" type="button" title="删除">${icon("close", 14)}</button>
      <div class="three"><div class="fld"><label>角色</label><input data-a="role" value="${esc(a.role || "")}" placeholder="导演 / 编剧 / 执行 / 合成…"></div>
        <div class="fld"><label>类型</label><select data-a="kind">${["模型", "程序", "人工"].map((k) => `<option ${k === (a.kind || "模型") ? "selected" : ""}>${k}</option>`).join("")}</select></div>
        <div class="fld"><label>模型或工具</label><input data-a="model" value="${esc(a.model || "")}" placeholder="Claude / Codex / Seedance / 程序"></div></div>
      <div class="fld"><label>做什么</label><input data-a="job" value="${esc(a.job || "")}"></div>
      <div class="two"><div class="fld"><label>交接物<em>交给下一个角色的东西</em></label><input data-a="handoff" value="${esc(a.handoff || "")}"></div>
        <div class="fld"><label>验收者<em>填角色名，可空</em></label><input data-a="review_by" value="${esc(a.review_by || "")}" placeholder="如：导演"></div></div>
      <div class="fld"><label>失败时怎么办</label><input data-a="fallback" value="${esc(a.fallback || "")}"></div></div>`;
    const evRow = (x = {}) => `<div class="rowbox" data-ev><button class="x" type="button" title="删除">${icon("close", 14)}</button><div class="fld"><label>证据说明</label><input data-e="note" value="${esc(x.note || "")}"></div><div class="fld"><label>链接（可选）</label><input data-e="url" value="${esc(x.url || "")}"></div></div>`;
    const tabs = ["基本", "输入输出与编排", "成本与价值", "变现与交付", "需求·技术·证据"];
    M.innerHTML = `<div class="dlg tall"><div class="dlg-hd"><h3>${isNew ? "新建生产流" : "编辑 " + esc(f.id)}</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      ${isNew ? `<div class="draft-box"><div class="row1"><div class="seg" id="dSeg"><button data-d="idea" class="on">一句想法</button><button data-d="repo">技术池项目</button></div>
        <div class="fld" id="dIdea"><input id="dText" placeholder="例如：为小型电商团队每周自动生成竞品价格与上新变化简报"></div>
        <div class="fld" id="dRepo" hidden><input id="dQ" type="search" placeholder="搜索技术池项目：名称、语言、说明、话题…" autocomplete="off"><input id="dSel" type="hidden"><div class="repo-pick" id="dList" role="listbox" aria-label="技术池项目"></div></div>
        <button class="btn sm" id="dGo" type="button">AI 起草</button></div>
        <div class="draft-note" id="dNote">让设计师智能体起草初稿：置信度固定为 C，需求与证据留空，金额都是估算，请你逐项核对后再保存。</div></div>` : ""}
      <div class="ftabs">${tabs.map((t, i) => `<button type="button" data-t="${i}" class="${i === 0 ? "on" : ""}">${t}</button>`).join("")}</div>
      <div class="dlg-bd"><datalist id="techList">${(state.flTech || []).map((t) => `<option value="${esc(t.full_name)}">`).join("")}</datalist><datalist id="dmIds">${(state.demands || []).map((d) => `<option value="${esc(d.id)}">${esc(d.title)}</option>`).join("")}</datalist>
        <div class="pane on" data-pane="0">${fld("名称", "name")}${fld("一句话", "one_liner", { hint: "谁的什么问题，被怎样解决" })}<div class="two">${fld("状态", "status", { t: "sel", opts: ["构想", "原型", "试运行", "稳定", "停用"] })}${fld("置信度", "confidence", { t: "sel", opts: ["C", "B", "A"], hint: "A 已实测并有付费证据 · B 原型可跑 · C 构想" })}</div></div>
        <div class="pane" data-pane="1"><div class="two">${fld("输入：数据与来源", "input.data", { t: "area" })}${fld("输入：质量要求", "input.quality", { t: "area" })}</div><div class="two">${fld("输出：格式", "output.format", { t: "area" })}${fld("输出：验收标准", "output.acceptance", { t: "area" })}</div>
          <div class="fld"><label>智能体编排<em>确定性环节用程序，需要理解或生成才用模型</em></label><div class="rows" id="agentRows">${f.agents.map(agentRow).join("")}</div><button class="btn ghost sm" type="button" id="addAgent" style="justify-self:start;margin-top:8px">添加一个角色</button></div></div>
        <div class="pane" data-pane="2"><div class="three">${fld("单次成本（元）", "cost.per_run", { t: "num" })}${fld("每月运行次数", "cost.runs_per_month", { t: "num" })}${fld("估算月度价值（元）", "value.monthly", { t: "num" })}</div>${fld("成本假设", "cost.assumption", { t: "area", hint: "写明按什么规模、什么单价算的" })}${fld("价值估算方法", "value.method", { t: "area", hint: "省下多少时间或带来多少收入，怎么得出的" })}
          <div class="two">${fld("产品化难度（1–5）", "productization.difficulty", { t: "num" })}${fld("难点与卡点", "productization.blockers", { t: "area", hint: "每行一条" })}</div></div>
        <div class="pane" data-pane="3"><div class="two">${fld("付费主体", "monetization.payer")}${fld("变现方式", "monetization.model", { hint: "订阅 / 按次 / 项目制 / API…" })}</div><div class="two">${fld("报价（元 / 月）", "monetization.price_per_month", { t: "num" })}${fld("报价备注", "monetization.price_note")}</div>${fld("替代方案", "monetization.alternatives", { t: "area" })}${fld("变现交付方法", "delivery", { t: "area", hint: "怎么交到客户手里：形式、频率、验收" })}</div>
        <div class="pane" data-pane="4">${fld("需求挂靠", "demand_links", { t: "csv", list: "dmIds", hint: "需求编号，如 D-001，逗号分隔，可从下拉里选" })}${fld("技术依赖", "tech_links", { t: "csv", list: 1, hint: "技术池项目名，如 owner/repo，系统会核对许可证" })}
          <div class="fld"><label>证据</label><div class="rows" id="evRows">${f.evidence.map(evRow).join("")}</div><button class="btn ghost sm" type="button" id="addEv" style="justify-self:start;margin-top:8px">添加证据</button></div>
          <div class="three">${fld("端到端耗时", "efficiency.end_to_end")}${fld("人工介入率", "efficiency.human_touch")}${fld("一次通过率", "efficiency.first_pass_rate")}</div></div></div>
      <div class="dlg-ft"><span class="hint" id="fHint"></span><button class="btn ghost sm" data-x type="button">取消</button><button class="btn sm" id="fSave" type="button">保存</button></div></div>`;
    const wire = () => {
      $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
      $$(".ftabs button", M).forEach((b) => (b.onclick = () => { $$(".ftabs button", M).forEach((x) => x.classList.toggle("on", x === b)); $$(".pane", M).forEach((p) => p.classList.toggle("on", p.dataset.pane === b.dataset.t)); }));
      const delBtns = () => $$(".rowbox .x", M).forEach((x) => (x.onclick = () => x.closest(".rowbox").remove()));
      delBtns();
      $("#addAgent", M).onclick = () => { $("#agentRows", M).insertAdjacentHTML("beforeend", agentRow()); delBtns(); };
      $("#addEv", M).onclick = () => { $("#evRows", M).insertAdjacentHTML("beforeend", evRow()); delBtns(); };
    };
    wire();
    const collect = () => {
      const o = JSON.parse(JSON.stringify(f));
      $$("[data-p]", M).forEach((el) => {
        const keys = el.dataset.p.split("."); let t = o;
        keys.slice(0, -1).forEach((k) => (t = t[k] = t[k] || {}));
        const last = keys.at(-1), raw = el.value.trim();
        t[last] = ["demand_links", "tech_links"].includes(last) ? raw.split(/[,，\n]/).map((x) => x.trim()).filter(Boolean) : last === "blockers" ? raw.split("\n").map((x) => x.trim()).filter(Boolean) : el.type === "number" ? (raw === "" ? null : +raw) : raw;
      });
      o.agents = $$("[data-agent]", M).map((r) => Object.fromEntries($$("[data-a]", r).map((i) => [i.dataset.a, i.value.trim()]))).filter((a) => a.role || a.job);
      o.evidence = $$("[data-ev]", M).map((r) => Object.fromEntries($$("[data-e]", r).map((i) => [i.dataset.e, i.value.trim()]))).filter((x) => x.note || x.url);
      return o;
    };
    $("#fSave", M).onclick = async () => {
      const o = collect();
      if (!o.name) { $("#fHint", M).textContent = "请先给它起个名字"; $$(".ftabs button", M)[0].click(); return; }
      const btn = $("#fSave", M); btn.disabled = true; btn.textContent = "保存中…";
      try {
        const saved = await api(isNew ? "/api/flows" : `/api/flows/${f.id}`, { method: isNew ? "POST" : "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) });
        closeModal(); state.demands = null; await loadFlows(saved.id); setView("flows"); toast(isNew ? "已创建" : "已保存");
      } catch (e) { btn.disabled = false; btn.textContent = "保存"; $("#fHint", M).textContent = "保存失败：" + e.message; }
    };
    if (isNew) {
      $$("#dSeg button", M).forEach((b) => (b.onclick = () => { $$("#dSeg button", M).forEach((x) => x.classList.toggle("on", x === b)); $("#dIdea", M).hidden = b.dataset.d !== "idea"; $("#dRepo", M).hidden = b.dataset.d !== "repo"; }));
      const fill = (d) => openFlowEditor({ ...d, id: "" }, { draft: true, trace: d._trace });
      const go = async (body) => {
        const done = busy($("#dGo", M), "起草中…");
        $("#dNote", M).innerHTML = `设计师智能体正在查阅资料（README、平台数据）、设计编排并估算成本；随后评审角色会逐条核对。通常 30–60 秒，期间可以切换到别的页面。${stagesHTML("flow_draft")}`;
        try { const d = await runJob({ kind: "flow_draft", seed: body }, (j) => paintStages(j, M), () => M.hidden || !$("#dGo", M)); fill(d); }
        catch (e) { if (e.message === "__aborted") return; done(); $("#dNote", M).textContent = "起草失败：" + e.message + "。你填的内容还在，直接再点一次「AI 起草」通常就能成功。"; }
      };
      /* 技术池项目搜索：按名称、语言、中英文说明、话题过滤；点一行选中，回车选第一条 */
      const pool = (state.report?.github?.repos || []).map((r) => ({ name: r.full_name, lang: r.language || "", stars: r.stars, desc: r.desc_zh || r.description || "", lic: r.license_info || {}, hay: [r.full_name, r.language, r.desc_zh, r.description, (r.topics || []).join(" "), r.kind].join(" ").toLowerCase() }));
      (state.flTech || []).forEach((t) => { if (!pool.some((p) => p.name.toLowerCase() === t.full_name.toLowerCase())) pool.push({ name: t.full_name, lang: "", stars: null, desc: "", lic: { label: t.license, code: t.code }, hay: t.full_name.toLowerCase() }); });
      const pick = (name) => { $("#dSel", M).value = name; $$("#dList .rp", M).forEach((el) => el.classList.toggle("on", el.dataset.n === name)); const sel = $("#dPicked", M); if (sel) sel.textContent = "已选：" + name; };
      const paint = () => {
        const q = $("#dQ", M).value.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean);
        const hit = pool.filter((p) => words.every((w) => p.hay.includes(w))).slice(0, 30);
        $("#dList", M).innerHTML = (hit.length ? hit.map((p) => `<button type="button" class="rp ${p.name === $("#dSel", M).value ? "on" : ""}" data-n="${esc(p.name)}" role="option"><b>${esc(p.name)}</b><span class="rp-m">${esc(p.lang)}${p.stars != null ? ` · ★ ${p.stars.toLocaleString()}` : ""}</span><em class="chip2 ${p.lic.code === "permissive" ? "ok" : p.lic.code === "copyleft" || p.lic.code === "none" || p.lic.code === "unknown" ? "cc" : ""}">${esc(p.lic.label || "许可待核实")}</em>${p.desc ? `<small>${esc(clip(p.desc, 80))}</small>` : ""}</button>`).join("") : `<div class="rp-empty">没有匹配的项目${pool.length ? `（技术池共 ${pool.length} 个，换个关键词试试）` : "，技术池还是空的"}</div>`) + `<div class="rp-sel" id="dPicked">${$("#dSel", M).value ? "已选：" + esc($("#dSel", M).value) : "点一行选中项目"}</div>`;
        $$("#dList .rp", M).forEach((b) => (b.onclick = () => pick(b.dataset.n)));
      };
      $("#dQ", M).addEventListener("input", paint);
      $("#dQ", M).addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); const f1 = $("#dList .rp", M); if (f1) { pick(f1.dataset.n); $("#dGo", M).click(); } } });
      if (pool.length) $("#dSel", M).value = pool[0].name;
      paint();
      $("#dText", M).addEventListener("keydown", (e) => { if (e.key === "Enter") $("#dGo", M).click(); });
      $("#dGo", M).onclick = () => { const kind = $("#dSeg .on", M).dataset.d; if (kind === "repo" && !$("#dSel", M).value) { $("#dNote", M).textContent = "请先在上面搜索并点选一个技术池项目"; return; } go(kind === "repo" ? { type: "repo", full_name: $("#dSel", M).value } : { type: "idea", text: $("#dText", M).value }); };
      if (seed?.type === "repo") { $("#dSeg [data-d=repo]", M).click(); $("#dSel", M).value = seed.full_name; go(seed); }
    } else if (seed?.draft) {
      // 由草稿重建的编辑器：仍当作「新建」保存，并提示草稿属性
      M.dataset.draft = "1"; M.dataset.dirty = "1";
      $("#fSave", M).onclick = null;
      M.querySelector("h3").textContent = "新建生产流（模型草稿）";
      $(".dlg-hd", M).insertAdjacentHTML("afterend", draftBanner(seed, flow));
      $("#fSave", M).onclick = async () => {
        const o = collect(); o.draft = true; o.source = flow.source;
        if (!o.name) { $("#fHint", M).textContent = "请先给它起个名字"; return; }
        const btn = $("#fSave", M); btn.disabled = true; btn.textContent = "保存中…";
        try { const saved = await api("/api/flows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(o) }); closeModal(); state.demands = null; await loadFlows(saved.id); setView("flows"); toast("已创建"); }
        catch (e) { btn.disabled = false; btn.textContent = "保存"; $("#fHint", M).textContent = "保存失败：" + e.message; }
      };
    }
    {
      const dkey = isNew || seed?.draft ? "flow:new" : "flow:" + f.id;
      DR.attach(M, dkey, {
        force: !!seed?.draft,
        meta: seed?.draft ? () => ({ flow: collect(), source: flow.source }) : null,
        reopen: dkey === "flow:new" ? (m) => openFlowEditor({ ...m.flow, id: "", source: m.source }, { draft: true }) : null,
      });
    }
  }
  /* 一键清理低质量生产流：质量分低于 90 的列出来，默认勾选没有任何验证记录的；删除前自动备份 */
  async function refreshCleanBtn() {
    try { const r = await api("/api/flows/cleanup"), b = $("#flClean"); b.hidden = !r.items.length; $("#flCleanT").textContent = `清理低质量 · ${r.items.length}`; b.title = `质量分低于 ${r.below} 的生产流`; } catch (e) { /* 按钮不显示即可 */ }
  }
  async function openCleanup() {
    const M = $("#flModal"); M.hidden = false;
    let r; try { r = await api("/api/flows/cleanup"); } catch (e) { toast("读取失败：" + e.message); M.hidden = true; return; }
    if (!r.items.length) { M.hidden = true; toast(`没有质量分低于 ${r.below} 的生产流`); refreshCleanBtn(); return; }
    M.innerHTML = `<div class="dlg"><div class="dlg-hd"><h3>清理低质量生产流</h3><button class="pill icon-only" data-x aria-label="关闭">${icon("close", 16)}</button></div>
      <div class="dlg-bd"><p style="margin:0 0 12px;line-height:1.8;font-size:13.5px;color:var(--ink-2)">下面是质量分低于 ${r.below} 的生产流。没有任何验证记录的默认勾选；有记录、正在运行或平台自带的默认不勾，删除会连同它的验证记录一起丢掉。<b>删除前会自动备份一份数据。</b></p>
        ${r.items.map((x) => `<label class="cand"><input type="checkbox" data-id="${esc(x.id)}" ${x.protected ? "" : "checked"}><div><h5>${esc(x.id)} ${esc(x.name || "（未命名）")} <span class="chip2 ${({ 优: "ca", 良: "cb", 中: "cc", 待改: "cc" })[x.grade]}">质量 ${x.score} · ${esc(x.grade)}</span> <span class="chip2">${esc(x.status)}</span></h5>
          <p class="none-v" style="font-size:12.5px">必改 ${x.must} 条 · 建议 ${x.tip} 条${x.why ? `　<span style="color:var(--pink-ink)">${esc(x.why)}</span>` : ""}</p></div></label>`).join("")}</div>
      <div class="dlg-ft"><span class="hint" id="clnHint"></span><button class="btn ghost sm" data-x>取消</button><button class="btn danger sm" id="clnGo">删除所选</button></div></div>`;
    $$("[data-x]", M).forEach((b) => (b.onclick = requestClose));
    const upd = () => { const n = $$("input:checked", M).length; $("#clnGo", M).textContent = n ? `删除所选 ${n} 条` : "删除所选"; $("#clnGo", M).disabled = !n; };
    $$("input", M).forEach((c) => (c.onchange = upd)); upd();
    $("#clnGo", M).onclick = async () => {
      const ids = $$("input:checked", M).map((c) => c.dataset.id), prot = ids.filter((i) => r.items.find((x) => x.id === i)?.protected);
      if (prot.length && !$("#clnGo", M).dataset.sure) { $("#clnGo", M).dataset.sure = "1"; $("#clnHint", M).style.color = "var(--pink-ink)"; $("#clnHint", M).textContent = `其中 ${prot.length} 条有验证记录或在运行，确定要删？再点一次确认`; return; }
      const end = busy($("#clnGo", M), "清理中…");
      try {
        const out = await api("/api/flows/cleanup", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids }) });
        closeModal(true); state.flSel = null; await loadFlows(); refreshCleanBtn(); toast(`已清理 ${out.deleted.length} 条，备份在 ${out.backup_dir}/${out.backup}`, 5000);
      } catch (e) { end(); $("#clnHint", M).style.color = "var(--pink-ink)"; $("#clnHint", M).textContent = "清理失败：" + e.message; }
    };
  }
  $("#flClean").onclick = openCleanup;
  $("#flNew").onclick = async () => { if (!state.flTech) await loadFlows(); openFlowEditor(null); };
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-flow]"); if (!b) return;
    e.preventDefault(); if (!state.flTech) await loadFlows();
    setView("flows"); openFlowEditor(null, { type: "repo", full_name: b.dataset.flow });
  });

  /* ---------- 画廊 ---------- */
  function renderGallery() {
    const r = state.report;
    const pool = r.items.filter((i) => i.category !== "research" && matchQ("sqGallery", title(i), i.summary_zh, i.summary, i.source && i.source.name, catLabel(i.category), i.entities));
    const size = pageSizes().gallery, pages = Math.max(1, Math.ceil(pool.length / size));
    state.gPage = Math.min(state.gPage, pages);
    const slice = pool.slice((state.gPage - 1) * size, state.gPage * size);
    $("#galleryInfo").textContent = `${pool.length} 篇${Q("sqGallery") ? "（已按搜索筛选）" : ""} · 第 ${state.gPage} / ${pages} 页 · 研究论文见「资讯」`;
    $("#gallery").innerHTML = slice.map((i, n) => `
      <article class="gcard" data-open="${i.id}" data-n="${n}" style="animation-delay:${n * 60}ms">
        <div class="gimg ${i.image ? "" : "typo t" + (n % 3)}">${i.image ? imgTag(i) : `<span>${esc(title(i))}</span>`}</div>
        <div class="gbody">
          <div class="meta"><span class="type ${i.source.type}">${TYPE[i.source.type]}</span>${esc(i.source.name)} · ${md(i.published_at)} ${hm(i.published_at)}${i.event_id ? `<span class="evbadge">${i.event_sources} 家报道</span>` : ""}</div>
          <h4>${esc(title(i))}</h4><p>${esc(summary(i))}</p>
        </div></article>`).join("");
    const pg = $("#galleryPager"); pg.innerHTML = pagerHTML(state.gPage, pages); bindPager(pg, (p) => { state.gPage = p; renderGallery(); });
    if (!pool.length) $("#gallery").innerHTML = noMatch("sqGallery", "资讯");
  }

  /* ---------- 数据 ---------- */
  function renderData(r) {
    const a = r.analysis, s = r.summary, total = s.total_items;
    const cats = a.by_category.filter((c) => c.count);
    // 环形图：周长 100 的圆，用 dasharray 画弧
    let off = 0;
    const arcs = cats.map((c, k) => { const len = (c.count / total) * 100; const seg = `<circle class="arc" data-cat="${c.id}" cx="21" cy="21" r="15.9155" stroke="${CAT_COLOR[k % 7]}" stroke-dasharray="${Math.max(0, len - 0.6)} ${100 - Math.max(0, len - 0.6)}" stroke-dashoffset="${-off}" transform="rotate(-90 21 21)"/>`; off += len; return seg; }).join("");
    const donut = `<svg class="donut" viewBox="0 0 42 42"><circle cx="21" cy="21" r="15.9155" stroke="var(--line)"/>${arcs}<text class="big" x="21" y="22.6">${total}</text><text class="small" x="21" y="27.4">篇</text></svg>`;
    const legend = `<ul class="legend">${cats.map((c, k) => `<li data-cat="${c.id}"><i style="background:${CAT_COLOR[k % 7]}"></i><span>${esc(c.name)}</span><span class="n">${c.count}</span><span class="p">${pct(c.count, total)}%</span></li>`).join("")}</ul>`;

    const ents = a.entities.slice(0, 8), emax = Math.max(1, ...ents.map((e) => e.count));
    const hasDelta = ents.some((e) => e.delta_vs_prev != null);
    const entRows = ents.map((e) => `<div class="hrow" data-ent="${esc(e.name)}" title="${esc(e.name)}：${e.count} 篇，占本期 ${pct(e.count, total)}%">
      <span class="nm">${esc(e.name)}</span><div class="htrack"><div class="hfill" data-w="${(e.count / emax) * 100}"></div></div><span class="c">${e.count}</span>
      <span class="d ${e.delta_vs_prev > 0 ? "up" : ""}">${hasDelta ? (e.delta_vs_prev == null ? "新" : e.delta_vs_prev === 0 ? "—" : (e.delta_vs_prev > 0 ? "+" : "") + e.delta_vs_prev) : pct(e.count, total) + "%"}</span></div>`).join("");

    const hrs = a.hourly_distribution, hmax = Math.max(1, ...hrs), peakH = hrs.indexOf(hmax);
    const part = (x, y) => hrs.slice(x, y).reduce((p, q) => p + q, 0);
    const bars = hrs.map((n, h) => `<i class="${n === hmax ? "peak" : ""}" data-h="${(n / hmax) * 100}" data-tip="${h}:00–${h + 1}:00 · ${n} 篇"></i>`).join("");
    const hours = `<div class="hours-chart"><div class="grid"><span data-v="${hmax}"></span><span data-v="${Math.round(hmax / 2)}"></span></div><div class="bars">${bars}</div></div>
      <div class="hours-axis">${[0, 3, 6, 9, 12, 15, 18, 21].map((h) => `<span>${h}时</span>`).join("")}</div>
      <p class="callout">高峰在 <b>${peakH}:00–${peakH + 1}:00</b>（${hmax} 篇）。凌晨 ${part(0, 6)} · 上午 ${part(6, 12)} · 下午 ${part(12, 18)} · 晚间 ${part(18, 24)} 篇。</p>`;

    const tm = a.by_source_type, tmEntries = Object.entries(tm);
    const stack = `<div class="stack">${tmEntries.map(([k, v]) => `<i style="width:${(v / total) * 100}%;background:${TYPE_COLOR[k]}" title="${TYPE[k]} ${v} 篇"></i>`).join("")}</div>
      <div class="stack-legend">${tmEntries.map(([k, v]) => `<div><i style="background:${TYPE_COLOR[k]}"></i>${TYPE[k]}<em>${v} 篇 · ${pct(v, total)}%</em></div>`).join("")}</div>`;

    const srcs = r.sources.filter((x) => x.items_selected).sort((x, y) => y.items_selected - x.items_selected).slice(0, 8), smax = Math.max(1, ...srcs.map((x) => x.items_selected));
    const srcRows = srcs.map((x) => `<div class="hrow" style="grid-template-columns:9em 1fr 2.2em 4.4em" title="窗口内 ${x.items_in_window} 篇，入选 ${x.items_selected} 篇">
      <span class="nm"><i style="display:inline-block;width:8px;height:8px;border-radius:3px;margin-right:7px;background:${TYPE_COLOR[x.type]}"></i>${esc(x.name)}</span>
      <div class="htrack"><div class="hfill" data-w="${(x.items_selected / smax) * 100}"></div></div><span class="c">${x.items_selected}</span><span class="d">${pct(x.items_selected, total)}%</span></div>`).join("");

    const inW = (f) => r.sources.filter(f).reduce((n, x) => n + x.items_in_window, 0), selN = (f) => r.sources.filter(f).reduce((n, x) => n + x.items_selected, 0);
    const fun = (label, note, x, y) => `<div class="fun"><div class="fl">${label}<em>${note}</em></div><div class="fb"><i style="width:100%"></i><i class="b" style="width:${Math.max(2.5, (y / Math.max(x, 1)) * 100)}%"></i></div><div class="fn">${x} → <b>${y}</b></div></div>`;
    const funnel = `<div class="divider"></div><h4>从抓取到入选</h4>
      ${fun("新闻类信源", "官方 / 媒体 / 社区", inW((x) => x.type !== "research"), selN((x) => x.type !== "research"))}
      ${fun("论文类信源", "arXiv，限额入选", inW((x) => x.type === "research"), selN((x) => x.type === "research"))}
      <p class="foot-note">左为 ${r.window.hours} 小时窗口内的条目数，右为最终入选篇数；每个信源有入选上限，重复条目已去重 ${r.integrity.dedup_removed} 条。</p>`;
    $("#dataNote").textContent = state.dataTab === "wk" ? "由已有数据自动汇总，不调用模型" : state.dataTab === "gh" ? "统计口径：技术池本期的项目 · 占比＝该项数量 ÷ 项目总数" : `统计口径：本期收录的 ${total} 篇 · 占比＝该项篇数 ÷ ${total}`;
    $("#dataGrid").innerHTML = `
      <div class="dcard glass s2"><h3>类别分布</h3><div class="sub">点击类别查看对应资讯</div><div class="donut-wrap">${donut}${legend}</div></div>
      <div class="dcard glass s2"><h3>被提及最多的机构 / 产品</h3><div class="sub">${hasDelta ? "右侧为较上一期的篇数变化" : "右侧为占本期篇数的比例（一篇可提及多家）"}</div><div class="hbars">${entRows}</div></div>
      <div class="dcard glass s2"><h3>发布时段</h3><div class="sub">每小时发布篇数 · 北京时间</div>${hours}</div>
      <div class="dcard glass s3"><h3>信源贡献</h3><div class="sub">入选篇数前 ${srcs.length} 位 · 右侧为占本期的比例</div><div class="hbars">${srcRows}</div></div>
      <div class="dcard glass s3"><h3>来源构成</h3><div class="sub">按信源类型</div>${stack}${funnel}</div>`;
    $$("#dataGrid .legend li, #dataGrid .arc").forEach((el) => {
      el.onmouseenter = () => { $(".donut").classList.add("hovering"); $$(".arc").forEach((x) => x.classList.toggle("hot", x.dataset.cat === el.dataset.cat)); };
      el.onmouseleave = () => { $(".donut").classList.remove("hovering"); $$(".arc").forEach((x) => x.classList.remove("hot")); };
      $(".donut-wrap")?.addEventListener("mouseleave", () => { $(".donut")?.classList.remove("hovering"); $$(".arc").forEach((x) => x.classList.remove("hot")); });
      el.onclick = () => { state.cat = el.dataset.cat; state.entity = null; state.fPage = 1; renderFeed(); setView("feed"); };
    });
    $$("#dataGrid .hrow[data-ent]").forEach((el) => (el.onclick = () => { state.entity = el.dataset.ent; state.cat = "all"; state.fPage = 1; renderFeed(); setView("feed"); }));
  }
  function renderDataGh(r) {
    const g = r.github || {}, repos = g.repos || [], n = repos.length;
    if (!n) { $("#dataGridGh").innerHTML = `<div class="none" style="grid-column:1/-1">本期没有 GitHub 数据。</div>`; return; }
    const COL = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)", "var(--c7)"];
    const donutOf = (list) => { let off = 0; const tot = list.reduce((x, y) => x + y.count, 0) || 1;
      const arcs = list.map((c, k) => { const len = (c.count / tot) * 100; const el = `<circle cx="21" cy="21" r="15.9155" stroke="${COL[k % 7]}" stroke-dasharray="${Math.max(0, len - 0.6)} ${100 - Math.max(0, len - 0.6)}" stroke-dashoffset="${-off}" transform="rotate(-90 21 21)"/>`; off += len; return el; }).join("");
      return `<svg class="donut" viewBox="0 0 42 42"><circle cx="21" cy="21" r="15.9155" stroke="var(--line)"/>${arcs}<text class="big" x="21" y="22.6">${tot}</text><text class="small" x="21" y="27.4">个</text></svg>
        <ul class="legend">${list.map((c, k) => `<li><i style="background:${COL[k % 7]}"></i><span>${esc(c.name)}</span><span class="n">${c.count}</span><span class="p">${pct(c.count, tot)}%</span></li>`).join("")}</ul>`; };
    const stackOf = (list) => `<div class="stack">${list.map((c) => `<i style="width:${(c.count / n) * 100}%;background:${c.color}" title="${esc(c.name)} ${c.count}"></i>`).join("")}</div>
      <div class="stack-legend col1">${list.map((c) => `<div><i style="background:${c.color}"></i>${esc(c.name)}<em>${c.count} 个 · ${pct(c.count, n)}%</em></div>`).join("")}</div>`;

    const langs = g.languages || [], lmax = Math.max(1, ...langs.map((x) => x.count));
    const langRows = langs.map((x) => `<div class="hrow" style="grid-template-columns:6.4em 1fr 2.2em 3.2em"><span class="nm"><i style="display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;background:${LANG_COLOR[x.name] || "var(--muted)"}"></i>${esc(x.name)}</span><div class="htrack"><div class="hfill" data-w="${(x.count / lmax) * 100}"></div></div><span class="c">${x.count}</span><span class="d">${pct(x.count, n)}%</span></div>`).join("");
    const licNames = { permissive: ["宽松，可商用", "var(--c1)"], copyleft: ["传染性（需遵守）", "var(--c2)"], none: ["未声明许可", "var(--c6)"], other: ["其他许可", "var(--c3)"], unknown: ["待核实", "var(--c7)"] };
    const lic = Object.entries(licNames).map(([k, [name, color]]) => ({ name, color, count: repos.filter((x) => x.license_info.code === k).length })).filter((x) => x.count);
    const potNames = [["高", "var(--c2)"], ["中", "var(--c1)"], ["低", "var(--c3)"], ["不确定", "var(--c7)"]];
    const pot = potNames.map(([k, color]) => ({ name: `潜力 ${k}`, color, count: repos.filter((x) => x.monetization?.potential === k).length })).filter((x) => x.count);
    const top = [...repos].sort((x, y) => y.daily_rate - x.daily_rate).slice(0, 8), tmax = Math.max(1, ...top.map((x) => x.daily_rate));
    const topRows = top.map((x) => `<div class="hrow" style="grid-template-columns:13em 1fr 4.4em 4.6em" title="${esc(x.full_name)}"><span class="nm"><a href="${esc(x.url)}" target="_blank" rel="noopener" style="text-decoration:none">${esc(x.full_name)}</a></span><div class="htrack"><div class="hfill" data-w="${(x.daily_rate / tmax) * 100}"></div></div><span class="c">+${x.daily_rate.toLocaleString()}</span><span class="d">${esc(x.tags[0] || "")}</span></div>`).join("");
    const st = g.streams || {};
    $("#dataGridGh").innerHTML = `
      <div class="dcard glass s2"><h3>语言分布</h3><div class="sub">技术池 ${n} 个项目 · 前 ${langs.length} 种语言</div><div class="hbars">${langRows}</div></div>
      <div class="dcard glass s2"><h3>项目类别</h3><div class="sub">模型依据仓库描述归类</div><div class="donut-wrap">${donutOf(g.kinds || [])}</div></div>
      <div class="dcard glass s2"><h3>许可证构成</h3><div class="sub">决定能不能直接拿来商用</div>${stackOf(lic)}<p class="foot-note">「待核实」是公开接口限流尚未读到，下次刷新会补齐。</p></div>
      <div class="dcard glass s4"><h3>日均新增星数 Top 8</h3><div class="sub">今日 ${st["今日趋势"] || 0} · 本周 ${st["本周趋势"] || 0} · 新建 ${st["新项目"] || 0} 个来源 · 右侧为所属来源</div><div class="hbars">${topRows}</div></div>
      <div class="dcard glass s2"><h3>变现潜力分布</h3><div class="sub">模型推测，仅作选题参考</div>${stackOf(pot)}<p class="foot-note">AI 相关 ${g.ai_count || 0} 个 · 许可宽松 ${g.permissive_count || 0} 个。</p></div>`;
  }
  $("#dataTabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-t]"); if (!b) return;
    state.dataTab = b.dataset.t;
    $$("#dataTabs button").forEach((x) => x.classList.toggle("on", x === b));
    $("#dataGrid").hidden = state.dataTab !== "news"; $("#dataGridGh").hidden = state.dataTab !== "gh"; $("#dataWeekly").hidden = state.dataTab !== "wk";
    if (state.dataTab === "wk") loadWeekly();
    $("#dataNote").textContent = state.dataTab === "gh" ? "统计口径：技术池本期的项目 · 占比＝该项数量 ÷ 项目总数" : `统计口径：本期收录的 ${state.report.summary.total_items} 篇 · 占比＝该项篇数 ÷ ${state.report.summary.total_items}`;
    animateCharts();
  });
  function animateCharts() {
    requestAnimationFrame(() => setTimeout(() => {
      $$(".data-grid .hfill").forEach((b) => (b.style.width = b.dataset.w + "%"));
      $$(".data-grid .bars i").forEach((b) => (b.style.height = Math.max(2, b.dataset.h) + "%"));
    }, 80));
  }

  /* ---------- 资讯 ---------- */
  const textOf = (i) => `${i.title} ${i.title_zh || ""} ${i.summary} ${i.summary_zh || ""} ${i.source.name} ${i.entities.join(" ")}`.toLowerCase();
  /* 先按「机构 + 搜索词」筛，再按类别：类别按钮上的数字就是点了之后真正会看到的篇数 */
  const feedItems = (withCat) => { const q = state.q.toLowerCase(); return state.report.items.filter((i) => (!withCat || state.cat === "all" || i.category === state.cat) && (!state.entity || i.entities.includes(state.entity)) && (!q || textOf(i).includes(q))); };
  function renderFilters() {
    const r = state.report, base = feedItems(false);
    const cnt = Object.fromEntries(r.analysis.by_category.map((c) => [c.id, base.filter((i) => i.category === c.id).length]));
    const cats = [{ id: "all", name: "全部", count: base.length }, ...r.analysis.by_category.filter((c) => c.count > 0).map((c) => ({ id: c.id, name: c.name, count: cnt[c.id] }))];
    $("#filters").innerHTML = cats.map((c) => `<button data-cat="${c.id}" class="${state.cat === c.id ? "on" : ""} ${c.count === 0 && state.cat !== c.id ? "zero" : ""}">${esc(c.name)}<small>${c.count}</small></button>`).join("") +
      (state.entity ? `<button class="on x" data-clear="entity">机构：${esc(state.entity)} ✕</button>` : "") + (state.q ? `<button class="on x" data-clear="q">搜索：${esc(clip(state.q, 14))} ✕</button>` : "");
    $$("#filters button[data-cat]").forEach((b) => (b.onclick = () => { state.cat = b.dataset.cat; state.fPage = 1; renderFeed(); }));
    $$("#filters [data-clear]").forEach((c) => (c.onclick = () => { if (c.dataset.clear === "entity") state.entity = null; else { state.q = ""; $("#q").value = ""; } state.fPage = 1; renderFeed(); }));
  }
  const hl = (text) => {
    const t = esc(text); if (!state.q) return t;
    return t.replace(new RegExp(`(${esc(state.q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))})`, "gi"), "<mark>$1</mark>");
  };
  const catLabel = (id) => (state.report.analysis.by_category.find((c) => c.id === id) || {}).name || "";
  function renderFeed() {
    renderFilters();
    const items = feedItems(true);
    const size = pageSizes().feed, pages = Math.max(1, Math.ceil(items.length / size));
    state.fPage = Math.min(state.fPage, pages);
    const slice = items.slice((state.fPage - 1) * size, state.fPage * size);
    state.nav = items.map((i) => i.id);
    $("#feed").innerHTML = slice.map((i, n) => `
      <div class="row" data-open="${i.id}" style="animation-delay:${n * 35}ms">
        <div class="th">${i.image ? imgTag(i) : esc(i.source.name.slice(0, 4))}</div>
        <div><h6>${hl(title(i))}</h6><p>${hl(summary(i))}</p></div>
        <div class="t">${esc(i.source.name)}<br>${md(i.published_at)} ${hm(i.published_at)}<br><span class="cat">${esc(catLabel(i.category))}</span>${i.event_id ? ` <span class="evbadge">${i.event_sources} 家报道</span>` : ""}</div></div>`).join("") || `<div class="none">${state.report.items.length ? `当前筛选下没有资讯（${[state.cat !== "all" ? "类别：" + esc(catLabel(state.cat)) : "", state.entity ? "机构：" + esc(state.entity) : "", state.q ? "搜索：" + esc(state.q) : ""].filter(Boolean).join(" · ")}）<br><button class="btn ghost sm" id="feedClear" style="margin-top:14px">清除全部筛选</button>` : "这个范围内没有资讯"}</div>`;
    $("#feedClear")?.addEventListener("click", () => { state.cat = "all"; state.entity = null; state.q = ""; $("#q").value = ""; state.fPage = 1; renderFeed(); });
    const pg = $("#feedPager"); pg.innerHTML = pagerHTML(state.fPage, pages) + (items.length ? `<span class="muted" style="margin-left:12px">共 ${items.length} 篇</span>` : "");
    bindPager(pg, (p) => { state.fPage = p; renderFeed(); });
  }
  $("#q").addEventListener("input", (e) => { state.q = e.target.value.trim(); state.fPage = 1; renderFeed(); });

  /* ---------- 信源 ---------- */
  function renderSources(r) {
    const s = r.summary;
    $("#srcHealth").textContent = `${s.sources_ok}/${s.sources_total} 正常 · ${s.sources_contributing} 个有收录`;
    $("#sources").innerHTML = `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>信源</th><th>类型</th><th>状态</th><th class="num">窗口内</th><th class="num">入选</th><th class="num">耗时</th></tr></thead><tbody>${r.sources.map((x) => `<tr title="${esc(x.error || x.url)}"><td>${esc(x.name)}</td><td>${TYPE[x.type]}</td><td><span class="st ${x.status !== "ok" ? "err" : x.items_selected ? "" : "idle"}">${x.status === "ok" ? (x.items_selected ? "正常" : "无新内容") : "失败"}</span></td><td class="num" data-l="窗口内">${x.items_in_window}</td><td class="num" data-l="入选">${x.items_selected}</td><td class="num" data-l="耗时">${x.elapsed_s}s</td></tr>`).join("")}</tbody></table></div>`;
    $("#notes").innerHTML = [...r.integrity.notes, `${r.integrity.time_filter}；去重 ${r.integrity.dedup_removed} 条。`, `生成于 ${r.generated_at.replace("T", " ")} · 分析方法 ${r.analysis.method}`].map((x) => `<li>${esc(x)}</li>`).join("");
    applyRows("sqSources");
  }

  /* ---------- 右侧「完整内容」抽屉：组件里放不下的文字，点一下在这里看全 ---------- */
  const peekKv = (rows) => `<dl>${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v ? esc(v) : '<span class="none-v">未填</span>'}</dd>`).join("")}</dl>`;
  function openPeek(kicker, title, html) {
    $("#peekBody").innerHTML = `<span class="kicker">${esc(kicker)}</span><h2>${esc(title)}</h2>${html}`;
    $("#peek").classList.add("on"); $("#peek").setAttribute("aria-hidden", "false"); $("#scrim").classList.add("on"); $("#peekBody").scrollTop = 0;
  }
  function closePeek() {
    $("#peek").classList.remove("on"); $("#peek").setAttribute("aria-hidden", "true");
    if (!$("#reader").classList.contains("on") && !$(".shell").classList.contains("drawer")) $("#scrim").classList.remove("on");
  }
  $("#peekClose").onclick = closePeek;
  function peekNode(f, n) {
    if (n === "in") return openPeek("输入", "这条生产流吃进什么", peekKv([["数据与来源", f.input.data], ["质量要求", f.input.quality]]));
    if (n === "out") return openPeek("输出", "这条生产流交付什么", peekKv([["格式", f.output.format], ["验收标准", f.output.acceptance]]));
    const a = f.agents[+n]; if (!a) return;
    const next = f.agents[+n + 1];
    openPeek(`第 ${+n + 1} 个角色 · ${a.kind}`, a.role, peekKv([["模型或工具", a.model], ["做什么", a.job], ["交接物", a.handoff], ["交给", next ? next.role : "输出"], ["验收者", a.review_by], ["失败时怎么办", a.fallback]]));
  }
  function peekRepo(name) {
    const r = ((state.report.github || {}).repos || []).find((x) => x.full_name === name); if (!r) return;
    const m = r.monetization;
    openPeek(`${r.language || "项目"} · 日均 +${r.daily_rate.toLocaleString()} ★`, r.full_name,
      `<p class="sum">${esc(r.desc_zh || r.description || "（仓库没有填写描述）")}</p>${r.desc_zh && r.description ? `<p class="orig">原文：${esc(r.description)}</p>` : ""}
      ${peekKv([["总星数", r.stars.toLocaleString()], ["分叉数", r.forks ? r.forks.toLocaleString() : ""], ["来源", r.tags.join("、")], ["类别", r.kind || ""], ["许可证", r.license_info.label + "：" + r.license_info.note], ["话题", (r.topics || []).join("、")], ["创建于", r.created_at || ""],
        ["变现思路（推测）", m ? `${m.idea}（潜力 ${m.potential}）` : ""], ["需注意", m ? m.caveat : ""], ["上榜情况", r.track ? `已上榜 ${r.track.days_seen} 天${r.track.badges.length ? "，" + r.track.badges.join("、") : ""}` : ""]])}
      <a class="go" href="${esc(r.url)}" target="_blank" rel="noopener">在 GitHub 打开 ${icon("external", 16)}</a>`);
  }
  document.addEventListener("click", (e) => {
    if (e.target.closest("a, button, input, select, textarea, label")) return;
    const n = e.target.closest("[data-peek-node]"), rr = e.target.closest("[data-peek-role]"), g = e.target.closest("[data-peek-repo]");
    const f = (state.flows || []).find((x) => x.id === state.flSel);
    if (n && f) peekNode(f, n.dataset.peekNode); else if (rr && f) peekNode(f, rr.dataset.peekRole); else if (g) peekRepo(g.dataset.peekRepo);
  });
  document.addEventListener("keydown", (e) => {
    if (!e.target.matches || e.target.matches("input,textarea,select,[contenteditable]")) return;
    if (e.key === "Escape" && $("#peek").classList.contains("on")) closePeek();
    if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-peek-node]")) { e.preventDefault(); e.target.click(); }
  });

  /* ---------- 阅读抽屉 ---------- */
  document.addEventListener("click", (e) => { const el = e.target.closest("[data-open]"); if (el) openReader(el.dataset.open); });
  function openReader(id) {
    const i = state.byId[id]; if (!i) return;
    const order = state.nav.includes(id) ? state.nav : state.report.items.map((x) => x.id);
    state.rnav = order; state.cur = order.indexOf(id);
    $("#readerBody").innerHTML = `
      <span class="cat">${esc(catLabel(i.category))} · ${esc(i.source.name)}</span>
      <h2>${esc(title(i))}</h2>
      ${i.title_zh && fixHy(i.title) !== title(i) ? `<p class="orig">${esc(fixHy(i.title))}</p>` : ""}
      ${i.image ? `<img class="hero" src="${esc(i.image)}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">` : ""}
      <p class="sum">${esc(summary(i)) || "该信源未提供摘要，请阅读原文。"}</p>
      <dl>
        <dt>来源</dt><dd>${esc(i.source.name)}（${TYPE[i.source.type]}）</dd>
        <dt>发布时间</dt><dd>${i.published_at.replace("T", " ").slice(0, 16)}（北京时间）</dd>
        <dt>相关机构</dt><dd>${i.entities.length ? i.entities.map(esc).join("、") : "—"}</dd>
        <dt>原文</dt><dd>${esc(i.url)}</dd>
      </dl>
      <a class="go" href="${esc(i.url)}" target="_blank" rel="noopener">阅读原文 ${icon("external", 16)}</a>`;
    $("#reader").classList.add("on"); $("#scrim").classList.add("on"); $("#reader").setAttribute("aria-hidden", "false"); $("#readerBody").scrollTop = 0;
  }
  const closeReader = () => { $("#reader").classList.remove("on"); if (!$(".shell").classList.contains("drawer")) $("#scrim").classList.remove("on"); $("#reader").setAttribute("aria-hidden", "true"); };
  const step = (d) => { const n = state.cur + d; if (state.rnav && n >= 0 && n < state.rnav.length) openReader(state.rnav[n]); };
  $("#closeBtn").onclick = closeReader; $("#scrim").onclick = () => { closeReader(); closePeek(); setDrawer(false); };
  $("#prevBtn").onclick = () => step(-1); $("#nextBtn").onclick = () => step(1);
  $("#fontBtn").onclick = () => { state.font = state.font >= 21 ? 15 : state.font + 2; document.documentElement.style.setProperty("--read", state.font + "px"); toast(`阅读字号 ${state.font}px`, 1200); };
  document.addEventListener("keydown", (e) => {
    if (!e.target.matches || e.target.matches("input,textarea,select,[contenteditable]") || !$("#flModal").hidden) return;
    if ($("#reader").classList.contains("on")) { if (e.key === "Escape") closeReader(); if (e.key === "ArrowLeft") step(-1); if (e.key === "ArrowRight") step(1); return; }
    const d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (d && state.view === "events") { state.ePage = Math.max(1, state.ePage + d); renderEvents(); }
    if (d && state.view === "github") { state.ghPage = Math.max(1, state.ghPage + d); renderGithub(); }
    if (d && state.view === "gallery") { state.gPage = Math.max(1, state.gPage + d); renderGallery(); }
    if (d && state.view === "feed") { state.fPage = Math.max(1, state.fPage + d); renderFeed(); }
    if (/^[0-9]$/.test(e.key) && VIEWS[(+e.key || 10) - 1]) setView(VIEWS[(+e.key || 10) - 1]);
    if (e.key === "[" && !narrow()) $("#sideToggle").click();
  });

  /* ---------- 报告 / 日期 / 导出 / 刷新 ---------- */
  function render(r, view) {
    state.report = r; state.byId = Object.fromEntries(r.items.map((i) => [i.id, i]));
    state.gPage = 1; state.fPage = 1; state.ePage = 1; state.ghPage = 1; state.ghFilter = "all";
    // 切换日期时保留资讯筛选（类别、机构、关键词）；只有新日期里已经没有对应条目时才自动清除，免得筛出空白
    if (state.cat !== "all" && !r.items.some((i) => i.category === state.cat)) state.cat = "all";
    if (state.entity && !r.items.some((i) => i.entities.includes(state.entity))) state.entity = null;
    $("#q").value = state.q || "";
    const d = new Date(r.date + "T12:00:00+08:00"), issue = state.reports.filter((x) => x.date <= r.date).length || 1;
    const MODE_NAME = { "7d": "近 7 天", "30d": "近 30 天", all: "全部" };
    $("#dateline").innerHTML = r.range
      ? `<b>${MODE_NAME[r.range.mode] || "自选"}</b><span>${esc(r.range.label)}</span><span>共 ${r.items.length} 篇资讯 · 按编号去重</span>`
      : `<b>${r.date.slice(5).replace("-", ".")}</b><span>${r.date.slice(0, 4)} 年 · 星期${WEEK[d.getUTCDay()]}</span><span>第 ${issue} 期</span><span>覆盖过去 ${r.window.hours} 小时 · ${hm(r.window.end)} 截稿</span>`;
    $("#mbarDate").textContent = r.range ? MODE_NAME[r.range.mode] || "自选" : r.date;
    renderRangeBar(r);
    renderOverview(r); renderEvents(); renderGallery(); renderGithub(); renderDataGh(r); renderData(r); renderFeed(); renderSources(r);
    $("#app").hidden = false; $("#empty").hidden = true;
    setView(view || state.view);
  }
  function renderRangeBar(r) {
    const dates = state.reports.map((x) => x.date), cur = r.range ? r.range.to : r.date, i = dates.indexOf(cur);
    $("#rangeBar").innerHTML = `<div class="seg" id="modeSeg">${[["day", "单日"], ["7d", "近 7 天"], ["30d", "近 30 天"], ["all", "全部期数"]].map(([k, n]) => `<button data-m="${k}" class="${state.mode === k ? "on" : ""}">${n}</button>`).join("")}</div>
      <div class="daypick ${state.mode === "day" ? "" : "off"}"><button class="pill icon-only" id="dayPrev" ${i >= dates.length - 1 || state.mode !== "day" ? "disabled" : ""} title="更早一期">${icon("left", 16)}</button>
        <label class="datein"><span data-icon="calendar"></span><input type="date" id="dayInput" value="${state.mode === "day" ? r.date : cur}" min="${dates.at(-1) || ""}" max="${dates[0] || ""}" ${state.mode !== "day" ? "disabled" : ""}></label>
        <button class="pill icon-only" id="dayNext" ${i <= 0 || state.mode !== "day" ? "disabled" : ""} title="更新一期">${icon("right", 16)}</button></div>
      <span class="muted">${dates.length} 期日报可选${dates.length ? `（${dates.at(-1)} 起）` : ""}</span>`;
    paintIcons($("#rangeBar"));
    $$("#modeSeg button").forEach((b) => (b.onclick = () => (b.dataset.m === "day" ? load(r.range ? r.range.to : r.date) : loadRange(b.dataset.m))));
    $("#dayPrev").onclick = () => load(dates[i + 1]);
    $("#dayNext").onclick = () => load(dates[i - 1]);
    $("#dayInput").onchange = (e) => {
      const v = e.target.value;
      if (dates.includes(v)) return load(v);
      const near = dates.filter((x) => x <= v)[0] || dates.at(-1);
      toast(`${v} 没有日报，已跳到最近的一期 ${near}`, 3200); load(near);
    };
  }
  async function loadRange(mode) {
    loader.show("正在合并多期日报", true);
    try { const r = await api(`/api/range?mode=${mode}`); state.mode = mode; render(r, state.view); renderDates(); }
    catch (e) { toast("载入失败：" + e.message); } finally { setTimeout(loader.hide, 350); }
  }
  function renderDates() {
    $("#dateList").innerHTML = state.reports.map((x) => `<a data-date="${x.date}" class="${state.report && state.mode === "day" && x.date === state.report.date ? "on" : ""}"><span>${x.date}</span><small>${x.total_items} 篇</small></a>`).join("") || `<small class="muted" style="padding:0 14px">暂无往期</small>`;
    $$("#dateList a[data-date]").forEach((a) => (a.onclick = () => load(a.dataset.date)));
  }
  async function load(date) {
    loader.show("正在载入 " + date, true);
    try { const r = await api(`/api/reports/${date}`); state.mode = "day"; render(r, state.view); renderDates(); } catch (e) { toast("载入失败：" + e.message); } finally { setTimeout(loader.hide, 350); }
  }
  $$("#exportMenu [data-fmt]").forEach((a) => (a.onclick = async () => {
    if (!state.report) return;
    const fmt = a.dataset.fmt; if (fmt === "pdf") loader.show("正在排版 PDF", true);
    try {
      const res = await fetch(state.mode === "day" ? `/api/export/${state.report.date}.${fmt}` : `/api/export-range/${state.mode}.${fmt}`);
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.status);
      const blob = await res.blob();
      const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `AI日报-${state.mode === "day" ? state.report.date : state.report.range.file}.${fmt}` });
      link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 4000);
      toast(`已导出 ${fmt.toUpperCase()}，同时保存在项目 exports/ 目录`);
    } catch (e) { toast("导出失败：" + e.message, 4000); } finally { loader.hide(); }
  }));
  $("#refreshBtn").onclick = async () => {
    const btn = $("#refreshBtn"); if (btn.classList.contains("spin")) return;
    btn.classList.add("spin"); loader.show("正在抓取各大信源", true);
    $("#loaderStages").innerHTML = stagesHTML("refresh");
    try {
      await api("/api/refresh", { method: "POST" });
      let st;
      do {
        await new Promise((r) => setTimeout(r, 500));
        st = await api("/api/status");
        const last = st.log.filter((l) => !l.startsWith("Traceback")).pop();
        if (last) $("#loaderText").textContent = last.replace(/^\[.*?\]\s*/, "");
        paintStages({ status: st.running ? "running" : st.error ? "error" : "done", steps: st.log.map((text) => ({ text })) }, $("#loaderStages"));
      } while (st.running);
      if (!st.error) await new Promise((r) => setTimeout(r, 600));
      if (st.error) throw new Error(st.error);
      state.reports = await api("/api/reports");
      render(await api(`/api/reports/${state.reports[0].date}`)); renderDates(); toast("已更新到最新一期");
    } catch (e) { toast("抓取失败：" + e.message, 4000); } finally { btn.classList.remove("spin"); loader.hide(); setTimeout(() => ($("#loaderStages").innerHTML = ""), 900); }
  };
  $("#themeBtn").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

  /* ---------- 各列表页的搜索框 ---------- */
  const SEARCHES = [
    ["sqEvents", () => $("#v-events .view-head"), "搜索事件标题、来源、机构…", () => { state.ePage = 1; renderEvents(); }],
    ["sqGallery", () => $("#v-gallery .view-head"), "搜索标题、摘要、来源…", () => { state.gPage = 1; renderGallery(); }],
    ["sqGithub", () => $("#v-github .view-head"), "搜索项目、描述、语言、话题…", () => { state.ghPage = 1; renderGithub(); }],
    ["sqDemands", () => $("#v-demands .head-l"), "搜索需求标题、问题、标签…", () => renderDemands()],
    ["sqFlows", () => $("#v-flows .head-l"), "搜索生产流、角色、技术…", () => renderFlows()],
    ["sqMatrix", () => $("#v-matrix .head-l"), "搜索需求或生产流…", () => applyRows("sqMatrix")],
    ["sqSources", () => $$("#v-sources > .view-head")[0], "搜索信源名称、类型…", () => applyRows("sqSources")],
    ["sqEngine", () => $$("#v-sources > .view-head")[1], "搜索任务、对象、结果…", () => applyRows("sqEngine")],
  ];
  const SQ = {};
  SEARCHES.forEach(([k, host, ph, run]) => {
    const h = host(); if (!h) return;
    const lab = document.createElement("label"); lab.className = "search";
    lab.innerHTML = `${icon("search", 16)}<input data-sq="${k}" placeholder="${ph}" autocomplete="off" aria-label="${ph}"><button type="button" class="sq-x" hidden aria-label="清除搜索">${icon("close", 12)}</button>`;
    h.append(lab);
    const inp = $("input", lab), x = $(".sq-x", lab); let t;
    const go = () => { state[k] = inp.value; x.hidden = !inp.value; clearTimeout(t); t = setTimeout(run, 120); };
    inp.addEventListener("input", (e) => { if (!e.isComposing) go(); });
    inp.addEventListener("compositionend", go);
    inp.addEventListener("keydown", (e) => { if (e.key === "Escape" && inp.value) { e.stopPropagation(); inp.value = ""; go(); } });
    x.onclick = () => { inp.value = ""; go(); inp.focus(); };
    SQ[k] = { inp, x, run };
  });
  document.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("[data-sq-clear]"); if (!b) return;
    const o = SQ[b.dataset.sqClear]; if (o) { o.inp.value = ""; state[b.dataset.sqClear] = ""; o.x.hidden = true; o.run(); }
  });
  /* 按 / 键跳到当前页面的搜索框 */
  document.addEventListener("keydown", (e) => {
    if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || (e.target.matches && e.target.matches("input,textarea,select,[contenteditable]"))) return;
    const box = state.view === "feed" ? $("#q") : $(`#v-${state.view} [data-sq]`);
    if (box) { e.preventDefault(); box.focus(); box.select(); }
  });

  (async () => {
    const t0 = performance.now();
    try {
      state.reports = await api("/api/reports");
      const [want, wantView] = location.hash.slice(1).split("/");
      const date = state.reports.find((x) => x.date === want) ? want : state.reports[0]?.date, view = VIEWS.includes(wantView) ? wantView : "overview";
      if (["7d", "30d", "all"].includes(want)) { state.mode = want; render(await api(`/api/range?mode=${want}`), view); }
      else if (date) render(await api(`/api/reports/${date}`), view); else $("#empty").hidden = false;
      renderDates();
    } catch (e) { $("#empty").hidden = false; $("#empty p").textContent = "无法连接本地服务，请先运行：python3 run.py serve"; }
    setTimeout(loader.hide, Math.max(0, 1500 - (performance.now() - t0)));
  })();
})();
