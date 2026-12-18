#!/usr/bin/env python3
"""Emit exports/ts-themes.json — a flat, app-consumable palette sheet.

Built for native clients (SkyLift, SwatchPad, Timer, MarkdownEditor) that need
exact per-theme, per-mode roles without parsing DTCG or hand-copying hexes.

Source of truth remains themes/tokens.json; every value here is derived from it
using the ratified recipes (semantic anchors, AA blending), so this file can be
regenerated at any pack version:

    python3 tools/export-theme-json.py        # -> exports/ts-themes.json

Roles per mode: bg, surface, text, accent, accent_soft, ok, warn, error,
label_ink (canonical ink for text ON an accent fill) and accent_text
(text-safe accent for accent-coloured TEXT — never equal to accent unless the
accent already clears 4.5:1 on that mode's bg).

Art-lane candidates are deliberately excluded: they are not collection themes.
"""

from __future__ import annotations

import json
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "exports", "ts-themes.json")

# ratified semantic anchors: ok/error/warn <- meadow/rose/ember accents
ANCHORS = {"ok": ("meadow", "accent"), "error": ("rose", "accent"),
           "warn": ("ember", "accent")}
ROLES = ("bg", "surface", "text", "accent", "accentSoft", "ink")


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
    return round((hi + 0.05) / (lo + 0.05), 2)


def aa_blend(color, bg, floor=4.5):
    if ratio(color, bg) >= floor:
        return color
    toward = "#000000" if rel_lum(bg) > 0.5 else "#FFFFFF"
    lo, hi, best = 0.0, 1.0, color
    for _ in range(40):
        mid = (lo + hi) / 2
        cand = mix(color, toward, mid)
        if ratio(cand, bg) >= floor:
            best, hi = cand, mid
        else:
            lo = mid
    return best


def label_on_fill(ink, accent, bg, floor=4.5):
    """Label colour for text ON an accent fill.

    Canonical `ink` where it clears AA; otherwise blend that mode's bg toward
    black until it does (the ratified StreamForge/ink-d remedy generalised).
    Returns (colour, ratio).
    """
    if ratio(ink, accent) >= floor:
        return ink, ratio(ink, accent)
    lo, hi, best = 0.0, 1.0, None
    for _ in range(40):
        mid = (lo + hi) / 2
        cand = mix(bg, "#000000", mid)
        if ratio(cand, accent) >= floor:
            best, hi = cand, mid
        else:
            lo = mid
    if best is None:
        return ink, ratio(ink, accent)
    return best, ratio(best, accent)


def safe_on(color, backing, floor=4.5):
    """Blend `color` toward the far end of the light scale until it clears AA
    against `backing` (text on a tinted chip needs this: the tint lifts the
    backing toward the text colour)."""
    if ratio(color, backing) >= floor:
        return color
    toward = "#000000" if rel_lum(backing) > 0.5 else "#FFFFFF"
    lo, hi, best = 0.0, 1.0, None
    for _ in range(40):
        mid = (lo + hi) / 2
        cand = mix(color, toward, mid)
        if ratio(cand, backing) >= floor:
            best, hi = cand, mid
        else:
            lo = mid
    return best if best is not None else color


def blend_until(bg, fg, target):
    """Smallest bg->fg blend that clears `target` contrast against bg.
    For non-text graphics (WCAG 1.4.11 wants 3:1) and secondary text (4.5:1)."""
    lo, hi, best = 0.0, 1.0, bg
    for _ in range(40):
        mid = (lo + hi) / 2
        cand = mix(bg, fg, mid)
        if ratio(cand, bg) >= target:
            best, hi = cand, mid
        else:
            lo = mid
    return best


def val(node):
    return node["$value"] if isinstance(node, dict) else node


