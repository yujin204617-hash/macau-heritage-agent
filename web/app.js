/* 澳遗智游 · 前端逻辑
   无框架、无构建步骤：原生 JS 直接跑，方便课堂现场改、现场讲。 */

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => Array.from(el.querySelectorAll(sel));
const API = "";

const state = {
  view: "chat",
  sites: [],
  food: [],
  ich: [],
  issues: [],
  stats: [],
  filter: "全部",
  busy: false,
  settings: { key: "", base: "", model: "", mode: "auto", lang: "zh", mapProvider: "amap-sat" },
  route: { theme: "世遗精华", days: 1, pace: "标准" },
  quiz: { list: [], answered: 0, correct: 0 },
  mapState: null,
  routeLayer: null,
  mapFilter: "all",
};

/* ───────────────────────── 工具 ───────────────────────── */
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function inline(text, sources) {
  let out = escapeHtml(text);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/\[(\d{1,2})\]/g, (m, n) => {
    const i = parseInt(n, 10);
    if (!sources || i > sources.length) return m;
    return `<span class="cite" data-i="${i}">${i}</span>`;
  });
  return out;
}

/* 极简 Markdown：标题 / 列表 / 粗体 / 引用 / 行内代码 / 引用角标 */
function renderMarkdown(text, sources) {
  const lines = String(text || "").split("\n");
  let html = "";
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    if (/^###\s+/.test(line)) { html += `<h3>${inline(line.replace(/^###\s+/, ""), sources)}</h3>`; i++; continue; }
    if (/^####\s+/.test(line)) { html += `<h4>${inline(line.replace(/^####\s+/, ""), sources)}</h4>`; i++; continue; }
    if (/^>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) { buf.push(lines[i].replace(/^>\s?/, "")); i++; }
      html += `<blockquote>${inline(buf.join(" "), sources)}</blockquote>`;
      continue;
    }
    if (/^[-•]\s+/.test(line)) {
      const buf = [];
      while (i < lines.length && /^[-•]\s+/.test(lines[i])) { buf.push(`<li>${inline(lines[i].replace(/^[-•]\s+/, ""), sources)}</li>`); i++; }
      html += `<ul>${buf.join("")}</ul>`;
      continue;
    }
    const buf = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !/^(###|####|>|[-•])\s/.test(lines[i])) { buf.push(lines[i]); i++; }
    html += `<p>${inline(buf.join(" "), sources)}</p>`;
  }
  return html;
}

/* ───────────────────────── 视图切换 ───────────────────────── */
const UI_TEXT = {
  zh: {
    nav_chat: "对话", nav_explore: "遗产图谱", nav_map: "地图", nav_route: "路线规划",
    nav_issues: "保护议题", nav_quiz: "课堂小测", nav_about: "关于本项目",
    new_chat: "新对话", settings: "模型设置", foot: "本地运行 · 数据不出本机",
    sources: "来源", mapbtn: "在地图上查看路线", engine_offline: "离线模式",
    engine_llm: "检索 + 大模型",
    em_sites: "38 处", em_map: "定位", em_route: "半日–两日", em_issues: "争议", em_quiz: "6 题", em_about: "答辩",
  },
  en: {
    nav_chat: "Chat", nav_explore: "Heritage map", nav_map: "Map", nav_route: "Routes",
    nav_issues: "Issues", nav_quiz: "Quiz", nav_about: "About",
    new_chat: "New chat", settings: "Model settings", foot: "Runs locally · data stays here",
    sources: "Sources", mapbtn: "View route on map", engine_offline: "Local knowledge base · offline",
    engine_llm: "Retrieval + LLM",
    em_sites: "38 sites", em_map: "locate", em_route: "half–2 days", em_issues: "debates", em_quiz: "6 Qs", em_about: "defence",
  },
  pt: {
    nav_chat: "Conversa", nav_explore: "Património", nav_map: "Mapa", nav_route: "Roteiros",
    nav_issues: "Temas", nav_quiz: "Questionário", nav_about: "Sobre",
    new_chat: "Nova conversa", settings: "Definições", foot: "Local · dados ficam neste computador",
    sources: "Fontes", mapbtn: "Ver rota no mapa", engine_offline: "Base local · offline",
    engine_llm: "Recuperação + LLM",
    em_sites: "38 locais", em_map: "localizar", em_route: "meio–2 dias", em_issues: "debates", em_quiz: "6 perguntas", em_about: "defesa",
  },
};

function t(key) {
  const lang = state.settings.lang || "zh";
  return (UI_TEXT[lang] && UI_TEXT[lang][key]) || UI_TEXT.zh[key] || key;
}

function applyI18n() {
  $$("[data-i18n]").forEach((el) => {
    const k = el.dataset.i18n;
    const val = t(k);
    if (val) el.textContent = val;
  });
}

function localizeEngine(s) {
  if (!s) return s;
  if ((state.settings.lang || "zh") === "zh") {
    if (s.indexOf("本地知识库") === 0) return "离线";
    if (s.indexOf("检索 +") === 0) return "模型 + 资料";
    if (s.indexOf("DeepSeek") === 0) return "模型 + 工具";
    return s;
  }
  const map = [
    ["本地知识库（离线）", "离线"],
    ["本地知识库", "离线"],
    ["本地策展内容", "Curated local content"],
    ["规则规划器", "Rule-based planner"],
    ["检索 + 大模型", t("engine_llm")],
    ["本地内容 + 葡萄牙语翻译", "Curated content + Portuguese translation"],
    ["本地内容（英文）", "Curated content (English)"],
  ];
  for (const [k, v] of map) if (s.includes(k)) return v;
  return s;
}

const CRUMBS = {
  chat: "对话 · 问小澳",
  explore: "遗产图谱 · 22 处被评定的不动产",
  map: "地图 · 热区与冷区",
  route: "路线规划 · 半日到两日",
  issues: "保护议题 · 事实与争议",
  quiz: "课堂小测 · 6 题",
  about: "关于本项目 · 技术架构",
};

const CRUMBS_EN = {
  chat: "Chat · Xiao Ao", explore: "Heritage map", map: "Map · hot & cool",
  route: "Routes", issues: "Issues", quiz: "Quiz", about: "About",
};
const CRUMBS_PT = {
  chat: "Conversa · Xiao Ao", explore: "Património", map: "Mapa · quente e calmo",
  route: "Roteiros", issues: "Temas", quiz: "Questionário", about: "Sobre",
};

function switchView(name) {
  state.view = name;
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + name));
  const lang = state.settings.lang || "zh";
  const table = lang === "en" ? CRUMBS_EN : lang === "pt" ? CRUMBS_PT : CRUMBS;
  $("#crumb").textContent = table[name] || name;
  $("#sidebar").classList.remove("show");

  if (name === "explore" && !state.sites.length) loadSites();
  if (name === "issues" && !state.issues.length) loadIssues();
  if (name === "quiz" && !state.quiz.list.length) loadQuiz();
  if (name === "map") initMap();
}

