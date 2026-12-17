#!/usr/bin/env python3
"""Build Rimple's knowledge site (static HTML) from her Obsidian vault.

Usage:  python3 build/build.py --vault "<path to RimplesLife/Rimple vault>" --out docs
Publishes ONLY wiki/Knowledge/** topic pages and wiki/Articles/** articles.
Never publishes sources/, Career, Personal, People or Research.
"""
import argparse, html, json, os, re, shutil, subprocess, datetime

EXCLUDE_TOPICS = set()
DROP_LINE_PATTERNS = []
# a line that links to any of these is dropped entirely (private pages, unpublished research)
PRIVATE_TARGETS = ["/wiki/Career/", "/wiki/Personal/", "/wiki/People/", "/wiki/Research/", "/sources/career/", "/sources/life/", "/To-do.md", "/Projects/"]
# Knowledge/ folders = Rimple's categories (keep in step with CLAUDE.md)
SECTIONS = [("01-Nursing-Practice","Nursing practice"),("02-Family-Medicine","Family medicine"),("03-Pharmacology","Pharmacology"),
            ("04-Chronic-Disease","Chronic disease"),("05-Prevention-Screening","Prevention & screening"),("06-Patient-Education","Patient education"),
            ("07-Public-Health","Public health"),("08-Research-Methods","Research methods"),("09-Quality-Safety-Leadership","Quality, safety & leadership"),
            ("10-ACEs-Trauma-Informed-Care","ACEs & trauma-informed care"),("11-Immunizations-Infection-Control","Immunizations & infection control"),
            ("12-Maternal-Child-Health","Maternal, child & pediatric health")]
SECTION_NAMES = dict(SECTIONS)
ORDER = [n for _, n in SECTIONS]
SITE_TITLE = "Clinic to Community"
SITE_SUB = "Rimple Bal's nursing and public health notes"
HERE = os.path.dirname(os.path.abspath(__file__))

def read(p): return open(p, encoding="utf-8").read()

def meta(md):
    t = re.search(r"^# (.+)$", md, re.M); s = re.search(r"\*\*Summary:\*\*\s*(.+)", md)
    d = re.search(r"\*\*Topic of the day:\*\*\s*(\d{4}-\d{2}-\d{2})", md)
    return (t.group(1).strip() if t else "Untitled", s.group(1).strip() if s else "", d.group(1) if d else None)

def collect(vault):
    w = os.path.join(vault, "wiki"); pages = {}
    med = os.path.join(w, "Knowledge")
    for r, _, fs in os.walk(med):
        for f in sorted(fs):
            if not f.endswith(".md") or f in EXCLUDE_TOPICS: continue
            p = os.path.join(r, f); rel = os.path.relpath(r, med); rel = "" if rel == "." else rel
            md = read(p); title, summ, _ = meta(md)
            pages[os.path.normpath(p)] = dict(kind="topic", slug=f[:-3], url=f"topics/{f[:-3]}.html", md=md,
                title=title, summary=summ, section=SECTION_NAMES.get(rel, rel))
    art = os.path.join(w, "Articles")
    if os.path.isdir(art):
        for f in sorted(os.listdir(art)):
            if not f.endswith(".md"): continue
            p = os.path.join(art, f); md = read(p); title, summ, date = meta(md)
            m = re.search(r"\*\*Topic page:\*\*\s*\[[^\]]*\]\(([^)]+)\)", md)
            topic = os.path.normpath(os.path.join(art, m.group(1))) if m else None
            pages[os.path.normpath(p)] = dict(kind="article", slug=f[:-3], url=f"articles/{f[:-3]}.html", md=md,
                title=title, summary=summ, date=date or "", topic=topic)
    return pages

LINK = re.compile(r"(?<!!)\[([^\]]+)\]\((<[^>]+>|[^)\s]+)\)")
IMG = re.compile(r"!\[([^\]]*)\]\((<[^>]+>|[^)\s]+)\)")
IMG_EXT = (".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif")
OUT_DIR = None   # set in main(); figures are copied to OUT_DIR/assets/figures