def main() -> int:
    doc = json.load(open(os.path.join(ROOT, "themes", "tokens.json")))
    themes = doc["ts"]["color"]["theme"]
    version = json.load(open(os.path.join(ROOT, "plugin.json")))["version"]
    try:
        commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = ""

    out = {"schema": "tungsten-skylark/themes@1",
           "pack_version": version, "pack_commit": commit,
           "source_of_truth": "themes/tokens.json",
           "note": ("Generated — do not hand-edit. Semantic roles derived from the "
                    "ratified meadow/rose/ember anchors and AA-blended per mode. "
                    "label_ink is the label colour for text ON an accent fill; "
                    "accent_text is the AA-safe colour for accent-coloured TEXT."),
           "themes": []}

    for tid, th in themes.items():
        lib = th.get("$extensions", {}).get("ts", {}).get("library", {})
        entry = {"id": tid,
                 "num": lib.get("num", ""),
                 "name": lib.get("display", tid),
                 "default": tid == "skylark",
                 "modes": {}}
        for mode in ("light", "dark"):
            m = th[mode]
            pal = {r: val(m[r]) for r in ROLES}
            bg = pal["bg"]
            roles = {"bg": pal["bg"], "surface": pal["surface"], "text": pal["text"],
                     "accent": pal["accent"], "accent_soft": pal["accentSoft"],
                     "label_ink": pal["ink"]}
            for role, (anchor_tid, slot) in ANCHORS.items():
                roles[role] = aa_blend(val(themes[anchor_tid][mode][slot]), bg)
            roles["accent_text"] = (val(m["accentText"]) if "accentText" in m
                                    else aa_blend(pal["accent"], bg))
            lab, lab_ratio = label_on_fill(roles["label_ink"], roles["accent"], bg)
            roles["label_ink_safe"] = lab
            # neutral informational role: the pack does NOT invent an
            # informational hue (a derived ink<->accent mix lands on brown,
            # which collides with warn's orange). Information is chromatic-
            # free: `info` == `text`, exactly as the theme-library cards do it.
            roles["info"] = pal["text"]

            # semantic variants for real UI furniture:
            #  - on_bg: the role itself (already AA vs bg by construction)
            #  - chip_text: role blended until AA against its own 11% tint,
            #    because a tint lifts the backing toward the text colour
            #    (raw role on its tint measured as low as 3.77:1)
            #  - label_on_fill: label colour for a SOLID role-coloured fill
            chip_text, fill_label, ok_ratios = {}, {}, {}
            for role in ("ok", "warn", "error", "info"):
                tint = mix(bg, roles[role], 0.11)
                chip_text[role] = safe_on(roles[role], tint)
                fill_label[role], _ = label_on_fill(bg, roles[role], bg)
                ok_ratios[role] = {
                    "on_bg": ratio(roles[role], bg),
                    "chip_text_on_tint": ratio(chip_text[role], tint),
                    "label_on_fill": ratio(fill_label[role], roles[role]),
                }
            # diagram roles: rails are meaningful graphics (WCAG 1.4.11 wants
            # 3:1), so structure is the text colour blended only as far as it
            # must be — NOT the 16% hairline (that measures 1.2-1.7:1 and is
            # decorative only). Matched path uses accent_text, because raw
            # accent is 1.77:1 on the cream canvas and would vanish.
            structure = blend_until(bg, roles["text"], 3.0)
            label_secondary = blend_until(bg, roles["text"], 4.5)
            diagram = {
                "structure": structure,
                "structure_soft": mix(bg, roles["text"], 0.16),
                "node_fill": roles["surface"],
                "node_border": structure,
                "label": roles["text"],
                "label_secondary": label_secondary,
                "match": roles["accent_text"],
                "match_fill": roles["accent_soft"],
                "focus": roles["accent_text"],
                "spark": roles["accent_soft"],
                "ratios": {
                    "structure_on_bg": ratio(structure, bg),
                    "structure_soft_on_bg": ratio(mix(bg, roles["text"], 0.16), bg),
                    "label_on_bg": ratio(roles["text"], bg),
                    "label_secondary_on_bg": ratio(label_secondary, bg),
                    "match_on_bg": ratio(roles["accent_text"], bg),
                    "node_fill_on_bg": ratio(roles["surface"], bg),
                },
            }
            entry["modes"][mode] = {
                "roles": roles,
                "diagram": diagram,
                "semantic": {"on_bg": {r: roles[r] for r in ("ok", "warn", "error", "info")},
                             "chip_text": chip_text,
                             "label_on_fill": fill_label,
                             "chip_tint": {r: mix(bg, roles[r], 0.11) for r in ("ok", "warn", "error", "info")}},
                "contrast": {
                    "text_on_bg": ratio(roles["text"], bg),
                    "accent_on_bg": ratio(roles["accent"], bg),
                    "label_ink_on_accent": ratio(roles["label_ink"], roles["accent"]),
                    "label_ink_safe_on_accent": lab_ratio,
                    "accent_text_on_bg": ratio(roles["accent_text"], bg),
                    "semantic": ok_ratios,
                }}
        out["themes"].append(entry)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)} — {len(out['themes'])} themes, "
          f"pack v{version} ({commit})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