/* ───────────────────────── 初始化 ───────────────────────── */
async function init() {
  loadSettings();
  bindEvents();
  const langSel = $("#langSel");
  if (langSel) langSel.value = state.settings.lang || "zh";
  applyLangHint();
  try {
    const h = await fetch(API + "/api/health").then((r) => r.json());
    const kb = h.kb;
    $("#kbStat").textContent = `知识库 ${kb.passages} 段 · ${kb.sites} 处遗产`;
    updateEnginePill(h.llm);
  } catch (e) {
    $("#kbStat").textContent = "后端未连接";
    $("#kbDot").classList.add("off");
  }
}

function applyLangHint() {
  const lang = state.settings.lang || "zh";
  applyI18n();
  const input = $("#input");
  const hint = $("#engineHint");
  const map = {
    zh: ["问点什么……比如：大三巴为什么刻着汉字？", "回答会标注来源；不确定时会直说。"],
    en: ["Ask anything — e.g. why does St. Paul's façade carry Chinese characters?", "Answers come from the local knowledge base, with sources; if it is not covered, it says so."],
    pt: ["Pergunte algo — por exemplo, porque é que a fachada tem caracteres chineses?", "As respostas vêm da base de conhecimento local, com fontes; se não estiver coberto, diz que não sabe."],
  };
  const [ph, h] = map[lang] || map.zh;
  if (input) input.placeholder = ph;
  if (hint) hint.textContent = h;
}

function updateEnginePill(kind) {  const hasKey = !!state.settings.key;
  const offline = state.settings.mode === "offline" || (!hasKey && kind !== "api");
  const pill = $("#enginePill");
  pill.innerHTML = offline
    ? `<span class="dot"></span> ${t("engine_offline")}`
    : `<span class="dot"></span> ${t("engine_llm")}`;
  $("#engineHint").textContent = offline
    ? "回答会标注来源；不确定时会直说。"
    : "事实来自本地资料，可点开来源核对。";
}

function loadSettings() {
  try {
    const raw = localStorage.getItem("mh_settings");
    if (raw) state.settings = { ...state.settings, ...JSON.parse(raw) };
  } catch (e) {}
}

function saveSettings() {
  localStorage.setItem("mh_settings", JSON.stringify(state.settings));
  updateEnginePill("offline");
}

/* ───────────────────────── 对话 ───────────────────────── */
function hideWelcome() { const w = $("#welcome"); if (w) w.style.display = "none"; }

function addUser(text) {
  hideWelcome();
  const el = document.createElement("div");
  el.className = "msg user";
  el.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
  $("#messages").appendChild(el);
  scrollBottom();
}

function addAssistantShell() {
  const el = document.createElement("div");
  el.className = "msg assistant";
  el.innerHTML = `
    <div class="avatar">澳</div>
    <div class="body">
      <div class="bubble md"><div class="typing"><i></i><i></i><i></i></div></div>
      <div class="msg-meta"></div>
      <div class="followups"></div>
    </div>`;
  $("#messages").appendChild(el);
  scrollBottom();
  return el;
}

function scrollBottom(force = true) {
  const box = $("#chatScroll");
  if (!box) return;
  const near = box.scrollHeight - box.scrollTop - box.clientHeight < 220;
  if (force || near) box.scrollTop = box.scrollHeight;
}