def clean_md(md, src_path, pages, root):
    out = []
    for line in md.split("\n"):
        if any(re.search(p, line, re.I) for p in DROP_LINE_PATTERNS): continue
        tg = [os.path.normpath(os.path.join(os.path.dirname(src_path), m.group(2).strip("<>"))) for m in LINK.finditer(line)]
        if any(pt in x for x in tg for pt in PRIVATE_TARGETS): continue
        out.append(line)
    md = "\n".join(out)
    def fix_img(m):
        alt, url = m.group(1), m.group(2).strip("<>")
        src = os.path.normpath(os.path.join(os.path.dirname(src_path), url))
        # only figures kept in wiki/figures are ever published
        if not (os.sep + os.path.join("wiki", "figures") + os.sep) in src or not src.lower().endswith(IMG_EXT) or not os.path.exists(src):
            return ""
        dst = os.path.join(OUT_DIR, "assets", "figures"); os.makedirs(dst, exist_ok=True)
        shutil.copy(src, os.path.join(dst, os.path.basename(src)))
        return f"![{alt}]({root}assets/figures/{os.path.basename(src)})"
    md = IMG.sub(fix_img, md)
    def fix(m):
        text, url = m.group(1), m.group(2).strip("<>")
        if url.startswith(("http://", "https://")): return m.group(0)
        tgt = os.path.normpath(os.path.join(os.path.dirname(src_path), url))
        if tgt in pages: return f"[{text}]({root}{pages[tgt]['url']})"
        if url.endswith("library.md"): return "library"
        return text          # sources, private pages, file:// links -> plain text
    md = LINK.sub(fix, md)
    md = re.sub(r"\(see library\)", "(in the library)", md)
    return md

def to_html(md):
    r = subprocess.run(["pandoc", "-f", "gfm", "-t", "html", "--wrap=none"], input=md, capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stderr)
    return r.stdout

def strip_head(md):
    """Remove the H1 and the Summary / Topic-of-the-day blockquotes; the template renders them."""
    md = re.sub(r"^# .+\n", "", md, count=1, flags=re.M)
    md = re.sub(r"^> \*\*Summary:\*\*.*\n", "", md, flags=re.M)
    md = re.sub(r"^> \*\*Topic of the day:\*\*.*\n", "", md, flags=re.M)
    return md

NAV = [("index.html", "Home"), ("today.html", "Today's topic"), ("encyclopedia.html", "Encyclopedia"),
       ("articles.html", "Articles"), ("about.html", "About")]

def page(title, body, root, active="", desc=""):
    nav = "".join(f'<a href="{root}{h}"{" class=on" if h == active else ""}>{n}</a>' for h, n in NAV)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="description" content="{html.escape(desc)}"><title>{html.escape(title)} · {SITE_TITLE}</title>
