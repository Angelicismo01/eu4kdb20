#!/usr/bin/env python3
"""One-shot: generate tools/manifest.json from raw/*.html.

Title = saved filename minus the " - Europa Universalis 4 Wiki" suffix.
Category from the rules below (default: mechanics). Description = first
sentence of the page's lead paragraph (hand-tune afterwards if weak).
"""
import json, os, re, sys

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest.json")

SCRIPTING = {
    "Triggers", "Effects", "Scopes", "Modifier list", "Variables",
    "On Actions", "Defines", "Customizable localization", "Localisation",
    "Scripted function modding", "Scripting Tutorial", "Run files",
    "List of Effects, Modifiers, Scopes, Triggers, and Localization Strings (Oh My!) _ Paradox Interactive Forums",
}
ASSETS = {
    "Model modding", "Unit models", "Music modding", "Sound modding",
    "Font modding", "Graphical asset modding", "Interface modding",
    "List of event pictures",
}
META = {
    "Modding", "Mod structure", "Mod troubleshooting", "Checksum",
    "Save-game editing", "Console commands",
}

def kebab(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")

def category(title):
    if title in SCRIPTING: return "scripting"
    if title in ASSETS: return "assets"
    if title in META: return "meta"
    return "mechanics"

def lead_sentence(path):
    html = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r'class="mw-parser-output"', html)
    body = html[m.end():] if m else html
    for p in re.finditer(r"<p[^>]*>(.*?)</p>", body, flags=re.S):
        text = re.sub(r"<[^>]+>", "", p.group(1))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > 40:
            return (text.split(". ")[0] + ".")[:160]
    return ""

def main():
    if not os.path.isdir(RAW):
        print("error: raw/ source corpus is unavailable; manifest was left unchanged", file=sys.stderr)
        return 2
    manifest = {}
    for fn in sorted(os.listdir(RAW)):
        if not fn.endswith(".html"):
            continue
        title = fn[:-5]
        title = title.replace(" - Europa Universalis 4 Wiki", "")
        cat = category(title)
        manifest[title] = {
            "file": "%s/%s.md" % (cat, kebab(title)),
            "category": cat,
            "description": lead_sentence(os.path.join(RAW, fn)),
        }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
    print("wrote %d entries -> %s" % (len(manifest), OUT))

if __name__ == "__main__":
    sys.exit(main())
