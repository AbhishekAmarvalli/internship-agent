"""Static, self-contained dashboard template (no external assets or CDNs)."""

INDEX_HTML = r"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#151412">
<title>Internship Agent — your verified matches</title>
<script>
(function () {
  try {
    var t = localStorage.getItem("ia-theme");
    document.documentElement.dataset.theme = (t === "light" || t === "dark") ? t : "dark";
  } catch (e) {}
})();
</script>
<style>
  /* Newsreader + Inter are self-hosted and embedded at build time (no CDN). */
  /*__EMBEDDED_FONTS__*/

  /* Modern broadsheet: Newsreader + Inter, vermilion accent, dark by default. */
  :root {
    --font-display: "Newsreader", Georgia, "Times New Roman", serif;
    --font-body: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif;
    --bg: #fbfaf7; --surface: #ffffff; --raise: #f1efe9;
    --ink: #141312; --ink-2: #4b4844; --muted: #706c66;
    --line: rgba(20, 19, 18, .14); --line-strong: rgba(20, 19, 18, .35);
    --accent: #b3441f; --accent-ink: #ffffff; --accent-soft: #f7e8e0;
    --danger: #9a3b2e; --warn: #8a6218; --warn-bg: #f6eedf;
    --radius: 2px; --ctl: 2px;
    --ease: cubic-bezier(.22, 1, .36, 1);
  }
  [data-theme="dark"] {
    --bg: #151412; --surface: #1b1a17; --raise: #24221e;
    --ink: #eeeae0; --ink-2: #b3aca1; --muted: #8d867b;
    --line: rgba(238, 234, 224, .11); --line-strong: rgba(238, 234, 224, .30);
    --accent: #ee9f7c; --accent-ink: #2d1308; --accent-soft: #2b1e18;
    --danger: #e08b7c; --warn: #d8b46a; --warn-bg: #2a2417;
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: var(--font-body); font-size: 15px; line-height: 1.55;
    -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility;
  }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; text-underline-offset: 2px; }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  button, select, input { font: inherit; color: inherit; }
  button { cursor: pointer; }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 0 32px; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
  .ico { width: 16px; height: 16px; flex: none; stroke-width: 1.5; }
  .num, .n, .fig, .cnt, .val { font-variant-numeric: tabular-nums; }
  .hidden { display: none !important; }

  /* Header */
  .site-head { border-bottom: 1px solid var(--ink); box-shadow: 0 3px 0 -2px var(--line-strong); }
  .head-inner { min-height: 64px; display: flex; align-items: center; gap: 24px; flex-wrap: wrap; padding: 10px 32px; }
  .wordmark { font-family: var(--font-body); font-size: 16px; font-weight: 600; color: var(--ink); letter-spacing: -.01em; }
  .wordmark:hover { color: var(--accent); text-decoration: none; }
  .top-nav { display: flex; align-items: center; gap: 20px; flex-wrap: wrap; font-size: 13px; }
  .top-nav a { color: var(--ink-2); padding: 4px 0; border-bottom: 1.5px solid transparent; }
  .top-nav a:hover { color: var(--ink); text-decoration: none; }
  .top-nav a.current { color: var(--ink); border-bottom-color: var(--accent); }
  .head-meta { margin-left: auto; display: flex; align-items: center; gap: 12px; color: var(--muted); font-size: 12px; }
  .quiet-btn { border: 0; background: none; padding: 4px 0; color: var(--muted); font-size: 12px; border-bottom: 1px solid var(--line-strong); }
  .quiet-btn:hover { color: var(--ink); border-bottom-color: var(--accent); }

  /* Hero */
  .hero { padding: 40px 0 0; }
  .eyebrow { margin: 0 0 8px; font-size: 12px; color: var(--muted); }
  .hero h1 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: clamp(30px, 4.5vw, 44px); line-height: 1.13; letter-spacing: -.02em; max-width: 24ch; }
  .lede { margin: 12px 0 0; color: var(--ink-2); font-size: 15px; max-width: 68ch; }

  .stats { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); margin: 28px 0 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
  .stat { padding: 16px; border-left: 1px solid var(--line); min-width: 0; }
  .stat:first-child { border-left: 0; padding-left: 0; }
  .stat .v { display: block; font-size: 27px; font-weight: 500; line-height: 1.05; letter-spacing: -.01em; }
  .stat .lbl { display: block; margin-top: 6px; font-size: 12px; color: var(--muted); line-height: 1.3; }
  .stat.key .v { color: var(--accent); }

  /* Profile used for ranking */
  .profile-band { margin-top: 28px; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
  .profile-grid { display: grid; grid-template-columns: 1.4fr 1fr; gap: 24px 40px; padding-top: 20px; padding-bottom: 24px; }
  .profile-grid h2 { margin: 0 0 4px; font-family: var(--font-display); font-size: 20px; font-weight: 500; line-height: 1.25; }
  .profile-grid .headline { margin: 0 0 12px; color: var(--muted); font-size: 13px; }
  .section-label { margin: 14px 0 8px; font-size: 12px; color: var(--muted); }
  .profile-grid .section-label:first-child { margin-top: 0; }
  .skill-list { display: flex; flex-wrap: wrap; gap: 4px 0; font-size: 13px; color: var(--ink-2); }
  .skill + .skill::before { content: "·"; margin: 0 6px; color: var(--muted); }
  .profile-links { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 13px; }
  .profile-links a { display: inline-flex; align-items: center; gap: 4px; }
  .profile-links .ico { width: 12px; height: 12px; }
  .kv { display: grid; grid-template-columns: 120px 1fr; gap: 8px 12px; font-size: 13px; margin: 0; }
  .kv dt { color: var(--muted); margin: 0; }
  .kv dd { margin: 0; color: var(--ink-2); overflow-wrap: anywhere; }
  .notice { background: var(--warn-bg); border-left: 2px solid var(--warn); padding: 8px 12px; font-size: 13px; margin: 12px 0 0; color: var(--ink-2); }

  /* Toolbar */
  .toolbar { position: sticky; top: 0; z-index: 10; background: var(--bg); border-bottom: 1px solid var(--line); }
  .toolbar-inner { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 20px; padding: 12px 32px; }
  .search { position: relative; flex: 1 1 190px; min-width: 160px; max-width: 300px; }
  .search .s-ico { position: absolute; left: 10px; top: 50%; transform: translateY(-50%); color: var(--muted); pointer-events: none; }
  .search input { width: 100%; height: 36px; padding: 0 34px 0 32px; border: 1px solid var(--line-strong); border-radius: var(--ctl); background: var(--surface); font-size: 13px; outline: none; }
  .search input::placeholder { color: var(--muted); }
  .search input:focus { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
  .search .clear { position: absolute; right: 4px; top: 50%; transform: translateY(-50%); width: 28px; height: 28px; display: flex; align-items: center; justify-content: center; border: 0; background: transparent; border-radius: 4px; color: var(--muted); }
  .search .clear:hover { background: var(--raise); color: var(--ink); }
  .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; }
  .filter { border: 0; background: none; padding: 4px 0; border-bottom: 1.5px solid transparent; color: var(--ink-2); font-size: 13px; white-space: nowrap; }
  .filter:hover { color: var(--ink); }
  .filter.active { color: var(--ink); border-bottom-color: var(--accent); }
  .filter .cnt { color: var(--muted); font-size: 11px; margin-left: 4px; }
  .sort { display: inline-flex; align-items: center; gap: 8px; color: var(--muted); font-size: 12px; margin-left: auto; white-space: nowrap; }
  .sort select { height: 36px; padding: 0 8px; border: 1px solid var(--line-strong); border-radius: var(--ctl); background: var(--surface); font-size: 12px; }

  /* Sections */
  .section { padding: 36px 0 0; scroll-margin-top: 76px; }
  #matches { scroll-margin-top: 96px; }
  .sec-head { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin-bottom: 14px; }
  .sec-head h2 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 24px; line-height: 1.2; letter-spacing: -.01em; }
  .sec-sub { margin: -6px 0 16px; color: var(--ink-2); font-size: 13px; max-width: 78ch; }
  .count { color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
  .gate-info { margin: 0 0 12px; font-size: 12px; color: var(--muted); }
  .gate-info summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 6px; }
  .gate-info summary::-webkit-details-marker { display: none; }
  .gate-info summary::before { content: "+"; display: inline-block; width: 10px; color: var(--muted); }
  .gate-info[open] summary::before { content: "–"; }
  .gate-info p { margin: 8px 0 0; max-width: 78ch; line-height: 1.55; }

  /* Ledger rows */
  .ledger { border-top: 1px solid var(--line); }
  .row { display: grid; grid-template-columns: 68px minmax(0, 1fr) 164px; column-gap: 24px; padding: 22px 0; border-bottom: 1px solid var(--line); }
  .score { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; border: 0; background: none; padding: 2px 0 0; text-align: left; color: var(--ink); }
  .score .n { font-size: 30px; font-weight: 500; line-height: 1; letter-spacing: -.02em; }
  .score .l { font-size: 11px; color: var(--muted); }
  .score.high .n { color: var(--accent); }
  .score.mid .n { color: var(--warn); }
  .score:hover .l { color: var(--ink); }
  .row-main { min-width: 0; }
  .title-line { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; }
  .title-line h3 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 20px; line-height: 1.3; letter-spacing: -.005em; }
  .title-line h3 a { color: var(--ink); }
  .title-line h3 a:hover { color: var(--accent); text-decoration: none; }
  .org { color: var(--muted); font-size: 13px; }
  .byline { margin: 4px 0 0; color: var(--muted); font-size: 13px; line-height: 1.45; }
  .byline .sep, .oss-meta .sep { color: var(--line-strong); margin: 0 6px; }
  .stamp-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-top: 10px; }
  .stamp { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border: 1px solid var(--accent); border-radius: var(--radius); color: var(--accent); font-size: 12px; font-weight: 500; line-height: 1.5; background: transparent; white-space: nowrap; }
  .stamp .ico { width: 12px; height: 12px; }
  .year-unstated { font-size: 12px; color: var(--muted); }
  .year-unstated.warn { color: var(--warn); }
  .year-unstated .dash { display: inline-block; width: 12px; height: 1px; background: currentColor; vertical-align: middle; margin-right: 6px; opacity: .6; }
  .pay-line { margin: 8px 0 0; font-size: 13px; color: var(--ink-2); }
  .pay-line strong { font-weight: 500; color: var(--ink); }
  .reasons { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 4px; font-size: 13px; color: var(--ink-2); line-height: 1.5; }
  .reasons li { position: relative; padding-left: 14px; }
  .reasons li::before { content: ""; position: absolute; left: 0; top: .62em; width: 5px; height: 1px; background: var(--muted); opacity: .75; }
  .reasons li.warn { color: var(--warn); }
  .reasons li.warn::before { background: var(--warn); opacity: 1; }
  .note { margin: 12px 0 0; padding: 8px 12px; border-left: 2px solid var(--accent); background: var(--surface); font-size: 13px; color: var(--ink-2); }
  details.more { margin-top: 10px; }
  details.more > summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
  details.more > summary::-webkit-details-marker { display: none; }
  details.more > summary::before { content: "+"; display: inline-block; width: 10px; }
  details.more[open] > summary::before { content: "–"; }
  details.more > summary:hover { color: var(--ink); }
  .bars { margin: 12px 0 4px; max-width: 420px; display: grid; gap: 6px; }
  .bar-row { display: grid; grid-template-columns: 100px minmax(0, 1fr) 34px; gap: 8px; align-items: center; font-size: 11px; color: var(--muted); }
  .bar-track { height: 4px; border-radius: 2px; background: var(--raise); overflow: hidden; }
  .bar-fill { display: block; height: 100%; border-radius: 2px; background: var(--ink); opacity: .32; }
  .bar-fill.lead { background: var(--accent); opacity: 1; }
  .bar-row .val { text-align: right; }
  .detail-note { margin: 6px 0 0; font-size: 12px; color: var(--muted); line-height: 1.5; max-width: 72ch; overflow-wrap: anywhere; }
  .detail-note .lbl { color: var(--ink-2); }
  .row-side { display: flex; flex-direction: column; align-items: flex-end; gap: 12px; text-align: right; }
  .posted { font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .side-actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 12px; }
  .save-btn { display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: var(--ctl); background: transparent; color: var(--ink-2); font-size: 12px; }
  .save-btn:hover { border-color: var(--accent); color: var(--ink); }
  .save-btn.on { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  .save-btn .ico { width: 14px; height: 14px; }
  .view-link { display: inline-flex; align-items: center; gap: 5px; font-size: 13px; font-weight: 500; color: var(--accent); white-space: nowrap; }
  .view-link .ico { width: 14px; height: 14px; }
  .view-link:hover { text-decoration: underline; text-underline-offset: 3px; }

  /* Paid OSS */
  .oss-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 0 0 12px; }
  .oss-controls .sort { margin-left: 0; }
  .payfig { display: inline-flex; align-items: baseline; gap: 8px; margin-top: 8px; }
  .payfig .fig { font-size: 23px; font-weight: 500; line-height: 1.1; letter-spacing: -.01em; }
  .payfig .figlbl { font-size: 12px; color: var(--muted); }
  .pay-text { margin: 8px 0 0; font-size: 13px; color: var(--ink-2); }
  .oss-meta { display: flex; flex-wrap: wrap; gap: 2px 0; font-size: 13px; color: var(--muted); margin-top: 4px; }
  .empty { margin: 24px 0 0; padding: 28px 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); color: var(--muted); font-size: 13px; }

  /* How it works */
  .how-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 40px; border-top: 1px solid var(--line); padding-top: 20px; }
  .how-grid h3 { margin: 0 0 10px; font-family: var(--font-display); font-weight: 500; font-size: 19px; }
  .how-list { list-style: none; margin: 0; padding: 0; font-size: 13px; color: var(--ink-2); }
  .how-list li { padding: 8px 0; border-bottom: 1px solid var(--line); }
  .how-list li:last-child { border-bottom: 0; }
  .how-list strong { font-weight: 500; color: var(--ink); }
  .how-note { margin: 12px 0 0; font-size: 12px; color: var(--muted); line-height: 1.55; }
  .weights { display: flex; flex-wrap: wrap; gap: 8px 16px; margin: 0 0 10px; font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .weights b { font-weight: 500; color: var(--ink); }

  /* Career pages */
  .career-links { display: flex; flex-wrap: wrap; gap: 8px 22px; font-size: 13px; }
  .career-links a { display: inline-flex; align-items: center; gap: 4px; color: var(--accent); }
  .career-links .ico { width: 12px; height: 12px; }

  footer { margin-top: 48px; border-top: 1px solid var(--line); padding: 20px 0 40px; color: var(--muted); font-size: 12px; line-height: 1.6; }
  footer p { margin: 0 0 6px; max-width: 90ch; }
  footer strong { font-weight: 500; color: var(--ink-2); }

  @media (max-width: 960px) {
    .stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .stat { border-left: 0; padding-left: 0; padding-right: 12px; border-top: 1px solid var(--line); }
    .stat:nth-child(-n+3) { border-top: 0; }
    .row { grid-template-columns: 56px minmax(0, 1fr); column-gap: 16px; }
    .row-side { grid-column: 2; flex-direction: row; align-items: center; justify-content: space-between; gap: 12px; text-align: left; margin-top: 14px; }
    .side-actions { justify-content: flex-start; }
    .profile-grid { grid-template-columns: 1fr; gap: 20px; }
  }
  @media (max-width: 720px) {
    .wrap { padding: 0 20px; }
    .head-inner { gap: 8px 16px; padding: 10px 20px; }
    .toolbar-inner { padding: 10px 20px; }
    .top-nav { order: 3; flex-basis: 100%; gap: 16px; overflow-x: auto; padding-bottom: 2px; }
    .hero { padding-top: 28px; }
    .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .stat:nth-child(3) { border-top: 1px solid var(--line); }
    .stat:nth-child(-n+2) { border-top: 0; }
    .how-grid { grid-template-columns: 1fr; gap: 28px; }
    .sort { margin-left: 0; }
  }
  @media (max-width: 480px) {
    .row { grid-template-columns: 44px minmax(0, 1fr); column-gap: 12px; padding: 18px 0; }
    .score .n { font-size: 25px; }
    .title-line h3 { font-size: 18px; }
    .lede { font-size: 14px; }
  }
  @media (prefers-reduced-motion: reduce) {
    html { scroll-behavior: auto; }
    *, *::before, *::after { transition: none !important; }
  }
</style>
</head>
<body>
<header class="site-head">
  <div class="wrap head-inner">
    <a class="wordmark" href="#matches">Internship Agent</a>
    <nav class="top-nav" aria-label="Sections">
      <a href="#matches" class="current">Matches</a>
      <a href="#paid-oss-section">Paid open-source</a>
      <a href="#careers-section">Career pages</a>
      <a href="#how-section">How it works</a>
    </nav>
    <div class="head-meta">
      <span id="updated-pill">Updated —</span>
      <button class="quiet-btn" id="theme-btn" type="button" title="Switch to light" aria-label="Switch to light">Light</button>
    </div>
  </div>
</header>

<main>
  <section class="wrap hero">
    <p class="eyebrow" id="hero-eyebrow">2nd year B.Tech CSE · graduating 2029 · India</p>
    <h1 id="hero-title">Internship and paid-OSS matches</h1>
    <p class="lede" id="hero-sub">Ranked by skill overlap, source trust and company reputation — with the year gate applied first and every score explained.</p>
    <div class="stats" id="stats" aria-label="Summary"></div>
  </section>

  <section class="profile-band" id="profile-section" aria-label="Profile used for ranking">
    <div class="wrap profile-grid" id="profile-panel"></div>
  </section>

  <section class="toolbar" aria-label="Search and filter matches">
    <div class="wrap toolbar-inner">
      <div class="search">
        <svg class="ico s-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.3-4.3"/></svg>
        <input id="search" type="search" placeholder="Search matches and opportunities" autocomplete="off" aria-label="Search matches and opportunities">
        <button type="button" class="clear hidden" id="search-clear" aria-label="Clear search" title="Clear search">
          <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"/></svg>
        </button>
      </div>
      <div class="filters" id="filters" role="group" aria-label="Filters"></div>
      <label class="sort">Sort
        <select id="sort" aria-label="Sort matches">
          <option value="score">Best match</option>
          <option value="newest">Newest first</option>
          <option value="company">Company A–Z</option>
        </select>
      </label>
    </div>
  </section>

  <section class="wrap section" id="matches-section">
    <div class="sec-head">
      <h2>Internship matches</h2>
      <span class="count" id="count"></span>
    </div>
    <details class="gate-info" id="gate-info">
      <summary id="gate-summary">Year gate</summary>
      <p id="gate-detail"></p>
    </details>
    <div class="ledger" id="matches" aria-live="polite"></div>
    <div id="empty" class="empty hidden"></div>
  </section>

  <section class="wrap section" id="paid-oss-section">
    <div class="sec-head">
      <h2>Paid open-source opportunities</h2>
      <span class="count" id="oss-count"></span>
    </div>
    <p class="sec-sub" id="oss-sub">Bounties, mentorships, fellowships, sponsored project grants and prize hackathons — ranked by your skills, learning goals and realistic pay. Pay labels say whether the money is guaranteed, a bounty, selective or a prize.</p>
    <div class="oss-controls">
      <div class="filters" id="oss-filters" role="group" aria-label="Filter paid open-source opportunities"></div>
      <label class="sort">Sort
        <select id="oss-sort" aria-label="Sort paid open-source opportunities">
          <option value="score">Best fit</option>
          <option value="deadline">Closing soonest</option>
          <option value="pay">Highest pay</option>
        </select>
      </label>
    </div>
    <div id="oss-matches" class="ledger" aria-live="polite"></div>
    <div id="oss-empty" class="empty hidden"></div>
  </section>

  <section class="wrap section" id="careers-section">
    <div class="sec-head">
      <h2>Official career pages worth checking directly</h2>
      <span class="count" id="career-count"></span>
    </div>
    <p class="sec-sub">Big-tech internships often open on their own portals before any free API sees them. These are official search pages.</p>
    <div class="career-links" id="career-links"></div>
  </section>

  <section class="wrap section" id="how-section">
    <div class="sec-head">
      <h2>How the ranking works</h2>
      <span class="count">Heuristic, not a guarantee</span>
    </div>
    <div class="how-grid">
      <div>
        <h3>Internship match score (0–100)</h3>
        <ul class="how-list">
          <li><strong>Year gate first</strong> — explicit year mismatches are rejected; unstated years are marked for verification</li>
          <li><strong>Skill overlap</strong> — your profile skills found in the posting</li>
          <li><strong>Semantic fit</strong> — TF-IDF similarity between the role and your profile</li>
          <li><strong>Role match</strong> — internship and level signals in the title</li>
          <li><strong>Source trust</strong> — official board, curated board or aggregator</li>
          <li><strong>Reputation and freshness</strong> — known-good company list; newer postings rank higher</li>
        </ul>
        <p class="how-note">Scores: 70+ strong fit · 55–69 worth a look · under 55 stretch. Only eligible roles above the score threshold are listed, deduplicated by company and title. Labels such as “2nd year eligible” mean the posting’s stated eligibility matches yours, not that you will be hired.</p>
      </div>
      <div>
        <h3>Paid OSS fit score (0–100)</h3>
        <div class="weights" id="oss-weights"></div>
        <ul class="how-list">
          <li><strong>Money</strong> — pay certainty × amount; bounties discounted by how many solvers compete</li>
          <li><strong>Speed and access</strong> — pace, weekly hours, remote work and India eligibility</li>
          <li><strong>Gates</strong> — lower the score when hours exceed your limit, eligibility is conditional, or a grant expects prior experience</li>
        </ul>
        <p class="how-note" id="pay-legend"></p>
        <p class="how-note" id="oss-verified"></p>
      </div>
    </div>
  </section>

  <footer>
    <div class="wrap" id="footer"></div>
  </footer>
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
  function sepLine(items) {
    return items.filter(Boolean).map(function (x) { return esc(x); }).join('<span class="sep">·</span>');
  }

  // ---------------- theme toggle ----------------
  var themeBtn = document.getElementById("theme-btn");
  function isDark() { return document.documentElement.dataset.theme === "dark"; }
  function syncThemeBtn() {
    if (!themeBtn) return;
    var dark = isDark();
    themeBtn.textContent = dark ? "Light" : "Dark";
    var title = dark ? "Switch to light" : "Switch to dark";
    themeBtn.title = title;
    themeBtn.setAttribute("aria-label", title);
  }
  try {
    var savedTheme = localStorage.getItem("ia-theme");
    document.documentElement.dataset.theme = (savedTheme === "light" || savedTheme === "dark") ? savedTheme : "dark";
  } catch (e) {
    document.documentElement.dataset.theme = "dark";
  }
  syncThemeBtn();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = isDark() ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("ia-theme", next); } catch (e) {}
      syncThemeBtn();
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
  var eligibility = DATA.eligibility || {};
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
  var heroEyebrow = document.getElementById("hero-eyebrow");
  if (heroEyebrow) {
    var eb = [];
    if (eligibility.year_of_study) eb.push((eligibility.year_label || (eligibility.year_of_study + " year")));
    if (eligibility.degree) eb.push(eligibility.degree);
    if (eligibility.graduation_year) eb.push("graduating " + eligibility.graduation_year);
    eb.push(profile.location || "India");
    heroEyebrow.textContent = eb.join(" · ");
  }
  var heroSub = document.getElementById("hero-sub");
  if (heroSub) {
    heroSub.textContent = "Ranked by skill overlap, source trust and company reputation — with the year gate applied first and every score explained." +
      (profile.headline ? " Profile: " + profile.headline + "." : "");
  }

  function renderStats() {
    var el = document.getElementById("stats");
    if (!el) return;
    var items = [
      { n: stats.jobs_tracked != null ? stats.jobs_tracked : "—", l: "Jobs tracked" },
      { n: matches.length, l: "Eligible matches", key: true },
      { n: stats.paid_oss_shown != null ? stats.paid_oss_shown : ossItems.length, l: "Paid OSS opportunities" },
      { n: stats.remote_matches != null ? stats.remote_matches : "—", l: "Remote matches" },
      { n: stats.official_matches != null ? stats.official_matches : "—", l: "From official boards" },
      { n: (stats.sources_ok != null && stats.sources_total) ? (stats.sources_ok + "/" + stats.sources_total) : "—", l: "Sources reachable" }
    ];
    el.innerHTML = items.map(function (it) {
      return '<div class="stat' + (it.key ? ' key' : '') + '"><span class="v num">' + esc(it.n) + '</span><span class="lbl">' + esc(it.l) + "</span></div>";
    }).join("");
  }

  var OUT_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M7 7h10v10"/></svg>';
  var CHECK_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6L9 17l-5-5"/></svg>';
  var SAVE_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>';

  function renderProfile() {
    var el = document.getElementById("profile-panel");
    if (!el) return;
    var skills = Array.isArray(profile.skills) ? profile.skills : [];
    var shown = skills.slice(0, 20);
    var extra = skills.length - shown.length;
    var links = profile.links || {};
    var linkHtml = "";
    if (links.github) linkHtml += '<a href="' + escapeAttr(links.github) + '" target="_blank" rel="noopener noreferrer">GitHub ' + OUT_SVG + '</a>';
    if (links.linkedin) linkHtml += '<a href="' + escapeAttr(links.linkedin) + '" target="_blank" rel="noopener noreferrer">LinkedIn ' + OUT_SVG + '</a>';
    if (links.website) linkHtml += '<a href="' + escapeAttr(links.website) + '" target="_blank" rel="noopener noreferrer">Website ' + OUT_SVG + '</a>';
    var li = profile.linkedin || {};
    el.innerHTML =
      '<div>' +
        '<h2>' + esc(profile.name || "Your profile") + '</h2>' +
        '<p class="headline">' + esc(profile.headline || "") + (profile.location ? " · " + esc(profile.location) : "") + '</p>' +
        '<div class="section-label">Skills detected</div>' +
        '<div class="skill-list">' +
          (shown.length ? shown.map(function (s) { return '<span class="skill">' + esc(s) + '</span>'; }).join("") : '<span class="skill">No skills detected yet</span>') +
          (extra > 0 ? '<span class="skill">+' + extra + ' more</span>' : "") +
        '</div>' +
        (linkHtml ? '<div class="section-label">Links</div><div class="profile-links">' + linkHtml + '</div>' : "") +
      '</div>' +
      '<div>' +
        '<dl class="kv">' +
          '<dt>Projects</dt><dd>' + esc(profile.projects_count != null ? profile.projects_count : 0) + '</dd>' +
          '<dt>Top languages</dt><dd>' + esc((profile.top_languages || []).join(", ") || "—") + '</dd>' +
          '<dt>GitHub</dt><dd>' + esc(profile.github_status || "—") + '</dd>' +
          '<dt>LinkedIn</dt><dd>' + esc(li.note || li.status || "—") + '</dd>' +
          '<dt>Profile updated</dt><dd>' + esc(profile.updated_at ? fmtDate(profile.updated_at) : (DATA.generated_at ? fmtDate(DATA.generated_at) : "—")) + '</dd>' +
        '</dl>' +
        (stats.new_this_run ? '<div class="notice">' + esc(stats.new_this_run) + ' new job(s) discovered in the latest run.</div>' : "") +
      '</div>';
  }

  // ---------------- how it works ----------------
  function renderHow() {
    var wEl = document.getElementById("oss-weights");
    if (wEl) {
      var w = (ossData.settings || {}).weights || {};
      var names = { skill: "Skills", learning: "Learning", money: "Money", speed: "Speed", access: "Access" };
      var parts = Object.keys(names).filter(function (k) { return w[k] != null; }).map(function (k) {
        return '<span><b>' + names[k] + '</b> ' + Number(w[k]).toFixed(2) + '</span>';
      });
      wEl.innerHTML = parts.length ? parts.join("") : "";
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
      if (vBits.length) vEl.textContent = vBits.join(" · ") + ". Re-check official pages before applying.";
    }
  }

  function renderGateInfo() {
    var summary = document.getElementById("gate-summary");
    var detail = document.getElementById("gate-detail");
    if (!summary || !detail) return;
    var gateOn = eligibility.year_gate && eligibility.year_gate !== "off" && eligibility.year_of_study;
    var yLabel = eligibility.year_label || (eligibility.year_of_study ? eligibility.year_of_study + " year" : "Year");
    var yearFiltered = Number(stats.year_filtered_out || 0);
    var degreeFiltered = Number(stats.degree_filtered_out || 0);
    if (!gateOn) {
      summary.textContent = "Year gate off";
      detail.textContent = "No year-of-study filter is active. Year labels are shown when the posting states them.";
      return;
    }
    summary.textContent = "Year gate · " + yLabel + (eligibility.graduation_year ? ", graduating " + eligibility.graduation_year : "") +
      " — " + yearFiltered + " role" + (yearFiltered === 1 ? "" : "s") + " filtered";
    var text = "Roles that explicitly ask for final-year or pre-final-year students, 1st/3rd/4th-year-only students, " +
      "PhD/Master's/MBA-only students, or a graduating batch other than " + (eligibility.graduation_year || "yours") +
      " are rejected. Roles that do not state a year stay visible and are marked “Year not stated — verify”.";
    if (eligibility.degree_gate === "related") {
      text += " A degree gate also rejects roles that explicitly require a non-CS/IT degree (" + degreeFiltered + " filtered).";
    }
    text += " Prior internship/experience and CGPA cut-offs are shown as verify labels only, never as hard gates.";
    text += " “" + yLabel + " eligible” means the posting’s stated eligibility matches yours — not that you will be hired.";
    detail.textContent = text;
  }

  // ---------------- matches ----------------
  function searchOk(m) {
    var q = state.q.trim().toLowerCase();
    if (!q) return true;
    var b = m.breakdown || {};
    var hay = [m.title, m.company, m.companyRaw, m.location, m.source, m.yearLabel, m.yearReason, m.yearEvidence,
      (m.caveats || []).join(" "), (m.reasons || []).join(" "), (b.matched_skills || []).join(" "), (m.gaps || []).join(" ")].join(" ").toLowerCase();
    return q.split(/\s+/).every(function (t) { return hay.indexOf(t) !== -1; });
  }
  function filterOk(m, f) {
    switch (f || state.filter) {
      case "year_eligible": return m.yearFit === "eligible";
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
    var defs = [{ k: "all", label: "All" }];
    if (eligibility.year_of_study && eligibility.year_gate !== "off") {
      defs.push({ k: "year_eligible", label: (eligibility.year_label || "Year") + " eligible" });
    }
    defs.push({ k: "remote", label: "Remote" }, { k: "official", label: "Official boards" },
      { k: "reputed", label: "Reputed" }, { k: "paid", label: "Paid stated" }, { k: "saved", label: "Saved" });
    el.innerHTML = defs.map(function (d) {
      var n = d.k === "all" ? base.length : base.filter(function (m) { return filterOk(m, d.k); }).length;
      var active = state.filter === d.k;
      return '<button type="button" data-filter="' + d.k + '" class="filter' + (active ? " active" : "") + '" aria-pressed="' + active + '">' +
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

  function bar(label, value, lead) {
    var p = pct(value);
    return '<div class="bar-row"><span>' + esc(label) + '</span><span class="bar-track"><span class="bar-fill' + (lead ? ' lead' : '') + '" style="width:' + p + '%"></span></span><span class="val">' + p + '</span></div>';
  }

  function saveBtn(id) {
    var on = saved.has(String(id));
    return '<button type="button" class="save-btn' + (on ? " on" : "") + '" data-save="' + escapeAttr(id) + '" aria-pressed="' + on + '">' +
      SAVE_SVG + (on ? "Saved" : "Save") + "</button>";
  }

  function yearStamp(m) {
    if (m.yearFit === "eligible") {
      return '<span class="stamp" title="' + escapeAttr(m.yearReason || m.yearEvidence || "") + '">' + CHECK_SVG + esc(m.yearLabel || "2nd year eligible") + '</span>';
    }
    if (m.yearFit === "unstated") {
      return '<span class="year-unstated"><span class="dash"></span>' + esc(m.yearLabel || "Year not stated — verify") + '</span>';
    }
    if (m.yearFit === "mismatch") {
      return '<span class="year-unstated warn"><span class="dash"></span>' + esc(m.yearLabel || "Year mismatch — verify") + '</span>';
    }
    return "";
  }

  function renderCard(m) {
    var b = m.breakdown || {};
    var score = Math.round(Number(m.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var tierLabel = m.tier === "official" ? "Official board" : (m.tier === "curated" ? "Curated board" : "Aggregator");
    var metaBits = [];
    metaBits.push(m.remote ? "Remote" : "On-site / hybrid");
    if (m.location && !(m.remote && String(m.location).toLowerCase() === "remote")) metaBits.push(m.location);
    metaBits.push(tierLabel);
    if (m.pay === "paid") metaBits.push("Paid signal");
    else if (m.pay === "unpaid") metaBits.push("Unpaid");
    else metaBits.push("Pay not stated");

    var plain = [], warns = [];
    (m.reasons || []).forEach(function (r) {
      var s = String(r);
      if (s.charAt(0) === "⚠") {
        var w = s.replace(/^⚠\s*/, "");
        if (w && warns.indexOf(w) === -1) warns.push(w);
      } else if (s) {
        plain.push(s);
      }
    });
    (m.caveats || []).forEach(function (c) {
      var s = String(c || "").trim();
      if (s && warns.indexOf(s) === -1) warns.push(s);
    });
    var visiblePlain = plain.slice(0, 4), extraPlain = plain.slice(4);
    var reasonHtml =
      visiblePlain.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") +
      warns.map(function (r) { return '<li class="warn">' + esc(r) + '</li>'; }).join("");

    var gaps = (m.gaps || []);
    var gapHtml = gaps.length
      ? '<p class="detail-note"><span class="lbl">Also asks for (your gaps):</span> ' + esc(gaps.join(", ")) + '</p>'
      : "";

    var matched = (b.matched_skills || []);
    var bars =
      bar("Skill overlap", b.skill, true) +
      bar("Semantic fit", b.semantic) +
      bar("Role match", b.role) +
      bar("Source trust", b.trust) +
      bar("Reputation", b.reputation) +
      bar("Freshness", b.freshness);
    var yearNote = (m.yearReason || m.yearEvidence)
      ? '<p class="detail-note"><span class="lbl">Year check:</span> ' + esc(m.yearReason || "") +
        (m.yearEvidence ? ' — “' + esc(m.yearEvidence) + '”' : "") + '</p>'
      : "";
    var priorNote = b.prior_experience_evidence
      ? '<p class="detail-note"><span class="lbl">Prior experience evidence:</span> “' + esc(b.prior_experience_evidence) + '”</p>'
      : "";
    var cgpaNote = b.cgpa_cutoff_evidence
      ? '<p class="detail-note"><span class="lbl">CGPA cut-off evidence:</span> “' + esc(b.cgpa_cutoff_evidence) + '”</p>'
      : "";
    var details =
      '<details class="more"><summary>Score breakdown and caveats</summary>' +
        '<div class="bars">' + bars + '</div>' +
        '<p class="detail-note"><span class="lbl">Semantic engine:</span> ' + esc(b.semantic_backend || "tfidf") +
          (b.canonical_company ? ' · <span class="lbl">Reputation:</span> ' + esc(b.reputation_label || "") : "") + '</p>' +
        yearNote + priorNote + cgpaNote +
        (matched.length ? '<p class="detail-note"><span class="lbl">Your skills found in this posting:</span> ' + esc(matched.join(", ")) + '</p>' : "") +
        (extraPlain.length ? '<ul class="reasons">' + extraPlain.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") + '</ul>' : "") +
        gapHtml +
        '<p class="detail-note"><span class="lbl">Source:</span> ' + esc(m.source || "") + '</p>' +
      '</details>';

    var note = b.llm_note ? '<p class="note">' + esc(b.llm_note) + '</p>' : "";
    var salary = (m.salary && /\d/.test(String(m.salary))) ? '<p class="pay-line"><strong>Pay</strong> ' + esc(m.salary) + '</p>' : "";
    var applyUrl = m.url || "";
    var postedHtml = '<span class="posted">' + (m.posted ? "Posted " + esc(fmtDate(m.posted)) : (m.firstSeen ? "Added " + esc(fmtDate(m.firstSeen)) : "")) + '</span>';

    return '<article class="row" data-uid="' + escapeAttr(m.uid || "") + '">' +
      '<div><button type="button" class="score ' + scoreCls + '" data-why title="Open the score breakdown"><span class="n">' + score + '</span><span class="l">match</span></button></div>' +
      '<div class="row-main">' +
        '<div class="title-line"><h3><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(m.title || "Untitled role") + '</a></h3></div>' +
        '<p class="byline"><span class="org">' + esc(m.company || "") + '</span><span class="sep">·</span>' + sepLine(metaBits) + '</p>' +
        '<div class="stamp-row">' + yearStamp(m) + '</div>' +
        salary +
        '<ul class="reasons">' + reasonHtml + '</ul>' +
        note + details +
      '</div>' +
      '<div class="row-side">' + postedHtml +
        '<div class="side-actions">' + saveBtn(m.uid) +
          (applyUrl ? '<a class="view-link" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">View role ' + OUT_SVG + '</a>' : "") +
        '</div>' +
      '</div>' +
    '</article>';
  }

  function emptyMessage(hasQuery) {
    if (state.filter === "saved") return "Nothing saved yet — select Save on a role to keep it here.";
    if (hasQuery) return 'No matches for “' + esc(state.q.trim()) + '” — clear the search or switch filters.';
    return 'No matches yet. Run <span class="mono">python -X utf8 -m internship_agent run</span> to fetch and score internships.';
  }

  function render() {
    var list = sortedMatches();
    var box = document.getElementById("matches");
    var empty = document.getElementById("empty");
    var count = document.getElementById("count");
    if (count) {
      var bits = ["Showing " + list.length + " of " + matches.length + " eligible"];
      if (eligibility.year_of_study && eligibility.year_gate !== "off") {
        bits.push((stats.year_eligible_matches != null ? stats.year_eligible_matches : 0) + " " + (eligibility.year_label || "year") + " eligible");
      }
      if (stats.jobs_tracked != null) bits.push(stats.jobs_tracked + " jobs tracked");
      count.textContent = bits.join(" · ");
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
      (it.reasons || []).join(" "), (b.matched_skills || []).join(" "), (it.requirements || []).join(" ")].join(" ").toLowerCase();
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
    var html = '<button type="button" data-oss-filter="all" class="filter' + (ossState.filter === "all" ? " active" : "") + '" aria-pressed="' + (ossState.filter === "all") + '">All <span class="cnt">' + base.length + "</span></button>";
    Object.keys(counts).forEach(function (k) {
      var label = ossKindLabel(ossItems.filter(function (it) { return it.kind === k; })[0]);
      var active = ossState.filter === k;
      html += '<button type="button" data-oss-filter="' + esc(k) + '" class="filter' + (active ? " active" : "") + '" aria-pressed="' + active + '">' +
        esc(label) + ' <span class="cnt">' + counts[k] + "</span></button>";
    });
    var savedN = base.filter(function (it) { return saved.has(String(it.id)); }).length;
    var savedActive = ossState.filter === "saved";
    html += '<button type="button" data-oss-filter="saved" class="filter' + (savedActive ? " active" : "") + '" aria-pressed="' + savedActive + '">Saved <span class="cnt">' + savedN + "</span></button>";
    el.innerHTML = html;
  }

  function renderOssCard(it) {
    var b = it.breakdown || {};
    var score = Math.round(Number(it.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var payKind = String(it.pay_kind || "varies");
    var metaBits = [ossKindLabel(it), PAY_LABELS[payKind] || "Pay varies — verify"];
    if (it.live) metaBits.push("Live bounty");
    if (it.remote) metaBits.push("Remote");
    if (it.india_eligible === "conditional") metaBits.push("Eligibility conditional");
    else if (it.india_eligible === "check") metaBits.push("Check India/payout eligibility");
    if (it.competition) metaBits.push(it.competition + " solvers competing");
    if (it.deadline_text) metaBits.push(it.deadline_text);
    else if (it.deadline) metaBits.push("Due " + fmtDate(it.deadline));

    var figAmt = Number(it.pay_usd_est);
    var figHtml = figAmt > 0
      ? '<div class="payfig"><span class="fig">' + esc(money(figAmt)) + '</span><span class="figlbl">' + esc(PAY_LABELS[payKind] || "Pay varies") + '</span></div>'
      : "";
    var payHtml = (!figHtml && it.pay_text) ? '<p class="pay-text">' + esc(it.pay_text) + '</p>' : "";
    var when = it.timeline || it.weekly_hours || "";
    var whenHtml = when ? '<p class="pay-text">' + esc(when) + '</p>' : "";

    var plain = [], warns = [];
    (it.reasons || []).forEach(function (r) {
      var s = String(r);
      if (/^(?:Time gate:|Eligibility gate:|Deadline has passed)/.test(s)) warns.push(s);
      else if (s) plain.push(s);
    });
    var visiblePlain = plain.slice(0, 2), extraPlain = plain.slice(2);
    var reasonHtml =
      visiblePlain.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") +
      warns.map(function (r) { return '<li class="warn">' + esc(r) + '</li>'; }).join("");

    var requirements = it.requirements || [];
    var gaps = (it.gaps || []);
    var gapHtml = gaps.length
      ? '<p class="detail-note"><span class="lbl">Also mentions (your gaps):</span> ' + esc(gaps.join(", ")) + '</p>'
      : "";
    var matched = (b.matched_skills || []);
    var matchedLearning = (b.matched_learning || []);
    var bars =
      bar("Skill fit", b.skill, true) +
      bar("Learning fit", b.learning) +
      bar("Money fit", b.money) +
      bar("Speed fit", b.speed) +
      bar("Access fit", b.access);
    var details =
      '<details class="more"><summary>Fit breakdown and payout caveats</summary>' +
        '<div class="bars">' + bars + '</div>' +
        (matched.length ? '<p class="detail-note"><span class="lbl">Your skills found here:</span> ' + esc(matched.join(", ")) + '</p>' : "") +
        (matchedLearning.length ? '<p class="detail-note"><span class="lbl">Learning goals covered:</span> ' + esc(matchedLearning.join(", ")) + '</p>' : "") +
        (b.multiplier != null && Number(b.multiplier) < 1 ? '<p class="detail-note"><span class="lbl">Fit adjustment:</span> ×' + esc(b.multiplier) + (b.raw_score != null ? ' (raw ' + esc(b.raw_score) + ')' : '') + '</p>' : "") +
        (it.pay_text ? '<p class="detail-note"><span class="lbl">Pay:</span> ' + esc(it.pay_text) + '</p>' : "") +
        (requirements.length ? '<ul class="reasons">' + requirements.map(function (r) { return '<li class="warn">' + esc(r) + '</li>'; }).join("") + '</ul>' : "") +
        (extraPlain.length ? '<ul class="reasons">' + extraPlain.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") + '</ul>' : "") +
        gapHtml +
        '<p class="detail-note"><span class="lbl">Source:</span> ' + esc(it.source || "curated") + (it.verified_on ? ' · facts verified ' + esc(it.verified_on) : "") + '</p>' +
      '</details>';

    var applyUrl = it.apply_url || it.url || "";
    var sideStatus = it.status === "upcoming" ? "Upcoming" : it.status === "rolling" ? "Rolling" :
      (it.status === "closing_soon" && it.days_left != null ? "Closes in " + it.days_left + " day(s)" :
      (it.status === "tba" ? "Dates TBA" : "Open now"));

    return '<article class="row" data-uid="' + escapeAttr(it.id || "") + '">' +
      '<div><button type="button" class="score ' + scoreCls + '" data-why title="Open the fit breakdown"><span class="n">' + score + '</span><span class="l">fit</span></button></div>' +
      '<div class="row-main">' +
        '<div class="title-line"><h3><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(it.title || "Opportunity") + '</a></h3><span class="org">' + esc(it.org || "") + '</span></div>' +
        '<div class="oss-meta">' + sepLine(metaBits) + '</div>' +
        figHtml + payHtml + whenHtml +
        '<ul class="reasons">' + reasonHtml + '</ul>' +
        details +
      '</div>' +
      '<div class="row-side"><span class="posted">' + esc(sideStatus) + '</span>' +
        '<div class="side-actions">' + saveBtn(it.id) +
          (applyUrl ? '<a class="view-link" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">Open ' + OUT_SVG + '</a>' : "") +
        '</div>' +
      '</div>' +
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
      if (state.q.trim()) empty.innerHTML = 'No opportunities for “' + esc(state.q.trim()) + '” — clear the search or switch filters.';
      else if (ossState.filter === "saved") empty.innerHTML = "Nothing saved yet — select Save on an opportunity to keep it here.";
      else empty.innerHTML = 'No paid open-source opportunities yet. Run <span class="mono">python -X utf8 -m internship_agent oss</span> to refresh.';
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
      return '<a href="' + escapeAttr(l.url) + '" target="_blank" rel="noopener noreferrer">' + esc(l.name) + ' ' + OUT_SVG + '</a>';
    }).join("");
    var count = document.getElementById("career-count");
    if (count) count.textContent = links.length + " link" + (links.length === 1 ? "" : "s");
  }

  function renderFooter() {
    var el = document.getElementById("footer");
    if (!el) return;
    var failed = (DATA.sources_failed || []);
    var failedHtml = failed.length
      ? '<p>Unreachable sources this run: ' + esc(failed.slice(0, 12).map(function (f) { return f.source; }).join(", ")) + (failed.length > 12 ? " …" : "") + '</p>'
      : "";
    el.innerHTML =
      "<p><strong>Verify before you apply.</strong> Scores are heuristic rankings, not guarantees. Always open the posting on the company’s official careers page. <strong>Never pay any fee</strong> for an internship (registration, training, kit, deposit) and never share Aadhaar/PAN/bank details before a written offer.</p>" +
      '<p>Generated ' + esc(DATA.generated_at ? fmtDate(DATA.generated_at) : "") + ' · Pipeline: GitHub + LinkedIn profile → official ATS boards and free feeds → eligibility gates + TF-IDF similarity + scam filtering → static page. No paid services, no external trackers.</p>' +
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

  // score opens the breakdown; save buttons shortlist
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
    var links = document.querySelectorAll(".top-nav a");
    if (!links.length || !("IntersectionObserver" in window)) return;
    var byId = {};
    each(links, function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var ids = ["matches-section", "paid-oss-section", "careers-section", "how-section"];
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        each(links, function (a) { a.classList.remove("current"); });
        var href = en.target.id === "matches-section" ? "matches" : en.target.id;
        var a = byId[href] || byId[en.target.id];
        if (a) a.classList.add("current");
      });
    }, { rootMargin: "-25% 0px -60% 0px" });
    ids.forEach(function (id) {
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
  renderGateInfo();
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