<link rel="stylesheet" href="{root}assets/style.css"></head><body>
<header class="top"><a class="brand" href="{root}index.html"><span class="mark">✚</span> {SITE_TITLE}</a>
<nav>{nav}</nav></header><main>{body}</main>
<footer><p><strong>Educational nursing and public health notes, not medical advice.</strong> Follow your facility's policies and current guidelines; check primary sources before clinical use.</p>
<p>Built from Rimple's second brain · last updated {datetime.date.today().isoformat()}</p></footer>
<script src="{root}assets/search.js" defer></script></body></html>"""

def card(p, root, extra=""):
    return (f'<a class="card" href="{root}{p["url"]}"><span class="kicker">{html.escape(extra or p.get("section",""))}</span>'
            f'<h3>{html.escape(p["title"])}</h3><p>{html.escape(p["summary"])}</p></a>')

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--vault", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(); out = a.out
    global OUT_DIR; OUT_DIR = out
    pages = collect(a.vault)
    for sub in ("topics", "articles", "assets"):
        d = os.path.join(out, sub)
        os.makedirs(d, exist_ok=True)
        # files are overwritten in place (no deleting: the Mac folder does not allow it);
        # a page whose topic was removed from the vault stays until removed by hand
    shutil.copy(os.path.join(HERE, "style.css"), os.path.join(out, "assets/style.css"))
    shutil.copy(os.path.join(HERE, "search.js"), os.path.join(out, "assets/search.js"))
    open(os.path.join(out, ".nojekyll"), "w").close()
    topics = sorted([p for p in pages.values() if p["kind"] == "topic"], key=lambda p: p["title"].lower())
    arts = sorted([p for p in pages.values() if p["kind"] == "article"], key=lambda p: (p["date"], p["slug"]), reverse=True)
    art_for_topic = {p["topic"]: p for p in arts if p.get("topic")}
    index = []
    for path, p in pages.items():
        md = clean_md(strip_head(p["md"]), path, pages, "../")
        body_html = to_html(md)
        if p["kind"] == "topic":
            a_ = art_for_topic.get(path)
            banner = (f'<a class="banner" href="../{a_["url"]}">📖 Read the full article: <strong>{html.escape(a_["title"])}</strong></a>' if a_ else "")
            head = f'<p class="kicker">{html.escape(p["section"])}</p><h1>{html.escape(p["title"])}</h1><p class="lede">{html.escape(p["summary"])}</p>{banner}'
            act = "encyclopedia.html"
        else:
            head = (f'<p class="kicker">Topic of the day · {p["date"]}</p><h1>{html.escape(p["title"])}</h1>'
                    f'<p class="lede">{html.escape(p["summary"])}</p>')
            act = "articles.html"
        body = f'<article class="{p["kind"]}">{head}{body_html}</article>'
        open(os.path.join(out, p["url"]), "w").write(page(p["title"], body, "../", act, p["summary"]))
        text = re.sub(r"<[^>]+>", " ", body_html); text = " ".join(text.split())[:1500]
        index.append(dict(t=p["title"], s=p["summary"], u=p["url"], k="Article" if p["kind"] == "article" else p["section"], x=text))
    json.dump(index, open(os.path.join(out, "assets/search-index.json"), "w"))
    # today
    if arts:
        t = arts[0]; md = clean_md(strip_head(t["md"]), [k for k, v in pages.items() if v is t][0], pages, "")
        body = (f'<article class="article"><p class="kicker">Today\'s topic · {t["date"]}</p><h1>{html.escape(t["title"])}</h1>'
                f'<p class="lede">{html.escape(t["summary"])}</p>{to_html(md)}</article>')
    else:
        body = "<p>No article yet. The first one is written tonight.</p>"
    open(os.path.join(out, "today.html"), "w").write(page("Today's topic", body, "", "today.html"))
    # encyclopedia
    secs = {}
    for p in topics: secs.setdefault(p["section"], []).append(p)
    order = ORDER
    enc = ['<h1>Encyclopedia</h1><p class="lede">Every topic in the knowledge base, by section. Use search to jump straight to a term.</p>',
           '<input id="q" class="search" type="search" placeholder="Search topics and articles… (e.g. sepsis bundle)" autocomplete="off"><div id="results"></div>']
    for s in sorted(secs, key=lambda s: order.index(s) if s in order else 99):
        enc.append(f'<h2>{html.escape(s)} <span class="count">{len(secs[s])}</span></h2><div class="grid">' + "".join(card(p, "") for p in secs[s]) + "</div>")
    open(os.path.join(out, "encyclopedia.html"), "w").write(page("Encyclopedia", "".join(enc), "", "encyclopedia.html"))
    # articles archive
    al = "".join(f'<li><span class="date">{p["date"]}</span> <a href="{p["url"]}">{html.escape(p["title"])}</a><br><small>{html.escape(p["summary"])}</small></li>' for p in arts)
    open(os.path.join(out, "articles.html"), "w").write(page("Articles", f'<h1>Articles</h1><p class="lede">One in-depth article a day, on a topic picked at random. Newest first.</p><ul class="archive">{al}</ul>', "", "articles.html"))
    # home
    hero = ""
    if arts:
        t = arts[0]
        hero = (f'<a class="hero" href="today.html"><span class="kicker">Today\'s topic · {t["date"]}</span><h2>{html.escape(t["title"])}</h2>'
                f'<p>{html.escape(t["summary"])}</p><span class="go">Read today\'s article →</span></a>')
    recent = "".join(card(p, "", p["date"]) for p in arts[:6])
    home = (f'<section class="intro"><h1>{SITE_TITLE}</h1><p class="lede">{SITE_SUB}: {len(topics)} topics and {len(arts)} full article{"s" if len(arts)!=1 else ""}, '
            f'built from my nursing school notes, MPH work and reading. A new topic is chosen at random every day.</p></section>{hero}'
            '<input id="q" class="search" type="search" placeholder="Search the encyclopedia…" autocomplete="off"><div id="results"></div>'
            f'<h2>Recent articles</h2><div class="grid">{recent}</div>'
            f'<h2>Browse by section</h2><div class="grid">' +
            "".join(f'<a class="card" href="encyclopedia.html"><span class="kicker">{len(secs[s])} topic{"s" if len(secs[s])!=1 else ""}</span><h3>{html.escape(s)}</h3><p>{", ".join(html.escape(p["title"]) for p in secs[s][:5])}…</p></a>' for s in sorted(secs, key=lambda s: order.index(s) if s in order else 99)) + "</div>")
    open(os.path.join(out, "index.html"), "w").write(page("Home", home, "", "index.html", SITE_SUB))
    about = ("<h1>About</h1><p class='lede'>A personal encyclopedia for bedside nursing, family medicine and community public health, by Rimple Bal, RN, MPH.</p>"
             "<p>These pages are written from my own nursing-school notes, MPH coursework and reading, and kept in an Obsidian vault. "
             "Each night a topic is chosen at random and written up as a full article. The site is rebuilt from the vault and published with GitHub Pages.</p>"
             "<h2>Important</h2><ul><li>This is a <strong>study aid</strong>, not medical advice or a clinical protocol.</li>"
             "<li>Guidelines change; always check current guidelines and primary sources.</li><li>No patient information is published here.</li></ul>")
    open(os.path.join(out, "about.html"), "w").write(page("About", about, "", "about.html"))
    print(f"built {len(topics)} topics, {len(arts)} articles -> {out}")

if __name__ == "__main__": main()