async function send(text) {
  text = (text || "").trim();
  if (!text || state.busy) return;
  $("#input").value = "";
  autoGrow($("#input"));
  state.busy = true;
  $("#send").disabled = true;

  addUser(text);

  // 先取历史再插入「正在输入」占位，避免把空的 assistant 气泡也发给后端
  const history = $$("#messages .msg")
    .map((m) => {
      const isUser = m.classList.contains("user");
      const b = $(".bubble", m);
      return { role: isUser ? "user" : "assistant", content: b ? (b.dataset.raw || b.textContent || "").trim() : "" };
    })
    .filter((m) => m.content);

  const shell = addAssistantShell();
  const bubble = $(".bubble", shell);
  const meta = $(".msg-meta", shell);
  const fus = $(".followups", shell);

  let acc = "";
  let sources = [];
  let engine = "";
  let rendered = false;
  let schedule = null;

  const paint = () => {
    bubble.innerHTML = renderMarkdown(acc, sources);
    if (!rendered) { rendered = true; }
    scrollBottom();
  };

  const onMeta = (d) => {
    sources = d.sources || [];
    engine = d.engine || "";
    const tag = document.createElement("span");
    tag.className = "engine-tag";
    tag.textContent = localizeEngine(engine);
    meta.appendChild(tag);
    if (sources.length) {
      const btn = document.createElement("button");
      btn.className = "src-btn";
      btn.textContent = `${t("sources")} ${sources.length}`;
      btn.onclick = () => openDrawer(sources);
      meta.appendChild(btn);
    }
    if (d.map) {
      state.lastMap = d.map;
      const mb = document.createElement("button");
      mb.className = "src-btn";
      mb.textContent = t("mapbtn");
      mb.onclick = () => showRouteOnMap(d.map);
      meta.appendChild(mb);
    }
    if (d.followups && d.followups.length) {
      d.followups.forEach((q) => {
        const c = document.createElement("button");
        c.className = "chip";
        c.textContent = q;
        c.onclick = () => send(q);
        fus.appendChild(c);
      });
    }
  };

  try {
    const res = await fetch(API + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        messages: history,
        api_key: state.settings.key,
        base_url: state.settings.base,
        model: state.settings.model,
        mode: state.settings.mode,
        lang: state.settings.lang || "zh",
      }),
    });

    if (!res.ok || !res.body) throw new Error("HTTP " + res.status);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const raw = buf.slice(0, idx).trim();
        buf = buf.slice(idx + 2);
        if (!raw) continue;
        const evLine = raw.split("\n").find((l) => l.startsWith("event:"));
        const dataLine = raw.split("\n").find((l) => l.startsWith("data:"));
        if (!evLine || !dataLine) continue;
        const type = evLine.slice(6).trim();
        let data = {};
        try { data = JSON.parse(dataLine.slice(5).trim()); } catch (e) { continue; }

        if (type === "meta") onMeta(data);
        else if (type === "delta") {
          acc += data.text || "";
          if (!schedule) {
            schedule = requestAnimationFrame(() => {
              schedule = null;
              paint();
            });
          }
        } else if (type === "status") {
          bubble.innerHTML = `<div class="agent-status"><span></span>${escapeHtml(data.text || "正在思考…")}</div>`;
        } else if (type === "replace") {
          acc = data.text || acc;
          bubble.innerHTML = renderMarkdown(acc, sources);
        } else if (type === "notice") {
          const n = document.createElement("div");
          n.className = "notice";
          n.textContent = data.message;
          $(".body", shell).insertBefore(n, meta);
        }
      }
    }
  } catch (e) {
    acc += "\n\n> 连接后端失败。请确认 `python run.py` 仍在运行，然后刷新页面。";
  }

  if (schedule) cancelAnimationFrame(schedule);
  bubble.innerHTML = renderMarkdown(acc || "（没有收到回答）", sources);
  bubble.dataset.raw = acc;
  state.busy = false;
  $("#send").disabled = false;
  scrollBottom();
}

/* ───────────────────────── 来源抽屉 ───────────────────────── */
function openDrawer(sources) {
  const lang = state.settings.lang || "zh";
  const head = $(".drawer-head h3");
  if (head) head.textContent = lang === "en" ? "Knowledge base sources" : lang === "pt" ? "Fontes" : "知识库来源";
  const body = $("#drawerBody");
  body.innerHTML = sources
    .map(
      (s, i) => `
      <div class="src-item">
        <div class="h"><strong>${escapeHtml(s.title || "")}</strong><span class="sec">${escapeHtml(s.section || "")}</span></div>
        ${s.snippet ? `<p>${escapeHtml(s.snippet)}${s.snippet.length >= 110 ? "…" : ""}</p>` : ""}
        ${s.url ? `<a href="${escapeHtml(s.url)}" target="_blank" rel="noopener">打开原始来源 ↗</a>` : "<p class='muted'>本地知识卡，未附外部链接</p>"}
        <div class="muted" style="font-size:10.5px;margin-top:6px">引用编号 [${i + 1}]</div>
      </div>`
    )
    .join("");
  $("#drawer").classList.add("show");
  $("#drawerMask").classList.add("show");
}

function closeDrawer() {
  $("#drawer").classList.remove("show");
  $("#drawerMask").classList.remove("show");
}

/* ───────────────────────── 遗产图谱 ───────────────────────── */
async function loadSites() {
  state.sites = await fetch(API + "/api/sites").then((r) => r.json());
  const cats = ["全部", ...new Set(state.sites.map((s) => s.category))];
  $("#siteFilters").innerHTML = cats
    .map((c) => `<button class="${c === state.filter ? "on" : ""}" data-c="${escapeHtml(c)}">${escapeHtml(c)}</button>`)
    .join("");
  $$("#siteFilters button").forEach((b) => (b.onclick = () => { state.filter = b.dataset.c; loadSites(); }));
  renderSiteCards();
}

function renderSiteCards() {
  const list = state.filter === "全部" ? state.sites : state.sites.filter((s) => s.category === state.filter);
  $("#siteGrid").innerHTML = list
    .map(
      (s) => `
      <button class="site-card" data-id="${escapeHtml(s.id)}">
        <div class="cat">${escapeHtml(s.category)}</div>
        <h3>${escapeHtml(s.name)}</h3>
        <div class="era">${escapeHtml(s.era || "")}</div>
        <p>${escapeHtml(s.summary || "")}</p>
        <span class="badge">${escapeHtml(s.tourism && s.tourism.crowd ? "人流 " + s.tourism.crowd : "世遗")}</span>
      </button>`
    )
    .join("");
  $$("#siteGrid .site-card").forEach((c) => (c.onclick = () => openSite(c.dataset.id)));
}

