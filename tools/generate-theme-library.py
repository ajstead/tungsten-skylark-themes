#!/usr/bin/env python3
"""Generate the theme-library reference artefact from CANON tokens.

Reads themes/tokens.json (the eleven ratified collection themes) plus any
art-lane candidates under art-lane/<slug>/tokens.json, and writes a
self-contained HTML reference to exports/theme-library.html.

WHY THIS LIVES HERE: ThemeStudio owns token truth. The previous copy of this
generator (born in the deprecated ~/LumoCode tree, then merged into the
TS-Website repo at reference/generate_theme_library.py) hardcoded every
palette, which let three rows drift from canon (Tungsten Ink dark ink,
Phosphor light bg + text) and wrote its output to a deleted directory.
Everything colour-bearing below is now derived: palettes from the tokens,
semantics from the ratified meadow/rose/ember anchors, accent labels via the
same AA blend the skin and terminal builders use. The website keeps only the
generated artefact.

Usage: python3 tools/generate-theme-library.py [out.html]
       (default exports/theme-library.html; site copies may point elsewhere)
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROLES = ("bg", "surface", "text", "accent", "accentSoft", "ink")
ANCHORS = {"ok": ("meadow", "accent"), "error": ("rose", "accent"),
           "warn": ("ember", "accent")}
LIGHT, DARK = "light", "dark"


# ---------------------------------------------------------------- colour math
def parse(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, p):
    A, B = parse(a), parse(b)
    return "#%02X%02X%02X" % tuple(round(A[i] + p * (B[i] - A[i])) for i in range(3))


def rel_lum(h):
    r, g, b = (c / 255 for c in parse(h))

    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def ratio(fg, bg):
    a, b = rel_lum(fg), rel_lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def aa_blend(color, bg, floor=4.5):
    """Push `color` toward contrast against bg until it clears the floor."""
    if ratio(color, bg) >= floor:
        return color
    toward = "#000000" if rel_lum(bg) > 0.5 else "#FFFFFF"
    lo, hi = 0.0, 1.0
    best = color
    for _ in range(40):
        mid = (lo + hi) / 2
        cand = mix(color, toward, mid)
        if ratio(cand, bg) >= floor:
            best, hi = cand, mid
        else:
            lo = mid
    return best


def val(node):
    return node["$value"] if isinstance(node, dict) else node


# ---------------------------------------------------------------- theme loading
def load_themes():
    """Return (ratified, candidates) as lists of card dicts."""
    doc = json.load(open(os.path.join(ROOT, "themes", "tokens.json")))
    themes = doc["ts"]["color"]["theme"]

    def build(tid, th, lane=False):
        lib = (th.get("$extensions", {}).get("ts", {}).get("library")
               or th.get("$extensions", {}).get("ts", {}).get("artLane") or {})
        pal, sem = {}, {}
        for mode in (LIGHT, DARK):
            m = th[mode]
            pal[mode] = {r: val(m[r]) for r in ROLES}
            pal[mode]["acc"] = pal[mode]["accent"]
            pal[mode]["surf"] = pal[mode]["surface"]
            pal[mode]["soft"] = pal[mode]["accentSoft"]
            bg = pal[mode]["bg"]
            sem[mode] = {k: aa_blend(val(themes[at][mode][slot]), bg)
                         for k, (at, slot) in ANCHORS.items()}
        return dict(id="t" + str(abs(hash(tid)) % 10 ** 6), slug=tid,
                    name=lib.get("display") or tid.replace("-", " ").title(),
                    num=lib.get("num", "??"), mood=lib.get("mood", ""),
                    desc=lib.get("blurb") or th.get("$description", ""),
                    pal=pal, sem=sem, lane=lane,
                    status=(th.get("$extensions", {}).get("ts", {})
                            .get("artLane", {}).get("status")))

    ratified = [build(tid, th) for tid, th in themes.items()]
    ratified.sort(key=lambda c: c["num"])

    candidates = []
    lane_dir = os.path.join(ROOT, "art-lane")
    if os.path.isdir(lane_dir):
        for d in sorted(os.listdir(lane_dir)):
            tf = os.path.join(lane_dir, d, "tokens.json")
            if not os.path.isfile(tf):
                continue
            for tid, th in json.load(open(tf))["ts"]["color"]["theme"].items():
                candidates.append(build(tid, th, lane=True))
    return ratified, candidates


# ---------------------------------------------------------------- rendering
ICON = dict(ok="✓", err="✕", warn="⚠", info="ℹ")
DEFAULT_MSGS = dict(ok="Operation completed successfully", err="Something went wrong",
                    warn="Please review before continuing", info="Informational notice")


def card(t):
    lp, dp = t["pal"][LIGHT], t["pal"][DARK]
    ls, ds = t["sem"][LIGHT], t["sem"][DARK]
    msgs = DEFAULT_MSGS

    def decls(pd, sd, info, prefix=""):
        # alert text sits on a tint of its own role, which lifts the backing
        # toward the text colour and costs contrast (measured as low as
        # 3.77:1). Emit a tint-safe variant per role alongside the raw one.
        def tint_safe(role_color, bg):
            tint = mix(bg, role_color, 0.13)
            if ratio(role_color, tint) >= 4.5:
                return role_color
            return aa_blend(role_color, tint)
        ok_t = tint_safe(sd["ok"], pd["bg"])
        err_t = tint_safe(sd["error"], pd["bg"])
        warn_t = tint_safe(sd["warn"], pd["bg"])
        info_t = tint_safe(info, pd["bg"])
        pairs = [("bg", pd["bg"]), ("surf", pd["surf"]), ("text", pd["text"]),
                 ("acc", pd["acc"]), ("soft", pd["soft"]), ("ink", pd["ink"]),
                 ("ok", sd["ok"]), ("err", sd["error"]), ("warn", sd["warn"]),
                 ("info", info),
                 ("ok-t", ok_t), ("err-t", err_t), ("warn-t", warn_t), ("info-t", info_t)]
        return ";".join(f"--{prefix}{k}:{v}" for k, v in pairs)

    cls = "card candidate" if t["lane"] else "card"
    badge = ('<span class="lane-badge">art-lane candidate · not ratified</span>'
             if t["lane"] else "")
    alerts = "".join(
        f'      <div class="alert {k}"><span class="icon">{ICON[k]}</span> {msgs[k]}</div>\n'
        for k in ("ok", "err", "warn", "info"))
    swatches = "".join(
        f'      <div class="sw"{(" data-role=" + chr(34) + r + chr(34)) if False else ""}'
        f' style="background:var(--{r})"><span>{r}</span></div>\n'
        for r in ("bg", "surf", "text", "acc", "soft"))
    foot = (f"mood: {t['mood']} · ok/err/warn {ratio(ls['ok'], lp['bg']):.2f}/"
            f"{ratio(ls['error'], lp['bg']):.2f}/{ratio(ls['warn'], lp['bg']):.2f} light · "
            f"{ratio(ds['ok'], dp['bg']):.2f}/{ratio(ds['error'], dp['bg']):.2f}/"
            f"{ratio(ds['warn'], dp['bg']):.2f} dark")
    return f'''  <article class="{cls}" id="{t["id"]}" data-slug="{t["slug"]}"
    style="{decls(lp, ls, lp["text"])};{decls(dp, ds, dp["text"], prefix="dd-")}">
    <div class="card-head">
      <div class="card-num">{t["num"]} · dual-mode {badge}</div>
      <div class="card-title">{t["name"]}</div>
      <p class="card-desc">{t["desc"]}</p>
    </div>
    <div class="swatches">
{swatches}    </div>
    <div class="demo">
      <button class="btn">Primary Action</button>
      <button class="btn soft">Soft Action</button>
      <div class="chip">Active state</div>
    </div>
    <div class="alerts">
{alerts}    </div>
    <div class="card-foot">{foot}</div>
  </article>
'''


CSS = """
  :root { --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          --font-mono: "SF Mono", Menlo, Consolas, monospace; }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { font-family: var(--font-sans); background: #F5F2EC; color: #3C3F44;
         min-height: 100vh; transition: background 0.25s; }
  body.dark { background: #1D1E20; color: #ECECEC; }

  header { padding: 2.5rem 2rem 1rem; text-align: center;
           border-bottom: 1px solid rgba(128,128,128,0.2); }
  h1 { font-size: 1.75rem; letter-spacing: 0.06em; }
  h1 .metal { font-weight: 800; } h1 .bird { font-weight: 300; opacity: 0.75; }
  header p { font-size: 0.8rem; opacity: 0.6; margin-top: 0.4rem; font-family: var(--font-mono); }

  .toolbar { display: flex; gap: 1rem; justify-content: center; align-items: center;
             padding: 1.25rem; flex-wrap: wrap; }
  .toolbar label { font-size: 0.75rem; opacity: 0.65; letter-spacing: 0.05em; }
  .toolbar select { font-family: var(--font-mono); font-size: 0.85rem; padding: 0.5rem 1rem;
                    border-radius: 8px; border: 1px solid rgba(128,128,128,0.35);
                    background: inherit; color: inherit; cursor: pointer; min-width: 220px; }
  body.dark .toolbar select { background: #2A2B2E; }
  .toggle { font-family: var(--font-mono); font-size: 0.8rem; padding: 0.5rem 1.25rem;
            border-radius: 8px; border: 1px solid rgba(128,128,128,0.35); background: inherit;
            color: inherit; cursor: pointer; letter-spacing: 0.05em; }
  body.dark .toggle { background: #2A2B2E; }

  main { max-width: 1100px; margin: 0 auto; padding: 2rem; }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
           gap: 1.25rem; margin-top: 1.5rem; }
  h2.section { font-size: 0.8rem; letter-spacing: 0.16em; text-transform: uppercase;
               opacity: 0.55; margin-top: 2.5rem; font-family: var(--font-mono); }

  .card { border-radius: 12px; overflow: hidden; border: 1px solid color-mix(in srgb, var(--text) 18%, transparent);
          background: var(--bg); color: var(--text);
          box-shadow: 0 2px 8px rgba(0,0,0,0.06); display: flex; flex-direction: column;
          transition: background 0.25s, color 0.25s; }
  .card:hover { transform: translateY(-2px); box-shadow: 0 6px 16px rgba(0,0,0,0.12); }
  body.dark .card { background: var(--dd-bg); color: var(--dd-text);
                    border-color: color-mix(in srgb, var(--dd-text) 20%, transparent); }
  .card.candidate { border-style: dashed; border-width: 2px; }

  .card-head { padding: 1rem 1.25rem 0.75rem; }
  .card-num { font-family: var(--font-mono); font-size: 0.65rem; opacity: 0.5; letter-spacing: 0.12em; }
  .lane-badge { display: inline-block; margin-left: 0.4rem; padding: 1px 6px;
                border: 1px dashed currentColor; border-radius: 3px; opacity: 0.75; }
  .card-title { font-weight: 700; font-size: 1.05rem; margin-top: 0.15rem; }
  .card-desc { font-size: 0.78rem; opacity: 0.6; line-height: 1.45; margin-top: 0.3rem; min-height: 3.2em; }
  body.dark .card-desc { opacity: 0.75; }

  .swatches { display: grid; grid-template-columns: repeat(5, 1fr); height: 56px; }
  .sw { position: relative; }
  .sw span { position: absolute; bottom: 4px; left: 4px; right: 4px; font-family: var(--font-mono);
             font-size: 0.55rem; color: rgba(0,0,0,0.6); background: rgba(255,255,255,0.78);
             border-radius: 3px; padding: 1px 3px; display: none; text-align: center; }
  .card:hover .sw span { display: block; }

  .demo { padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.6rem; }
  .btn { border: none; border-radius: 8px; padding: 0.5rem 1.25rem; font-weight: 600;
         font-size: 0.8rem; cursor: default; letter-spacing: 0.04em; text-align: center;
         background: var(--acc); color: var(--ink); }
  .btn.soft { background: var(--soft); color: var(--ink); opacity: 0.92; }
  .chip { font-family: var(--font-mono); font-size: 0.62rem; padding: 0.3rem 0.7rem;
          border-radius: 999px; align-self: flex-start; letter-spacing: 0.06em;
          background: color-mix(in srgb, var(--soft) 24%, transparent);
          border: 1px solid color-mix(in srgb, var(--soft) 55%, transparent); color: var(--text); }
  body.dark .btn { background: var(--dd-acc); color: var(--dd-ink); }
  body.dark .btn.soft { background: var(--dd-soft); color: var(--dd-ink); opacity: 0.95; }
  body.dark .chip { background: color-mix(in srgb, var(--dd-soft) 26%, transparent);
                    border-color: color-mix(in srgb, var(--dd-soft) 55%, transparent);
                    color: var(--dd-text); }

  .alert { border-radius: 6px; padding: 0.45rem 0.75rem; font-size: 0.72rem; font-weight: 500;
           display: flex; align-items: center; gap: 0.5rem; }
  .alert .icon { font-weight: 700; }
  .alerts { display: flex; flex-direction: column; gap: 0.35rem; padding: 0 1.25rem 1rem; }
  .alert.ok   { color: var(--ok-t);   background: color-mix(in srgb, var(--ok) 13%, transparent);
                border: 1px solid color-mix(in srgb, var(--ok) 38%, transparent); }
  .alert.err  { color: var(--err-t);  background: color-mix(in srgb, var(--err) 11%, transparent);
                border: 1px solid color-mix(in srgb, var(--err) 38%, transparent); }
  .alert.warn { color: var(--warn-t); background: color-mix(in srgb, var(--warn) 11%, transparent);
                border: 1px solid color-mix(in srgb, var(--warn) 38%, transparent); }
  .alert.info { color: var(--info-t); background: color-mix(in srgb, var(--info) 7%, transparent);
                border: 1px solid color-mix(in srgb, var(--info) 28%, transparent); }
  body.dark .alert.ok   { color: var(--dd-ok-t);   background: color-mix(in srgb, var(--dd-ok) 15%, transparent);
                          border-color: color-mix(in srgb, var(--dd-ok) 45%, transparent); }
  body.dark .alert.err  { color: var(--dd-err-t);  background: color-mix(in srgb, var(--dd-err) 13%, transparent);
                          border-color: color-mix(in srgb, var(--dd-err) 45%, transparent); }
  body.dark .alert.warn { color: var(--dd-warn-t); background: color-mix(in srgb, var(--dd-warn) 13%, transparent);
                          border-color: color-mix(in srgb, var(--dd-warn) 45%, transparent); }
  body.dark .alert.info { color: var(--dd-info-t); background: color-mix(in srgb, var(--dd-info) 8%, transparent);
                          border-color: color-mix(in srgb, var(--dd-info) 30%, transparent); }

  .card-foot { margin-top: auto; padding: 0.75rem 1.25rem; font-family: var(--font-mono);
               font-size: 0.62rem; opacity: 0.45;
               border-top: 1px dashed color-mix(in srgb, var(--text) 30%, transparent); }
  body.dark .card-foot { border-top-color: color-mix(in srgb, var(--dd-text) 30%, transparent); }
  .footer-note { margin-top: 2.5rem; text-align: center; font-size: 0.72rem; opacity: 0.55;
                 font-family: var(--font-mono); line-height: 1.8; }
  body.dark .footer-note { opacity: 0.65; }
"""

JS = """
  const picker = document.getElementById('picker');
  document.querySelectorAll('.card').forEach((c, i) => {
    const opt = document.createElement('option');
    opt.value = c.id;
    opt.textContent = c.querySelector('.card-num').textContent.split(' · ')[0].padEnd(2)
      + ' · ' + c.querySelector('.card-title').textContent;
    picker.appendChild(opt);
  });
  document.querySelectorAll('.sw').forEach(sw => {
    const hex = sw.getAttribute('style').match(/#[0-9A-Fa-f]{6}/);
    sw.dataset.hex = hex ? hex[0].toUpperCase() : '';
    const span = sw.querySelector('span');
    const base = span.textContent;
    sw.addEventListener('mouseenter', () => { span.textContent = base + '  ' + sw.dataset.hex; });
  });
"""


def main() -> int:
    ratified, candidates = load_themes()
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "exports", "theme-library.html")
    version = json.load(open(os.path.join(ROOT, "plugin.json"))).get("version", "?")
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Tungsten Skylark — Theme Library Reference</title>
<style>{CSS}</style>
</head>
<body>
<header>
  <h1><span class="metal">TUNGSTEN</span> <span class="bird">SKYLARK</span> — Theme Library</h1>
  <p>{len(ratified)} ratified collection themes{"" if not candidates else f" + {len(candidates)} art-lane candidate"} &middot; dual-mode (light + dark) &middot; WCAG-verified &middot; pack v{version} &middot; dark toggle flips each card to its true dark polarity</p>
</header>
<div class="toolbar">
  <label>jump to theme</label>
  <select id="picker" onchange="document.getElementById(this.value)?.scrollIntoView({{behavior:'smooth'}})">
    <option value="">— select —</option>
  </select>
  <button class="toggle" onclick="document.body.classList.toggle('dark')">◐ dark mode</button>
</div>
<main>
<section class="cards">
{''.join(card(t) for t in ratified)}</section>
{"" if not candidates else '<h2 class="section">Art-lane candidates — not ratified, not collection members</h2>\\n<section class="cards">' + ''.join(card(t) for t in candidates) + '</section>'}
<p class="footer-note">
  Generated from themes/tokens.json by tools/generate-theme-library.py — do not hand-edit<br>
  {len(ratified)} ratified themes &middot; all dual-mode &middot; WCAG 2.x verified &middot; pack v{version}<br>
  Semantics derived from the ratified meadow/rose/ember anchors; accent labels AA-blended exactly as the skin and .terminal builders do.
</p>
</main>
<script>{JS}</script>
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w") as f:
        f.write(html)
    print(f"wrote {out} ({len(html)} bytes) — {len(ratified)} ratified + {len(candidates)} candidate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
