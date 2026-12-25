"""Static, self-contained dashboard template (no external assets or CDNs)."""

INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Internship Agent — your verified matches</title>
<style>
  :root {
    --bg:#f5f4ef; --surface:#ffffff; --surface2:#faf9f5; --ink:#16181b; --muted:#5f646b;
    --line:#e4e1d8; --chip:#eeebe2; --accent:#0e6f5c; --accent-2:#0a5446; --accent-ink:#ffffff;
    --high:#0e6f5c; --mid:#8a6a1c; --danger:#a13b2a; --warn-bg:#fbf3df;
    --shadow: 0 1px 2px rgba(20,20,20,.05), 0 10px 30px rgba(20,20,20,.05);
    --radius:14px; --r-ctl:8px; --r-chip:6px;
    --t: 150ms ease;
  }
  [data-theme="dark"] {
    --bg:#101214; --surface:#181b1e; --surface2:#1d2125; --ink:#eef0f2; --muted:#9aa1a9;
    --line:#2a2f34; --chip:#23282d; --accent:#5ad2b4; --accent-2:#8ae6cf; --accent-ink:#06221b;
    --high:#5ad2b4; --mid:#e3bd63; --danger:#f08b76; --warn-bg:#2a2417;
    --shadow: none;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg:#101214; --surface:#181b1e; --surface2:#1d2125; --ink:#eef0f2; --muted:#9aa1a9;
      --line:#2a2f34; --chip:#23282d; --accent:#5ad2b4; --accent-2:#8ae6cf; --accent-ink:#06221b;
      --high:#5ad2b4; --mid:#e3bd63; --danger:#f08b76; --warn-bg:#2a2417;
      --shadow: none;
    }
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin:0; background:var(--bg); color:var(--ink);
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 15px; line-height: 1.55; -webkit-font-smoothing: antialiased;
  }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .wrap { max-width: 1160px; margin: 0 auto; padding: 0 24px; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
  .ico { width:16px; height:16px; flex:none; stroke-width:1.5; }
  .num, .n, .fig, .cnt, .val { font-variant-numeric: tabular-nums; }

  header.top { border-bottom: 1px solid var(--line); background: var(--surface); }
  .top-inner { display:flex; align-items:center; justify-content:space-between; gap:16px; padding: 16px 0; flex-wrap: wrap; }
  .brand { display:flex; align-items:baseline; gap:12px; flex-wrap: wrap; }
  .brand h1 { margin:0; font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: 21px; }
  .brand span { color: var(--muted); font-size: 13px; }
  .top-actions { display:flex; align-items:center; gap:8px; }
  .pill { display:inline-flex; align-items:center; padding: 4px 12px; border-radius: var(--r-chip); background: var(--chip); color: var(--muted); font-size: 12px; white-space: nowrap; }
  button, select, input { font: inherit; color: inherit; }
  button.btn {
    border:1px solid var(--line); background: var(--surface); border-radius: var(--r-ctl); padding: 7px 12px; cursor:pointer;
    transition: border-color var(--t), background-color var(--t), color var(--t);
  }
  button.btn:hover { border-color: var(--accent); }

  .hero { padding: 32px 0 0; }
  .hero h2 { margin:0; font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: clamp(24px, 4vw, 28px); line-height: 1.2; }
  .hero p.sub { margin:8px 0 0; color: var(--muted); max-width: 760px; }
  .stats { display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 24px 0 0; }
  .stat { background: var(--surface); border:1px solid var(--line); border-radius: var(--radius); padding: 16px; box-shadow: var(--shadow); }
  .stat .n { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 28px; font-weight: 600; line-height: 1.1; }
  .stat .lbl { color: var(--muted); font-size: 12px; margin-top: 4px; }
  .legend { margin:12px 0 0; font-size: 13px; color: var(--muted); }
  .legend strong { color: var(--ink); font-weight: 600; }
  .toc { display:flex; flex-wrap:wrap; gap:16px; margin:16px 0 0; font-size: 13px; }
  .toc a { color: var(--muted); padding-bottom: 4px; border-bottom: 2px solid transparent; }
  .toc a:hover { color: var(--ink); text-decoration: none; }
  .toc a.current { color: var(--ink); border-bottom-color: var(--accent); }

  .panel { background: var(--surface); border:1px solid var(--line); border-radius: 16px; padding: 20px; box-shadow: var(--shadow); }
  .profile { margin: 24px 0 0; display:grid; grid-template-columns: 1.4fr 1fr; gap: 20px; }
  @media (max-width: 860px) { .profile { grid-template-columns: 1fr; } }
  .profile h3 { margin:0 0 4px; font-size: 21px; font-weight: 600; line-height: 1.25; }
  .profile .headline { color: var(--muted); margin-bottom: 12px; font-size: 13px; }
  .chips { display:flex; flex-wrap:wrap; gap: 6px; }
  .chip { display:inline-flex; align-items:center; gap:4px; padding: 4px 8px; border-radius: var(--r-chip); background: var(--chip); font-size: 12px; white-space: nowrap; }
  .chip.skill { background: transparent; border: 1px solid var(--line); }
  .chip.link a { color: inherit; }
  .kv { display:grid; grid-template-columns: 120px 1fr; gap: 8px 12px; font-size: 13px; margin: 0; }
  .kv dt { color: var(--muted); margin:0; }
  .kv dd { margin:0; overflow-wrap:anywhere; }
  .profile .section-label { font-size: 12px; color: var(--muted); margin: 16px 0 8px; }

  .toolbar { position: sticky; top: 0; z-index: 5; margin: 24px 0 16px; padding: 12px 0; background: color-mix(in srgb, var(--bg) 88%, transparent); backdrop-filter: blur(8px); border-bottom: 1px solid var(--line); }
  .toolbar-inner { display:flex; gap: 8px; align-items:center; flex-wrap: wrap; }
  .search { flex: 1 1 240px; min-width: 200px; position: relative; }
  .search input { width: 100%; padding: 8px 36px 8px 34px; border-radius: var(--r-ctl); border: 1px solid var(--line); background: var(--surface); outline: none; transition: border-color var(--t); }
  .search input:focus { border-color: var(--accent); }
  .search .s-ico { position:absolute; left:10px; top:50%; transform:translateY(-50%); color: var(--muted); pointer-events:none; }
  .search .clear { position:absolute; right:4px; top:50%; transform:translateY(-50%); width:28px; height:28px; display:flex; align-items:center; justify-content:center; border:none; background:transparent; border-radius: var(--r-chip); color: var(--muted); cursor:pointer; }
  .search .clear:hover { background: var(--chip); color: var(--ink); }
  .filters { display:flex; gap: 8px; flex-wrap: wrap; }
  .filters button { border:1px solid var(--line); background:var(--surface); padding: 7px 12px; border-radius: var(--r-ctl); cursor:pointer; font-size: 13px; transition: border-color var(--t), background-color var(--t), color var(--t); }
  .filters button:hover { border-color: color-mix(in srgb, var(--accent) 45%, var(--line)); }
  .filters button.active { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
  .filters button.active .cnt { color: inherit; opacity: .8; }
  .filters .cnt { color: var(--muted); font-size: 12px; }
  .sort { display:flex; align-items:center; gap: 8px; color: var(--muted); font-size: 13px; }
  .sort select { border:1px solid var(--line); background:var(--surface); border-radius: var(--r-ctl); padding: 7px 8px; }
  .count { color: var(--muted); font-size: 13px; margin-left: auto; }

  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 16px; align-items: start; scroll-margin-top: 72px; }
  @media (max-width: 560px) { .grid { grid-template-columns: 1fr; } }
  .card { background: var(--surface); border:1px solid var(--line); border-radius: var(--radius); padding: 20px; box-shadow: var(--shadow); display:flex; flex-direction:column; gap: 12px; transition: border-color var(--t); }
  .card:hover { border-color: color-mix(in srgb, var(--accent) 45%, var(--line)); }
  .card-top { display:flex; gap: 12px; align-items:flex-start; flex-wrap: wrap; }
  .card-head { flex: 1 1 180px; min-width: 0; }
  .score { flex: 0 0 56px; width: 56px; height: 56px; border-radius: var(--r-ctl); display:flex; flex-direction:column; align-items:center; justify-content:center; border: 1px solid var(--line); background: var(--surface2); font: inherit; cursor: pointer; transition: border-color var(--t), background-color var(--t), color var(--t); }
  .score:hover { border-color: var(--accent); }
  .score .n { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 600; font-size: 21px; line-height: 1; }
  .score .l { font-size: 11px; color: var(--muted); margin-top: 4px; }
  .score.high { border-color: var(--high); color: var(--high); }
  .score.mid { border-color: var(--mid); color: var(--mid); }
  .payfig { margin-left: auto; text-align: right; }
  .payfig .fig { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 600; font-size: 21px; line-height: 1.1; display:block; }
  .payfig .figlbl { font-size: 11px; color: var(--muted); display:block; margin-top: 4px; }
  .card-title { margin: 0; font-size: 17px; line-height: 1.35; font-weight: 600; }
  .card-title a { color: var(--ink); }
  .card-title a:hover { color: var(--accent); text-decoration: none; }
  .company { color: var(--muted); font-size: 13px; margin-top: 2px; }
  .meta { display:flex; flex-wrap:wrap; gap: 6px; }
  .payline { margin:0; font-size: 13px; color: var(--muted); }
  .reasons { margin: 0; padding: 0; list-style: none; display:flex; flex-direction:column; gap: 6px; font-size: 13px; color: var(--ink); }
  .reasons li { position: relative; padding-left: 16px; }
  .reasons li::before { content: ""; position: absolute; left: 2px; top: 8px; width: 5px; height: 5px; border-radius: 50%; background: var(--muted); opacity: .6; }
  .reasons li.flag::before { background: var(--mid); opacity: 1; }
  .note { margin: 0; padding: 8px 12px; border: 1px solid var(--line); background: var(--surface2); border-radius: var(--r-ctl); font-size: 13px; color: var(--muted); }
  details.more { font-size: 13px; color: var(--muted); }
  details.more summary { cursor: pointer; user-select: none; color: var(--muted); list-style: none; }
  details.more summary::-webkit-details-marker { display: none; }
  details.more summary::after { content: "›"; display:inline-block; margin-left: 6px; transition: transform var(--t); }
  details.more[open] summary::after { transform: rotate(90deg); }
  details.more summary:hover { color: var(--ink); }
  .bars { display:grid; gap: 8px; margin: 12px 0 4px; }
  .bar-row { display:grid; grid-template-columns: 96px 1fr 40px; gap: 8px; align-items:center; font-size: 12px; }
  .bar-row .track { height: 6px; border-radius: 999px; background: var(--chip); overflow:hidden; }
  .bar-row .fill { height: 100%; border-radius: 999px; background: var(--accent); opacity: .75; }
  .bar-row .val { text-align:right; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; color: var(--muted); }
  .detail-note { margin: 8px 0 0; font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
  .gaps { margin-top: 4px; }
  .gaps .lbl { font-size: 12px; color: var(--muted); margin-bottom: 8px; }
  .card-foot { display:flex; align-items:center; justify-content:space-between; gap: 8px; margin-top: auto; padding-top: 4px; flex-wrap: wrap; }
  .foot-left { display:flex; align-items:center; gap: 8px; min-width: 0; }
  .card-foot .src { color: var(--muted); font-size: 11px; overflow-wrap: anywhere; }
  .save { display:inline-flex; align-items:center; gap: 6px; border:1px solid var(--line); background: var(--surface); border-radius: var(--r-ctl); padding: 5px 10px; font-size: 12px; color: var(--muted); cursor: pointer; transition: border-color var(--t), background-color var(--t), color var(--t); }
  .save:hover { border-color: var(--accent); color: var(--ink); }
  .save.on { background: var(--chip); border-color: var(--accent); color: var(--accent); }
  .apply { display:inline-flex; align-items:center; gap: 6px; font-weight: 600; font-size: 13px; padding: 7px 12px; border-radius: var(--r-ctl); background: var(--accent); color: var(--accent-ink); transition: background-color var(--t); }
  .apply:hover { background: var(--accent-2); text-decoration: none; }

  .section { margin: 40px 0 8px; scroll-margin-top: 72px; }
  .section h3 { margin: 0 0 4px; font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: 21px; }
  .section p.sub { margin: 0 0 16px; color: var(--muted); font-size: 13px; max-width: 820px; }
  .oss-bar { display:flex; gap: 8px; align-items:center; flex-wrap: wrap; margin: 0 0 16px; }
  .career-links { display:flex; flex-wrap:wrap; gap: 8px; }
  .career-links a { border:1px solid var(--line); background:var(--surface); padding: 7px 12px; border-radius: var(--r-ctl); font-size: 13px; color: var(--ink); transition: border-color var(--t), color var(--t); }
  .career-links a:hover { border-color: var(--accent); color: var(--accent); text-decoration: none; }
  .how { display:grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }
  .how-panel h4 { margin: 0 0 8px; font-size: 15px; font-weight: 600; }
  .how-list { margin: 0; padding-left: 18px; font-size: 13px; color: var(--muted); display:grid; gap: 6px; }
  .how-list strong { color: var(--ink); font-weight: 600; }
  .how-note { margin: 12px 0 0; font-size: 12px; color: var(--muted); }
  .how .chips { margin-top: 12px; }
  .empty { padding: 32px; text-align:center; color: var(--muted); border: 1px dashed var(--line); border-radius: var(--radius); font-size: 14px; }
  footer { margin: 40px 0 32px; color: var(--muted); font-size: 12px; border-top: 1px solid var(--line); padding-top: 16px; }
  footer p { margin: 0 0 8px; }
  .hidden { display: none !important; }
  .notice { background: var(--warn-bg); border:1px solid color-mix(in srgb, var(--mid) 30%, var(--line)); border-radius: var(--r-ctl); padding: 8px 12px; font-size: 13px; margin: 12px 0 0; }
  @media (prefers-reduced-motion: reduce) {
    html { scroll-behavior: auto; }
    * { transition: none !important; }
  }
</style>
</head>
<body>
<header class="top">
  <div class="wrap top-inner">
    <div class="brand">
      <h1>Internship Agent</h1>
      <span>Verified, ranked, and explained — built from your GitHub + LinkedIn profile</span>
    </div>
    <div class="top-actions">
      <span class="pill" id="updated-pill">Updated —</span>
      <button class="btn" id="theme-btn" type="button" title="Toggle light / dark">Theme</button>
    </div>
  </div>
</header>

<main class="wrap">
  <section class="hero">
    <h2 id="hero-title">Your next internship, already filtered.</h2>
    <p class="sub" id="hero-sub">Loading matches…</p>
    <div class="stats" id="stats"></div>
    <p class="legend"><strong>How to read scores:</strong> 70+ strong fit · 55–69 worth a look · under 55 stretch — select any score to open its breakdown</p>
    <nav class="toc" aria-label="Sections">
      <a href="#matches">Internship matches</a>
      <a href="#paid-oss-section">Paid open-source</a>
      <a href="#careers-section">Career pages</a>
      <a href="#how-section">How it works</a>
    </nav>
  </section>

  <section class="profile panel" id="profile-panel"></section>

  <div class="matches-scope">
  <div class="toolbar">
    <div class="toolbar-inner">
      <div class="search">
        <svg class="ico s-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.3-4.3"/></svg>
        <input id="search" type="search" placeholder="Search" autocomplete="off" aria-label="Search matches and opportunities">
        <button type="button" class="clear hidden" id="search-clear" aria-label="Clear search" title="Clear search">
          <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"/></svg>
        </button>
      </div>
      <div class="filters" id="filters"></div>
      <label class="sort">Sort
        <select id="sort" aria-label="Sort matches">
          <option value="score">Best match</option>
          <option value="newest">Newest first</option>
          <option value="company">Company A–Z</option>
        </select>
      </label>
      <span class="count" id="count"></span>
    </div>
  </div>

  <section id="matches" class="grid" aria-live="polite"></section>
  <div id="empty" class="empty hidden"></div>
  </div>

  <section class="section" id="paid-oss-section">
    <h3>Paid open-source opportunities</h3>
    <p class="sub" id="oss-sub">Bounties, mentorships, fellowships, sponsored project grants and prize hackathons — ranked by your skills, learning goals and realistic pay.</p>
    <div class="oss-bar">
      <div class="filters" id="oss-filters"></div>
      <label class="sort">Sort
        <select id="oss-sort" aria-label="Sort paid open-source opportunities">
          <option value="score">Best fit</option>
          <option value="deadline">Closing soonest</option>
          <option value="pay">Highest pay</option>
        </select>
      </label>
      <span class="count" id="oss-count"></span>
    </div>
    <div id="oss-matches" class="grid" aria-live="polite"></div>
    <div id="oss-empty" class="empty hidden"></div>
  </section>

  <section class="section" id="careers-section">
    <h3>Official career pages worth checking directly</h3>
    <p class="sub">Big-tech internships often open on their own portals before any free API sees them. These links are official search pages.</p>
    <div class="career-links" id="career-links"></div>
  </section>

  <section class="section" id="how-section">
    <h3>How the ranking works</h3>
    <p class="sub">Every number here is explainable — open any score tile or breakdown to see the parts.</p>
    <div class="how">
      <div class="panel how-panel">
        <h4>Internship match score (0–100)</h4>
        <ul class="how-list">
          <li><strong>Skill overlap</strong> — your profile skills found in the posting</li>
          <li><strong>Semantic fit</strong> — TF-IDF similarity between the role and your profile</li>
          <li><strong>Role match</strong> — internship and level signals in the title</li>
          <li><strong>Source trust</strong> — official board vs curated vs aggregator</li>
          <li><strong>Reputation</strong> — whether the company is on the known-good list</li>
          <li><strong>Freshness</strong> — newer postings rank higher</li>
        </ul>
        <p class="how-note">Only eligible roles above the notify threshold are listed, deduplicated by company + title — that is why the count is small on purpose.</p>
      </div>
      <div class="panel how-panel">
        <h4>Paid OSS fit score (0–100)</h4>
        <div id="oss-weights"></div>
        <ul class="how-list">
          <li><strong>Money</strong> — pay certainty × amount; bounties discounted by how many solvers compete</li>
          <li><strong>Speed and access</strong> — pace, weekly hours, remote and India eligibility</li>
          <li><strong>Gates</strong> — lower the score when hours exceed your limit, eligibility is conditional, or a grant expects prior experience</li>
        </ul>
        <p class="how-note" id="pay-legend"></p>
        <p class="how-note" id="oss-verified"></p>
      </div>
    </div>
  </section>

  <footer id="footer"></footer>
</main>

<script src="matches.js"></script>
<script>
(function () {
  "use strict";
  var DATA = window.AGENT_DATA || {};
  var state = { q: "", filter: "all", sort: "score" };
  var ossState = { filter: "all", sort: "score" };
  var SAVED_KEY = "ia-saved";
  var saved = new Set();

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function escapeAttr(s) { return esc(s).replace(/\n/g, " "); }
  function fmtDate(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso).slice(0, 10);
    return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  }
  function pct(v) { return Math.max(0, Math.min(100, Math.round((Number(v) || 0) * 100))); }
  function money(v) {
    var n = Number(v);
    if (!isFinite(n) || n <= 0) return "";
    var r = Math.round(n * 100) / 100;
    return "$" + r.toLocaleString(undefined, { minimumFractionDigits: r % 1 ? 2 : 0, maximumFractionDigits: 2 });
  }
  function each(list, fn) { Array.prototype.forEach.call(list, fn); }

  // ---------------- theme toggle ----------------
  var themeBtn = document.getElementById("theme-btn");
  try {
    var savedTheme = localStorage.getItem("ia-theme");
    if (savedTheme === "light" || savedTheme === "dark") document.documentElement.dataset.theme = savedTheme;
  } catch (e) {}
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var root = document.documentElement;
      var isDark = root.dataset.theme === "dark" ||
        (!root.dataset.theme && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
      var next = isDark ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem("ia-theme", next); } catch (e) {}
    });
  }

  // ---------------- shortlist (localStorage) ----------------
  try {
    var rawSaved = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]");
    if (Array.isArray(rawSaved)) rawSaved.forEach(function (id) { if (id) saved.add(String(id)); });
  } catch (e) {}
  function persistSaved() {
    try { localStorage.setItem(SAVED_KEY, JSON.stringify(Array.from(saved))); } catch (e) {}
  }

  // ---------------- data ----------------
  var profile = DATA.profile || {};
  var stats = DATA.stats || {};
  var matches = Array.isArray(DATA.matches) ? DATA.matches : [];
  var ossData = DATA.paid_oss || {};
  var ossItems = Array.isArray(ossData.items) ? ossData.items : [];
  var PAY_LABELS = {
    guaranteed: "Guaranteed stipend",
    bounty: "Cash bounty",
    varies: "Pay varies — verify",
    select: "Stipend may be selective",
    prize: "Prize, not guaranteed"
  };
  var PAY_HELP = {
    guaranteed: "paid by the program if you are accepted",
    bounty: "paid when a maintainer accepts your solution",
    varies: "amount depends on the project — check the page",
    select: "not everyone accepted receives it",
    prize: "only winners are paid"
  };

  var updatedEl = document.getElementById("updated-pill");
  if (updatedEl) updatedEl.textContent = "Updated " + (DATA.generated_at ? fmtDate(DATA.generated_at) : "—");

  var heroTitle = document.getElementById("hero-title");
  if (heroTitle) heroTitle.textContent = profile.name ? "Internship and paid-OSS matches for " + profile.name : "Your best-fit matches";
  var heroSub = document.getElementById("hero-sub");
  if (heroSub) {
    var bits = [];
    if (profile.headline) bits.push(profile.headline);
    bits.push("Ranked by skill overlap, semantic similarity, source trust and company reputation.");
    heroSub.textContent = bits.join(" · ");
  }

  function renderStats() {
    var el = document.getElementById("stats");
    if (!el) return;
    var items = [
      { n: stats.jobs_tracked != null ? stats.jobs_tracked : "—", l: "Jobs tracked" },
      { n: matches.length, l: "Eligible matches shown" },
      { n: stats.paid_oss_shown != null ? stats.paid_oss_shown : ossItems.length, l: "Paid OSS opportunities" },
      { n: stats.remote_matches != null ? stats.remote_matches : "—", l: "Remote matches" },
      { n: stats.official_matches != null ? stats.official_matches : "—", l: "From official boards" },
      { n: (stats.sources_ok != null && stats.sources_total) ? (stats.sources_ok + "/" + stats.sources_total) : "—", l: "Sources reachable" }
    ];
    el.innerHTML = items.map(function (it) {
      return '<div class="stat"><div class="n">' + esc(it.n) + '</div><div class="lbl">' + esc(it.l) + "</div></div>";
    }).join("");
  }

  function renderProfile() {
    var el = document.getElementById("profile-panel");
    if (!el) return;
    var skills = Array.isArray(profile.skills) ? profile.skills : [];
    var shown = skills.slice(0, 22);
    var extra = skills.length - shown.length;
    var links = profile.links || {};
    var linkChips = [];
    if (links.github) linkChips.push('<span class="chip link"><a href="' + escapeAttr(links.github) + '" target="_blank" rel="noopener noreferrer">GitHub ↗</a></span>');
    if (links.linkedin) linkChips.push('<span class="chip link"><a href="' + escapeAttr(links.linkedin) + '" target="_blank" rel="noopener noreferrer">LinkedIn ↗</a></span>');
    if (links.website) linkChips.push('<span class="chip link"><a href="' + escapeAttr(links.website) + '" target="_blank" rel="noopener noreferrer">Website ↗</a></span>');
    var li = profile.linkedin || {};
    el.innerHTML =
      '<div>' +
        '<h3>' + esc(profile.name || "Your profile") + '</h3>' +
        '<div class="headline">' + esc(profile.headline || "") + (profile.location ? " · " + esc(profile.location) : "") + '</div>' +
        '<div class="section-label">Skills detected</div>' +
        '<div class="chips">' +
          (shown.length ? shown.map(function (s) { return '<span class="chip skill">' + esc(s) + '</span>'; }).join("") : '<span class="chip">No skills detected yet</span>') +
          (extra > 0 ? '<span class="chip">+' + extra + ' more</span>' : "") +
        '</div>' +
        (linkChips.length ? '<div class="section-label">Links</div><div class="chips">' + linkChips.join("") + '</div>' : "") +
      '</div>' +
      '<div>' +
        '<dl class="kv">' +
          '<dt>Projects</dt><dd>' + esc(profile.projects_count != null ? profile.projects_count : (Array.isArray(profile.projects) ? profile.projects.length : 0)) + '</dd>' +
          '<dt>Top languages</dt><dd>' + esc((profile.top_languages || []).join(", ") || "—") + '</dd>' +
          '<dt>GitHub</dt><dd>' + esc(profile.github_status || "—") + '</dd>' +
          '<dt>LinkedIn</dt><dd>' + esc(li.note || li.status || "—") + '</dd>' +
          '<dt>Profile updated</dt><dd>' + esc(DATA.generated_at ? fmtDate(profile.updated_at || DATA.generated_at) : "—") + '</dd>' +
        '</dl>' +
        (stats.new_this_run ? '<div class="notice">' + esc(stats.new_this_run) + ' new job(s) discovered in the latest run.</div>' : "") +
      '</div>';
  }

  // ---------------- how it works ----------------
  function renderHow() {
    var wEl = document.getElementById("oss-weights");
    if (wEl) {
      var w = (ossData.settings || {}).weights || {};
      var names = { skill: "skills", learning: "learning", money: "money", speed: "speed", access: "access" };
      var parts = Object.keys(names).filter(function (k) { return w[k] != null; }).map(function (k) {
        return '<span class="chip mono">' + names[k] + " " + Number(w[k]).toFixed(2) + "</span>";
      });
      wEl.innerHTML = parts.length
        ? '<div class="chips">' + parts.join("") + "</div>"
        : "";
    }
    var pEl = document.getElementById("pay-legend");
    if (pEl) {
      pEl.innerHTML = "Pay labels: " + Object.keys(PAY_LABELS).map(function (k) {
        return "<strong>" + esc(PAY_LABELS[k]) + "</strong> (" + esc(PAY_HELP[k]) + ")";
      }).join(" · ");
    }
    var vEl = document.getElementById("oss-verified");
    if (vEl) {
      var vBits = [];
      if (ossData.catalog_verified_on) vBits.push("Curated facts verified " + ossData.catalog_verified_on);
      var live = (ossData.live_feeds || {}).opire || {};
      if (live.status === "ok") vBits.push("live Opire board: " + (live.count || 0) + " open bounties");
      else if (live.status === "cached") vBits.push("live bounties from cache");
      if (vBits.length) vEl.textContent = vBits.join(" · ") + ". Re-check official pages before applying";
    }
  }

  // ---------------- matches ----------------
  function searchOk(m) {
    var q = state.q.trim().toLowerCase();
    if (!q) return true;
    var b = m.breakdown || {};
    var hay = [m.title, m.company, m.companyRaw, m.location, m.source, (m.reasons || []).join(" "), (b.matched_skills || []).join(" "), (m.gaps || []).join(" ")].join(" ").toLowerCase();
    return q.split(/\s+/).every(function (t) { return hay.indexOf(t) !== -1; });
  }
  function filterOk(m, f) {
    switch (f || state.filter) {
      case "remote": return !!m.remote;
      case "official": return m.tier === "official";
      case "reputed": return !!m.reputable;
      case "paid": return m.pay === "paid";
      case "saved": return saved.has(String(m.uid));
      default: return true;
    }
  }
  function renderFilters() {
    var el = document.getElementById("filters");
    if (!el) return;
    var base = matches.filter(searchOk);
    var defs = [
      { k: "all", label: "All" },
      { k: "remote", label: "Remote" },
      { k: "official", label: "Official boards" },
      { k: "reputed", label: "Reputed" },
      { k: "paid", label: "Paid stated" },
      { k: "saved", label: "Saved" }
    ];
    el.innerHTML = defs.map(function (d) {
      var n = d.k === "all" ? base.length : base.filter(function (m) { return filterOk(m, d.k); }).length;
      var active = state.filter === d.k;
      return '<button type="button" data-filter="' + d.k + '" class="' + (active ? "active" : "") + '" aria-pressed="' + active + '">' +
        esc(d.label) + ' <span class="cnt">' + n + "</span></button>";
    }).join("");
  }
  function sortedMatches() {
    var list = matches.filter(function (m) { return filterOk(m) && searchOk(m); });
    if (state.sort === "newest") {
      list.sort(function (a, b) {
        return String(b.firstSeen || b.posted || "").localeCompare(String(a.firstSeen || a.posted || ""));
      });
    } else if (state.sort === "company") {
      list.sort(function (a, b) { return String(a.company || "").localeCompare(String(b.company || "")); });
    } else {
      list.sort(function (a, b) { return (b.score || 0) - (a.score || 0); });
    }
    return list;
  }

  function bar(label, value) {
    var p = pct(value);
    return '<div class="bar-row"><span>' + esc(label) + '</span><span class="track"><span class="fill" style="width:' + p + '%"></span></span><span class="val">' + p + '</span></div>';
  }

  var SAVE_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>';
  var OUT_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M7 7h10v10"/></svg>';

  function saveBtn(id) {
    var on = saved.has(String(id));
    return '<button type="button" class="save' + (on ? " on" : "") + '" data-save="' + escapeAttr(id) + '" aria-pressed="' + on + '">' +
      SAVE_SVG + (on ? "Saved" : "Save") + "</button>";
  }

  function renderCard(m) {
    var b = m.breakdown || {};
    var score = Math.round(Number(m.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var tierLabel = m.tier === "official" ? "Official board" : (m.tier === "curated" ? "Curated board" : "Aggregator");
    var chips = [];
    chips.push('<span class="chip">' + (m.remote ? "Remote" : "On-site / hybrid") + '</span>');
    chips.push('<span class="chip">' + esc(tierLabel) + '</span>');
    if (m.pay === "paid") chips.push('<span class="chip">Paid signal</span>');
    else if (m.pay === "unpaid") chips.push('<span class="chip">Unpaid</span>');
    else chips.push('<span class="chip">Pay not stated</span>');
    if (m.location) chips.push('<span class="chip">' + esc(m.location) + '</span>');
    if (m.posted) chips.push('<span class="chip">Posted ' + esc(fmtDate(m.posted)) + '</span>');

    var reasons = (m.reasons || []).map(function (r) {
      var flag = String(r).charAt(0) === "⚠";
      return '<li class="' + (flag ? "flag" : "") + '">' + esc(r) + '</li>';
    }).join("");

    var gaps = (m.gaps || []);
    var gapHtml = gaps.length
      ? '<div class="gaps"><div class="gaps lbl">Also asks for (your gaps)</div><div class="chips">' + gaps.map(function (g) { return '<span class="chip">' + esc(g) + '</span>'; }).join("") + '</div></div>'
      : "";

    var matched = (b.matched_skills || []);
    var details =
      '<details class="more"><summary>How this score was computed</summary>' +
        '<div class="bars">' +
          bar("Skill overlap", b.skill) +
          bar("Semantic fit", b.semantic) +
          bar("Role match", b.role) +
          bar("Source trust", b.trust) +
          bar("Reputation", b.reputation) +
          bar("Freshness", b.freshness) +
        '</div>' +
        '<div>Semantic engine: <span class="mono">' + esc(b.semantic_backend || "tfidf") + '</span>' +
          (b.canonical_company ? ' · Reputation: ' + esc(b.reputation_label || "") : "") + '</div>' +
        (matched.length ? '<div class="detail-note">Your skills found in this posting: ' + esc(matched.join(", ")) + '</div>' : "") +
        ((b.soft_flags || []).length ? '<div class="detail-note">Soft flags: ' + esc((b.soft_flags || []).join("; ")) + '</div>' : "") +
        '<div class="detail-note">Source: <span class="mono">' + esc(m.source || "") + '</span></div>' +
      '</details>';

    var note = b.llm_note ? '<p class="note">' + esc(b.llm_note) + '</p>' : "";
    var salary = (m.salary && /\d/.test(String(m.salary))) ? '<p class="payline">Pay: ' + esc(m.salary) + '</p>' : "";
    var applyUrl = m.url || "";
    var applyHtml = applyUrl
      ? '<a class="apply" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">View &amp; apply ' + OUT_SVG + '</a>'
      : "";

    return '<article class="card">' +
      '<div class="card-top">' +
        '<button type="button" class="score ' + scoreCls + '" data-why title="See how this score was calculated"><span class="n">' + score + '</span><span class="l">match</span></button>' +
        '<div class="card-head">' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(m.title || "Untitled role") + '</a></h3>' +
          '<div class="company">' + esc(m.company || "") + '</div>' +
        '</div>' +
      '</div>' +
      '<div class="meta">' + chips.join("") + '</div>' +
      salary +
      '<ul class="reasons">' + reasons + '</ul>' +
      note +
      details + gapHtml +
      '<div class="card-foot"><div class="foot-left"><span class="src">' + esc(m.source || "") + '</span>' + saveBtn(m.uid) + '</div>' + applyHtml + '</div>' +
    '</article>';
  }

  function emptyMessage(hasQuery) {
    if (state.filter === "saved") return "Nothing saved yet — select Save on a card to keep it here";
    if (hasQuery) return 'No matches for “' + esc(state.q.trim()) + '” — clear the search or switch filters';
    return 'No matches yet. Run <span class="mono">python -X utf8 -m internship_agent run</span> to fetch and score internships';
  }

  function render() {
    var list = sortedMatches();
    var box = document.getElementById("matches");
    var empty = document.getElementById("empty");
    var count = document.getElementById("count");
    if (count) {
      count.textContent = "Showing " + list.length + " of " + matches.length + " eligible" +
        (stats.jobs_tracked ? " · " + stats.jobs_tracked + " jobs tracked" : "");
    }
    if (empty) {
      empty.innerHTML = emptyMessage(!!state.q.trim());
      empty.classList.toggle("hidden", list.length !== 0);
    }
    if (box) box.innerHTML = list.map(renderCard).join("");
    renderFilters();
  }

  // ---------------- paid open-source opportunities ----------------
  function ossKindLabel(it) {
    return it.kind_label || it.kind || "Opportunity";
  }

  function ossSearchOk(it) {
    var q = state.q.trim().toLowerCase();
    if (!q) return true;
    var b = it.breakdown || {};
    var hay = [it.title, it.org, ossKindLabel(it), it.pay_text, (it.skills || []).join(" "),
      (it.reasons || []).join(" "), (b.matched_skills || []).join(" ")].join(" ").toLowerCase();
    return q.split(/\s+/).every(function (t) { return hay.indexOf(t) !== -1; });
  }
  function ossFilterOk(it, f) {
    f = f || ossState.filter;
    if (f === "saved") return saved.has(String(it.id));
    return f === "all" || it.kind === f;
  }
  function renderOssFilters() {
    var el = document.getElementById("oss-filters");
    if (!el) return;
    var base = ossItems.filter(ossSearchOk);
    var counts = {};
    base.forEach(function (it) { counts[it.kind] = (counts[it.kind] || 0) + 1; });
    var html = '<button type="button" data-oss-filter="all" class="' + (ossState.filter === "all" ? "active" : "") + '" aria-pressed="' + (ossState.filter === "all") + '">All <span class="cnt">' + base.length + "</span></button>";
    Object.keys(counts).forEach(function (k) {
      var label = ossKindLabel(ossItems.filter(function (it) { return it.kind === k; })[0]);
      var active = ossState.filter === k;
      html += '<button type="button" data-oss-filter="' + esc(k) + '" class="' + (active ? "active" : "") + '" aria-pressed="' + active + '">' +
        esc(label) + ' <span class="cnt">' + counts[k] + "</span></button>";
    });
    var savedN = base.filter(function (it) { return saved.has(String(it.id)); }).length;
    var savedActive = ossState.filter === "saved";
    html += '<button type="button" data-oss-filter="saved" class="' + (savedActive ? "active" : "") + '" aria-pressed="' + savedActive + '">Saved <span class="cnt">' + savedN + "</span></button>";
    el.innerHTML = html;
  }

  function renderOssCard(it) {
    var b = it.breakdown || {};
    var score = Math.round(Number(it.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var payKind = String(it.pay_kind || "varies");
    var chips = [];
    chips.push('<span class="chip">' + esc(ossKindLabel(it)) + '</span>');
    chips.push('<span class="chip">' + esc(PAY_LABELS[payKind] || "Pay varies — verify") + '</span>');
    if (it.live) chips.push('<span class="chip">Live bounty</span>');
    if (it.remote) chips.push('<span class="chip">Remote</span>');
    if (it.india_eligible === "conditional") chips.push('<span class="chip">Eligibility conditional</span>');
    else if (it.india_eligible === "check") chips.push('<span class="chip">Check India/payout eligibility</span>');
    if (it.competition) chips.push('<span class="chip">' + esc(it.competition) + ' solvers competing</span>');
    if (it.status === "closing_soon" && it.days_left != null) chips.push('<span class="chip">Closes in ' + esc(it.days_left) + ' day(s)</span>');
    else if (it.deadline) chips.push('<span class="chip">Due ' + esc(fmtDate(it.deadline)) + '</span>');
    else if (it.status === "rolling" || it.status === "open") chips.push('<span class="chip">Open now</span>');
    else if (it.status === "tba") chips.push('<span class="chip">Dates TBA</span>');

    var figAmt = Number(it.pay_usd_est);
    var fig = figAmt > 0
      ? '<div class="payfig"><span class="fig">' + esc(money(figAmt)) + '</span><span class="figlbl">' + esc(PAY_LABELS[payKind] || "Pay varies") + '</span></div>'
      : "";
    var payLine = (!fig && it.pay_text) ? '<p class="payline">Pay: ' + esc(it.pay_text) + '</p>' : "";

    var reasons = (it.reasons || []).map(function (r) {
      var flag = /^Time gate:|^Eligibility gate:|^Deadline has passed/.test(String(r));
      return '<li class="' + (flag ? "flag" : "") + '">' + esc(r) + '</li>';
    }).join("");

    var when = it.deadline_text || it.timeline || it.weekly_hours || "";
    var whenHtml = when ? '<p class="payline">' + esc(when) + '</p>' : "";

    var requirements = it.requirements || [];
    var caveats = (it.pay_text ? '<p class="detail-note">Pay: ' + esc(it.pay_text) + '</p>' : "") +
      (requirements.length
        ? '<ul class="reasons" style="margin-top:8px;">' + requirements.map(function (r) { return '<li class="flag">' + esc(r) + '</li>'; }).join("") + '</ul>'
        : "");
    var reqHtml = caveats
      ? '<details class="more"><summary>Eligibility, effort and payout caveats</summary>' + caveats + '</details>'
      : "";

    var gaps = (it.gaps || []);
    var gapHtml = gaps.length
      ? '<div class="gaps"><div class="lbl">Also mentions (your gaps)</div><div class="chips">' + gaps.map(function (g) { return '<span class="chip">' + esc(g) + '</span>'; }).join("") + '</div></div>'
      : "";

    var matched = (b.matched_skills || []);
    var matchedLearning = (b.matched_learning || []);
    var details =
      '<details class="more"><summary>How this fit score was computed</summary>' +
        '<div class="bars">' +
          bar("Skill fit", b.skill) +
          bar("Learning fit", b.learning) +
          bar("Money fit", b.money) +
          bar("Speed fit", b.speed) +
          bar("Access fit", b.access) +
        '</div>' +
        (matched.length ? '<div class="detail-note">Your skills found here: ' + esc(matched.join(", ")) + '</div>' : "") +
        (matchedLearning.length ? '<div class="detail-note">Learning goals covered: ' + esc(matchedLearning.join(", ")) + '</div>' : "") +
        (b.multiplier != null && Number(b.multiplier) < 1 ? '<div class="detail-note">Fit adjustment: ×' + esc(b.multiplier) + (b.raw_score != null ? ' (raw ' + esc(b.raw_score) + ')' : '') + '</div>' : "") +
        '<div class="detail-note">Source: <span class="mono">' + esc(it.source || "") + '</span>' + (it.verified_on ? ' · facts verified ' + esc(it.verified_on) : '') + '</div>' +
      '</details>';

    var applyUrl = it.apply_url || it.url || "";
    var applyHtml = applyUrl
      ? '<a class="apply" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">Open / apply ' + OUT_SVG + '</a>'
      : "";

    return '<article class="card">' +
      '<div class="card-top">' +
        '<button type="button" class="score ' + scoreCls + '" data-why title="See how this score was calculated"><span class="n">' + score + '</span><span class="l">fit</span></button>' +
        '<div class="card-head">' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(it.title || "Opportunity") + '</a></h3>' +
          '<div class="company">' + esc(it.org || "") + '</div>' +
        '</div>' +
        fig +
      '</div>' +
      '<div class="meta">' + chips.join("") + '</div>' +
      payLine + whenHtml +
      '<ul class="reasons">' + reasons + '</ul>' +
      details + reqHtml + gapHtml +
      '<div class="card-foot"><div class="foot-left"><span class="src">' + esc(it.source || "") + '</span>' + saveBtn(it.id) + '</div>' + applyHtml + '</div>' +
    '</article>';
  }

  function sortedOss() {
    var list = ossItems.filter(function (it) { return ossFilterOk(it) && ossSearchOk(it); });
    if (ossState.sort === "deadline") {
      list.sort(function (a, b) {
        var da = a.deadline || "9999", db = b.deadline || "9999";
        return da < db ? -1 : da > db ? 1 : (b.score || 0) - (a.score || 0);
      });
    } else if (ossState.sort === "pay") {
      list.sort(function (a, b) { return (Number(b.pay_usd_est) || 0) - (Number(a.pay_usd_est) || 0); });
    } else {
      list.sort(function (a, b) { return (b.score || 0) - (a.score || 0); });
    }
    return list;
  }

  function renderOss() {
    var box = document.getElementById("oss-matches");
    var empty = document.getElementById("oss-empty");
    var sub = document.getElementById("oss-sub");
    var count = document.getElementById("oss-count");
    if (sub) {
      var live = (ossData.live_feeds || {}).opire || {};
      var sBits = ["Ranked by your skills, learning goals and realistic pay — bounties use expected value after competition."];
      if (ossData.catalog_verified_on) sBits.push("Curated facts verified " + ossData.catalog_verified_on + "; always re-check official pages.");
      if (live.status === "ok") sBits.push("Live Opire board connected (" + (live.count || 0) + " open bounties).");
      else if (live.status === "cached") sBits.push("Showing cached live bounties.");
      sub.textContent = sBits.join(" ");
    }
    var list = sortedOss();
    if (count) count.textContent = "Showing " + list.length + " of " + ossItems.length;
    if (empty) {
      if (state.q.trim()) empty.innerHTML = 'No opportunities for “' + esc(state.q.trim()) + '” — clear the search or switch filters';
      else if (ossState.filter === "saved") empty.innerHTML = "Nothing saved yet — select Save on a card to keep it here";
      else empty.innerHTML = 'No paid open-source opportunities yet. Run <span class="mono">python -X utf8 -m internship_agent oss</span> to refresh';
      empty.classList.toggle("hidden", list.length !== 0);
    }
    if (box) box.innerHTML = list.map(renderOssCard).join("");
    renderOssFilters();
  }

  function renderCareer() {
    var el = document.getElementById("career-links");
    if (!el) return;
    var links = Array.isArray(DATA.career_links) ? DATA.career_links : [];
    el.innerHTML = links.map(function (l) {
      return '<a href="' + escapeAttr(l.url) + '" target="_blank" rel="noopener noreferrer">' + esc(l.name) + ' ↗</a>';
    }).join("");
  }

  function renderFooter() {
    var el = document.getElementById("footer");
    if (!el) return;
    var failed = (DATA.sources_failed || []);
    var failedHtml = failed.length
      ? '<p>Unreachable sources this run: ' + esc(failed.slice(0, 12).map(function (f) { return f.source; }).join(", ")) + (failed.length > 12 ? " …" : "") + '</p>'
      : "";
    el.innerHTML =
      "<p><strong>Verify before you apply.</strong> Scores are heuristic rankings, not guarantees. Always open the posting on the company's official careers page. <strong>Never pay any fee</strong> for an internship (registration, training, kit, deposit) and never share Aadhaar/PAN/bank details before a written offer.</p>" +
      '<p>Generated ' + esc(DATA.generated_at || "") + ' · Pipeline: GitHub + LinkedIn profile → official ATS boards and free remote feeds → TF-IDF similarity + scam filtering → static page. No paid services, no external trackers.</p>' +
      failedHtml;
  }

  // ---------------- URL state ----------------
  function readHash() {
    var h = (location.hash || "").replace(/^#/, "");
    if (!h) return;
    h.split("&").forEach(function (pair) {
      var kv = pair.split("=");
      var k = decodeURIComponent(kv[0] || "");
      var v = decodeURIComponent(kv[1] || "");
      if (k === "q") state.q = v;
      else if (k === "f") state.filter = v;
      else if (k === "s") state.sort = v;
      else if (k === "of") ossState.filter = v;
      else if (k === "os") ossState.sort = v;
    });
  }
  function syncHash() {
    var parts = [];
    if (state.q) parts.push("q=" + encodeURIComponent(state.q));
    if (state.filter !== "all") parts.push("f=" + encodeURIComponent(state.filter));
    if (state.sort !== "score") parts.push("s=" + encodeURIComponent(state.sort));
    if (ossState.filter !== "all") parts.push("of=" + encodeURIComponent(ossState.filter));
    if (ossState.sort !== "score") parts.push("os=" + encodeURIComponent(ossState.sort));
    try {
      history.replaceState(null, "", parts.length ? "#" + parts.join("&") : location.pathname + location.search);
    } catch (e) {}
  }

  // ---------------- events ----------------
  var searchEl = document.getElementById("search");
  var clearEl = document.getElementById("search-clear");
  function onSearch(v) {
    state.q = v || "";
    if (clearEl) clearEl.classList.toggle("hidden", !state.q);
    syncHash();
    render();
    renderOss();
  }
  if (searchEl) searchEl.addEventListener("input", function (e) { onSearch(e.target.value); });
  if (clearEl) clearEl.addEventListener("click", function () {
    if (searchEl) { searchEl.value = ""; searchEl.focus(); }
    onSearch("");
  });

  var filtersEl = document.getElementById("filters");
  if (filtersEl) {
    filtersEl.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("button[data-filter]") : null;
      if (!btn) return;
      state.filter = btn.getAttribute("data-filter") || "all";
      syncHash();
      render();
    });
  }
  var sortEl = document.getElementById("sort");
  if (sortEl) {
    sortEl.addEventListener("change", function (e) { state.sort = e.target.value; syncHash(); render(); });
  }
  var ossFiltersEl = document.getElementById("oss-filters");
  if (ossFiltersEl) {
    ossFiltersEl.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("button[data-oss-filter]") : null;
      if (!btn) return;
      ossState.filter = btn.getAttribute("data-oss-filter") || "all";
      syncHash();
      renderOss();
    });
  }
  var ossSortEl = document.getElementById("oss-sort");
  if (ossSortEl) {
    ossSortEl.addEventListener("change", function (e) { ossState.sort = e.target.value; syncHash(); renderOss(); });
  }

  // score tile opens the breakdown; save buttons shortlist
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!t.closest) return;
    var why = t.closest("[data-why]");
    if (why) {
      var card = why.closest("article");
      var det = card && card.querySelector("details.more");
      if (det) {
        det.open = !det.open;
        if (det.open) det.scrollIntoView({ block: "nearest" });
      }
      return;
    }
    var sv = t.closest("[data-save]");
    if (sv) {
      var id = String(sv.getAttribute("data-save") || "");
      if (saved.has(id)) saved.delete(id); else saved.add(id);
      persistSaved();
      render();
      renderOss();
    }
  });

  // "/" focuses search, Esc clears it
  document.addEventListener("keydown", function (e) {
    var t = document.activeElement;
    var tag = t ? t.tagName : "";
    if (e.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
      e.preventDefault();
      if (searchEl) { searchEl.focus(); searchEl.select(); }
    } else if (e.key === "Escape" && t === searchEl && searchEl.value) {
      searchEl.value = "";
      onSearch("");
    }
  });

  // section nav highlight
  function setupToc() {
    var links = document.querySelectorAll(".toc a");
    if (!links.length || !("IntersectionObserver" in window)) return;
    var byId = {};
    each(links, function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        each(links, function (a) { a.classList.remove("current"); });
        var a = byId[en.target.id];
        if (a) a.classList.add("current");
      });
    }, { rootMargin: "-25% 0px -60% 0px" });
    Object.keys(byId).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) obs.observe(el);
    });
  }

  // ---------------- init ----------------
  readHash();
  if (searchEl) searchEl.value = state.q;
  if (clearEl) clearEl.classList.toggle("hidden", !state.q);
  if (sortEl) sortEl.value = state.sort;
  if (ossSortEl) ossSortEl.value = ossState.sort;

  renderStats();
  renderProfile();
  renderHow();
  renderOssFilters();
  renderOss();
  renderCareer();
  renderFooter();
  render();
  setupToc();
})();
</script>
</body>
</html>
"""