function openSite(id) {
  const s = state.sites.find((x) => x.id === id);
  if (!s) return;
  const p = s.protection || {};
  const t = s.tourism || {};
  $("#siteDetail").innerHTML = `
    <div class="sd-head">
      <div class="cat">${escapeHtml(s.category)} · ${escapeHtml(s.region || "")}</div>
      <h2>${escapeHtml(s.name)}</h2>
      <div class="era">${escapeHtml(s.era || "")}</div>
    </div>
    <p style="font-size:13.5px;color:var(--ink-soft);margin:0 0 14px">${escapeHtml(s.summary || "")}</p>
    <div class="sd-grid">
      <div class="sd-box full"><h4>为什么是遗产</h4><p>${escapeHtml(s.heritage_value || "")}</p></div>
      <div class="sd-box"><h4>看点</h4><ul>${(s.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("")}</ul></div>
      <div class="sd-box"><h4>参观信息</h4>
        <p>${escapeHtml(t.hours || "")}</p>
        <p style="margin-top:6px">建议停留 ${escapeHtml(t.duration || "")}｜人流 ${escapeHtml(t.crowd || "")}</p>
        <p style="margin-top:6px">${escapeHtml(t.note || "")}</p>
      </div>
      <div class="sd-box"><h4>保护现状</h4><p>${escapeHtml(p.status || "")}</p></div>
      <div class="sd-box risk"><h4>风险与压力</h4><ul>${(p.risks || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul></div>
      <div class="sd-box full"><h4>你能做的</h4><p>${escapeHtml(p.tip || "")}</p></div>
    </div>
    <div class="sd-actions">
      ${s.source ? `<a class="btn-ghost" href="${escapeHtml(s.source)}" target="_blank" rel="noopener" style="text-decoration:none;margin-right:10px">官方资料 ↗</a>` : ""}
      <button class="btn-ghost" id="askSite" style="margin-right:10px">快速了解</button>
      <button class="btn-primary" id="deepSite">读深度档案</button>
    </div>`;
  $("#siteMask").classList.add("show");
  $("#askSite").onclick = () => {
    closeSite();
    switchView("chat");
    send(`讲讲${s.name}：看点、它为什么是遗产、现在面临什么保护问题？`);
  };
  $("#deepSite").onclick = () => {
    closeSite();
    switchView("chat");
    send(`详细讲讲${s.name}`);
  };
}

function closeSite() { $("#siteMask").classList.remove("show"); }

/* ───────────────────────── 地图 ───────────────────────── */
const CROWD_COLOR = { "极高": "#b4552d", "高": "#c2673c", "中高": "#c9a227", "中": "#c9a227", "低": "#4a9d6a" };

const MAP_PROVIDERS = {
  "amap-sat": {
    url: "https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
    labelUrl: "https://webst0{s}.is.autonavi.com/appmaptile?style=8&x={x}&y={y}&z={z}",
    subdomains: "1234", maxZoom: 18, attr: "© 高德地图", gcj: true,
  },
  "amap-street": {
    url: "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
    subdomains: "1234", maxZoom: 18, attr: "© 高德地图", gcj: true,
  },
  "esri": {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    labelUrl: "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
    maxZoom: 18, attr: "Esri, Maxar, Earthstar Geographics", gcj: false,
  },
  "schematic": { maxZoom: 19, attr: "示意底图", gcj: false },
};

// WGS84 → GCJ-02：高德瓦片用火星坐标，标记与路线要跟着偏
const PI = Math.PI, GCJ_A = 6378245.0, GCJ_EE = 0.00669342162296594323;

function _outOfChina(lat, lng) {
  return lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271;
}
function _tLat(x, y) {
  let r = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * Math.sqrt(Math.abs(x));
  r += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3;
  r += (20 * Math.sin(y * PI) + 40 * Math.sin(y / 3 * PI)) * 2 / 3;
  r += (160 * Math.sin(y / 12 * PI) + 320 * Math.sin(y * PI / 30)) * 2 / 3;
  return r;
}
function _tLng(x, y) {
  let r = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * Math.sqrt(Math.abs(x));
  r += (20 * Math.sin(6 * x * PI) + 20 * Math.sin(2 * x * PI)) * 2 / 3;
  r += (20 * Math.sin(x * PI) + 40 * Math.sin(x / 3 * PI)) * 2 / 3;
  r += (150 * Math.sin(x / 12 * PI) + 300 * Math.sin(x / 30 * PI)) * 2 / 3;
  return r;
}
function wgs84ToGcj02(lat, lng) {
  if (_outOfChina(lat, lng)) return [lat, lng];
  let dLat = _tLat(lng - 105, lat - 35);
  let dLng = _tLng(lng - 105, lat - 35);
  const rad = lat / 180 * PI;
  let magic = Math.sin(rad);
  magic = 1 - GCJ_EE * magic * magic;
  const sqrtMagic = Math.sqrt(magic);
  dLat = (dLat * 180) / ((GCJ_A * (1 - GCJ_EE)) / (magic * sqrtMagic) * PI);
  dLng = (dLng * 180) / (GCJ_A / sqrtMagic * Math.cos(rad) * PI);
  return [lat + dLat, lng + dLng];
}
function toDisplay(coord) {
  const p = MAP_PROVIDERS[state.settings.mapProvider || "amap-sat"];
  return p && p.gcj ? wgs84ToGcj02(coord[0], coord[1]) : coord;
}

function initMap() {
  if (!state.mapInit) state.mapInit = buildMap();
  return state.mapInit.then(() => {
    if (state.mapState) state.mapState.invalidateSize();
  });
}

