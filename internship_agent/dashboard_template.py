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
    --radius:14px;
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
  .wrap { max-width: 1160px; margin: 0 auto; padding: 0 22px; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }

  header.top { border-bottom: 1px solid var(--line); background: var(--surface); }
  .top-inner { display:flex; align-items:center; justify-content:space-between; gap:16px; padding: 18px 0; flex-wrap: wrap; }
  .brand { display:flex; align-items:baseline; gap:12px; flex-wrap: wrap; }
  .brand h1 { margin:0; font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: 26px; letter-spacing: -.2px; }
  .brand span { color: var(--muted); font-size: 13px; }
  .top-actions { display:flex; align-items:center; gap:10px; flex-wrap: wrap; }
  .pill { display:inline-flex; align-items:center; gap:6px; padding: 5px 11px; border-radius: 999px; background: var(--chip); color: var(--ink); font-size: 12.5px; white-space: nowrap; }
  .pill.good { color: var(--accent); }
  .pill.warn { color: var(--mid); background: var(--warn-bg); }
  .pill.bad { color: var(--danger); }
  button, select, input { font: inherit; color: inherit; }
  button.btn {
    border:1px solid var(--line); background: var(--surface); border-radius: 9px; padding: 7px 12px; cursor:pointer;
  }
  button.btn:hover { border-color: var(--accent); }

  .hero { padding: 28px 0 8px; }
  .hero h2 { margin:0 0 6px; font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: clamp(26px, 4vw, 40px); line-height: 1.15; letter-spacing: -.4px; }
  .hero p { margin:0; color: var(--muted); max-width: 760px; }
  .stats { display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 22px 0 6px; }
  .stat { background: var(--surface); border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); }
  .stat .num { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 26px; font-weight: 600; letter-spacing: -.5px; line-height: 1.1; }
  .stat .lbl { color: var(--muted); font-size: 12.5px; margin-top: 3px; }

  .panel { background: var(--surface); border:1px solid var(--line); border-radius: var(--radius); padding: 18px; box-shadow: var(--shadow); }
  .profile { margin: 18px 0 6px; display:grid; grid-template-columns: 1.4fr 1fr; gap: 18px; }
  @media (max-width: 860px) { .profile { grid-template-columns: 1fr; } }
  .profile h3 { margin:0 0 2px; font-size: 19px; }
  .profile .headline { color: var(--muted); margin-bottom: 10px; }
  .chips { display:flex; flex-wrap:wrap; gap: 6px; }
  .chip { display:inline-flex; align-items:center; gap:4px; padding: 3px 9px; border-radius: 999px; background: var(--chip); font-size: 12px; white-space: nowrap; }
  .chip.skill { background: transparent; border: 1px solid var(--line); }
  .chip.link a { color: inherit; }
  .kv { display:grid; grid-template-columns: 118px 1fr; gap: 6px 10px; font-size: 13px; }
  .kv dt { color: var(--muted); margin:0; }
  .kv dd { margin:0; overflow-wrap:anywhere; }
  .profile .section-label { font-size: 11.5px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); margin: 12px 0 6px; }

  .toolbar { position: sticky; top: 0; z-index: 5; margin: 20px 0 14px; padding: 12px 0; background: color-mix(in srgb, var(--bg) 88%, transparent); backdrop-filter: blur(8px); border-bottom: 1px solid var(--line); }
  .toolbar-inner { display:flex; gap: 10px; align-items:center; flex-wrap: wrap; }
  .search { flex: 1 1 240px; min-width: 200px; position: relative; }
  .search input { width: 100%; padding: 9px 12px 9px 34px; border-radius: 10px; border: 1px solid var(--line); background: var(--surface); outline: none; }
  .search input:focus { border-color: var(--accent); }
  .search::before { content: "⌕"; position:absolute; left: 11px; top: 50%; transform: translateY(-50%); color: var(--muted); font-size: 18px; }
  .filters { display:flex; gap: 6px; flex-wrap: wrap; }
  .filters button { border:1px solid var(--line); background: var(--surface); padding: 7px 12px; border-radius: 999px; cursor:pointer; font-size: 13px; }
  .filters button.active { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
  .sort { display:flex; align-items:center; gap: 6px; color: var(--muted); font-size: 13px; }
  .sort select { border:1px solid var(--line); background: var(--surface); border-radius: 9px; padding: 7px 8px; }
  .count { color: var(--muted); font-size: 13px; margin-left: auto; }

  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 16px; align-items: start; }
  @media (max-width: 560px) { .grid { grid-template-columns: 1fr; } }
  .card { background: var(--surface); border:1px solid var(--line); border-radius: var(--radius); padding: 17px 17px 14px; box-shadow: var(--shadow); display:flex; flex-direction:column; gap: 10px; }
  .card:hover { border-color: color-mix(in srgb, var(--accent) 45%, var(--line)); }
  .card-top { display:flex; gap: 12px; align-items:flex-start; }
  .score { flex: 0 0 54px; width: 54px; height: 54px; border-radius: 14px; display:flex; flex-direction:column; align-items:center; justify-content:center; border: 1px solid var(--line); background: var(--surface2); }
  .score .n { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 700; font-size: 19px; line-height: 1; }
  .score .l { font-size: 9.5px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); margin-top: 3px; }
  .score.high { border-color: var(--high); color: var(--high); }
  .score.mid { border-color: var(--mid); color: var(--mid); }
  .card-title { margin: 0; font-size: 16.5px; line-height: 1.32; font-weight: 650; letter-spacing: -.1px; }
  .card-title a { color: var(--ink); }
  .card-title a:hover { color: var(--accent); text-decoration: none; }
  .company { color: var(--muted); font-size: 13.5px; margin-top: 2px; }
  .meta { display:flex; flex-wrap:wrap; gap: 5px; }
  .meta .chip { font-size: 11.5px; }
  .chip.tier-official { color: var(--accent); }
  .chip.remote { color: var(--accent); }
  .chip.warn { color: var(--mid); background: var(--warn-bg); }
  .chip.pay-paid { color: var(--accent); }
  .reasons { margin: 0; padding: 0; list-style: none; display:flex; flex-direction:column; gap: 4px; font-size: 13px; color: var(--ink); }
  .reasons li { position: relative; padding-left: 14px; }
  .reasons li::before { content: ""; position: absolute; left: 2px; top: 8px; width: 5px; height: 5px; border-radius: 50%; background: var(--accent); opacity: .75; }
  .reasons li.flag::before { background: var(--mid); }
  .llm-note { margin: 0; padding: 8px 10px; border-left: 2px solid var(--accent); background: var(--surface2); border-radius: 0 8px 8px 0; font-size: 12.5px; color: var(--muted); }
  details.more { font-size: 12.5px; color: var(--muted); }
  details.more summary { cursor: pointer; user-select: none; color: var(--muted); }
  details.more summary:hover { color: var(--ink); }
  .bars { display:grid; gap: 6px; margin: 9px 0 4px; }
  .bar-row { display:grid; grid-template-columns: 92px 1fr 38px; gap: 8px; align-items:center; }
  .bar-row .track { height: 6px; border-radius: 999px; background: var(--chip); overflow:hidden; }
  .bar-row .fill { height: 100%; border-radius: 999px; background: var(--accent); opacity: .8; }
  .bar-row .val { text-align:right; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; }
  .gaps { margin-top: 10px; }
  .gaps .lbl { font-size: 11.5px; text-transform: uppercase; letter-spacing: .07em; margin-bottom: 5px; }
  .card-foot { display:flex; align-items:center; justify-content:space-between; gap: 10px; margin-top: auto; padding-top: 4px; }
  .card-foot .src { color: var(--muted); font-size: 11.5px; }
  .apply { display:inline-flex; align-items:center; gap: 6px; font-weight: 600; font-size: 13px; padding: 7px 12px; border-radius: 9px; background: var(--accent); color: var(--accent-ink); }
  .apply:hover { background: var(--accent-2); text-decoration: none; }

  .section { margin: 34px 0 8px; }
  .section h3 { margin: 0 0 4px; font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: 21px; }
  .section p.sub { margin: 0 0 12px; color: var(--muted); font-size: 13.5px; }
  .career-links { display:flex; flex-wrap:wrap; gap: 8px; }
  .career-links a { border:1px solid var(--line); background: var(--surface); padding: 6px 12px; border-radius: 999px; font-size: 13px; color: var(--ink); }
  .career-links a:hover { border-color: var(--accent); color: var(--accent); text-decoration: none; }
  .empty { padding: 34px; text-align:center; color: var(--muted); border: 1px dashed var(--line); border-radius: var(--radius); }
  footer { margin: 40px 0 30px; color: var(--muted); font-size: 12.5px; border-top: 1px solid var(--line); padding-top: 16px; }
  footer p { margin: 0 0 6px; }
  .hidden { display: none !important; }
  .notice { background: var(--warn-bg); border:1px solid color-mix(in srgb, var(--mid) 30%, var(--line)); border-radius: 10px; padding: 10px 13px; font-size: 13px; margin: 12px 0; }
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
    <p id="hero-sub">Loading matches…</p>
    <div class="stats" id="stats"></div>
  </section>

  <section class="profile panel" id="profile-panel"></section>

  <div class="toolbar">
    <div class="toolbar-inner">
      <div class="search"><input id="search" type="search" placeholder="Search title, company, skill…" autocomplete="off" aria-label="Search matches"></div>
      <div class="filters" id="filters">
        <button type="button" data-filter="all" class="active">All</button>
        <button type="button" data-filter="remote">Remote</button>
        <button type="button" data-filter="official">Official boards</button>
        <button type="button" data-filter="reputed">Reputed</button>
        <button type="button" data-filter="paid">Paid stated</button>
      </div>
      <label class="sort">Sort
        <select id="sort">
          <option value="score">Best match</option>
          <option value="newest">Newest first</option>
        </select>
      </label>
      <span class="count" id="count"></span>
    </div>
  </div>

  <section id="matches" class="grid" aria-live="polite"></section>
  <div id="empty" class="empty hidden">No matches yet. Run <span class="mono">python -m internship_agent run</span> to fetch and score internships.</div>

  <section class="section" id="paid-oss-section">
    <h3>Paid open-source opportunities</h3>
    <p class="sub" id="oss-sub">Bounties, mentorships, fellowships, sponsored project grants and prize hackathons — ranked by your skills, learning goals and realistic pay.</p>
    <div class="filters" id="oss-filters" style="margin:0 0 14px;"></div>
    <div id="oss-matches" class="grid" aria-live="polite"></div>
    <div id="oss-empty" class="empty hidden">No paid open-source opportunities yet. Run <span class="mono">python -m internship_agent oss</span> to refresh.</div>
  </section>

  <section class="section">
    <h3>Official career pages worth checking directly</h3>
    <p class="sub">Big-tech internships often open on their own portals before any free API sees them. These links are official search pages.</p>
    <div class="career-links" id="career-links"></div>
  </section>

  <footer id="footer"></footer>
