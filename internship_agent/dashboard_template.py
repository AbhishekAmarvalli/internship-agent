"""Static, self-contained dashboard template (no external assets or CDNs)."""

INDEX_HTML = r"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#12110f">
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

  /* Calm dashboard: Newsreader headings, Inter interface, warm neutrals, one vermilion accent. */
  :root {
    --font-display: "Newsreader", Georgia, "Times New Roman", serif;
    --font-body: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif;
    --bg: #f7f6f2; --surface: #ffffff; --surface-2: #f1efe9;
    --ink: #161513; --ink-2: #55514b; --muted: #7a756d;
    --line: rgba(20, 19, 18, .10); --line-strong: rgba(20, 19, 18, .18);
    --accent: #b3441f; --accent-ink: #ffffff; --accent-soft: #f7e8e0;
    --danger: #9a3b2e; --warn: #8a6218; --warn-bg: #f6eedf;
    --radius: 12px; --ctl: 8px; --tag: 6px;
    --ease: cubic-bezier(.22, 1, .36, 1);
  }
  [data-theme="dark"] {
    --bg: #12110f; --surface: #1a1916; --surface-2: #22201c;
    --ink: #f0ece3; --ink-2: #b8b1a6; --muted: #8d867b;
    --line: rgba(240, 236, 227, .09); --line-strong: rgba(240, 236, 227, .18);
    --accent: #ee9f7c; --accent-ink: #2d1308; --accent-soft: #2b1e18;
    --danger: #e08b7c; --warn: #d8b46a; --warn-bg: #2a2417;
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: var(--font-body); font-size: 14px; line-height: 1.55;
    -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility;
  }
  a { color: inherit; text-decoration: none; }
  a:hover { color: var(--accent); }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  button, select, input { font: inherit; color: inherit; }
  button { cursor: pointer; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; }
  .ico { width: 18px; height: 18px; flex: none; stroke-width: 1.5; }
  .ico-sm { width: 16px; height: 16px; }
  .num, .n, .fig, .cnt, .val { font-variant-numeric: tabular-nums; }
  .hidden { display: none !important; }
  .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }

  /* App shell */
  .app { display: grid; grid-template-columns: 248px minmax(0, 1fr); min-height: 100vh; }
  .sidebar {
    position: sticky; top: 0; height: 100vh; min-width: 0; display: flex; flex-direction: column;
    padding: 24px 16px; background: var(--surface); border-right: 1px solid var(--line);
  }
  .brand { display: flex; align-items: center; gap: 10px; padding: 0 8px 24px; }
  .brand-mark { width: 28px; height: 28px; display: grid; place-items: center; border: 1px solid var(--line-strong); border-radius: 8px; color: var(--accent); }
  .brand-mark .ico { width: 16px; height: 16px; }
  .brand-name { display: block; font-size: 15px; font-weight: 600; letter-spacing: -.01em; line-height: 1.2; }
  .brand-sub { display: block; margin-top: 2px; font-size: 11px; color: var(--muted); }
  .nav { display: flex; flex-direction: column; gap: 4px; }
  .nav-label { margin: 24px 12px 8px; font-size: 11px; color: var(--muted); }
  .nav-item {
    display: flex; align-items: center; gap: 10px; width: 100%; height: 40px; padding: 0 12px;
    border: 0; border-radius: var(--ctl); background: transparent; color: var(--ink-2);
    font-size: 13px; text-align: left; transition: background-color .15s var(--ease), color .15s var(--ease);
  }
  .nav-item:hover { background: var(--surface-2); color: var(--ink); }
  .nav-item.current { background: var(--surface-2); color: var(--ink); font-weight: 500; }
  .nav-item.current .ico { color: var(--accent); }
  .nav-item .ico { color: var(--muted); }
  .nav-count { margin-left: auto; font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .nav-item.current .nav-count { color: var(--ink-2); }
  .sidebar-foot { margin-top: auto; padding: 16px 8px 0; border-top: 1px solid var(--line); }
  .side-label { display: block; margin-bottom: 6px; font-size: 11px; color: var(--muted); }
  .side-elig { font-size: 13px; font-weight: 500; line-height: 1.35; }
  .side-elig-sub { margin-top: 4px; font-size: 12px; color: var(--muted); line-height: 1.4; }

  .main { min-width: 0; display: flex; flex-direction: column; }
  .topbar {
    position: sticky; top: 0; z-index: 10; display: flex; align-items: center; justify-content: space-between;
    gap: 24px; min-height: 64px; padding: 12px 40px; background: var(--bg); border-bottom: 1px solid var(--line);
  }
  .topbar h1 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 24px; line-height: 1.2; letter-spacing: -.01em; }
  .topbar-actions { display: flex; align-items: center; gap: 16px; flex: 1; justify-content: flex-end; }
  .search { position: relative; flex: 1 1 220px; max-width: 320px; min-width: 160px; }
  .search .s-ico { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); color: var(--muted); pointer-events: none; width: 16px; height: 16px; }
  .search input {
    width: 100%; height: 36px; padding: 0 36px 0 36px; border: 1px solid var(--line-strong);
    border-radius: var(--ctl); background: var(--surface); font-size: 13px; outline: none;
  }
  .search input::placeholder { color: var(--muted); }
  .search input:focus { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
  .search .clear { position: absolute; right: 4px; top: 50%; transform: translateY(-50%); width: 28px; height: 28px; display: flex; align-items: center; justify-content: center; border: 0; background: transparent; border-radius: 6px; color: var(--muted); }
  .search .clear:hover { background: var(--surface-2); color: var(--ink); }
  .updated { color: var(--muted); font-size: 12px; white-space: nowrap; }
  .theme-btn { display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px; border: 1px solid var(--line); border-radius: var(--ctl); background: transparent; color: var(--ink-2); font-size: 12px; white-space: nowrap; }
  .theme-btn:hover { border-color: var(--line-strong); color: var(--ink); background: var(--surface); }
  .theme-btn .ico { width: 14px; height: 14px; color: var(--muted); }

  .content { width: 100%; max-width: 1320px; margin: 0 auto; padding: 32px 40px 48px; }
  .view { display: none; }
  .view.active { display: block; animation: viewIn .18s var(--ease); }
  @keyframes viewIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }

  /* Shared pieces */
  .context { margin: 0 0 4px; font-size: 12px; color: var(--muted); }
  .view-lede { margin: 0; color: var(--ink-2); font-size: 14px; max-width: 68ch; }
  .view-head { margin-bottom: 24px; }
  .view-head .view-lede { margin-top: 6px; }
  .panel { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 24px; }
  .panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; margin-bottom: 16px; }
  .panel-head h2 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 20px; line-height: 1.25; letter-spacing: -.005em; }
  .panel-meta { color: var(--muted); font-size: 12px; }
  .panel-note { margin: 12px 0 0; color: var(--muted); font-size: 12px; line-height: 1.55; }
  .text-link { border: 0; background: none; padding: 0; color: var(--accent); font-size: 12px; }
  .text-link:hover { text-decoration: underline; text-underline-offset: 3px; }
  .tag { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border: 1px solid var(--line); border-radius: var(--tag); background: transparent; color: var(--ink-2); font-size: 11px; line-height: 1.4; white-space: nowrap; }
  .tag.accent { border-color: var(--accent); color: var(--accent); }
  .tag.warn { border-color: var(--warn); color: var(--warn); }
  .tag .ico { width: 12px; height: 12px; }
  .chip-row { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip { display: inline-flex; align-items: center; padding: 3px 8px; border-radius: var(--tag); background: var(--surface-2); color: var(--ink-2); font-size: 11px; line-height: 1.4; }
  .empty { margin-top: 16px; padding: 28px 24px; border: 1px dashed var(--line-strong); border-radius: var(--radius); color: var(--muted); font-size: 13px; text-align: center; }

  /* Overview */
  .stats { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 16px; margin: 24px 0; }
  .stat { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px 24px; min-width: 0; }
  .stat .v { display: block; font-family: var(--font-display); font-size: 32px; font-weight: 500; line-height: 1.05; letter-spacing: -.01em; }
  .stat .lbl { display: block; margin-top: 8px; font-size: 12px; color: var(--muted); line-height: 1.3; }
  .stat.key .v { color: var(--accent); }
  .overview-grid { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(280px, .9fr); gap: 24px; align-items: start; }
  .overview-stack { display: grid; gap: 24px; }
  .mini-list { display: grid; gap: 4px; }
  .mini-row { display: flex; align-items: center; gap: 16px; padding: 12px 8px; margin: 0 -8px; border-radius: var(--ctl); transition: background-color .15s var(--ease); }
  .mini-row:hover { background: var(--surface-2); color: inherit; }
  .mini-main { min-width: 0; flex: 1; }
  .mini-title { display: block; font-size: 14px; font-weight: 500; line-height: 1.35; overflow-wrap: anywhere; }
  .mini-sub { display: block; margin-top: 2px; color: var(--muted); font-size: 12px; line-height: 1.4; }
  .mini-side { display: flex; align-items: center; gap: 12px; flex: none; }
  .mini-score { min-width: 28px; text-align: right; font-size: 15px; font-weight: 500; font-variant-numeric: tabular-nums; }
  .mini-empty { padding: 12px 0; color: var(--muted); font-size: 13px; }
  .profile-name { margin: 0; font-size: 16px; font-weight: 500; line-height: 1.3; }
  .profile-headline { margin: 4px 0 16px; color: var(--muted); font-size: 12px; line-height: 1.5; }
  .profile-links { display: flex; flex-wrap: wrap; gap: 8px 16px; margin-top: 16px; font-size: 12px; }
  .profile-links a { display: inline-flex; align-items: center; gap: 4px; color: var(--accent); }
  .profile-links .ico { width: 12px; height: 12px; }
  .info-list { display: grid; gap: 10px; margin: 0; }
  .info-row { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; font-size: 13px; }
  .info-row dt { color: var(--muted); margin: 0; }
  .info-row dd { margin: 0; color: var(--ink); text-align: right; }

  /* List controls */
  .list-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 16px; }
  .control { display: inline-flex; align-items: center; gap: 8px; color: var(--muted); font-size: 12px; white-space: nowrap; }
  .control select { height: 36px; padding: 0 28px 0 10px; border: 1px solid var(--line-strong); border-radius: var(--ctl); background: var(--surface); color: var(--ink); font-size: 12px; }
  .list-count { margin-left: auto; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
  .gate-info { margin: 0 0 20px; color: var(--muted); font-size: 12px; }
  .gate-info summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 6px; }
  .gate-info summary::-webkit-details-marker { display: none; }
  .gate-info summary::before { content: "+"; display: inline-block; width: 10px; color: var(--muted); }
  .gate-info[open] summary::before { content: "–"; }
  .gate-info p { margin: 8px 0 0; max-width: 78ch; line-height: 1.6; }

  /* Cards */
  .card-list { display: grid; gap: 16px; }
  .card-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; }
  .card {
    background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
    padding: 24px; min-width: 0;
  }
  .card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
  .card-title { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 20px; line-height: 1.3; letter-spacing: -.005em; overflow-wrap: anywhere; }
  .card-title a:hover { color: var(--accent); }
  .card-sub { margin: 4px 0 0; color: var(--muted); font-size: 12px; line-height: 1.45; }
  .card-sub .sep { margin: 0 6px; color: var(--line-strong); }
  .score-btn { display: flex; flex-direction: column; align-items: center; justify-content: center; flex: none; min-width: 56px; padding: 6px 8px; border: 1px solid var(--line); border-radius: var(--ctl); background: transparent; color: var(--ink); }
  .score-btn:hover { border-color: var(--line-strong); background: var(--surface-2); }
  .score-btn .n { font-size: 20px; font-weight: 500; line-height: 1.1; letter-spacing: -.01em; }
  .score-btn .l { margin-top: 2px; font-size: 11px; color: var(--muted); }
  .score-btn.high .n { color: var(--accent); }
  .score-btn.mid .n { color: var(--warn); }
  .card-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 14px; }
  .card-pay { margin: 12px 0 0; color: var(--ink-2); font-size: 13px; }
  .card-pay strong { font-weight: 500; color: var(--ink); }
  .card-skills { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 12px; }
  .card-skills .lbl { margin-right: 2px; color: var(--muted); font-size: 11px; }
  .card-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; margin-top: 20px; }
  .card-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; height: 34px; padding: 0 12px; border: 1px solid var(--line-strong); border-radius: var(--ctl); background: transparent; color: var(--ink-2); font-size: 12px; white-space: nowrap; transition: background-color .15s var(--ease), border-color .15s var(--ease), color .15s var(--ease); }
  .btn:hover { border-color: var(--line-strong); background: var(--surface-2); color: var(--ink); }
  .btn .ico { width: 14px; height: 14px; }
  .btn.primary { border-color: var(--ink); background: var(--ink); color: var(--bg); }
  .btn.primary:hover { opacity: .9; color: var(--bg); }
  .btn.on { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  .posted { color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }
  details.more { margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line); }
  details.more > summary { cursor: pointer; list-style: none; display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-size: 12px; }
  details.more > summary::-webkit-details-marker { display: none; }
  details.more > summary::before { content: "+"; display: inline-block; width: 10px; }
  details.more[open] > summary::before { content: "–"; }
  details.more > summary:hover { color: var(--ink); }
  .bars { margin: 14px 0 4px; max-width: 420px; display: grid; gap: 8px; }
  .bar-row { display: grid; grid-template-columns: 100px minmax(0, 1fr) 34px; gap: 8px; align-items: center; font-size: 11px; color: var(--muted); }
  .bar-track { height: 4px; border-radius: 2px; background: var(--surface-2); overflow: hidden; }
  .bar-fill { display: block; height: 100%; border-radius: 2px; background: var(--ink); opacity: .32; }
  .bar-fill.lead { background: var(--accent); opacity: 1; }
  .bar-row .val { text-align: right; }
  .detail-note { margin: 8px 0 0; font-size: 12px; color: var(--muted); line-height: 1.55; max-width: 72ch; overflow-wrap: anywhere; }
  .detail-note .lbl { color: var(--ink-2); }
  .reasons { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 6px; font-size: 12px; color: var(--ink-2); line-height: 1.5; }
  .reasons li { position: relative; padding-left: 14px; }
  .reasons li::before { content: ""; position: absolute; left: 0; top: .65em; width: 5px; height: 1px; background: var(--muted); opacity: .75; }
  .reasons li.warn { color: var(--warn); }
  .reasons li.warn::before { background: var(--warn); opacity: 1; }
  .note { margin: 12px 0 0; padding: 10px 12px; border-left: 2px solid var(--accent); background: var(--surface-2); border-radius: 0 var(--tag) var(--tag) 0; font-size: 12px; color: var(--ink-2); }

  /* Paid OSS */
  .payfig { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 8px; margin-top: 14px; }
  .payfig .fig { font-family: var(--font-display); font-size: 24px; font-weight: 500; line-height: 1.1; letter-spacing: -.01em; }
  .payfig .figlbl { color: var(--muted); font-size: 11px; }
  .pay-text { margin: 8px 0 0; color: var(--ink-2); font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
  .oss-facts { margin: 12px 0 0; color: var(--muted); font-size: 12px; line-height: 1.55; overflow-wrap: anywhere; }
  .oss-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
  .oss-inr { margin: 4px 0 0; color: var(--muted); font-size: 11.5px; line-height: 1.5; }
  .oss-caveats { margin: 10px 0 0; padding: 10px 12px; border-left: 2px solid var(--warn); background: var(--surface-2); border-radius: 0 var(--tag) var(--tag) 0; color: var(--warn); font-size: 12px; line-height: 1.55; }
  .oss-caveats ul { margin: 0; padding-left: 16px; }
  .inv-panel { margin-top: 32px; padding-top: 26px; border-top: 1px solid var(--line); }
  .inv-head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
  .inv-head h2 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 24px; line-height: 1.25; letter-spacing: -.005em; }
  .inv-lede { margin: 6px 0 0; max-width: 78ch; color: var(--ink-2); font-size: 13px; line-height: 1.55; }
  .inv-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .inv-controls { display: grid; grid-template-columns: repeat(4, minmax(150px, 1fr)); gap: 10px 12px; margin: 14px 0 10px; }
  .inv-controls label { display: flex; flex-direction: column; gap: 4px; color: var(--muted); font-size: 11px; }
  .inv-controls select, .inv-controls input { width: 100%; height: 34px; padding: 0 8px; border: 1px solid var(--line-strong); border-radius: var(--ctl); background: var(--surface); color: var(--ink); font-size: 12px; }
  .table-wrap { overflow-x: auto; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
  table.inv { width: 100%; min-width: 1180px; border-collapse: collapse; font-size: 12px; }
  table.inv th { padding: 10px; text-align: left; font-size: 10.5px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); background: var(--surface-2); border-bottom: 1px solid var(--line); white-space: nowrap; }
  table.inv td { padding: 10px; vertical-align: top; border-bottom: 1px solid var(--line); color: var(--ink-2); line-height: 1.45; }
  table.inv tbody tr:last-child td { border-bottom: 0; }
  table.inv tbody tr:hover td { background: var(--surface-2); }
  .inv-title { display: block; margin-bottom: 2px; color: var(--ink); font-weight: 500; overflow-wrap: anywhere; }
  .inv-title a:hover { color: var(--accent); }
  .inv-sub { color: var(--muted); font-size: 11.5px; line-height: 1.45; overflow-wrap: anywhere; }
  .inv-reward { color: var(--ink); font-weight: 500; overflow-wrap: anywhere; }
  .inv-num { font-variant-numeric: tabular-nums; white-space: nowrap; }
  .inv-warn { color: var(--warn); }
  .inv-tags { display: flex; flex-wrap: wrap; gap: 4px; }
  .inv-tag { display: inline-flex; align-items: center; padding: 2px 6px; border: 1px solid var(--line); border-radius: var(--tag); font-size: 10.5px; color: var(--ink-2); white-space: nowrap; }
  .inv-tag.warn { border-color: var(--warn); color: var(--warn); }
  .inv-empty { padding: 24px 16px; text-align: center; color: var(--muted); font-size: 13px; }
  .inv-pager { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin-top: 12px; }
  .inv-pager .pages { color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
  .status-select { max-width: 132px; height: 30px; padding: 0 6px; border: 1px solid var(--line-strong); border-radius: 6px; background: var(--surface); color: var(--ink); font-size: 11px; }
  .status-select.wide { width: 100%; max-width: none; }
  .status-inline { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-size: 11px; white-space: nowrap; }
  .fx-note { margin: 6px 0 0; color: var(--muted); font-size: 11.5px; line-height: 1.55; }
  .btn[disabled] { opacity: .45; cursor: not-allowed; }
  .btn.pressed { border-color: var(--accent); color: var(--accent); }
  .modal-overlay { position: fixed; inset: 0; z-index: 60; display: flex; align-items: center; justify-content: center; padding: 20px; background: rgba(10, 9, 8, .56); }
  .modal-overlay.hidden { display: none; }
  .modal-card { width: min(720px, 100%); max-height: 88vh; overflow: auto; padding: 22px; background: var(--surface); border: 1px solid var(--line-strong); border-radius: var(--radius); box-shadow: 0 20px 60px rgba(0, 0, 0, .28); }
  .modal-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 8px; }
  .modal-head h3 { margin: 0; font-family: var(--font-display); font-weight: 500; font-size: 20px; line-height: 1.3; }
  .draft-box textarea { width: 100%; min-height: 190px; margin-top: 10px; padding: 10px; resize: vertical; border: 1px solid var(--line-strong); border-radius: 8px; background: var(--surface-2); color: var(--ink); font: 12.5px/1.55 var(--font-body, inherit); }
  .draft-box .draft-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; }
  .draft-box .copy-note { color: var(--muted); font-size: 11.5px; }

  /* Hackathons */
  .hack-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 16px; }
  .hack-summary .lbl { color: var(--muted); font-size: 12px; margin-right: 2px; }
  .chip-btn { border: 1px solid var(--line); background: var(--surface); cursor: pointer; transition: border-color .15s var(--ease), background-color .15s var(--ease), color .15s var(--ease); }
  .chip-btn:hover { border-color: var(--line-strong); color: var(--ink); }
  .chip-btn.on { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
  .hack-line { margin: 10px 0 0; color: var(--ink-2); font-size: 12px; line-height: 1.55; overflow-wrap: anywhere; }
  .hack-line strong { font-weight: 500; color: var(--ink); margin-right: 6px; }
  .hack-prize { margin: 12px 0 0; padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm, 8px); background: var(--surface-2); color: var(--ink); font-family: var(--font-display); font-size: 15px; font-weight: 500; line-height: 1.4; overflow-wrap: anywhere; }
  .hack-prize .lbl { display: block; margin-bottom: 2px; font-family: var(--font-body, inherit); font-size: 10px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
  .hack-hidden-note { flex-basis: 100%; margin: 2px 0 0; color: var(--muted); font-size: 11.5px; line-height: 1.5; }
  .hack-desc { margin: 10px 0 0; color: var(--ink-2); font-size: 12px; line-height: 1.55; overflow-wrap: anywhere; }

  /* Career pages */
  .link-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  .link-card { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 16px 20px; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); font-size: 13px; font-weight: 500; transition: border-color .15s var(--ease), background-color .15s var(--ease); }
  .link-card:hover { border-color: var(--line-strong); background: var(--surface-2); color: var(--ink); }
  .link-card .ico { color: var(--muted); width: 16px; height: 16px; }

  /* How it works */
  .how-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 24px; align-items: start; }
  .how-grid .panel.wide { grid-column: 1 / -1; }
  .how-grid h2 { margin: 0 0 12px; font-family: var(--font-display); font-weight: 500; font-size: 20px; line-height: 1.25; }
  .plain-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; color: var(--ink-2); font-size: 13px; line-height: 1.55; }
  .plain-list li { position: relative; padding-left: 14px; }
  .plain-list li::before { content: ""; position: absolute; left: 0; top: .7em; width: 5px; height: 1px; background: var(--muted); opacity: .75; }
  .plain-list strong { font-weight: 500; color: var(--ink); }
  .weights { display: flex; flex-wrap: wrap; gap: 8px 16px; margin: 0 0 14px; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
  .weights b { font-weight: 500; color: var(--ink); }

  /* Footer */
  .footer { margin-top: 40px; padding-top: 20px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12px; line-height: 1.6; }
  .footer p { margin: 0 0 6px; max-width: 90ch; }
  .footer strong { font-weight: 500; color: var(--ink-2); }

  @media (max-width: 1080px) {
    .overview-grid { grid-template-columns: 1fr; }
    .overview-stack { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
    .stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  }
  @media (max-width: 900px) {
    .app { grid-template-columns: 1fr; }
    .sidebar { position: static; height: auto; padding: 10px 12px; border-right: 0; border-bottom: 1px solid var(--line); background: var(--surface); gap: 6px; }
    .brand { padding: 0 4px; }
    .brand-sub { display: none; }
    .nav { flex-direction: row; flex-wrap: wrap; gap: 4px; padding-bottom: 2px; }
    .nav-item { flex: none; width: auto; height: 34px; padding: 0 9px; gap: 7px; font-size: 12px; white-space: nowrap; }
    .nav-count { font-size: 11px; }
    .nav-label, .sidebar-foot { display: none; }
    .topbar { position: static; flex-wrap: wrap; gap: 12px; padding: 16px; }
    .topbar-actions { flex: 1 1 100%; justify-content: flex-start; flex-wrap: wrap; gap: 12px; }
    .search { order: 3; flex: 1 1 100%; max-width: none; }
    .updated { margin-left: auto; }
    .content { padding: 20px 16px 40px; }
    .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 20px 0; }
    .stat { padding: 16px 20px; }
    .stat .v { font-size: 28px; }
    .overview-stack { grid-template-columns: 1fr; }
    .card-grid, .how-grid, .link-grid { grid-template-columns: 1fr; }
    .inv-controls { grid-template-columns: repeat(2, minmax(140px, 1fr)); }
    .how-grid .panel.wide { grid-column: auto; }
    .panel, .card { padding: 20px; }
    .list-count { flex-basis: 100%; margin-left: 0; }
  }
  @media (max-width: 520px) {
    .card-head { gap: 12px; }
    .card-title { font-size: 18px; }
    .score-btn { min-width: 50px; padding: 6px; }
    .score-btn .n { font-size: 18px; }
    .mini-row { align-items: flex-start; flex-wrap: wrap; gap: 8px 12px; }
    .mini-side { margin-left: auto; }
    .card-foot { align-items: flex-start; flex-direction: column; }
    .updated { display: none; }
  }
  @media (prefers-reduced-motion: reduce) {
    html { scroll-behavior: auto; }
    *, *::before, *::after { transition: none !important; animation: none !important; }
  }
</style>
</head>
<body>
<div class="app">
  <aside class="sidebar" aria-label="Dashboard navigation">
    <a class="brand" href="#v=overview" data-view="overview" aria-label="Internship Agent overview">
      <span class="brand-mark" aria-hidden="true">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M4 12h16M4 17h10"/></svg>
      </span>
      <span>
        <span class="brand-name">Internship Agent</span>
        <span class="brand-sub">Personal dashboard</span>
      </span>
    </a>
    <nav class="nav" aria-label="Views">
      <button type="button" class="nav-item current" data-view="overview" aria-current="page">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>
        <span>Overview</span>
      </button>
      <button type="button" class="nav-item" data-view="internships">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"/></svg>
        <span>Internships</span>
        <span class="nav-count" id="nav-match-count">0</span>
      </button>
      <button type="button" class="nav-item" data-view="oss">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 9l-4 3 4 3M16 9l4 3-4 3M13 5l-2 14"/></svg>
        <span>Paid open-source</span>
        <span class="nav-count" id="nav-oss-count">0</span>
      </button>
      <button type="button" class="nav-item" data-view="hackathons">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 21h8M12 17v4M7 4h10v4a5 5 0 0 1-10 0V4zM7 6H4a2 2 0 0 0 0 4h1.5M17 6h3a2 2 0 0 1 0 4h-1.5"/></svg>
        <span>Hackathons</span>
        <span class="nav-count" id="nav-hack-count">0</span>
      </button>
      <div class="nav-label">Resources</div>
      <button type="button" class="nav-item" data-view="careers">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>
        <span>Career pages</span>
      </button>
      <button type="button" class="nav-item" data-view="how">
        <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4 2c-.9.7-1.5 1.2-1.5 2.5M12 17h.01"/></svg>
        <span>How it works</span>
      </button>
    </nav>
    <div class="sidebar-foot">
      <span class="side-label">Eligibility</span>
      <div class="side-elig" id="side-elig">2nd year · B.Tech CSE</div>
      <div class="side-elig-sub" id="side-elig-sub">Graduating 2029 · India</div>
    </div>
  </aside>

  <div class="main">
    <header class="topbar">
      <h1 id="view-title">Overview</h1>
      <div class="topbar-actions">
        <div class="search">
          <svg class="ico s-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.3-4.3"/></svg>
          <input id="search" type="search" placeholder="Search roles, OSS, hackathons" autocomplete="off" aria-label="Search internships, paid open-source opportunities and hackathons">
          <button type="button" class="clear hidden" id="search-clear" aria-label="Clear search" title="Clear search">
            <svg class="ico ico-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"/></svg>
          </button>
        </div>
        <span class="updated" id="updated-pill">Updated —</span>
        <button class="theme-btn" id="theme-btn" type="button" title="Switch to light" aria-label="Switch to light">
          <svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
          <span id="theme-label">Light</span>
        </button>
      </div>
    </header>

    <main class="content">
      <!-- Overview -->
      <section class="view active" id="view-overview" data-view-panel="overview">
        <div class="view-head">
          <p class="context" id="hero-eyebrow">2nd year · B.Tech CSE · graduating 2029 · India</p>
          <p class="view-lede" id="hero-sub">Your matches, checked against the year gate and ranked by fit.</p>
        </div>
        <div class="stats" id="stats" aria-label="Summary"></div>
        <div class="overview-grid">
          <div class="overview-stack">
            <section class="panel">
              <div class="panel-head">
                <h2>Top internships</h2>
                <button type="button" class="text-link" data-view="internships">View all</button>
              </div>
              <div class="mini-list" id="overview-matches"></div>
            </section>
            <section class="panel">
              <div class="panel-head">
                <h2>Top paid open-source</h2>
                <button type="button" class="text-link" data-view="oss">View all</button>
              </div>
              <div class="mini-list" id="overview-oss"></div>
            </section>
            <section class="panel">
              <div class="panel-head">
                <h2>Top hackathons</h2>
                <button type="button" class="text-link" data-view="hackathons">View all</button>
              </div>
              <div class="mini-list" id="overview-hackathons"></div>
            </section>
          </div>
          <div class="overview-stack">
            <section class="panel">
              <div class="panel-head">
                <h2>Your profile</h2>
                <span class="panel-meta">Used for ranking</span>
              </div>
              <div id="profile-panel"></div>
            </section>
            <section class="panel">
              <div class="panel-head">
                <h2>Eligibility</h2>
                <button type="button" class="text-link" data-view="how">How it works</button>
              </div>
              <div id="eligibility-panel"></div>
            </section>
          </div>
        </div>
      </section>

      <!-- Internships -->
      <section class="view" id="view-internships" data-view-panel="internships">
        <div class="view-head">
          <p class="view-lede">Roles that passed the year and degree gates, ranked by fit. Open a card for its score breakdown and caveats.</p>
        </div>
        <details class="gate-info" id="gate-info">
          <summary id="gate-summary">Year gate</summary>
          <p id="gate-detail"></p>
        </details>
        <div class="list-controls">
          <label class="control">Filter
            <select id="filters" aria-label="Filter internships"></select>
          </label>
          <label class="control">Sort
            <select id="sort" aria-label="Sort internships">
              <option value="score">Best match</option>
              <option value="newest">Newest first</option>
              <option value="company">Company A–Z</option>
            </select>
          </label>
          <span class="list-count" id="count"></span>
        </div>
        <div class="card-list" id="matches" aria-live="polite"></div>
        <div id="empty" class="empty hidden"></div>
      </section>

      <!-- Paid OSS -->
      <section class="view" id="view-oss" data-view-panel="oss">
        <div class="view-head">
          <p class="view-lede" id="oss-sub">Paid open-source opportunities: bounties, mentorships, fellowships, grants and prize hackathons, ranked by skills, learning goals and realistic pay.</p>
        </div>
        <div class="list-controls">
          <label class="control">Filter
            <select id="oss-filters" aria-label="Filter paid open-source opportunities"></select>
          </label>
          <label class="control">Sort
            <select id="oss-sort" aria-label="Sort paid open-source opportunities">
              <option value="score">Best fit</option>
              <option value="deadline">Closing soonest</option>
              <option value="pay">Highest pay</option>
            </select>
          </label>
          <span class="list-count" id="oss-count"></span>
        </div>
        <div id="oss-matches" class="card-grid" aria-live="polite"></div>
        <div id="oss-empty" class="empty hidden"></div>

        <section class="inv-panel" id="oss-inventory-panel" aria-labelledby="inv-title">
          <div class="inv-head">
            <div>
              <h2 id="inv-title">Full paid-project inventory</h2>
              <p class="inv-lede" id="inv-lede">Every open project from enabled sources, kept separate from the personal top picks above. Ranked by personal fit, then expected-reward heuristic (stated reward × odds × pay certainty × effort), then freshness; low-fit items stay in the table rather than disappearing. The expected-reward figure is not profit after expenses.</p>
            </div>
            <div class="inv-actions">
              <button type="button" class="btn" id="inv-export-json" title="Download the inventory embedded in this dashboard as JSON (client-side, with your local statuses)">Export JSON</button>
              <button type="button" class="btn" id="inv-export-csv" title="Download the inventory embedded in this dashboard as CSV (client-side, with your local statuses)">Export CSV</button>
            </div>
          </div>
          <div class="inv-controls" aria-label="Inventory filters">
            <label>Search inventory
              <input id="inv-search" type="search" placeholder="Title, org, skill, caveat…" autocomplete="off">
            </label>
            <label>Source
              <select id="inv-source" aria-label="Filter inventory by source"></select>
            </label>
            <label>Category
              <select id="inv-category" aria-label="Filter inventory by category"></select>
            </label>
            <label>Reward
              <select id="inv-reward" aria-label="Filter inventory by reward">
                <option value="all">Any stated reward</option>
                <option value="cash">Cash / stated value</option>
                <option value="high">$250+ est.</option>
                <option value="low">Under $250 est.</option>
                <option value="noncash">Non-cash / points / swag</option>
                <option value="unknown">Reward not stated</option>
              </select>
            </label>
            <label>Freshness
              <select id="inv-fresh" aria-label="Filter inventory by freshness">
                <option value="all">Any (inside freshness window)</option>
                <option value="1">Today / 1 day</option>
                <option value="7">Within 7 days</option>
                <option value="30">Within 30 days</option>
              </select>
            </label>
            <label>Competition
              <select id="inv-comp" aria-label="Filter inventory by competition">
                <option value="all">Any competition</option>
                <option value="low">Low (0–2)</option>
                <option value="medium">Medium (3–9)</option>
                <option value="high">Crowded (10+)</option>
                <option value="unstated">Not published / not a solver count</option>
              </select>
            </label>
            <label>Local status
              <select id="inv-status" aria-label="Filter inventory by local status">
                <option value="all">Any status</option>
                <option value="new">New</option>
                <option value="saved">Saved</option>
                <option value="ignored">Ignored</option>
                <option value="applied">Applied</option>
                <option value="submitted">Submitted</option>
                <option value="won_paid">Won / Paid</option>
                <option value="lost_closed">Lost / Closed</option>
              </select>
            </label>
            <label>Sort
              <select id="inv-sort" aria-label="Sort inventory">
                <option value="fit">Personal fit</option>
                <option value="net">Expected reward estimate</option>
                <option value="reward">Sticker reward</option>
                <option value="fresh">Freshness</option>
                <option value="deadline">Deadline soonest</option>
                <option value="competition">Least crowded</option>
              </select>
            </label>
          </div>
          <p class="fx-note" id="inv-fx-note"></p>
          <div class="table-wrap">
            <table class="inv" aria-label="Full paid-project inventory">
              <thead>
                <tr>
                  <th scope="col">Project</th>
                  <th scope="col">Source</th>
                  <th scope="col">Reward</th>
                  <th scope="col">Fit / expected reward</th>
                  <th scope="col">Effort / level</th>
                  <th scope="col">Freshness</th>
                  <th scope="col">Competition / activity</th>
                  <th scope="col">Trust</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody id="inv-body"></tbody>
            </table>
          </div>
          <div class="inv-pager">
            <span class="pages" id="inv-pages"></span>
            <div class="inv-actions">
              <label class="control">Rows
                <select id="inv-page-size" aria-label="Rows per page"></select>
              </label>
              <button type="button" class="btn" id="inv-prev">Previous</button>
              <button type="button" class="btn" id="inv-next">Next</button>
            </div>
          </div>
          <p class="panel-note">Statuses are saved only in this browser (localStorage): New → Saved / Ignored / Applied → Submitted → Won / Paid or Lost / Closed. Source state auto-closes projects that disappear when a source refreshes successfully. Draft proposal opens a short comment draft you copy and post yourself — nothing is auto-applied or auto-posted. Exported files come from the rows embedded in this dashboard; the complete local snapshot lives in gitignored <span class="mono">data/paid_projects_inventory.json</span>.</p>
        </section>
      </section>

      <!-- Hackathons -->
      <section class="view" id="view-hackathons" data-view-panel="hackathons">
        <div class="view-head">
          <p class="view-lede" id="hack-sub">Upcoming hackathons from Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests. Only events explicitly labelled Free are shown by default (paid and fee-not-stated events are hidden), with explicit eligibility mismatches hidden; all themes count equally, solo or small teams are boosted, and prize pools are shown first. Anything a source does not state stays “verify”.</p>
        </div>
        <div class="hack-summary" id="hack-summary" aria-label="Hackathon summary"></div>
        <div class="list-controls">
          <label class="control">Filter
            <select id="hack-filters" aria-label="Filter hackathons"></select>
          </label>
          <label class="control">Sort
            <select id="hack-sort" aria-label="Sort hackathons">
              <option value="score">Best fit</option>
              <option value="deadline">Closing soonest</option>
              <option value="soonest">Starting soonest</option>
            </select>
          </label>
          <span class="list-count" id="hack-count"></span>
        </div>
        <div id="hack-matches" class="card-grid" aria-live="polite"></div>
        <div id="hack-empty" class="empty hidden"></div>
      </section>

      <!-- Career pages -->
      <section class="view" id="view-careers" data-view-panel="careers">
        <div class="view-head">
          <p class="view-lede">Official career portals worth checking directly. Big-tech internships often open here before free feeds see them.</p>
        </div>
        <div class="link-grid" id="career-links"></div>
        <p class="panel-note" id="career-count"></p>
      </section>

      <!-- How it works -->
      <section class="view" id="view-how" data-view-panel="how">
        <div class="view-head">
          <p class="view-lede">How roles are filtered and ranked. Scores are heuristic, not a guarantee.</p>
        </div>
        <div class="how-grid">
          <section class="panel">
            <h2>Eligibility first</h2>
            <ul class="plain-list">
              <li><strong>Year gate</strong> — explicit final/pre-final-year, other-year-only, PhD/Master's/MBA-only and wrong graduation-batch roles are rejected. Recent-grad / 2025–2026-batch-only postings are kept with a caveat (not rejected) so you can decide.</li>
              <li><strong>Unstated years</strong> — roles that do not state a year stay visible as “Year not stated — verify”.</li>
              <li><strong>Degree gate</strong> — explicit non-CS/IT degree requirements are rejected; optional or preferred degrees are not.</li>
              <li><strong>Verify labels</strong> — prior internship/experience and CGPA cut-offs are flagged for you to check, never used as hard gates.</li>
            </ul>
            <p class="panel-note">“2nd year eligible” means the posting’s stated criteria accept 2nd year / 2029. It does not mean you will be hired.</p>
          </section>
          <section class="panel">
            <h2>Internship match score (0–100)</h2>
            <ul class="plain-list">
              <li><strong>Skill overlap</strong> — your profile skills found in the posting.</li>
              <li><strong>Semantic fit</strong> — TF-IDF similarity between the role and your profile.</li>
              <li><strong>Role match</strong> — internship and level signals in the title.</li>
              <li><strong>Source trust</strong> — official board, curated board or aggregator.</li>
              <li><strong>Reputation and freshness</strong> — known-good company list; newer postings rank higher.</li>
            </ul>
            <p class="panel-note">Scores: 70+ strong fit · 55–69 worth a look · under 55 stretch. Only gate-eligible roles above the score threshold are listed, deduplicated by company and title.</p>
          </section>
          <section class="panel wide">
            <h2>Paid OSS fit score (0–100)</h2>
            <div class="weights" id="oss-weights"></div>
            <ul class="plain-list">
              <li><strong>Money</strong> — pay certainty × amount; bounties are discounted by how many solvers compete.</li>
              <li><strong>Speed and access</strong> — pace, weekly hours, remote work and India eligibility.</li>
              <li><strong>Gates</strong> — lower the score when hours exceed your limit, eligibility is conditional, or a grant expects prior experience. Bitcoin/nostr/freedom-tech entries stay listed but are weighted lower.</li>
              <li><strong>Outreachy</strong> — kept with its eligibility criteria shown: for people facing under-representation, systemic bias or discrimination in tech in their country; 18+ by cohort start; students need 42 consecutive days free from school/exams; no full-time job during the internship.</li>
            </ul>
            <p class="panel-note" id="pay-legend"></p>
            <p class="panel-note" id="oss-verified"></p>
          </section>
          <section class="panel wide">
            <h2>Hackathon labels and fit score (0–100)</h2>
            <div class="weights" id="hack-weights"></div>
            <ul class="plain-list">
              <li><strong>Mode</strong> — Online (join from anywhere), In person, or Hybrid. A listing that does not state the format stays marked “verify”.</li>
              <li><strong>Near you</strong> — an in-person or hybrid event in your saved home country counts as near you; add <span class="mono">home_city</span>/<span class="mono">home_region</span> under <span class="mono">[hackathons]</span> in <span class="mono">config.toml</span> to narrow it to your city or state.</li>
              <li><strong>Fee policy</strong> — only events explicitly labelled Free are shown by default (sources: Devfolio page text, Unstop payment flag or amount, MLH/Devpost page wording, Hack2skill ticket tag). Paid and fee-not-stated events are hidden and counted in the summary; switch <span class="mono">fee_policy = "show_all"</span> to see everything.</li>
              <li><strong>Eligibility policy</strong> — explicit mismatches (high-school-only, PhD/doctoral-only, postgraduate-only, professionals-only, startups-only, foreign-residency-only) are hidden. Soft restrictions (women-only, 18+, India-residency, invite-only) stay with a caveat; invite-only is down-weighted. All themes count equally; invite-only is not dropped.</li>
              <li><strong>Team and beginner preferences</strong> — events allowing solo or small teams (≤4) get a small boost; beginner-friendliness has minimal weight. Free-only events without a stated deadline/mode stay marked “verify”.</li>
              <li><strong>Sources and dedupe</strong> — Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests (SIH + <span class="mono">data/techfests.json</span>). Refreshed weekly per source; the same event on several sites is merged and shown as “Also on …”. Kaggle and HackerEarth do not state a fee, so they are hidden under the free-only default until a fee is confirmed.</li>
            </ul>
            <p class="panel-note" id="hack-verified"></p>
          </section>
        </div>
      </section>

      <footer class="footer" id="footer"></footer>
    </main>
  </div>
</div>

<div class="modal-overlay hidden" id="draft-modal" role="dialog" aria-modal="true" aria-labelledby="draft-title">
  <div class="modal-card">
    <div class="modal-head">
      <div>
        <h3 id="draft-title">Proposal comment draft</h3>
        <p class="panel-note">Copy, edit and post this yourself on the project page. Nothing is auto-applied or auto-posted.</p>
      </div>
      <button type="button" class="btn" id="draft-close">Close</button>
    </div>
    <div class="draft-box">
      <textarea id="draft-text" readonly aria-label="Proposal comment draft"></textarea>
      <div class="draft-actions">
        <button type="button" class="btn primary" id="draft-copy">Copy draft</button>
        <span class="copy-note" id="draft-copy-note"></span>
      </div>
    </div>
  </div>
</div>

<script src="matches.js"></script>
<script>
(function () {
  "use strict";
  var DATA = window.AGENT_DATA || {};
  var state = { view: "overview", q: "", filter: "all", sort: "score" };
  var ossState = { filter: "all", sort: "score" };
  var hackState = { filter: "all", sort: "score" };
  var invState = { q: "", source: "all", category: "all", reward: "all", fresh: "all", comp: "all", status: "all", sort: "fit", page: 1, pageSize: 30 };
  var SAVED_KEY = "ia-saved";
  var saved = new Set();
  var VIEW_META = {
    overview: { title: "Overview" },
    internships: { title: "Internships" },
    oss: { title: "Paid open-source" },
    hackathons: { title: "Hackathons" },
    careers: { title: "Career pages" },
    how: { title: "How it works" }
  };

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
  var themeLabel = document.getElementById("theme-label");
  function isDark() { return document.documentElement.dataset.theme === "dark"; }
  function syncThemeBtn() {
    if (!themeBtn) return;
    var dark = isDark();
    if (themeLabel) themeLabel.textContent = dark ? "Light" : "Dark";
    var title = dark ? "Switch to light" : "Switch to dark";
    themeBtn.title = title;
    themeBtn.setAttribute("aria-label", title);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", dark ? "#12110f" : "#f7f6f2");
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
  var hackData = DATA.hackathons || {};
  var hackItems = Array.isArray(hackData.items) ? hackData.items : [];
  var invItems = Array.isArray(ossData.inventory) ? ossData.inventory : [];
  var ossSettings = ossData.settings || {};
  var invTotalFromSource = Number(ossData.inventory_total || (ossData.summary || {}).inventory_total || invItems.length) || 0;
  invState.pageSize = Number(ossSettings.inventory_page_size) || 30;
  var PAID_STATUS_KEY = "ia-paid-status";
  var PAID_STATUS_LABELS = {
    new: "New", saved: "Saved", ignored: "Ignored", applied: "Applied",
    submitted: "Submitted", won_paid: "Won / Paid", lost_closed: "Lost / Closed"
  };
  var paidStatus = {};
  try {
    var rawPaid = JSON.parse(localStorage.getItem(PAID_STATUS_KEY) || "{}");
    if (rawPaid && typeof rawPaid === "object" && !Array.isArray(rawPaid)) paidStatus = rawPaid;
  } catch (e) {}
  function persistPaidStatus() {
    try { localStorage.setItem(PAID_STATUS_KEY, JSON.stringify(paidStatus)); } catch (e) {}
  }
  function paidKey(it) { return String((it && (it.id || it.dedupe_key)) || ""); }
  function localPaidStatus(it) {
    var rec = paidStatus[paidKey(it)];
    return (rec && PAID_STATUS_LABELS[rec.status]) ? rec.status : "new";
  }
  function effectivePaidStatus(it) {
    var s = localPaidStatus(it);
    if (it && it.source_status === "closed" && s !== "won_paid" && s !== "lost_closed") return "lost_closed";
    return s;
  }
  function paidStatusSelect(it, compact) {
    var cur = effectivePaidStatus(it);
    var id = paidKey(it);
    var opts = Object.keys(PAID_STATUS_LABELS).map(function (k) {
      return '<option value="' + k + '"' + (k === cur ? " selected" : "") + '>' + esc(PAID_STATUS_LABELS[k]) + '</option>';
    }).join("");
    return '<select class="status-select' + (compact ? "" : " wide") + '" data-paid-status="' + escapeAttr(id) + '" aria-label="Local status for ' + escapeAttr(it.title || id) + '">' + opts + '</select>';
  }
  function setPaidStatus(id, status) {
    if (!id) return;
    if (!PAID_STATUS_LABELS[status]) status = "new";
    if (status === "new") delete paidStatus[id];
    else paidStatus[id] = { status: status, updated_at: new Date().toISOString() };
    persistPaidStatus();
    renderOss();
    renderInventory();
  }
  function proposalDraft(it) {
    var title = String(it.title || "this task").trim();
    var org = String(it.org || "the maintainers").trim();
    var matched = (it.skills && it.skills.length ? it.skills : ((it.breakdown || {}).matched_skills || [])).slice(0, 4).map(String);
    var EFFORT = { microtask: "a microtask (<2h)", short: "a few hours", day: "about a day", days: "a few days", week: "about a week", multi_week: "a few weeks" };
    var effort = EFFORT[String(it.effort || "short")] || "a few hours";
    var est = it.effort_estimated === false ? "" : " (estimated)";
    var skillsLine = matched.length ? matched.join(", ") : "the stack used in this repo";
    return "Hi " + org + " team, I'd like to work on \u201c" + title + "\u201d.\n" +
      "Problem understanding: I understand this as delivering the requested change/fix with tests and a clear PR, using my experience in " + skillsLine + ".\n" +
      "Proposed approach: reproduce/inspect the current behaviour, make a focused change, keep it scoped to the issue, and document any trade-offs in the PR.\n" +
      "Test plan: add or update automated tests for the changed path, run the existing test suite/linters, and verify edge cases before opening the PR.\n" +
      "Time estimate: " + effort + est + " for a first complete draft.\n" +
      "Verification questions: Is the reward still funded/escrowed and open? Which branch or acceptance tests should I target? Are there payout/KYC constraints for contributors in India?\n" +
      "\u2014 Send manually after reviewing the platform terms; this is only a draft. (" + title + ")";
  }
  var HACK_MODE_LABEL = { online: "Online", offline: "In person", hybrid: "Hybrid", unknown: "Format not stated — verify" };
  var PAY_LABELS = {
    guaranteed: "Stipend if accepted",
    bounty: "Cash bounty",
    varies: "Pay varies — verify",
    select: "Stipend may be selective",
    prize: "Prize, not guaranteed"
  };
  var PAY_HELP = {
    guaranteed: "paid by the program if accepted; selection itself is competitive",
    bounty: "paid when a maintainer accepts your solution",
    varies: "amount depends on the project — check the page",
    select: "not everyone accepted receives it",
    prize: "only winners are paid"
  };
  var FEED_LABELS = {
    opire: "Opire", superteam: "Superteam Earn", cantina: "Cantina",
    code4rena: "Code4rena", sherlock: "Sherlock", bugcrowd: "Bugcrowd",
    immunefi: "Immunefi", algora_legacy: "Legacy Algora import"
  };
  function ossFeedStatusBits() {
    var feeds = ossData.live_feeds || {};
    var bits = [];
    Object.keys(feeds).forEach(function (k) {
      var f = feeds[k] || {};
      var label = FEED_LABELS[k] || k;
      if (f.status === "disabled") return;
      if (f.status === "skipped_offline") bits.push(label + ": skipped offline");
      else if (f.status === "ok") bits.push(label + ": " + (f.count || 0) + " live");
      else if (f.status === "cached") bits.push(label + ": " + (f.count || 0) + " cached");
      else if (f.status === "error") bits.push(label + ": failed" + (f.error ? " (" + f.error + ")" : ""));
      else if (f.status === "empty") bits.push(label + ": no local records");
      else bits.push(label + ": " + (f.status || "unknown"));
    });
    return bits;
  }

  var updatedEl = document.getElementById("updated-pill");
  if (updatedEl) updatedEl.textContent = "Updated " + (DATA.generated_at ? fmtDate(DATA.generated_at) : "—");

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
    var subBits = ["Your matches, paid open-source opportunities and near-you hackathons — ranked by fit."];
    if (stats.sources_ok != null && stats.sources_total) subBits.push(stats.sources_ok + "/" + stats.sources_total + " job sources reachable.");
    heroSub.textContent = subBits.join(" ");
  }
  var sideElig = document.getElementById("side-elig");
  if (sideElig) sideElig.textContent = (eligibility.year_label || "2nd year") + " · " + (eligibility.degree || "B.Tech CSE");
  var sideEligSub = document.getElementById("side-elig-sub");
  if (sideEligSub) sideEligSub.textContent = "Graduating " + (eligibility.graduation_year || "2029") + " · " + (profile.location || "India");

  function renderStats() {
    var el = document.getElementById("stats");
    if (!el) return;
    var items = [
      { n: matches.length, l: "Matches shown", key: true },
      { n: stats.year_eligible_matches != null ? stats.year_eligible_matches : 0, l: "2nd year eligible" },
      { n: stats.paid_oss_shown != null ? stats.paid_oss_shown : ossItems.length, l: "Paid OSS opportunities" },
      { n: stats.hackathons_near != null ? stats.hackathons_near : hackItems.filter(function (h) { return h.near_me; }).length, l: "Hackathons near you" },
      { n: stats.jobs_tracked != null ? stats.jobs_tracked : "—", l: "Jobs tracked" }
    ];
    el.innerHTML = items.map(function (it) {
      return '<div class="stat' + (it.key ? ' key' : '') + '"><span class="v num">' + esc(it.n) + '</span><span class="lbl">' + esc(it.l) + "</span></div>";
    }).join("");
    var nm = document.getElementById("nav-match-count");
    if (nm) nm.textContent = matches.length;
    var no = document.getElementById("nav-oss-count");
    if (no) no.textContent = ossItems.length;
    var nh = document.getElementById("nav-hack-count");
    if (nh) nh.textContent = hackItems.length;
  }

  var OUT_SVG = '<svg class="ico ico-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M7 7h10v10"/></svg>';
  var CHECK_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6L9 17l-5-5"/></svg>';
  var SAVE_SVG = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>';

  function renderProfile() {
    var el = document.getElementById("profile-panel");
    if (!el) return;
    var skills = Array.isArray(profile.skills) ? profile.skills : [];
    var shown = skills.slice(0, 10);
    var extra = skills.length - shown.length;
    var links = profile.links || {};
    var linkHtml = "";
    if (links.github) linkHtml += '<a href="' + escapeAttr(links.github) + '" target="_blank" rel="noopener noreferrer">GitHub ' + OUT_SVG + '</a>';
    if (links.linkedin) linkHtml += '<a href="' + escapeAttr(links.linkedin) + '" target="_blank" rel="noopener noreferrer">LinkedIn ' + OUT_SVG + '</a>';
    if (links.website) linkHtml += '<a href="' + escapeAttr(links.website) + '" target="_blank" rel="noopener noreferrer">Website ' + OUT_SVG + '</a>';
    var li = profile.linkedin || {};
    var metaBits = [];
    if (profile.projects_count != null) metaBits.push(profile.projects_count + " projects");
    if (profile.github_status) metaBits.push("GitHub " + profile.github_status);
    if (li.note || li.status) metaBits.push("LinkedIn " + (li.note || li.status));
    el.innerHTML =
      '<p class="profile-name">' + esc(profile.name || "Your profile") + '</p>' +
      '<p class="profile-headline">' + esc(profile.headline || "") + '</p>' +
      '<div class="chip-row">' +
        (shown.length ? shown.map(function (s) { return '<span class="chip">' + esc(s) + '</span>'; }).join("") : '<span class="chip">No skills detected yet</span>') +
        (extra > 0 ? '<span class="chip">+' + extra + ' more</span>' : "") +
      '</div>' +
      (linkHtml ? '<div class="profile-links">' + linkHtml + '</div>' : "") +
      (metaBits.length ? '<p class="panel-note">' + esc(metaBits.join(" · ")) + '</p>' : "");
  }

  function renderEligibility() {
    var el = document.getElementById("eligibility-panel");
    if (!el) return;
    var yLabel = eligibility.year_label || "2nd year";
    var yearFiltered = Number(stats.year_filtered_out || 0);
    var degreeFiltered = Number(stats.degree_filtered_out || 0);
    el.innerHTML =
      '<dl class="info-list">' +
        '<div class="info-row"><dt>Year</dt><dd>' + esc(yLabel) + '</dd></div>' +
        '<div class="info-row"><dt>Degree</dt><dd>' + esc(eligibility.degree || "B.Tech CSE") + '</dd></div>' +
        '<div class="info-row"><dt>Graduation</dt><dd>' + esc(eligibility.graduation_year || "2029") + '</dd></div>' +
        '<div class="info-row"><dt>Year gate filtered</dt><dd class="num">' + yearFiltered + '</dd></div>' +
        (eligibility.degree_gate === "related" ? '<div class="info-row"><dt>Degree gate filtered</dt><dd class="num">' + degreeFiltered + '</dd></div>' : "") +
      '</dl>' +
      '<p class="panel-note">“2nd year eligible” means the posting states it accepts 2nd year. “Year not stated — verify” means check the posting before applying.</p>';
  }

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
      var feedBits = ossFeedStatusBits();
      if (feedBits.length) vBits.push("Feeds — " + feedBits.join(" · "));
      if (vBits.length) vEl.textContent = vBits.join(" · ") + ". Re-check official pages before applying.";
    }
    var hwEl = document.getElementById("hack-weights");
    if (hwEl) {
      var hw = (hackData.settings || {}).weights || {};
      var hNames = { skills: "Skills", relevance: "Relevance", access: "Access", cost: "Cost", timing: "Timing", beginner: "Beginner" };
      var hParts = Object.keys(hNames).filter(function (k) { return hw[k] != null; }).map(function (k) {
        return '<span><b>' + hNames[k] + '</b> ' + Number(hw[k]).toFixed(2) + '</span>';
      });
      hwEl.innerHTML = hParts.length ? hParts.join("") : "";
    }
    var hvEl = document.getElementById("hack-verified");
    if (hvEl) {
      var hSources = hackData.sources || {};
      var hStatus = Object.keys(hSources).map(function (k) {
        var s = hSources[k] || {};
        return k + " " + (s.status || "?") + (s.count != null ? " (" + s.count + ")" : "");
      });
      var hBits = [];
      var hSet = hackData.settings || {};
      if (hSet.fee_policy) hBits.push("Fee policy: " + hSet.fee_policy);
      if (hSet.eligibility_policy) hBits.push("Eligibility: " + hSet.eligibility_policy);
      if (hSet.team_preference) hBits.push("Teams: " + hSet.team_preference);
      if (hSet.beginner_preference) hBits.push("Beginner: " + hSet.beginner_preference);
      if (hackData.home && hackData.home.label) hBits.push("Near me = " + hackData.home.label);
      if (hStatus.length) hBits.push("Sources: " + hStatus.join(", "));
      if (hackData.generated_at) hBits.push("Listings fetched " + fmtDate(hackData.generated_at));
      if (hackData.summary && hackData.summary.eligible != null) {
        var shownN = hackData.summary.shown || hackItems.length;
        hBits.push(shownN + " shown of " + hackData.summary.eligible + " eligible — best fit plus all near-you events");
        var hs = hackData.summary;
        if (hs.hidden_paid || hs.hidden_fee_unknown || hs.hidden_eligibility) {
          hBits.push((hs.hidden_paid || 0) + " paid + " + (hs.hidden_fee_unknown || 0) + " fee-unknown + " + (hs.hidden_eligibility || 0) + " eligibility mismatches hidden");
        }
      }
      hBits.push("Refreshed weekly per source; fee, dates, venue and eligibility change — re-check the official page before applying.");
      hvEl.textContent = hBits.join(" · ");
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
      " are rejected — except recent-grad / 2025–2026-batch-only roles, which stay visible with a caveat. " +
      "Roles that do not state a year stay visible and are marked “Year not stated — verify”.";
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
  function matchFilterDefs() {
    var defs = [{ k: "all", label: "All" }];
    if (eligibility.year_of_study && eligibility.year_gate !== "off") {
      defs.push({ k: "year_eligible", label: (eligibility.year_label || "Year") + " eligible" });
    }
    defs.push({ k: "remote", label: "Remote" }, { k: "official", label: "Official boards" },
      { k: "reputed", label: "Reputed" }, { k: "paid", label: "Paid stated" }, { k: "saved", label: "Saved" });
    return defs;
  }
  function renderFilters() {
    var el = document.getElementById("filters");
    if (!el) return;
    var base = matches.filter(searchOk);
    var defs = matchFilterDefs();
    if (!defs.some(function (d) { return d.k === state.filter; })) state.filter = "all";
    el.innerHTML = defs.map(function (d) {
      var n = d.k === "all" ? base.length : base.filter(function (m) { return filterOk(m, d.k); }).length;
      return '<option value="' + d.k + '">' + esc(d.label) + " (" + n + ")</option>";
    }).join("");
    el.value = state.filter;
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
    return '<button type="button" class="btn' + (on ? " on" : "") + '" data-save="' + escapeAttr(id) + '" aria-pressed="' + on + '">' +
      SAVE_SVG + (on ? "Saved" : "Save") + "</button>";
  }

  function yearStamp(m) {
    if (m.yearFit === "eligible") {
      return '<span class="tag accent" title="' + escapeAttr(m.yearReason || m.yearEvidence || "") + '">' + CHECK_SVG + esc(m.yearLabel || "2nd year eligible") + '</span>';
    }
    if (m.yearFit === "unstated") {
      return '<span class="tag">' + esc(m.yearLabel || "Year not stated — verify") + '</span>';
    }
    if (m.yearFit === "mismatch") {
      return '<span class="tag warn">' + esc(m.yearLabel || "Year mismatch — verify") + '</span>';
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
    var reasonHtml =
      plain.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") +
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
      '<details class="more"><summary>Details and score breakdown</summary>' +
        '<div class="bars">' + bars + '</div>' +
        '<p class="detail-note"><span class="lbl">Semantic engine:</span> ' + esc(b.semantic_backend || "tfidf") +
          (b.canonical_company ? ' · <span class="lbl">Reputation:</span> ' + esc(b.reputation_label || "") : "") + '</p>' +
        yearNote + priorNote + cgpaNote +
        (matched.length ? '<p class="detail-note"><span class="lbl">Your skills found in this posting:</span> ' + esc(matched.join(", ")) + '</p>' : "") +
        (reasonHtml ? '<ul class="reasons">' + reasonHtml + '</ul>' : "") +
        gapHtml +
        '<p class="detail-note"><span class="lbl">Source:</span> ' + esc(m.source || "") + '</p>' +
      '</details>';

    var note = b.llm_note ? '<p class="note">' + esc(b.llm_note) + '</p>' : "";
    var salary = (m.salary && /\d/.test(String(m.salary))) ? '<p class="card-pay"><strong>Pay</strong> ' + esc(m.salary) + '</p>' : "";
    var applyUrl = m.url || "";
    var postedHtml = '<span class="posted">' + (m.posted ? "Posted " + esc(fmtDate(m.posted)) : (m.firstSeen ? "Added " + esc(fmtDate(m.firstSeen)) : "")) + '</span>';
    var skillChips = matched.length
      ? '<div class="card-skills"><span class="lbl">Skills matched</span>' + matched.slice(0, 5).map(function (s) { return '<span class="chip">' + esc(s) + '</span>'; }).join("") + '</div>'
      : "";

    return '<article class="card" data-uid="' + escapeAttr(m.uid || "") + '">' +
      '<div class="card-head">' +
        '<div>' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(m.title || "Untitled role") + '</a></h3>' +
          '<p class="card-sub"><span>' + esc(m.company || "") + '</span><span class="sep">·</span>' + sepLine(metaBits) + '</p>' +
        '</div>' +
        '<button type="button" class="score-btn ' + scoreCls + '" data-why title="Open the score breakdown"><span class="n">' + score + '</span><span class="l">match</span></button>' +
      '</div>' +
      '<div class="card-tags">' + yearStamp(m) + '</div>' +
      salary + skillChips + note +
      '<div class="card-foot">' +
        '<div class="card-actions">' + saveBtn(m.uid) +
          (applyUrl ? '<a class="btn primary" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">View role ' + OUT_SVG + '</a>' : "") +
        '</div>' +
        postedHtml +
      '</div>' +
      details +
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
      count.textContent = bits.join(" · ");
    }
    if (empty) {
      empty.innerHTML = emptyMessage(!!state.q.trim());
      empty.classList.toggle("hidden", list.length !== 0);
    }
    if (box) box.innerHTML = list.map(renderCard).join("");
    renderFilters();
    renderOverview();
  }

  // ---------------- overview mini lists ----------------
  function renderOverview() {
    var mEl = document.getElementById("overview-matches");
    if (mEl) {
      var top = sortedMatches().slice(0, 2);
      mEl.innerHTML = top.length ? top.map(function (m) {
        var url = m.url || "#";
        return '<a class="mini-row" href="' + escapeAttr(url) + '" target="_blank" rel="noopener noreferrer">' +
          '<span class="mini-main"><span class="mini-title">' + esc(m.title || "Untitled role") + '</span>' +
          '<span class="mini-sub">' + esc(m.company || "") + (m.location ? " · " + esc(m.location) : "") + '</span></span>' +
          '<span class="mini-side">' + yearStamp(m) + '<span class="mini-score">' + Math.round(Number(m.score) || 0) + '</span></span>' +
        '</a>';
      }).join("") : '<div class="mini-empty">No matches in this view.</div>';
    }
    var oEl = document.getElementById("overview-oss");
    if (oEl) {
      var topOss = sortedOss().slice(0, 3);
      oEl.innerHTML = topOss.length ? topOss.map(function (it) {
        var url = it.apply_url || it.url || "#";
        var pay = Number(it.pay_usd_est) > 0 ? money(Number(it.pay_usd_est)) : (it.pay_text || "");
        return '<a class="mini-row" href="' + escapeAttr(url) + '" target="_blank" rel="noopener noreferrer">' +
          '<span class="mini-main"><span class="mini-title">' + esc(it.title || "Opportunity") + '</span>' +
          '<span class="mini-sub">' + esc(it.org || "") + (pay ? " · " + esc(pay) : "") + '</span></span>' +
          '<span class="mini-side"><span class="mini-score">' + Math.round(Number(it.score) || 0) + '</span></span>' +
        '</a>';
      }).join("") : '<div class="mini-empty">No paid open-source opportunities in this view.</div>';
    }
    var hEl = document.getElementById("overview-hackathons");
    if (hEl) {
      var topHack = sortedHack().slice(0, 3);
      hEl.innerHTML = topHack.length ? topHack.map(function (it) {
        var url = it.apply_url || it.url || "#";
        var where = (it.mode === "online" || !it.mode_label)
          ? (it.near_label || it.mode_label || HACK_MODE_LABEL[it.mode] || "")
          : [it.mode_label, it.near_label].filter(Boolean).join(" · ");
        var sub = [where, it.cost_label || ""].filter(Boolean).join(" · ");
        return '<a class="mini-row" href="' + escapeAttr(url) + '" target="_blank" rel="noopener noreferrer">' +
          '<span class="mini-main"><span class="mini-title">' + esc(it.title || "Hackathon") + '</span>' +
          '<span class="mini-sub">' + esc(sub) + '</span></span>' +
          '<span class="mini-side"><span class="mini-score">' + Math.round(Number(it.score) || 0) + '</span></span>' +
        '</a>';
      }).join("") : '<div class="mini-empty">No hackathons in this view.</div>';
    }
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
    var defs = [{ k: "all", label: "All", n: base.length }];
    Object.keys(counts).forEach(function (k) {
      var label = ossKindLabel(ossItems.filter(function (it) { return it.kind === k; })[0]);
      defs.push({ k: k, label: label, n: counts[k] });
    });
    defs.push({ k: "saved", label: "Saved", n: base.filter(function (it) { return saved.has(String(it.id)); }).length });
    if (!defs.some(function (d) { return d.k === ossState.filter; })) ossState.filter = "all";
    el.innerHTML = defs.map(function (d) {
      return '<option value="' + esc(d.k) + '">' + esc(d.label) + " (" + d.n + ")</option>";
    }).join("");
    el.value = ossState.filter;
  }

  function clipText(s, n) {
    s = String(s == null ? "" : s);
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }
  function renderOssCard(it) {
    var b = it.breakdown || {};
    var score = Math.round(Number(it.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var payKind = String(it.pay_kind || "varies");
    var facts = [];
    if (it.live) facts.push("Live listing");
    if (it.source_label || it.source) facts.push(it.source_label || it.source);
    if ((it.sources || []).length > 1) facts.push("Also on: " + (it.sources || []).join(", "));
    if (it.remote) facts.push("Remote");
    if (it.india_eligible === "conditional") facts.push("Eligibility conditional");
    else if (it.india_eligible === "check") facts.push("Check India/payout eligibility");
    if (it.competition_known === false) {
      facts.push(it.competition_text || "Competition count not published");
    } else if (it.competition || it.competition_text) {
      facts.push(it.competition_text || (it.competition + " competing"));
    }
    if (it.linked_prs) facts.push(it.linked_prs + " linked PR" + (Number(it.linked_prs) === 1 ? "" : "s"));
    if (it.claim_count) facts.push(it.claim_count + " claim" + (Number(it.claim_count) === 1 ? "" : "s"));
    if (it.freshness_label) facts.push(it.freshness_label);
    if (it.updated_at) facts.push("Updated " + fmtDate(it.updated_at));
    if (it.weekly_hours) facts.push(it.weekly_hours);
    if (it.timeline) facts.push(it.timeline);
    if (it.deadline_text) facts.push(it.deadline_text);
    else if (it.deadline) facts.push("Due " + fmtDate(it.deadline) + (it.days_left != null ? " (" + it.days_left + " day(s) left)" : ""));
    var factsHtml = facts.length ? '<p class="oss-facts">' + esc(facts.join(" · ")) + '</p>' : "";

    var figAmt = Number(it.pay_usd_est);
    var figLabel = it.pay_kind_label || PAY_LABELS[payKind] || "Pay varies — verify";
    var figHtml = figAmt > 0
      ? '<div class="payfig"><span class="fig">' + esc(money(figAmt)) + '</span><span class="figlbl">' + esc(figLabel) + ' (USD est.)</span></div>'
      : "";
    var payHtml = (!figHtml && it.pay_text) ? '<p class="pay-text">' + esc(it.pay_text) + '</p>' : "";
    var payBits = [];
    if (it.pay_original_text && it.pay_currency && String(it.pay_currency).toUpperCase() !== "USD") {
      payBits.push("Original: " + it.pay_original_text);
      if (figAmt > 0) payBits.push("≈ " + money(figAmt) + " USD est.");
    }
    if (Number(it.pay_inr_est) > 0) {
      payBits.push("≈ ₹" + Math.round(Number(it.pay_inr_est)).toLocaleString() + " INR est.");
    }
    if (payBits.length && ossSettings.usd_inr_rate) {
      payBits.push("offline FX " + ossSettings.usd_inr_rate + " INR/USD" + (ossSettings.fx_rate_date ? " (" + ossSettings.fx_rate_date + ")" : ""));
    }
    var inrHtml = payBits.length ? '<p class="oss-inr">' + esc(payBits.join(" · ")) + '</p>' : "";

    var metaChips = [];
    if (it.pay_kind_label) metaChips.push(it.pay_kind_label);
    if (it.effort_label) metaChips.push(it.effort_label);
    if (it.skill_level_label) metaChips.push(it.skill_level_label);
    if (it.portfolio_value_label) metaChips.push(it.portfolio_value_label);
    if (it.trust_level_label) metaChips.push(it.trust_level_label);
    var metaHtml = metaChips.length
      ? '<div class="oss-meta">' + metaChips.map(function (x) { return '<span class="chip">' + esc(x) + '</span>'; }).join("") + '</div>'
      : "";
    var caveats = it.caveats || [];
    var caveatHtml = caveats.length
      ? '<div class="oss-caveats"><strong>Caveats</strong><ul>' + caveats.map(function (c) { return '<li>' + esc(c) + '</li>'; }).join("") + '</ul></div>'
      : "";

    var plain = [], warns = [];
    (it.reasons || []).forEach(function (r) {
      var s = String(r);
      if (/^(?:Time gate:|Eligibility gate:|Deadline has passed)/.test(s)) warns.push(s);
      else if (s) plain.push(s);
    });
    var reasonHtml =
      plain.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("") +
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
    var trustBits = [];
    if (it.funding_proof) trustBits.push("Funding proof: " + it.funding_proof);
    if (it.repo_activity) trustBits.push("Repo activity: " + it.repo_activity);
    if (it.clarity) trustBits.push("Clarity: " + it.clarity);
    if ((it.scam_signals || []).length) trustBits.push("Scam signals: " + it.scam_signals.join("; "));
    (it.trust_notes || []).forEach(function (n) { trustBits.push(String(n)); });
    var trustHtml = trustBits.length
      ? '<p class="detail-note"><span class="lbl">Trust and funding:</span> ' + esc(trustBits.join(" · ")) + '</p>'
      : "";
    var details =
      '<details class="more"><summary>Details and payout caveats</summary>' +
        '<div class="bars">' + bars + '</div>' +
        (matched.length ? '<p class="detail-note"><span class="lbl">Your skills found here:</span> ' + esc(matched.join(", ")) + '</p>' : "") +
        (matchedLearning.length ? '<p class="detail-note"><span class="lbl">Learning goals covered:</span> ' + esc(matchedLearning.join(", ")) + '</p>' : "") +
        (b.multiplier != null && Number(b.multiplier) < 1 ? '<p class="detail-note"><span class="lbl">Fit adjustment:</span> ×' + esc(b.multiplier) + (b.raw_score != null ? ' (raw ' + esc(b.raw_score) + ')' : '') + '</p>' : "") +
        (it.pay_text ? '<p class="detail-note"><span class="lbl">Pay:</span> ' + esc(it.pay_text) + '</p>' : "") +
        (it.pay_original_text && it.pay_original_text !== it.pay_text ? '<p class="detail-note"><span class="lbl">Original reward:</span> ' + esc(it.pay_original_text) + '</p>' : "") +
        trustHtml +
        (requirements.length ? '<ul class="reasons">' + requirements.map(function (r) { return '<li class="warn">' + esc(r) + '</li>'; }).join("") + '</ul>' : "") +
        (reasonHtml ? '<ul class="reasons">' + reasonHtml + '</ul>' : "") +
        gapHtml +
        '<p class="detail-note"><span class="lbl">Source:</span> ' + esc(it.source_label || it.source || "curated") + (it.verified_on ? ' · facts verified ' + esc(it.verified_on) : "") +
          (it.first_seen ? ' · first seen ' + esc(fmtDate(it.first_seen)) : "") + (it.last_seen ? ' · last seen ' + esc(fmtDate(it.last_seen)) : "") + '</p>' +
      '</details>';

    var applyUrl = it.apply_url || it.url || "";
    var sideStatus = it.status === "upcoming" ? "Upcoming" : it.status === "rolling" ? "Rolling" :
      (it.status === "closing_soon" && it.days_left != null ? "Closes in " + it.days_left + " day(s)" :
      (it.status === "tba" ? "Dates TBA" : "Open now"));
    var skillChips = matched.length
      ? '<div class="card-skills"><span class="lbl">Skills matched</span>' + matched.slice(0, 4).map(function (s) { return '<span class="chip">' + esc(s) + '</span>'; }).join("") + '</div>'
      : "";

    return '<article class="card" data-uid="' + escapeAttr(it.id || "") + '">' +
      '<div class="card-head">' +
        '<div>' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(it.title || "Opportunity") + '</a></h3>' +
          '<p class="card-sub">' + esc(it.org || "") + '</p>' +
        '</div>' +
        '<button type="button" class="score-btn ' + scoreCls + '" data-why title="Open the fit breakdown"><span class="n">' + score + '</span><span class="l">fit</span></button>' +
      '</div>' +
      '<div class="card-tags"><span class="tag">' + esc(sideStatus) + '</span><span class="tag">' + esc(ossKindLabel(it)) + '</span></div>' +
      figHtml + payHtml + inrHtml + metaHtml + skillChips + factsHtml + caveatHtml +
      '<div class="card-foot">' +
        '<div class="card-actions">' + saveBtn(it.id) +
          '<button type="button" class="btn" data-draft="' + escapeAttr(it.id || "") + '">Draft proposal</button>' +
          (applyUrl ? '<a class="btn primary" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">Open ' + OUT_SVG + '</a>' : "") +
        '</div>' +
        '<div class="status-inline">Status ' + paidStatusSelect(it, true) + '</div>' +
      '</div>' +
      details +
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

  // ---------------- full paid-project inventory ----------------
  function invHay(it) {
    return [
      it.title, it.org, it.description, it.source, it.source_label, it.source_category, it.source_category_label,
      (it.sources || []).join(" "), it.pay_text, it.pay_original_text, it.pay_kind_label, it.pay_currency,
      it.effort_label, it.skill_level_label, it.portfolio_value_label, it.trust_level_label,
      it.funding_proof, it.repo_activity, it.clarity, it.competition_text, it.freshness_label,
      (it.skills || []).join(" "), (it.caveats || []).join(" "), (it.requirements || []).join(" "),
      (it.reasons || []).join(" "), (it.trust_notes || []).join(" "), (it.scam_signals || []).join(" "),
      (it.reward_summaries || []).join(" "), ((it.breakdown || {}).matched_skills || []).join(" ")
    ].join(" ").toLowerCase();
  }
  function invRewardOk(it, f) {
    if (f === "all") return true;
    var usd = Number(it.pay_usd_est) || 0;
    var pk = String(it.pay_kind || "").toLowerCase();
    var noncash = pk === "swag" || pk === "points";
    if (f === "cash") return usd > 0 && !noncash;
    if (f === "high") return usd >= 250;
    if (f === "low") return usd > 0 && usd < 250;
    if (f === "noncash") return noncash;
    if (f === "unknown") return usd <= 0 && !noncash;
    return true;
  }
  function invCompOk(it, f) {
    if (f === "all") return true;
    var known = it.competition_known !== false;
    var c = Number(it.competition) || 0;
    if (!known) return f === "unstated";
    if (f === "unstated") return false;
    if (f === "low") return c <= 2;
    if (f === "medium") return c >= 3 && c <= 9;
    if (f === "high") return c >= 10;
    return true;
  }
  function invFilterOk(it) {
    var q = invState.q.trim().toLowerCase();
    if (q && !q.split(/\s+/).every(function (t) { return invHay(it).indexOf(t) !== -1; })) return false;
    if (invState.source !== "all") {
      var srcs = (it.sources && it.sources.length ? it.sources : [it.source]);
      if (String(it.source || "") !== invState.source && srcs.indexOf(invState.source) === -1) return false;
    }
    if (invState.category !== "all" && String(it.source_category || "") !== invState.category) return false;
    if (!invRewardOk(it, invState.reward)) return false;
    if (invState.fresh !== "all") {
      var days = it.freshness_days_ago == null ? 0 : Number(it.freshness_days_ago);
      if (!(days <= Number(invState.fresh))) return false;
    }
    if (!invCompOk(it, invState.comp)) return false;
    if (invState.status !== "all" && effectivePaidStatus(it) !== invState.status) return false;
    return true;
  }
  function invSortNum(v, fallback) {
    var n = Number(v);
    return isFinite(n) ? n : fallback;
  }
  function sortedInventory() {
    var list = invItems.filter(invFilterOk);
    var s = invState.sort;
    list.sort(function (a, b) {
      if (s === "net") {
        return (invSortNum(b.net_expected_usd, 0) - invSortNum(a.net_expected_usd, 0)) ||
          (invSortNum(b.score, 0) - invSortNum(a.score, 0));
      }
      if (s === "reward") {
        return (invSortNum(b.pay_usd_est, 0) - invSortNum(a.pay_usd_est, 0)) ||
          (invSortNum(b.net_expected_usd, 0) - invSortNum(a.net_expected_usd, 0)) ||
          (invSortNum(b.score, 0) - invSortNum(a.score, 0));
      }
      if (s === "fresh") {
        return (invSortNum(a.freshness_days_ago, 0) - invSortNum(b.freshness_days_ago, 0)) ||
          (invSortNum(b.score, 0) - invSortNum(a.score, 0));
      }
      if (s === "deadline") {
        var da = String(a.deadline || "9999-12-31"), db = String(b.deadline || "9999-12-31");
        return (da < db ? -1 : da > db ? 1 : 0) || (invSortNum(b.score, 0) - invSortNum(a.score, 0));
      }
      if (s === "competition") {
        var ca = a.competition_known === false ? 9999 : (invSortNum(a.competition, 0) || 0);
        var cb = b.competition_known === false ? 9999 : (invSortNum(b.competition, 0) || 0);
        return (ca - cb) || (invSortNum(b.score, 0) - invSortNum(a.score, 0));
      }
      return (invSortNum(b.score, 0) - invSortNum(a.score, 0)) ||
        (invSortNum(b.net_expected_usd, 0) - invSortNum(a.net_expected_usd, 0)) ||
        (invSortNum(a.freshness_days_ago, 0) - invSortNum(b.freshness_days_ago, 0));
    });
    return list;
  }
  function fillInvSelect(id, options, value) {
    var el = document.getElementById(id);
    if (!el) return;
    var sig = options.map(function (o) { return String(o.v); }).join("|");
    if (el.getAttribute("data-sig") !== sig) {
      el.innerHTML = options.map(function (o) {
        return '<option value="' + escapeAttr(o.v) + '">' + esc(o.l) + '</option>';
      }).join("");
      el.setAttribute("data-sig", sig);
    }
    el.value = String(value);
    if (el.value !== String(value) && options.length) {
      el.value = String(options[0].v);
    }
  }
  function renderInventoryControls() {
    var sourceMap = {}, catMap = {};
    invItems.forEach(function (it) {
      var srcs = (it.sources && it.sources.length ? it.sources : [it.source]);
      srcs.forEach(function (s) {
        if (!s) return;
        var label = (s === it.source && it.source_label) ? it.source_label : s;
        if (!sourceMap[s]) sourceMap[s] = label;
      });
      if (it.source_category) catMap[it.source_category] = it.source_category_label || it.source_category;
    });
    var sources = [{ v: "all", l: "All sources" }];
    Object.keys(sourceMap).sort(function (a, b) { return sourceMap[a].localeCompare(sourceMap[b]); }).forEach(function (k) {
      sources.push({ v: k, l: sourceMap[k] });
    });
    fillInvSelect("inv-source", sources, invState.source);
    var cats = [{ v: "all", l: "All categories" }];
    Object.keys(catMap).sort(function (a, b) { return catMap[a].localeCompare(catMap[b]); }).forEach(function (k) {
      cats.push({ v: k, l: catMap[k] });
    });
    fillInvSelect("inv-category", cats, invState.category);
    var sizes = [25, 50, 100];
    if ([25, 50, 100].indexOf(invState.pageSize) === -1) sizes.push(invState.pageSize);
    sizes.sort(function (a, b) { return a - b; });
    fillInvSelect("inv-page-size", sizes.map(function (n) { return { v: n, l: n + " / page" }; }), invState.pageSize);
  }
  function invRow(it) {
    var id = paidKey(it);
    var url = it.apply_url || it.url || "#";
    var closed = it.source_status === "closed" || (it.auto_status === "closed_from_source");
    var st = effectivePaidStatus(it);
    var also = (it.sources || []).filter(function (s) { return s && s !== it.source; });
    var srcCell =
      '<span class="inv-title">' + esc(it.source_label || it.source || "—") + '</span>' +
      (also.length ? '<div class="inv-sub">Also: ' + esc(also.join(", ")) + '</div>' : "") +
      '<div class="inv-sub">' + esc(it.source_category_label || it.source_category || "") + '</div>';

    var rewardBits = [];
    var payLabel = it.pay_kind_label || PAY_LABELS[it.pay_kind] || it.pay_kind || "";
    if (payLabel) rewardBits.push('<div class="inv-tags"><span class="inv-tag">' + esc(payLabel) + '</span></div>');
    if (it.pay_original_text || it.pay_text) {
      rewardBits.push('<div class="inv-reward">' + esc(it.pay_text || it.pay_original_text) + '</div>');
    }
    if (Number(it.pay_usd_est) > 0) {
      rewardBits.push('<div class="inv-sub">≈ ' + esc(money(it.pay_usd_est)) + ' USD est.' +
        (it.pay_currency && String(it.pay_currency).toUpperCase() !== "USD" ? ' (original ' + esc(it.pay_currency) + ')' : '') + '</div>');
    }
    if (Number(it.pay_inr_est) > 0) {
      rewardBits.push('<div class="inv-sub">≈ ₹' + Math.round(Number(it.pay_inr_est)).toLocaleString() + ' INR est.</div>');
    }
    if (!rewardBits.length) rewardBits.push('<div class="inv-sub">Reward not stated</div>');

    var net = Number(it.net_expected_usd) || 0;
    var fitCell = '<span class="inv-title">' + Math.round(Number(it.score) || 0) + ' / 100</span>' +
      '<div class="inv-sub" title="Stated reward × competition odds × pay certainty × effort factor; not net profit after expenses">' +
      (net > 0 ? 'Expected reward ≈ ' + esc(money(net)) : 'Expected reward not stated') + '</div>';

    var effortCell = '<span class="inv-title">' + esc(it.effort_label || it.effort || "—") + '</span>' +
      '<div class="inv-sub">' + esc(it.skill_level_label || "") +
      (it.portfolio_value_label ? (it.skill_level_label ? ' · ' : '') + esc(it.portfolio_value_label) : '') + '</div>';

    var freshSub = [];
    if (it.updated_at) freshSub.push('Updated ' + esc(fmtDate(it.updated_at)));
    var dl = it.deadline_text || (it.deadline ? 'Due ' + fmtDate(it.deadline) : '');
    if (it.days_left != null) dl += (dl ? ' · ' : '') + esc(String(it.days_left)) + ' day(s) left';
    freshSub.push(dl ? esc(dl) : 'No stated deadline');
    var freshCell = '<span class="inv-title">' + esc(it.freshness_label || 'Observed this refresh') + '</span>' +
      '<div class="inv-sub">' + freshSub.join(' · ') + '</div>';

    var comp = Number(it.competition) || 0;
    var compKnown = it.competition_known !== false;
    var compBits = [];
    if (it.linked_prs) compBits.push(it.linked_prs + ' linked PR' + (Number(it.linked_prs) === 1 ? '' : 's'));
    if (it.claim_count) compBits.push(it.claim_count + ' claim' + (Number(it.claim_count) === 1 ? '' : 's'));
    var compHead = compKnown
      ? (comp > 0 ? (comp + ' competing') : (it.competition_text || 'None stated'))
      : (it.competition_text || 'Not published');
    if (!compKnown) compBits.unshift('Not a verified solver count; ranking uses a placeholder estimate');
    var compCell = '<span class="inv-title">' + esc(compHead) + '</span>' +
      (compBits.length ? '<div class="inv-sub">' + esc(compBits.join(' · ')) + '</div>' : '');

    var trustCls = it.trust_level === "verified_platform" ? "" : " warn";
    var trustSub = [];
    if (it.funding_proof) trustSub.push('Funding: ' + clipText(it.funding_proof, 90));
    if (it.repo_activity) trustSub.push('Repo: ' + clipText(it.repo_activity, 60));
    if ((it.scam_signals || []).length) trustSub.push('Scam signals: ' + clipText(it.scam_signals.join('; '), 100));
    else if (it.clarity) trustSub.push('Clarity: ' + clipText(it.clarity, 50));
    var trustCell = '<div class="inv-tags"><span class="inv-tag' + trustCls + '">' + esc(it.trust_level_label || it.trust_level || 'Unverified') + '</span></div>' +
      (trustSub.length ? '<div class="inv-sub' + ((it.scam_signals || []).length ? ' inv-warn' : '') + '">' + esc(trustSub.join(' · ')) + '</div>' : '');

    var statusCell = paidStatusSelect(it, true) +
      (closed ? '<div class="inv-sub inv-warn">Auto-closed from source</div>' : '');

    return '<tr data-inv-id="' + escapeAttr(id) + '">' +
      '<td><a class="inv-title" href="' + escapeAttr(url) + '" target="_blank" rel="noopener noreferrer">' + esc(it.title || "Untitled project") + '</a>' +
        (it.org ? '<div class="inv-sub">' + esc(it.org) + '</div>' : '') +
        (it.description ? '<div class="inv-sub">' + esc(clipText(it.description, 150)) + '</div>' : '') +
        ((it.caveats || []).length ? '<div class="inv-sub inv-warn"><strong>Caveats:</strong> ' + esc((it.caveats || []).join(' · ')) + '</div>' : '') +
        ((it.skills || []).length ? '<div class="inv-tags" style="margin-top:5px">' + (it.skills || []).slice(0, 5).map(function (s) { return '<span class="inv-tag">' + esc(s) + '</span>'; }).join('') + '</div>' : '') +
      '</td>' +
      '<td>' + srcCell + '</td>' +
      '<td>' + rewardBits.join('') + '</td>' +
      '<td class="inv-num">' + fitCell + '</td>' +
      '<td>' + effortCell + '</td>' +
      '<td>' + freshCell + '</td>' +
      '<td>' + compCell + '</td>' +
      '<td>' + trustCell + '</td>' +
      '<td>' + statusCell + '</td>' +
      '<td><div class="inv-tags">' +
        '<a class="btn" href="' + escapeAttr(url) + '" target="_blank" rel="noopener noreferrer">Open</a>' +
        '<button type="button" class="btn" data-draft="' + escapeAttr(id) + '">Draft</button>' +
      '</div></td>' +
    '</tr>';
  }
  var invPageCount = 1;
  function renderInventory() {
    var body = document.getElementById("inv-body");
    if (!body) return;
    renderInventoryControls();
    var fxEl = document.getElementById("inv-fx-note");
    if (fxEl) {
      var rate = ossSettings.usd_inr_rate;
      var fxBits = ["Estimates only: original reward and currency are shown alongside USD/INR conversions."];
      if (rate) fxBits.push("Offline FX rate: 1 USD = ₹" + rate + (ossSettings.fx_rate_date ? " (rate date " + ossSettings.fx_rate_date + ")" : "") + ".");
      if (ossSettings.fx_rate_note) fxBits.push(String(ossSettings.fx_rate_note));
      if (invTotalFromSource > invItems.length) {
        fxBits.push("Dashboard embeds " + invItems.length + " of " + invTotalFromSource + " open projects (configurable cap " + (ossSettings.max_inventory_items || invItems.length) + "); the complete local snapshot is in gitignored data/paid_projects_inventory.json.");
      } else if (invTotalFromSource) {
        fxBits.push(invTotalFromSource + " open project" + (invTotalFromSource === 1 ? "" : "s") + " in the full open inventory.");
      }
      fxEl.textContent = fxBits.join(" ");
    }
    var filtered = sortedInventory();
    var total = filtered.length;
    var pageSize = Math.max(1, Number(invState.pageSize) || 30);
    invPageCount = Math.max(1, Math.ceil(total / pageSize));
    if (invState.page < 1) invState.page = 1;
    if (invState.page > invPageCount) invState.page = invPageCount;
    var start = (invState.page - 1) * pageSize;
    var rows = filtered.slice(start, start + pageSize);
    body.innerHTML = rows.length
      ? rows.map(invRow).join("")
      : '<tr><td colspan="10"><div class="inv-empty">No open projects match these filters' + (invState.q.trim() ? ' for “' + esc(invState.q.trim()) + '”' : '') + '. Clear the search or widen the filters.</div></td></tr>';
    var pagesEl = document.getElementById("inv-pages");
    if (pagesEl) {
      pagesEl.textContent = total
        ? "Showing " + (start + 1) + "–" + (start + rows.length) + " of " + total + " matching (page " + invState.page + " of " + invPageCount + ")"
        : "Showing 0 of 0 matching";
    }
    var prev = document.getElementById("inv-prev");
    var next = document.getElementById("inv-next");
    if (prev) prev.disabled = invState.page <= 1;
    if (next) next.disabled = invState.page >= invPageCount;
    var pageSizeEl = document.getElementById("inv-page-size");
    if (pageSizeEl) pageSizeEl.value = String(invState.pageSize);
  }
  function inventoryExportRows() {
    var keys = [
      "id", "title", "org", "url", "apply_url", "source", "source_label", "source_category", "source_category_label",
      "sources", "score", "net_expected_usd", "pay_kind", "pay_kind_label", "pay_text", "pay_original_text",
      "pay_currency", "pay_usd_est", "pay_inr_est", "effort", "effort_label", "effort_estimated",
      "skill_level", "skill_level_label", "portfolio_value_label", "trust_level", "trust_level_label",
      "funding_proof", "repo_activity", "competition", "competition_known", "competition_text", "linked_prs", "claim_count",
      "deadline", "deadline_text", "days_left", "updated_at", "first_seen", "last_seen",
      "freshness_label", "freshness_days_ago", "source_status", "auto_status", "caveats", "skills", "reward_summaries"
    ];
    return sortedInventory().map(function (it) {
      var row = {};
      keys.forEach(function (k) { if (it[k] !== undefined) row[k] = it[k]; });
      var st = effectivePaidStatus(it);
      row.user_status = st;
      row.user_status_label = PAID_STATUS_LABELS[st] || st;
      row.status_updated_at = (paidStatus[paidKey(it)] || {}).updated_at || "";
      row.local_status_note = "Browser-local status; never sent anywhere";
      return row;
    });
  }
  function csvCell(v) {
    var s = (v == null) ? "" : (Array.isArray(v) ? v.join("; ") : (typeof v === "object" ? JSON.stringify(v) : String(v)));
    return '"' + s.replace(/"/g, '""').replace(/\r?\n/g, " ") + '"';
  }
  function downloadTextFile(filename, mime, text) {
    try {
      var blob = new Blob([text], { type: mime });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      setTimeout(function () {
        try { document.body.removeChild(a); URL.revokeObjectURL(url); } catch (e) {}
      }, 0);
      return true;
    } catch (e) { return false; }
  }
  function exportInventory(kind) {
    var rows = inventoryExportRows();
    if (kind === "csv") {
      var cols = [
        "id", "title", "org", "url", "source", "source_label", "source_category_label", "score", "net_expected_usd",
        "pay_kind_label", "pay_text", "pay_currency", "pay_usd_est", "pay_inr_est", "effort_label",
        "skill_level_label", "portfolio_value_label", "trust_level_label", "funding_proof", "repo_activity",
        "competition", "competition_known", "competition_text", "linked_prs", "claim_count", "deadline", "days_left",
        "freshness_label", "updated_at", "first_seen", "last_seen", "source_status", "user_status",
        "user_status_label", "caveats", "skills"
      ];
      var lines = [cols.map(csvCell).join(",")];
      rows.forEach(function (row) {
        lines.push(cols.map(function (c) { return csvCell(row[c]); }).join(","));
      });
      downloadTextFile("paid-projects-inventory.csv", "text/csv;charset=utf-8", "\ufeff" + lines.join("\r\n"));
      return;
    }
    var payload = {
      exported_at: new Date().toISOString(),
      generated_at: ossData.generated_at || DATA.generated_at || null,
      note: "Client-side export of the rows embedded in this dashboard with your browser-local statuses. The complete local snapshot lives in gitignored data/paid_projects_inventory.json and is never published.",
      inventory_total_at_source: invTotalFromSource,
      embedded_count: invItems.length,
      filtered_count: rows.length,
      filters: {
        q: invState.q, source: invState.source, category: invState.category, reward: invState.reward,
        fresh: invState.fresh, comp: invState.comp, status: invState.status, sort: invState.sort
      },
      fx: {
        usd_inr_rate: ossSettings.usd_inr_rate || null,
        fx_rate_date: ossSettings.fx_rate_date || null,
        note: ossSettings.fx_rate_note || ""
      },
      items: rows
    };
    downloadTextFile("paid-projects-inventory.json", "application/json;charset=utf-8", JSON.stringify(payload, null, 2));
  }
  function openDraft(it) {
    var modal = document.getElementById("draft-modal");
    var ta = document.getElementById("draft-text");
    if (!modal || !ta) return;
    ta.value = proposalDraft(it);
    var titleEl = document.getElementById("draft-title");
    if (titleEl) titleEl.textContent = "Proposal comment draft — " + (it.title || "project");
    var note = document.getElementById("draft-copy-note");
    if (note) note.textContent = "";
    modal.classList.remove("hidden");
  }
  function closeDraft() {
    var modal = document.getElementById("draft-modal");
    if (modal) modal.classList.add("hidden");
  }

  function renderOss() {
    var box = document.getElementById("oss-matches");
    var empty = document.getElementById("oss-empty");
    var sub = document.getElementById("oss-sub");
    var count = document.getElementById("oss-count");
    if (sub) {
      var sBits = ["Paid open-source opportunities: bounties, mentorships, fellowships, grants and prize hackathons, ranked by personal fit, expected-reward heuristic and freshness."];
      if (ossData.catalog_verified_on) sBits.push("Curated facts verified " + ossData.catalog_verified_on + "; re-check official pages.");
      var feedBits = ossFeedStatusBits();
      if (feedBits.length) sBits.push("Feeds — " + feedBits.join(" · ") + ".");
      if (invItems.length) sBits.push((Number(ossData.inventory_total) || invItems.length) + " open projects in the full inventory below.");
      sub.textContent = sBits.join(" ");
    }
    var list = sortedOss();
    if (count) count.textContent = "Showing " + list.length + " of " + ossItems.length + " top picks";
    if (empty) {
      if (state.q.trim()) empty.innerHTML = 'No opportunities for “' + esc(state.q.trim()) + '” — clear the search or switch filters.';
      else if (ossState.filter === "saved") empty.innerHTML = "Nothing saved yet — select Save on an opportunity to keep it here.";
      else empty.innerHTML = 'No paid open-source opportunities yet. Run <span class="mono">python -X utf8 -m internship_agent oss</span> to refresh.';
      empty.classList.toggle("hidden", list.length !== 0);
    }
    if (box) box.innerHTML = list.map(renderOssCard).join("");
    renderOssFilters();
    renderInventory();
    renderOverview();
  }

  // ---------------- hackathons ----------------
  var HACK_FILTERS = [
    { k: "all", label: "All" },
    { k: "near", label: "Near you" },
    { k: "online", label: "Online" },
    { k: "offline", label: "In person" },
    { k: "hybrid", label: "Hybrid" },
    { k: "free", label: "Free" },
    { k: "paid", label: "Paid" },
    { k: "unknown", label: "Fee not stated" },
    { k: "saved", label: "Saved" }
  ];
  function hackFreeOnly() {
    return ((hackData.settings || {}).fee_policy || "free_only") === "free_only";
  }
  var HACK_SOURCE_LABEL = {
    devpost: "Devpost", devfolio: "Devfolio", mlh: "MLH", unstop: "Unstop", dorahacks: "DoraHacks",
    hackerearth: "HackerEarth", hack2skill: "Hack2skill", kaggle: "Kaggle", techfests: "University tech fests"
  };
  function hackSearchOk(it) {
    var q = state.q.trim().toLowerCase();
    if (!q) return true;
    var b = it.breakdown || {};
    var hay = [
      it.title, it.org, it.mode_label, it.cost_label, it.status_label, it.cost_text, it.near_label, it.location_note,
      it.location, it.city, it.region, it.country, it.venue, it.source_label, it.source,
      (it.also_on || []).join(" "), (it.themes || []).join(" "), (it.skills || []).join(" "),
      it.eligibility_text, it.eligibility_note, it.description, it.prize_text, it.team_text,
      (it.reasons || []).join(" "), (it.caveats || []).join(" "),
      (b.matched_skills || []).join(" "), (b.matched_learning || []).join(" "), (b.matched_domains || []).join(" ")
    ].join(" ").toLowerCase();
    return q.split(/\s+/).every(function (t) { return hay.indexOf(t) !== -1; });
  }
  function hackFilterOk(it, f) {
    f = f || hackState.filter;
    if (f === "saved") return saved.has(String(it.id));
    if (f === "all") return true;
    if (f === "near") return !!it.near_me;
    if (f === "free" || f === "paid") return it.cost === f;
    if (f === "unknown") return it.cost === "unknown";
    if (f === "mode_unknown") return it.mode === "unknown";
    return it.mode === f;
  }
  function hackFilterCounts() {
    var base = hackItems.filter(hackSearchOk);
    var counts = { all: base.length };
    ["near", "online", "offline", "hybrid", "free", "paid", "unknown", "mode_unknown", "saved"].forEach(function (k) {
      counts[k] = base.filter(function (it) { return hackFilterOk(it, k); }).length;
    });
    return { base: base, counts: counts };
  }
  function renderHackFilters() {
    var el = document.getElementById("hack-filters");
    if (!el) return;
    var info = hackFilterCounts();
    var counts = info.counts;
    var defs = HACK_FILTERS.filter(function (d) {
      if (hackFreeOnly() && (d.k === "paid" || d.k === "unknown")) return false;
      if (d.k === "all" || d.k === "near" || d.k === "saved") return true;
      return counts[d.k] > 0 || hackState.filter === d.k;
    });
    if (counts.mode_unknown > 0 || hackState.filter === "mode_unknown") {
      defs.splice(defs.length - 1, 0, { k: "mode_unknown", label: "Format not stated" });
    }
    if (!defs.some(function (d) { return d.k === hackState.filter; })) hackState.filter = "all";
    el.innerHTML = defs.map(function (d) {
      return '<option value="' + esc(d.k) + '">' + esc(d.label) + " (" + (counts[d.k] || 0) + ")</option>";
    }).join("");
    el.value = hackState.filter;
  }
  function renderHackSummary() {
    var el = document.getElementById("hack-summary");
    if (!el) return;
    var counts = hackFilterCounts().counts;
    var freeOnly = hackFreeOnly();
    var allChips = [
      { k: "near", label: "Near you", n: counts.near },
      { k: "online", label: "Online", n: counts.online },
      { k: "offline", label: "In person", n: counts.offline },
      { k: "free", label: "Free (explicit)", n: counts.free },
      { k: "paid", label: "Paid", n: counts.paid },
      { k: "unknown", label: "Fee not stated", n: counts.unknown }
    ];
    var chips = allChips.filter(function (x) {
      if (freeOnly && (x.k === "paid" || x.k === "unknown")) return false;
      return x.n > 0;
    });
    var showAll = chips.some(function (x) { return hackState.filter === x.k; });
    var sum = hackData.summary || {};
    var hiddenBits = [];
    if (freeOnly) {
      var hp = Number(sum.hidden_paid || 0), hu = Number(sum.hidden_fee_unknown || 0), he = Number(sum.hidden_eligibility || 0);
      if (hp || hu) hiddenBits.push(hp + " paid + " + hu + " fee-not-stated hidden (free-only policy)");
      if (he) hiddenBits.push(he + " explicit eligibility mismatch" + (he === 1 ? "" : "es") + " hidden");
    }
    var hiddenNote = hiddenBits.length ? '<p class="hack-hidden-note">' + esc(hiddenBits.join(" · ")) + '.</p>' : "";
    el.innerHTML = (chips.length
      ? '<span class="lbl">Quick filters</span>' +
        (showAll ? '<button type="button" class="tag chip-btn" data-hack-quick="all">Show all</button>' : "") +
        chips.map(function (x) {
          var on = hackState.filter === x.k;
          return '<button type="button" class="tag chip-btn' + (on ? " on" : "") + '" data-hack-quick="' + x.k + '" aria-pressed="' + on + '">' +
            esc(x.label) + ' <span class="num">' + x.n + '</span></button>';
        }).join("")
      : "") + hiddenNote;
  }
  function hackStatusShort(it) {
    var s = String(it.status || "unknown");
    if (s === "closing_soon") return { label: "Closing soon", cls: "tag warn" };
    if (s === "in_progress") return { label: "In progress", cls: "tag warn" };
    if (s === "upcoming") return { label: "Upcoming", cls: "tag" };
    if (s === "reg_closed") return { label: "Registration passed — verify", cls: "tag warn" };
    return { label: "Dates not stated — verify", cls: "tag warn" };
  }
  function renderHackCard(it) {
    var b = it.breakdown || {};
    var score = Math.round(Number(it.score) || 0);
    var scoreCls = score >= 70 ? "high" : (score >= 55 ? "mid" : "");
    var mode = String(it.mode || "unknown");
    var modeLabel = it.mode_label || HACK_MODE_LABEL[mode] || HACK_MODE_LABEL.unknown;
    var modeCls = mode === "online" ? "tag accent" : (mode === "unknown" ? "tag warn" : "tag");
    var cost = String(it.cost || "unknown");
    var costLabel = it.cost_label || (cost === "free" ? "Free" : cost === "paid" ? "Paid" : "Fee not stated");
    var costCls = cost === "free" ? "tag accent" : (cost === "paid" ? "tag warn" : "tag");
    var shortStatus = hackStatusShort(it);
    var nearLabel = it.near_label || (mode === "online" ? "Online — join from anywhere" : "Location not stated — verify");
    var whereLine = mode === "online" ? nearLabel : modeLabel + " · " + nearLabel;
    var datesText = it.date_text || "Dates not stated — verify";
    var whenLine = datesText + (it.status_label ? " · " + it.status_label : "");
    var feeText = it.cost_text || (cost === "free" ? "Free registration" : cost === "paid" ? "Paid registration" : "Fee not stated — verify on the official page");
    var applyUrl = it.apply_url || it.url || "";
    var listingUrl = it.url || "";
    var orgLine = [it.org, it.source_label || it.source || ""].filter(Boolean).join(" · ");
    var alsoLine = (it.also_on || []).length ? " · Also on " + it.also_on.join(", ") : "";
    var prizeHtml = it.prize_text ? '<p class="hack-prize"><span class="lbl">Prize pool</span>' + esc(it.prize_text) + '</p>' : "";
    var descHtml = it.description ? '<p class="hack-desc">' + esc(it.description) + '</p>' : "";
    var matched = (b.matched_skills || []);
    var skillChips = matched.length
      ? '<div class="card-skills"><span class="lbl">Skills matched</span>' + matched.slice(0, 4).map(function (s) { return '<span class="chip">' + esc(s) + '</span>'; }).join("") + '</div>'
      : "";

    var bars =
      bar("Skill fit", b.skills, true) +
      bar("Relevance", b.relevance) +
      bar("Access", b.access) +
      bar("Cost fit", b.cost) +
      bar("Timing", b.timing) +
      bar("Beginner", b.beginner);
    var matchedLearning = (b.matched_learning || []);
    var matchedDomains = (b.matched_domains || []);
    var caveats = (it.caveats || []).slice();
    (b.gates || []).forEach(function (g) { if (g && caveats.indexOf(g) === -1) caveats.push(g); });
    var bits = "";
    if (b.multiplier != null && Number(b.multiplier) < 1) {
      bits += '<p class="detail-note"><span class="lbl">Fit adjustment:</span> ×' + esc(b.multiplier) + (b.raw_score != null ? ' (raw ' + esc(b.raw_score) + ')' : '') + '</p>';
    }
    if (matched.length) bits += '<p class="detail-note"><span class="lbl">Your skills found here:</span> ' + esc(matched.join(", ")) + '</p>';
    if (matchedLearning.length) bits += '<p class="detail-note"><span class="lbl">Learning goals covered:</span> ' + esc(matchedLearning.join(", ")) + '</p>';
    if (matchedDomains.length) bits += '<p class="detail-note"><span class="lbl">Themes:</span> ' + esc(matchedDomains.join(", ")) + '</p>';
    bits += '<p class="detail-note"><span class="lbl">Eligibility:</span> ' + esc(it.eligibility_note || "Eligibility not stated — verify") + '</p>';
    if (it.team_text) bits += '<p class="detail-note"><span class="lbl">Team:</span> ' + esc(it.team_text) + '</p>';
    if (it.location_note) bits += '<p class="detail-note"><span class="lbl">Near me:</span> ' + esc(it.location_note) + '</p>';
    var reasons = (it.reasons || []).filter(function (r) { return String(r || "").trim(); });
    var reasonHtml = reasons.map(function (r) { return '<li>' + esc(r) + '</li>'; }).join("");
    var caveatHtml = caveats.map(function (c) { return '<li class="warn">' + esc(c) + '</li>'; }).join("");
    var sourceBits = [it.source_label || it.source || "source"];
    if (it.fetched_at) sourceBits.push("listing fetched " + fmtDate(it.fetched_at));
    if ((it.also_on || []).length) sourceBits.push("also listed on " + it.also_on.join(", "));
    var listingLink = (listingUrl && listingUrl !== applyUrl)
      ? '<a class="text-link" href="' + escapeAttr(listingUrl) + '" target="_blank" rel="noopener noreferrer">listing</a>'
      : "";
    var details =
      '<details class="more"><summary>Details and fit breakdown</summary>' +
        '<div class="bars">' + bars + '</div>' +
        bits +
        (reasonHtml || caveatHtml ? '<ul class="reasons">' + reasonHtml + caveatHtml + '</ul>' : "") +
        '<p class="detail-note"><span class="lbl">Source:</span> ' + esc(sourceBits.join(" · ")) + (listingLink ? ' · ' + listingLink : "") + '</p>' +
      '</details>';

    return '<article class="card" data-uid="' + escapeAttr(it.id || "") + '">' +
      '<div class="card-head">' +
        '<div>' +
          '<h3 class="card-title"><a href="' + escapeAttr(applyUrl || "#") + '" target="_blank" rel="noopener noreferrer">' + esc(it.title || "Hackathon") + '</a></h3>' +
          '<p class="card-sub"><span>' + esc(orgLine) + '</span>' + (alsoLine ? '<span class="sep">·</span><span>' + esc(alsoLine.replace(/^ · /, "")) + '</span>' : "") + '</p>' +
        '</div>' +
        '<button type="button" class="score-btn ' + scoreCls + '" data-why title="Open the fit breakdown"><span class="n">' + score + '</span><span class="l">fit</span></button>' +
      '</div>' +
      '<div class="card-tags">' +
        '<span class="' + modeCls + '">' + esc(modeLabel) + '</span>' +
        '<span class="' + costCls + '">' + esc(costLabel) + '</span>' +
        '<span class="' + shortStatus.cls + '">' + esc(shortStatus.label) + '</span>' +
      '</div>' +
      prizeHtml +
      '<p class="hack-line"><strong>When</strong> ' + esc(whenLine) + '</p>' +
      '<p class="hack-line"><strong>Where</strong> ' + esc(whereLine) + '</p>' +
      '<p class="hack-line"><strong>Fee</strong> ' + esc(feeText) + '</p>' +
      skillChips + descHtml +
      '<div class="card-foot">' +
        '<div class="card-actions">' + saveBtn(it.id) +
          (applyUrl ? '<a class="btn primary" href="' + escapeAttr(applyUrl) + '" target="_blank" rel="noopener noreferrer">Open official page ' + OUT_SVG + '</a>' : "") +
        '</div>' +
      '</div>' +
      details +
    '</article>';
  }
  function sortedHack() {
    var list = hackItems.filter(function (it) { return hackFilterOk(it) && hackSearchOk(it); });
    if (hackState.sort === "deadline") {
      list.sort(function (a, b) {
        var da = a.deadline || "9999-12-31", db = b.deadline || "9999-12-31";
        return da < db ? -1 : da > db ? 1 : (b.score || 0) - (a.score || 0);
      });
    } else if (hackState.sort === "soonest") {
      list.sort(function (a, b) {
        var sa = a.starts_at || "9999-12-31", sb = b.starts_at || "9999-12-31";
        return sa < sb ? -1 : sa > sb ? 1 : (b.score || 0) - (a.score || 0);
      });
    } else {
      list.sort(function (a, b) {
        if ((b.score || 0) !== (a.score || 0)) return (b.score || 0) - (a.score || 0);
        var da = a.deadline || "9999-12-31", db = b.deadline || "9999-12-31";
        return da < db ? -1 : da > db ? 1 : 0;
      });
    }
    return list;
  }
  function renderHackathons() {
    var box = document.getElementById("hack-matches");
    var empty = document.getElementById("hack-empty");
    var count = document.getElementById("hack-count");
    var list = sortedHack();
    if (count) {
      var totalHack = Number((hackData.summary || {}).eligible);
      if (!isFinite(totalHack) || totalHack < hackItems.length) totalHack = hackItems.length;
      var bits = [];
      if (hackItems.length >= totalHack) {
        bits.push("Showing " + list.length + " of " + totalHack + " eligible upcoming");
      } else {
        bits.push("Showing " + list.length + " of " + hackItems.length + " shown (best fit + all near you)");
        bits.push(totalHack + " eligible upcoming");
      }
      if (state.q.trim()) bits.push("matching “" + state.q.trim() + "”");
      count.textContent = bits.join(" · ");
    }
    if (empty) {
      if (hackData.enabled === false) {
        empty.innerHTML = 'The hackathon section is turned off. Set <span class="mono">enabled = true</span> under <span class="mono">[hackathons]</span> in <span class="mono">config.toml</span>.';
      } else if (state.q.trim()) {
        empty.innerHTML = 'No hackathons for “' + esc(state.q.trim()) + '” — clear the search or switch filters.';
      } else if (hackState.filter === "saved") {
        empty.innerHTML = "Nothing saved yet — select Save on a hackathon to keep it here.";
      } else if (hackState.filter !== "all") {
        empty.innerHTML = "No upcoming hackathons match this filter right now.";
      } else {
        empty.innerHTML = 'No upcoming hackathons matched yet. Run <span class="mono">python -X utf8 -m internship_agent hackathons</span> to refresh the listings.';
      }
      empty.classList.toggle("hidden", list.length !== 0);
    }
    if (box) box.innerHTML = list.map(renderHackCard).join("");
    renderHackFilters();
    renderHackSummary();
    renderOverview();
  }

  function renderCareer() {
    var el = document.getElementById("career-links");
    if (!el) return;
    var links = Array.isArray(DATA.career_links) ? DATA.career_links : [];
    el.innerHTML = links.map(function (l) {
      return '<a class="link-card" href="' + escapeAttr(l.url) + '" target="_blank" rel="noopener noreferrer"><span>' + esc(l.name) + '</span>' + OUT_SVG + '</a>';
    }).join("");
    var count = document.getElementById("career-count");
    if (count) count.textContent = links.length + " official career page" + (links.length === 1 ? "" : "s");
  }

  function renderFooter() {
    var el = document.getElementById("footer");
    if (!el) return;
    var failed = (DATA.sources_failed || []);
    var failedHtml = failed.length
      ? '<p>Unreachable sources this run: ' + esc(failed.slice(0, 12).map(function (f) { return f.source; }).join(", ")) + (failed.length > 12 ? " …" : "") + '</p>'
      : "";
    el.innerHTML =
      "<p><strong>Verify before you apply.</strong> Scores are heuristic rankings, not guarantees. Always open the posting on the company’s official careers page. <strong>Never pay any fee</strong> for an internship (registration, training, kit, deposit) and never share Aadhaar/PAN/bank details before a written offer. For hackathons, only events explicitly labelled Free are shown by default — paid and fee-not-stated events are hidden; verify what any fee covers on the official page.</p>" +
      '<p>Generated ' + esc(DATA.generated_at ? fmtDate(DATA.generated_at) : "") + ' · GitHub + LinkedIn profile → official ATS boards and free feeds → eligibility gates + TF-IDF similarity + scam filtering. Hackathons from Devpost, Devfolio, MLH, Unstop, DoraHacks, HackerEarth, Hack2skill, Kaggle and curated university tech fests (refreshed weekly). No paid services, no external trackers.</p>' +
      failedHtml;
  }

  // ---------------- views ----------------
  function setView(view, opts) {
    opts = opts || {};
    if (!VIEW_META[view]) view = "overview";
    state.view = view;
    each(document.querySelectorAll("[data-view-panel]"), function (panel) {
      panel.classList.toggle("active", panel.getAttribute("data-view-panel") === view);
    });
    each(document.querySelectorAll(".nav-item[data-view]"), function (btn) {
      var on = btn.getAttribute("data-view") === view;
      btn.classList.toggle("current", on);
      if (on) btn.setAttribute("aria-current", "page"); else btn.removeAttribute("aria-current");
    });
    var title = document.getElementById("view-title");
    if (title) title.textContent = VIEW_META[view].title;
    if (!opts.keepHash) syncHash();
    if (!opts.noScroll) window.scrollTo(0, 0);
  }

  // ---------------- URL state ----------------
  function readHash() {
    var h = (location.hash || "").replace(/^#/, "");
    if (!h) return;
    if (h === "matches" || h === "matches-section") { state.view = "internships"; return; }
    if (h === "paid-oss-section") { state.view = "oss"; return; }
    if (h === "careers-section") { state.view = "careers"; return; }
    if (h === "how-section") { state.view = "how"; return; }
    var explicitView = false;
    var hasListState = false;
    var hasHackState = false;
    h.split("&").forEach(function (pair) {
      var kv = pair.split("=");
      var k = decodeURIComponent(kv[0] || "");
      var v = decodeURIComponent(kv[1] || "");
      if (k === "v" && VIEW_META[v]) { state.view = v; explicitView = true; }
      else if (k === "q") { state.q = v; hasListState = true; }
      else if (k === "f") { state.filter = v; hasListState = true; }
      else if (k === "s") { state.sort = v; hasListState = true; }
      else if (k === "of") { ossState.filter = v; hasListState = true; }
      else if (k === "os") { ossState.sort = v; hasListState = true; }
      else if (k === "hf") { hackState.filter = v; hasHackState = true; }
      else if (k === "hs") { hackState.sort = v; hasHackState = true; }
    });
    if (!explicitView && (hasHackState || hasListState)) {
      if (hasHackState) state.view = "hackathons";
      else state.view = (ossState.filter !== "all" || ossState.sort !== "score") ? "oss" : "internships";
    }
  }
  function syncHash() {
    var parts = [];
    if (state.view !== "overview") parts.push("v=" + encodeURIComponent(state.view));
    if (state.q) parts.push("q=" + encodeURIComponent(state.q));
    if (state.filter !== "all") parts.push("f=" + encodeURIComponent(state.filter));
    if (state.sort !== "score") parts.push("s=" + encodeURIComponent(state.sort));
    if (ossState.filter !== "all") parts.push("of=" + encodeURIComponent(ossState.filter));
    if (ossState.sort !== "score") parts.push("os=" + encodeURIComponent(ossState.sort));
    if (hackState.filter !== "all") parts.push("hf=" + encodeURIComponent(hackState.filter));
    if (hackState.sort !== "score") parts.push("hs=" + encodeURIComponent(hackState.sort));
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
    if (state.q && state.view !== "internships" && state.view !== "oss" && state.view !== "hackathons") {
      setView("internships", { keepHash: true, noScroll: true });
    }
    syncHash();
    render();
    renderOss();
    renderHackathons();
  }
  if (searchEl) searchEl.addEventListener("input", function (e) { onSearch(e.target.value); });
  if (clearEl) clearEl.addEventListener("click", function () {
    if (searchEl) { searchEl.value = ""; searchEl.focus(); }
    onSearch("");
  });

  var filtersEl = document.getElementById("filters");
  if (filtersEl) {
    filtersEl.addEventListener("change", function (e) {
      state.filter = e.target.value || "all";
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
    ossFiltersEl.addEventListener("change", function (e) {
      ossState.filter = e.target.value || "all";
      syncHash();
      renderOss();
    });
  }
  var ossSortEl = document.getElementById("oss-sort");
  if (ossSortEl) {
    ossSortEl.addEventListener("change", function (e) { ossState.sort = e.target.value; syncHash(); renderOss(); });
  }
  var hackFiltersEl = document.getElementById("hack-filters");
  if (hackFiltersEl) {
    hackFiltersEl.addEventListener("change", function (e) {
      hackState.filter = e.target.value || "all";
      syncHash();
      renderHackathons();
    });
  }
  var hackSortEl = document.getElementById("hack-sort");
  if (hackSortEl) {
    hackSortEl.addEventListener("change", function (e) { hackState.sort = e.target.value; syncHash(); renderHackathons(); });
  }
  // ---- paid-project inventory controls ----
  var invSearchEl = document.getElementById("inv-search");
  if (invSearchEl) {
    invSearchEl.addEventListener("input", function (e) { invState.q = e.target.value || ""; invState.page = 1; renderInventory(); });
  }
  [
    ["inv-source", "source"], ["inv-category", "category"], ["inv-reward", "reward"],
    ["inv-fresh", "fresh"], ["inv-comp", "comp"], ["inv-status", "status"], ["inv-sort", "sort"]
  ].forEach(function (pair) {
    var el = document.getElementById(pair[0]);
    if (el) {
      el.addEventListener("change", function (e) {
        invState[pair[1]] = e.target.value || "all";
        invState.page = 1;
        renderInventory();
      });
    }
  });
  var invPageSizeEl = document.getElementById("inv-page-size");
  if (invPageSizeEl) {
    invPageSizeEl.addEventListener("change", function (e) {
      invState.pageSize = Number(e.target.value) || 30;
      invState.page = 1;
      renderInventory();
    });
  }
  var invPrevEl = document.getElementById("inv-prev");
  if (invPrevEl) {
    invPrevEl.addEventListener("click", function () {
      if (invState.page > 1) { invState.page -= 1; renderInventory(); }
    });
  }
  var invNextEl = document.getElementById("inv-next");
  if (invNextEl) {
    invNextEl.addEventListener("click", function () {
      if (invState.page < invPageCount) { invState.page += 1; renderInventory(); }
    });
  }
  var invExportJsonEl = document.getElementById("inv-export-json");
  if (invExportJsonEl) invExportJsonEl.addEventListener("click", function () { exportInventory("json"); });
  var invExportCsvEl = document.getElementById("inv-export-csv");
  if (invExportCsvEl) invExportCsvEl.addEventListener("click", function () { exportInventory("csv"); });
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t && t.getAttribute && t.hasAttribute("data-paid-status")) {
      setPaidStatus(t.getAttribute("data-paid-status"), t.value);
    }
  });
  var draftCloseBtn = document.getElementById("draft-close");
  if (draftCloseBtn) draftCloseBtn.addEventListener("click", closeDraft);
  var draftModalEl = document.getElementById("draft-modal");
  if (draftModalEl) {
    draftModalEl.addEventListener("click", function (e) { if (e.target === draftModalEl) closeDraft(); });
  }
  var draftCopyBtn = document.getElementById("draft-copy");
  if (draftCopyBtn) {
    draftCopyBtn.addEventListener("click", function () {
      var ta = document.getElementById("draft-text");
      var note = document.getElementById("draft-copy-note");
      if (!ta) return;
      function copied() { if (note) note.textContent = "Copied — paste it on the project page yourself."; }
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(ta.value).then(copied, function () {
            ta.focus(); ta.select();
            try { document.execCommand("copy"); copied(); } catch (err) {}
          });
          return;
        }
      } catch (e) {}
      ta.focus(); ta.select();
      try { document.execCommand("copy"); copied(); } catch (err) {}
    });
  }

  // navigation and "view all" buttons
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (!t.closest) return;
    var nav = t.closest("[data-view]");
    if (nav) {
      e.preventDefault();
      setView(nav.getAttribute("data-view"));
      return;
    }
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
    var quick = t.closest("[data-hack-quick]");
    if (quick) {
      var qk = quick.getAttribute("data-hack-quick") || "all";
      hackState.filter = (hackState.filter === qk) ? "all" : qk;
      syncHash();
      renderHackathons();
      return;
    }
    var draftBtn = t.closest("[data-draft]");
    if (draftBtn) {
      var did = String(draftBtn.getAttribute("data-draft") || "");
      var allPaid = invItems.concat(ossItems);
      var chosen = null;
      for (var di = 0; di < allPaid.length; di++) {
        if (paidKey(allPaid[di]) === did) { chosen = allPaid[di]; break; }
      }
      if (chosen) openDraft(chosen);
      return;
    }
    var sv = t.closest("[data-save]");
    if (sv) {
      var id = String(sv.getAttribute("data-save") || "");
      if (saved.has(id)) saved.delete(id); else saved.add(id);
      persistSaved();
      render();
      renderOss();
      renderHackathons();
    }
  });

  // "/" focuses search, Esc clears it
  document.addEventListener("keydown", function (e) {
    var t = document.activeElement;
    var tag = t ? t.tagName : "";
    if (e.key === "Escape") {
      var modalEl = document.getElementById("draft-modal");
      if (modalEl && !modalEl.classList.contains("hidden")) { closeDraft(); return; }
    }
    if (e.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
      e.preventDefault();
      if (searchEl) { searchEl.focus(); searchEl.select(); }
    } else if (e.key === "Escape" && t === searchEl && searchEl.value) {
      searchEl.value = "";
      onSearch("");
    }
  });

  // ---------------- init ----------------
  readHash();
  if (searchEl) searchEl.value = state.q;
  if (clearEl) clearEl.classList.toggle("hidden", !state.q);
  if (sortEl) sortEl.value = state.sort;
  if (ossSortEl) ossSortEl.value = ossState.sort;
  if (hackSortEl) hackSortEl.value = hackState.sort;

  renderStats();
  renderProfile();
  renderEligibility();
  renderHow();
  renderGateInfo();
  renderOssFilters();
  renderOss();
  renderInventory();
  renderCareer();
  renderFooter();
  render();
  renderHackathons();
  setView(state.view, { keepHash: true, noScroll: true });
})();
</script>
</body>
</html>
"""