async function buildMap() {
  if (!state.sites.length) await loadSites();
  const el = $("#map");
  if (!el || typeof L === "undefined") {
    if (el) el.innerHTML = '<div class="map-fallback">地图组件未加载。请刷新页面，或检查 /static/vendor/leaflet.js。</div>';
    return;
  }
  if (state.mapState) return;

  const map = L.map(el, { zoomControl: true, attributionControl: false }).setView([22.1935, 113.5405], 14);
  state.mapState = map;
  window.__map = map;
  window.__toDisplay = toDisplay;
  state.markerLayer = L.layerGroup().addTo(map);
  state.areaLayer = L.layerGroup().addTo(map);
  state.busLayer = L.layerGroup().addTo(map);
  state.ichLayer = L.layerGroup();
  addAreaLabels();
  addBusStops();

  // 离线示意底图：不依赖任何瓦片服务
  const PaperGrid = L.GridLayer.extend({
    createTile(coords) {
      const tile = document.createElement("canvas");
      const size = this.getTileSize();
      tile.width = size.x;
      tile.height = size.y;
      const ctx = tile.getContext("2d");
      ctx.fillStyle = "#f0e9da";
      ctx.fillRect(0, 0, size.x, size.y);
      ctx.strokeStyle = "rgba(31,78,121,0.07)";
      ctx.lineWidth = 1;
      for (let i = 0; i <= size.x; i += 64) {
        ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, size.y); ctx.stroke();
      }
      for (let j = 0; j <= size.y; j += 64) {
        ctx.beginPath(); ctx.moveTo(0, j); ctx.lineTo(size.x, j); ctx.stroke();
      }
      return tile;
    },
  });
  state.gridLayer = new PaperGrid({ maxZoom: 19 });
  state.districtLayer = L.layerGroup();
  state.baseLayer = null;
  state.labelLayer = null;
  state.tileErrors = 0;

  const credit = document.createElement("div");
  credit.className = "map-credit";
  credit.id = "mapCredit";
  el.appendChild(credit);

  applyMapProvider();
  map.on("zoomend", () => {
    if (state.settings.mapProvider === "schematic") drawMarkers();
  });

  const ichBtn = $("#ichToggle");
  if (ichBtn) {
    ichBtn.onclick = () => {
      const on = !map.hasLayer(state.ichLayer);
      if (on) {
        state.ichLayer.clearLayers();
        ICH_PLACES.forEach(([label, siteName]) => {
          const site = state.sites.find((s) => s.name === siteName);
          if (!site) return;
          L.marker(toDisplay(site.coord), {
            icon: L.divIcon({ className: "ich-stop", html: "非", iconSize: [18, 18], iconAnchor: [9, 9] }),
          }).addTo(state.ichLayer).bindTooltip(`非遗实践点 · ${label}`, { direction: "top", offset: [0, -8] });
        });
        state.ichLayer.addTo(map);
        ichBtn.classList.add("on");
      } else {
        map.removeLayer(state.ichLayer);
        ichBtn.classList.remove("on");
      }
    };
  }

  window.__askSite = (id) => {
    const s = state.sites.find((x) => x.id === id);
    switchView("chat");
    send(`详细讲讲${s ? s.name : "这里"}`);
  };
  window.__routeTo = (id) => {
    const s = state.sites.find((x) => x.id === id);
    switchView("chat");
    send(`怎么去${s ? s.name : "这里"}`);
  };

  drawMarkers();
  renderRouteLayer();
}

function applyMapProvider() {
  const map = state.mapState;
  if (!map) return;
  state.tileErrors = 0;
  const name = state.settings.mapProvider || "amap-sat";
  const cfg = MAP_PROVIDERS[name] || MAP_PROVIDERS["amap-sat"];

  if (state.baseLayer) { map.removeLayer(state.baseLayer); state.baseLayer = null; }
  if (state.labelLayer) { map.removeLayer(state.labelLayer); state.labelLayer = null; }
  if (map.hasLayer(state.gridLayer)) map.removeLayer(state.gridLayer);
  if (map.hasLayer(state.districtLayer)) map.removeLayer(state.districtLayer);

  const credit = $("#mapCredit");
  if (name === "schematic") {
    state.gridLayer.addTo(map);
    const districts = [
      ["妈阁 · 内港", 22.1875, 113.5305],
      ["议事亭 · 板樟堂", 22.1936, 113.5395],
      ["大三巴 · 大炮台", 22.1982, 113.5412],
      ["东望洋", 22.1993, 113.5493],
      ["白鸽巢", 22.1966, 113.5344],
    ];
    state.districtLayer.clearLayers();
    districts.forEach(([label, lat, lng]) => {
      L.marker([lat, lng], {
        interactive: false,
        icon: L.divIcon({ className: "district-label", html: label, iconSize: [120, 20], iconAnchor: [60, 10] }),
      }).addTo(state.districtLayer);
    });
    state.districtLayer.addTo(map);
    if (credit) credit.textContent = "离线示意底图 · 点位来自知识卡坐标";
    $("#mapNote").textContent = "离线示意底图：断网也能用，但没有街道与建筑";
    return;
  }

  state.baseLayer = L.tileLayer(cfg.url, {
    subdomains: cfg.subdomains || "abc",
    maxZoom: cfg.maxZoom || 18,
    attribution: cfg.attr,
    detectRetina: true,
  });
  state.baseLayer.on("tileerror", () => {
    state.tileErrors = (state.tileErrors || 0) + 1;
    if (state.tileErrors === 20) {
      $("#mapNote").textContent = "实景底图加载失败，已自动切回离线示意底图";
      state.settings.mapProvider = "schematic";
      applyMapProvider();
      drawMarkers();
      renderRouteLayer();
    }
  });
  state.baseLayer.addTo(map);

  if (cfg.labelUrl) {
    state.labelLayer = L.tileLayer(cfg.labelUrl, {
      subdomains: cfg.subdomains || "abc",
      maxZoom: cfg.maxZoom || 18,
      pane: "shadowPane",
      opacity: 0.95,
    }).addTo(map);
  }

  if (credit) credit.textContent = cfg.attr;
  $("#mapNote").textContent = name === "amap-sat" ? "高德实景卫星 · 缩放可看建筑细节"
    : name === "amap-street" ? "高德街道图 · 中文路名"
    : "Esri 卫星影像 · 全球覆盖";
}