</main>

<script src="matches.js"></script>
<script>
(function () {
  "use strict";
  var DATA = window.AGENT_DATA || {};
  var state = { q: "", filter: "all", sort: "score" };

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

  // ---------------- theme toggle ----------------
  var themeBtn = document.getElementById("theme-btn");
  try {
    var saved = localStorage.getItem("ia-theme");
    if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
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

  // ---------------- header / stats ----------------
  var profile = DATA.profile || {};
  var stats = DATA.stats || {};
  var matches = Array.isArray(DATA.matches) ? DATA.matches : [];
  var ossData = DATA.paid_oss || {};
  var ossItems = Array.isArray(ossData.items) ? ossData.items : [];
  var ossState = { filter: "all" };
  var PAY_LABELS = {
    guaranteed: "Guaranteed stipend",
    bounty: "Cash bounty",
    varies: "Pay varies — verify",
    select: "Stipend may be selective",
    prize: "Prize, not guaranteed"
  };

  var updatedEl = document.getElementById("updated-pill");
  if (updatedEl) updatedEl.textContent = "Updated " + (DATA.generated_at ? fmtDate(DATA.generated_at) : "—");

  var heroTitle = document.getElementById("hero-title");
  if (heroTitle && profile.name) {
    heroTitle.textContent = (profile.name.split(" ")[0] || "Your") + ", here are your best-fit internships.";
  }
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
      { n: matches.length, l: "Verified matches shown" },
      { n: stats.paid_oss_shown != null ? stats.paid_oss_shown : ossItems.length, l: "Paid OSS opportunities" },
      { n: stats.remote_matches != null ? stats.remote_matches : "—", l: "Remote matches" },
      { n: stats.official_matches != null ? stats.official_matches : "—", l: "From official boards" },
      { n: stats.sources_ok != null ? (stats.sources_ok + "/" + (stats.sources_total || 0)) : "—", l: "Sources reachable" }
    ];
    el.innerHTML = items.map(function (it) {
      return '<div class="stat"><div class="num">' + esc(it.n) + '</div><div class="lbl">' + esc(it.l) + "</div></div>";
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

  // ---------------- matches ----------------
  function searchOk(m) {
    var q = state.q.trim().toLowerCase();
    if (!q) return true;
    var b = m.breakdown || {};
    var hay = [m.title, m.company, m.companyRaw, m.location, m.source, (m.reasons || []).join(" "), (b.matched_skills || []).join(" "), (m.gaps || []).join(" ")].join(" ").toLowerCase();
    return q.split(/\s+/).every(function (t) { return hay.indexOf(t) !== -1; });
  }
  function filterOk(m) {
    switch (state.filter) {
      case "remote": return !!m.remote;
      case "official": return m.tier === "official";
      case "reputed": return !!m.reputable;
      case "paid": return m.pay === "paid";
      default: return true;
    }
  }
  function filtered() {
    var list = matches.filter(function (m) { return filterOk(m) && searchOk(m); });
    if (state.sort === "newest") {
      list.sort(function (a, b) {
        return String(b.firstSeen || b.posted || "").localeCompare(String(a.firstSeen || a.posted || ""));
      });
    } else {
      list.sort(function (a, b) { return (b.score || 0) - (a.score || 0); });
    }
    return list;
  }

  function bar(label, value) {
    var p = pct(value);
    return '<div class="bar-row"><span>' + esc(label) + '</span><span class="track"><span class="fill" style="width:' + p + '%"></span></span><span class="val">' + p + '</span></div>';
  }

  function renderCard(m) {
    var b = m.breakdown || {};
    var score = Math.round(Number(m.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var tierLabel = m.tier === "official" ? "Official board" : (m.tier === "curated" ? "Curated board" : "Aggregator");
    var chips = [];
    chips.push('<span class="chip ' + (m.remote ? "remote" : "") + '">' + (m.remote ? "Remote" : "On-site / hybrid") + '</span>');
    chips.push('<span class="chip ' + (m.tier === "official" ? "tier-official" : "") + '">' + esc(tierLabel) + '</span>');
    if (m.pay === "paid") chips.push('<span class="chip pay-paid">Paid signal</span>');
    else if (m.pay === "unpaid") chips.push('<span class="chip warn">Unpaid</span>');
    else chips.push('<span class="chip">Pay not stated</span>');
    if (m.location) chips.push('<span class="chip">' + esc(m.location) + '</span>');
    if (m.posted) chips.push('<span class="chip">Posted ' + esc(fmtDate(m.posted)) + '</span>');

    var reasons = (m.reasons || []).map(function (r) {
      var flag = String(r).charAt(0) === "⚠";
      return '<li class="' + (flag ? "flag" : "") + '">' + esc(r) + '</li>';
    }).join("");

    var gaps = (m.gaps || []);
    var gapHtml = gaps.length
      ? '<div class="gaps"><div class="lbl">Job also mentions (your gaps)</div><div class="chips">' + gaps.map(function (g) { return '<span class="chip">' + esc(g) + '</span>'; }).join("") + '</div></div>'
      : "";

    var matched = (b.matched_skills || []);
    var details =
      '<details class="more"><summary>Score breakdown &amp; skill details</summary>' +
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
        (matched.length ? '<div style="margin-top:6px">Your skills found in this posting: ' + esc(matched.join(", ")) + '</div>' : "") +
        ((b.soft_flags || []).length ? '<div style="margin-top:6px">Soft flags: ' + esc((b.soft_flags || []).join("; ")) + '</div>' : "") +
        '<div style="margin-top:6px">Source: <span class="mono">' + esc(m.source || "") + '</span></div>' +
      '</details>';

    var llm = b.llm_note ? '<p class="llm-note">' + esc(b.llm_note) + '</p>' : "";
    var applyUrl = m.url || "";
    var applyHtml = applyUrl
      ? '<a class="apply" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">View &amp; apply ↗</a>'
      : "";

    return '<article class="card">' +
      '<div class="card-top">' +
        '<div class="score ' + scoreCls + '" title="Composite match score out of 100"><span class="n">' + score + '</span><span class="l">match</span></div>' +
        '<div style="min-width:0">' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(m.title || "Untitled role") + '</a></h3>' +
          '<div class="company">' + esc(m.company || "") + '</div>' +
        '</div>' +
      '</div>' +
      '<div class="meta">' + chips.join("") + '</div>' +
      '<ul class="reasons">' + reasons + '</ul>' +
      llm +
      details + gapHtml +
      '<div class="card-foot"><span class="src">' + esc(m.source || "") + '</span>' + applyHtml + '</div>' +
    '</article>';
  }

  function render() {
    var list = filtered();
    var box = document.getElementById("matches");
    var empty = document.getElementById("empty");
    var count = document.getElementById("count");
    if (count) count.textContent = "Showing " + list.length + " of " + matches.length;
    if (!box) return;
    box.innerHTML = list.map(renderCard).join("");
    if (empty) empty.classList.toggle("hidden", list.length !== 0);
  }

  // ---------------- paid open-source opportunities ----------------
  function ossKindLabel(it) {
    return it.kind_label || it.kind || "Opportunity";
  }

  function renderOssFilters() {
    var el = document.getElementById("oss-filters");
    if (!el) return;
    var counts = {};
    ossItems.forEach(function (it) { counts[it.kind] = (counts[it.kind] || 0) + 1; });
    var kinds = Object.keys(counts);
    var html = '<button type="button" data-oss-filter="all"' + (ossState.filter === "all" ? ' class="active"' : '') + '>All (' + ossItems.length + ')</button>';
    kinds.forEach(function (k) {
      var label = ossKindLabel(ossItems.filter(function (it) { return it.kind === k; })[0]);
      html += '<button type="button" data-oss-filter="' + esc(k) + '"' + (ossState.filter === k ? ' class="active"' : '') + '>' + esc(label) + ' (' + counts[k] + ')</button>';
    });
    el.innerHTML = html;
  }

  function renderOssCard(it) {
    var b = it.breakdown || {};
    var score = Math.round(Number(it.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var chips = [];
    chips.push('<span class="chip">' + esc(ossKindLabel(it)) + '</span>');
    var payKind = String(it.pay_kind || "varies");
    chips.push('<span class="chip ' + (payKind === "guaranteed" || payKind === "bounty" ? "pay-paid" : "warn") + '">' + esc(PAY_LABELS[payKind] || "Pay varies — verify") + '</span>');
    if (it.live) chips.push('<span class="chip remote">Live bounty</span>');
    if (it.remote) chips.push('<span class="chip remote">Remote</span>');
    if (it.india_eligible === "conditional") chips.push('<span class="chip warn">Eligibility conditional</span>');
    else if (it.india_eligible === "check") chips.push('<span class="chip warn">Check India/payout eligibility</span>');
    if (it.competition) chips.push('<span class="chip warn">' + esc(it.competition) + ' solvers competing</span>');
    if (it.status === "closing_soon" && it.days_left != null) chips.push('<span class="chip warn">Closes in ' + esc(it.days_left) + ' day(s)</span>');
    else if (it.deadline) chips.push('<span class="chip">Due ' + esc(fmtDate(it.deadline)) + '</span>');
    else if (it.status === "rolling" || it.status === "open") chips.push('<span class="chip">Open now</span>');
    else if (it.status === "tba") chips.push('<span class="chip warn">Dates TBA</span>');

    var reasons = (it.reasons || []).map(function (r) {
      var flag = /^Time gate:|^Eligibility gate:|^Deadline has passed/.test(String(r));
      return '<li class="' + (flag ? "flag" : "") + '">' + esc(r) + '</li>';
    }).join("");

    var pay = it.pay_text ? '<p class="llm-note"><strong>Pay:</strong> ' + esc(it.pay_text) + '</p>' : "";
    var when = it.deadline_text || it.timeline || it.weekly_hours || "";
    var whenHtml = when ? '<div class="src" style="color:var(--muted);font-size:12.5px;">' + esc(when) + '</div>' : "";

    var requirements = it.requirements || [];
    var reqHtml = requirements.length
      ? '<details class="more"><summary>Eligibility, effort &amp; payout caveats</summary><ul class="reasons" style="margin-top:6px;">' +
          requirements.map(function (r) { return '<li class="flag">' + esc(r) + '</li>'; }).join("") + '</ul></details>'
      : "";

    var gaps = (it.gaps || []);
    var gapHtml = gaps.length
      ? '<div class="gaps"><div class="lbl">Also mentions (your gaps)</div><div class="chips">' + gaps.map(function (g) { return '<span class="chip">' + esc(g) + '</span>'; }).join("") + '</div></div>'
      : "";

    var matched = (b.matched_skills || []);
    var matchedLearning = (b.matched_learning || []);
    var details =
      '<details class="more"><summary>Fit breakdown: skills · learning · money · speed · access</summary>' +
        '<div class="bars">' +
          bar("Skill fit", b.skill) +
          bar("Learning fit", b.learning) +
          bar("Money fit", b.money) +
          bar("Speed fit", b.speed) +
          bar("Access fit", b.access) +
        '</div>' +
        (matched.length ? '<div>Your skills found here: ' + esc(matched.join(", ")) + '</div>' : "") +
        (matchedLearning.length ? '<div>Learning goals covered: ' + esc(matchedLearning.join(", ")) + '</div>' : "") +
        (b.multiplier != null && Number(b.multiplier) < 1 ? '<div>Fit adjustment: ×' + esc(b.multiplier) + (b.raw_score != null ? ' (raw ' + esc(b.raw_score) + ')' : '') + '</div>' : "") +
        '<div style="margin-top:6px">Source: <span class="mono">' + esc(it.source || "") + '</span>' + (it.verified_on ? ' · facts verified ' + esc(it.verified_on) : '') + '</div>' +
      '</details>';

    var applyUrl = it.apply_url || it.url || "";
    var applyHtml = applyUrl
      ? '<a class="apply" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">Open / apply ↗</a>'
      : "";

    return '<article class="card">' +
      '<div class="card-top">' +
        '<div class="score ' + scoreCls + '" title="Paid OSS fit score out of 100 (skills, learning, money + speed/access)"><span class="n">' + score + '</span><span class="l">fit</span></div>' +
        '<div style="min-width:0">' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(it.title || "Opportunity") + '</a></h3>' +
          '<div class="company">' + esc(it.org || "") + '</div>' +
        '</div>' +
      '</div>' +
      '<div class="meta">' + chips.join("") + '</div>' +
      pay + whenHtml +
      '<ul class="reasons">' + reasons + '</ul>' +
      details + reqHtml + gapHtml +
      '<div class="card-foot"><span class="src">' + esc(it.source || "") + '</span>' + applyHtml + '</div>' +
    '</article>';
  }

  function renderOss() {
    var box = document.getElementById("oss-matches");
    var empty = document.getElementById("oss-empty");
    var sub = document.getElementById("oss-sub");
    if (sub) {
      var live = (ossData.live_feeds || {}).opire || {};
      var bits = ["Ranked by your skills, learning goals and realistic pay (bounties use expected value after competition)."];
      if (ossData.catalog_verified_on) bits.push("Curated facts verified " + ossData.catalog_verified_on + "; always re-check official pages.");
      if (live.status === "ok") bits.push("Live Opire board connected (" + (live.count || 0) + " open bounties).");
      else if (live.status === "cached") bits.push("Showing cached live bounties.");
      sub.textContent = bits.join(" ");
    }
    if (!box) return;
    var list = ossItems.filter(function (it) { return ossState.filter === "all" || it.kind === ossState.filter; });
    box.innerHTML = list.map(renderOssCard).join("");
    if (empty) empty.classList.toggle("hidden", list.length !== 0);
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
      '<p>Generated ' + esc(DATA.generated_at || "") + ' · Pipeline: GitHub + LinkedIn profile → official ATS boards &amp; free remote feeds → TF-IDF / MiniLM similarity + scam filtering → static page. No paid services, no external trackers.</p>' +
      failedHtml;
  }

  // ---------------- events ----------------
  var searchEl = document.getElementById("search");
  if (searchEl) {
    searchEl.addEventListener("input", function (e) { state.q = e.target.value || ""; render(); });
  }
  var filtersEl = document.getElementById("filters");
  if (filtersEl) {
    filtersEl.addEventListener("click", function (e) {
      var btn = e.target.closest("button[data-filter]");
      if (!btn) return;
      state.filter = btn.getAttribute("data-filter") || "all";
      Array.prototype.forEach.call(filtersEl.querySelectorAll("button"), function (b) {
        b.classList.toggle("active", b === btn);
      });
      render();
    });
  }
  var sortEl = document.getElementById("sort");
  if (sortEl) {
    sortEl.addEventListener("change", function (e) { state.sort = e.target.value; render(); });
  }
  var ossFiltersEl = document.getElementById("oss-filters");
  if (ossFiltersEl) {
    ossFiltersEl.addEventListener("click", function (e) {
      var btn = e.target.closest("button[data-oss-filter]");
      if (!btn) return;
      ossState.filter = btn.getAttribute("data-oss-filter") || "all";
      renderOssFilters();
      renderOss();
    });
  }

  renderStats();
  renderProfile();
  renderOssFilters();
  renderOss();
  renderCareer();
  renderFooter();
  render();
})();
</script>
</body>
</html>
"""