function drawMarkers() {
  if (!state.mapState || !state.markerLayer) return;
  state.markerLayer.clearLayers();
  const list = state.sites.filter((s) => {
    const lvl = (s.tourism || {}).crowd || "中";
    if (state.mapFilter === "hot") return ["极高", "高", "中高"].includes(lvl);
    if (state.mapFilter === "cold") return ["中", "低"].includes(lvl);
    return true;
  });
  list.forEach((s) => {
    const lvl = (s.tourism || {}).crowd || "中";
    const color = CROWD_COLOR[lvl] || "#c9a227";
    const icon = L.divIcon({
      className: "",
      html: `<span class="dot-icon" style="background:${color}"></span>`,
      iconSize: [16, 16],
      iconAnchor: [8, 8],
    });
    const marker = L.marker(toDisplay(s.coord), { icon }).addTo(state.markerLayer);
    marker.bindPopup(
      `<b>${escapeHtml(s.name)}</b><span class="popup-crowd">人流 ${escapeHtml(lvl)}</span><br>` +
        `<span style="color:#756c5b">${escapeHtml(s.era || "")}</span>` +
        `<div class="popup-actions">` +
        `<button onclick="window.__askSite('${s.id}')">讲讲这里</button>` +
        `<button onclick="window.__routeTo('${s.id}')">怎么去</button>` +
        `</div>`,
      { maxWidth: 240 }
    );
  });
}

const AREA_LABELS = [
  ["澳门半岛", 22.2050, 113.5515],
  ["氹仔", 22.1630, 113.5685],
  ["路环", 22.1120, 113.5640],
];

const ICH_PLACES = [
  ["妈阁庙", "妈阁庙"], ["大三巴哪吒庙", "哪吒庙"],
  ["圣奥斯定堂", "圣奥斯定堂"], ["主教座堂", "主教座堂（大堂）"],
  ["玫瑰圣母堂", "玫瑰堂"], ["西望洋圣堂", "主教山小堂（西望洋圣堂）"],
  ["圣安多尼堂", "圣安多尼堂"], ["圣老楞佐堂", "圣老楞佐堂"],
  ["普济禅院", "普济禅院（观音堂）"],
];

const BUS_STOPS = [
  ["关闸广场", 22.2129, 113.5460], ["妈阁庙", 22.1863, 113.5315],
  ["新马路 / 议事亭", 22.1932, 113.5392], ["大三巴", 22.1972, 113.5404],
  ["东望洋斜巷", 22.1990, 113.5488], ["外港码头", 22.1960, 113.5555],
  ["氹仔中葡小学", 22.1575, 113.5595], ["官也街", 22.1537, 113.5590],
  ["路环市区", 22.1178, 113.5578], ["黑沙海滩", 22.1185, 113.5720],
  ["澳门机场", 22.1595, 113.5745], ["关闸总站", 22.2138, 113.5465],
];

function addAreaLabels() {
  AREA_LABELS.forEach(([name, lat, lng]) => {
    L.marker([lat, lng], {
      interactive: false,
      icon: L.divIcon({ className: "area-label", html: name, iconSize: [110, 20], iconAnchor: [55, 10] }), zIndexOffset: 1200,
    }).addTo(state.areaLayer);
  });
}

function addBusStops() {
  BUS_STOPS.forEach(([name, lat, lng]) => {
    L.marker([lat, lng], {
      icon: L.divIcon({ className: "bus-stop", html: "巴", iconSize: [18, 18], iconAnchor: [9, 9] }),
    }).addTo(state.busLayer).bindTooltip(`巴士站 · ${name}`, { direction: "top", offset: [0, -8] });
  });
}

async function fetchPrecisePath(m) {
  try {
    const r = await fetch("/api/path", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        origin: [m.origin.coord[0], m.origin.coord[1]],
        dest: [m.dest.coord[0], m.dest.coord[1]],
      }),
    });
    const j = await r.json();
    if (j.ok && j.coords && j.coords.length > 1 && state.routeLine) {
      state.routeLine.setLatLngs(j.coords.map(([lon, lat]) => toDisplay([lat, lon])));
      state.mapState.fitBounds(state.routeLine.getBounds().pad(0.2));
    }
  } catch (e) { /* 保留直线，不打断演示 */ }
}

function renderRouteLayer() {
  if (!state.mapState || !state.lastMap) return;
  if (state.routeLayer) state.mapState.removeLayer(state.routeLayer);
  const m = state.lastMap;
  const pts = [m.origin.coord, ...(m.via || []).map((v) => v.coord), m.dest.coord].map(toDisplay);
  state.routeLayer = L.layerGroup().addTo(state.mapState);
  state.routeLine = L.polyline(pts, { color: "#b4552d", weight: 5, opacity: 0.85, lineJoin: "round" }).addTo(state.routeLayer);
  fetchPrecisePath(m);
  const pin = (coord, label, color) =>
    L.circleMarker(coord, { radius: 9, color: "#fff", weight: 2, fillColor: color, fillOpacity: 1 })
      .addTo(state.routeLayer)
      .bindTooltip(label, { permanent: true, direction: "top", offset: [0, -8] });
  pin(toDisplay(m.origin.coord), `出发 · ${m.origin.name}`, "#1f4e79");
  pin(toDisplay(m.dest.coord), `到达 · ${m.dest.name}`, "#b4552d");
  (m.via || []).forEach((v) => {
    L.circleMarker(toDisplay(v.coord), { radius: 5, color: "#fff", weight: 1.5, fillColor: "#c9a227", fillOpacity: 1 })
      .addTo(state.routeLayer)
      .bindTooltip(v.name, { direction: "right", offset: [6, 0] });
  });
  state.mapState.fitBounds(L.latLngBounds(pts).pad(0.25));
  $("#mapNote").textContent = `${m.origin.name} → ${m.dest.name}｜${fmtDist(m.distance_m)}｜步行约 ${m.walk_min} 分钟`;
}

function fmtDist(m) {
  return m >= 1000 ? (m / 1000).toFixed(1) + " 公里" : Math.round(m / 10) * 10 + " 米";
}

async function showRouteOnMap(data) {
  state.lastMap = data;
  switchView("map");
  await initMap();
  renderRouteLayer();
}

/* ───────────────────────── 路线 ───────────────────────── */
function bindSeg(id, key) {
  $$(`#${id} button`).forEach((b) => {
    b.onclick = () => {
      $$(`#${id} button`).forEach((x) => x.classList.remove("on"));
      b.classList.add("on");
      state.route[key] = key === "days" ? parseFloat(b.dataset.v) : b.dataset.v;
    };
  });
}

async function genRoute() {
  $("#routeResult").innerHTML = `<div class="muted" style="padding:20px 0">正在计算步行距离与时间轴…</div>`;
  const plan = await fetch(API + "/api/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(state.route),
  }).then((r) => r.json());
  renderRoute(plan);
}

function renderRoute(plan) {
  const days = plan.days
    .map(
      (d) => `
      <div class="day-block">
        <div class="day-title"><b>${escapeHtml(d.label)}</b><span>${d.blocks[0].time}–${d.end_time} · 步行约 ${d.walk_minutes} 分钟</span></div>
        <ul class="tl">
          ${d.blocks
            .map(
              (b) => `
            <li class="${b.type === "walk" ? "walk" : b.type === "meal" ? "meal" : ""}">
              <span class="t">${escapeHtml(b.time)}</span>
              <span class="k"></span>
              <span class="c">
                <strong>${b.type === "walk" ? "🚶 " : b.type === "meal" ? "🍜 " : b.type === "evening" ? "🌙 " : ""}${escapeHtml(b.title)}</strong>
                ${b.subtitle ? `<small>${escapeHtml(b.subtitle)}${b.duration ? " · " + b.duration + " 分钟" : ""}</small>` : ""}
                ${b.note ? `<small>${escapeHtml(b.note)}</small>` : ""}
                ${b.protection ? `<small style="color:var(--terra)">保护提示：${escapeHtml(b.protection)}</small>` : ""}
              </span>
            </li>`
            )
            .join("")}
        </ul>
      </div>`
    )
    .join("");

  $("#routeResult").innerHTML = `
    <div class="route-head">
      <div>
        <h3>${escapeHtml(plan.title)}</h3>
        <p>${escapeHtml(plan.desc)}　·　节奏：${escapeHtml(plan.pace)}（${escapeHtml(plan.pace_note)}）</p>
      </div>
      <button class="print" onclick="window.print()">打印行程</button>
    </div>
    ${days}
    <div class="route-tips">
      <h4>出发前请记住</h4>
      <ul>${plan.tips.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul>
    </div>`;
}

/* ───────────────────────── 议题 ───────────────────────── */
async function loadIssues() {
  state.issues = await fetch(API + "/api/issues").then((r) => r.json());
  $("#issueList").innerHTML = state.issues
    .map(
      (it, i) => `
      <details class="issue" ${i === 0 ? "open" : ""}>
        <summary>
          <span class="no">${String(i + 1).padStart(2, "0")}</span>
          <h3>${escapeHtml(it.title)}</h3>
          <span class="tag">${escapeHtml(it.type || "议题")}</span>
        </summary>
        <div class="inner">
          <div><h4>事实</h4><p>${escapeHtml(it.summary)}</p></div>
          <div><h4>争议</h4><p>${escapeHtml(it.debate)}</p></div>
          <div><h4>可以怎么做</h4><ul>${(it.suggestions || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul></div>
          ${it.source ? `<div><a href="${escapeHtml(it.source)}" target="_blank" rel="noopener" style="font-size:12px">政策/资料来源 ↗</a></div>` : ""}
        </div>
      </details>`
    )
    .join("");
}

/* ───────────────────────── 小测 ───────────────────────── */
async function loadQuiz() {
  state.quiz = { list: await fetch(API + "/api/quiz").then((r) => r.json()), answered: 0, correct: 0 };
  $("#quizList").innerHTML = state.quiz.list
    .map(
      (q, qi) => `
      <div class="q-card" data-q="${qi}">
        <h3><span>Q${qi + 1}</span>${escapeHtml(q.q)}</h3>
        <div class="q-opts">
          ${q.options.map((o, oi) => `<button class="q-opt" data-o="${oi}">${escapeHtml(o)}</button>`).join("")}
        </div>
        <div class="q-explain">${escapeHtml(q.explain)}</div>
      </div>`
    )
    .join("");
  $$("#quizList .q-card").forEach((card) => {
    const qi = parseInt(card.dataset.q, 10);
    $$(".q-opt", card).forEach((btn) => {
      btn.onclick = () => answerQuiz(card, qi, parseInt(btn.dataset.o, 10));
    });
  });
  $("#quizFoot").textContent = "";
}

function answerQuiz(card, qi, oi) {
  if (card.dataset.done) return;
  card.dataset.done = "1";
  const q = state.quiz.list[qi];
  $$(".q-opt", card).forEach((b, i) => {
    b.classList.add("done");
    if (i === q.answer) b.classList.add("right");
    if (i === oi && oi !== q.answer) b.classList.add("wrong");
  });
  $(".q-explain", card).classList.add("show");
  state.quiz.answered++;
  if (oi === q.answer) state.quiz.correct++;
  if (state.quiz.answered === state.quiz.list.length) {
    $("#quizFoot").innerHTML = `全部完成：答对 <b>${state.quiz.correct} / ${state.quiz.list.length}</b> 题。${state.quiz.correct >= 5 ? "可以上台讲了。" : "建议回到「遗产图谱」再看一遍卡片。"}`;
  } else {
    $("#quizFoot").textContent = `已答 ${state.quiz.answered} / ${state.quiz.list.length} 题`;
  }
}

/* ───────────────────────── 设置 ───────────────────────── */
function openSettings() {
  $("#cfgKey").value = state.settings.key || "";
  $("#cfgBase").value = state.settings.base || "";
  $("#cfgModel").value = state.settings.model || "";
  $("#cfgMode").value = state.settings.mode || "auto";
  $("#cfgMap").value = state.settings.mapProvider || "amap-sat";
  $("#settingsMask").classList.add("show");
}

function closeSettings() { $("#settingsMask").classList.remove("show"); }

/* ───────────────────────── 事件绑定 ───────────────────────── */
function autoGrow(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 150) + "px";
}

function bindEvents() {
  $$(".nav-item").forEach((b) => (b.onclick = () => switchView(b.dataset.view)));
  $("#toggleSide").onclick = () => $("#sidebar").classList.toggle("show");
  $("#newChat").onclick = () => {
    $("#messages").innerHTML = "";
    const w = $("#welcome");
    if (w) w.style.display = "";
    switchView("chat");
    $("#input").focus();
  };

  $("#composer").onsubmit = (e) => { e.preventDefault(); send($("#input").value); };
  $("#input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("#input").value); }
  });
  $("#input").addEventListener("input", () => autoGrow($("#input")));

  $$("[data-prompt]").forEach((b) => (b.onclick = () => send(b.dataset.prompt)));

  $("#drawerMask").onclick = closeDrawer;
  $("#closeDrawer").onclick = closeDrawer;
  $("#siteMask").onclick = (e) => { if (e.target.id === "siteMask") closeSite(); };
  $("#closeSite").onclick = closeSite;
  $("#settingsMask").onclick = (e) => { if (e.target.id === "settingsMask") closeSettings(); };
  $("#closeSettings").onclick = closeSettings;
  $("#openSettings").onclick = openSettings;
  $("#openSettings2").onclick = openSettings;
  const langSel = $("#langSel");
  if (langSel) {
    langSel.onchange = () => {
      state.settings.lang = langSel.value;
      saveSettings();
      applyLangHint();
      switchView(state.view);
      updateEnginePill("offline");
    };
  }
  $("#saveSettings").onclick = () => {
    state.settings = {
      ...state.settings,
      key: $("#cfgKey").value.trim(),
      base: $("#cfgBase").value.trim(),
      model: $("#cfgModel").value.trim(),
      mode: $("#cfgMode").value,
      mapProvider: $("#cfgMap").value,
    };
    saveSettings();
    closeSettings();
    updateEnginePill("offline");
    if (state.mapState) {
      applyMapProvider();
      drawMarkers();
      renderRouteLayer();
    }
  };
  $("#clearKey").onclick = () => {
    state.settings.key = "";
    $("#cfgKey").value = "";
    saveSettings();
  };
  $("#testKey").onclick = async () => {
    const el = $("#testResult");
    el.textContent = "正在连接…";
    el.className = "test-result";
    try {
      const r = await fetch("/api/testkey", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_key: $("#cfgKey").value.trim(),
          base_url: $("#cfgBase").value.trim(),
          model: $("#cfgModel").value.trim(),
        }),
      });
      const j = await r.json();
      if (j.ok) {
        el.textContent = `连接成功：${j.model}。保存后即可用模型回答。`;
        el.className = "test-result ok";
      } else {
        el.textContent = `连接失败：${j.error}`;
        el.className = "test-result bad";
      }
    } catch (e) {
      el.textContent = "请求失败：" + e.message;
      el.className = "test-result bad";
    }
  };

  bindSeg("themeSeg", "theme");
  bindSeg("daysSeg", "days");
  bindSeg("paceSeg", "pace");
  $("#genRoute").onclick = genRoute;

  $$("#mapFilter button").forEach((b) => {
    b.onclick = () => {
      $$("#mapFilter button").forEach((x) => x.classList.remove("on"));
      b.classList.add("on");
      state.mapFilter = b.dataset.v;
      drawMarkers();
    };
  });
  $("#fitMap").onclick = () => {
    if (state.mapState) state.mapState.setView([22.1935, 113.5405], 14);
  };

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeDrawer(); closeSite(); closeSettings(); }
  });

  // 引用角标点击 → 打开来源
  document.addEventListener("click", (e) => {
    const chip = e.target.closest(".cite");
    if (!chip) return;
    const msg = chip.closest(".msg");
    const btn = msg && $(".src-btn", msg);
    if (btn) btn.click();
  });
}

init();
