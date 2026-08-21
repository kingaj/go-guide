#!/usr/bin/env python3
"""Build the Go-for-Java-Developers PDF from markdown sources."""
import re
import glob
import pathlib
import markdown
from weasyprint import HTML, CSS

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
PUBLIC = ROOT / "public"
PUBLIC.mkdir(exist_ok=True)
SRC = sorted(str(p) for p in CONTENT.glob("[0-9]*.md"))

md = markdown.Markdown(
    extensions=[
        "extra",          # tables, fenced_code, attr_list, def_list
        "codehilite",
        "toc",
        "sane_lists",
    ],
    extension_configs={
        "codehilite": {"guess_lang": False, "noclasses": False, "pygments_style": "friendly"},
        "toc": {"toc_depth": "1-2", "permalink": False},
    },
)

def inline(text: str) -> str:
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    return text


def checklists(src: str) -> str:
    """Turn '- [ ] item' runs into styled checklist blocks."""
    out, buf = [], []

    def flush():
        if buf:
            out.append('<div class="checklist">')
            out.extend(f'<div class="check">&#9744;&nbsp; {inline(b)}</div>' for b in buf)
            out.append("</div>\n")
            buf.clear()

    for line in src.split("\n"):
        m = re.match(r"^- \[ \] (.*)$", line)
        if m:
            buf.append(m.group(1))
        else:
            flush()
            out.append(line)
    flush()
    return "\n".join(out)


body_parts = []
for path in SRC:
    with open(path) as f:
        body_parts.append(checklists(f.read()))

body_html = md.convert("\n\n".join(body_parts))
toc_html = md.toc

# Drop the deepest level noise: keep h1 + h2
toc_html = toc_html.replace('<div class="toc">', '<div class="toc-inner">')

CSS_TEXT = r"""
@page {
    size: A4;
    margin: 20mm 18mm 18mm 18mm;
    @bottom-center {
        content: counter(page);
        font-family: "Poppins", sans-serif;
        font-size: 8pt;
        color: #8a9199;
        margin-top: 4mm;
    }
    @top-right {
        content: string(chapter);
        font-family: "Poppins", sans-serif;
        font-size: 7.5pt;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #a4abb3;
    }
}
@page :first { margin: 0; @bottom-center { content: none; } @top-right { content: none; } }
@page cover  { margin: 0; @bottom-center { content: none; } @top-right { content: none; } }
@page toc    { @top-right { content: none; } }

:root {
    --ink:      #1c2024;
    --muted:    #5b636b;
    --rule:     #e3e7ea;
    --accent:   #007d9c;   /* Go cyan, print-safe */
    --accent-2: #00add8;
    --code-bg:  #f6f8fa;
    --java:     #b45309;
}

* { box-sizing: border-box; }

body {
    font-family: "Lora", "TeX Gyre Pagella", serif;
    font-size: 9.4pt;
    line-height: 1.55;
    color: var(--ink);
    hyphens: none;
}

/* ---------- cover ---------- */
.cover {
    page: cover;
    break-after: page;
    height: 297mm;
    width: 210mm;
    padding: 34mm 22mm 20mm 22mm;
    background: linear-gradient(160deg, #04303c 0%, #075a70 48%, #00889e 100%);
    color: #fff;
    position: relative;
}
.cover .eyebrow {
    font-family: "Poppins", sans-serif;
    font-size: 9pt;
    letter-spacing: 0.28em;
    text-transform: uppercase;
    color: #8fe3f5;
    margin-bottom: 14mm;
}
.cover h1 {
    font-family: "Poppins", sans-serif;
    font-size: 40pt;
    font-weight: 600;
    line-height: 1.06;
    letter-spacing: -0.02em;
    margin: 0 0 6mm 0;
    color: #fff;
    border: none;
    padding: 0;
}
.cover .rule { width: 34mm; height: 3px; background: #8fe3f5; margin: 0 0 8mm 0; }
.cover h2 {
    font-family: "Poppins", sans-serif;
    font-size: 15pt;
    font-weight: 400;
    color: #c8f1fb;
    margin: 0 0 12mm 0;
    border: none; padding: 0;
}
.cover p.lede {
    font-size: 11pt;
    line-height: 1.6;
    color: #e6f8fd;
    max-width: 128mm;
    margin: 0 0 8mm 0;
}
.cover .meta {
    position: absolute;
    bottom: 24mm; left: 22mm; right: 22mm;
    font-family: "Poppins", sans-serif;
    font-size: 8.5pt;
    color: #a8dfef;
    border-top: 1px solid rgba(255,255,255,0.22);
    padding-top: 5mm;
}
.cover .meta strong { color: #fff; font-weight: 500; }

/* ---------- table of contents ---------- */
.toc-page { page: toc; break-after: page; }
.toc-page > h1 {
    font-family: "Poppins", sans-serif;
    font-size: 20pt; font-weight: 600;
    color: var(--accent);
    border: none; padding: 0; margin: 0 0 8mm 0;
    break-before: avoid;
}
.toc-inner ul { list-style: none; padding-left: 0; margin: 0; }
.toc-inner > ul > li { margin: 3.4mm 0 0 0; }
.toc-inner > ul > li > a {
    font-family: "Poppins", sans-serif;
    font-size: 10.5pt;
    font-weight: 500;
    color: var(--ink);
}
.toc-inner ul ul { margin: 1.2mm 0 0 6mm; }
.toc-inner ul ul li { margin: 0.9mm 0; }
.toc-inner ul ul a { font-family: "Lora", serif; font-size: 8.8pt; color: var(--muted); }
.toc-inner a { text-decoration: none; display: block; }
.toc-inner a::after {
    content: " " leader('.') " " target-counter(attr(href), page);
    color: #b9c0c7;
    font-family: "Poppins", sans-serif;
    font-size: 8pt;
}

/* ---------- headings ---------- */
h1 {
    font-family: "Poppins", sans-serif;
    font-size: 21pt;
    font-weight: 600;
    letter-spacing: -0.015em;
    color: var(--accent);
    margin: 0 0 6mm 0;
    padding-bottom: 3mm;
    border-bottom: 2.5px solid var(--accent);
    string-set: chapter content();
    break-after: avoid;
}
h2 {
    font-family: "Poppins", sans-serif;
    font-size: 13pt;
    font-weight: 600;
    color: #12333d;
    margin: 8mm 0 3mm 0;
    break-after: avoid;
}
h3 {
    font-family: "Poppins", sans-serif;
    font-size: 10.5pt;
    font-weight: 600;
    color: #23303a;
    margin: 6mm 0 2mm 0;
    break-after: avoid;
}
h4 { font-family: "Poppins", sans-serif; font-size: 9.5pt; font-weight: 600; margin: 4mm 0 1.5mm; }

p { margin: 0 0 2.8mm 0; orphans: 2; widows: 2; }

a { color: var(--accent); text-decoration: none; }

strong { font-weight: 700; color: #101418; }
em { font-style: italic; }

/* ---------- lists ---------- */
ul, ol { margin: 0 0 3mm 0; padding-left: 5.5mm; }
li { margin: 0.9mm 0; }
li > p { margin: 0 0 1.5mm 0; }

/* ---------- code ---------- */
code {
    font-family: "DejaVu Sans Mono", "Liberation Mono", monospace;
    font-size: 0.83em;
    background: #eef2f5;
    color: #0d4553;
    padding: 0.5mm 1.1mm;
    border-radius: 2px;
}
pre {
    background: var(--code-bg);
    border: 1px solid #e1e7ec;
    border-left: 3px solid var(--accent-2);
    border-radius: 3px;
    padding: 3mm 3.5mm;
    margin: 0 0 3.5mm 0;
    overflow-wrap: normal;
    orphans: 3; widows: 3;
}
pre code {
    font-family: "DejaVu Sans Mono", "Liberation Mono", monospace;
    font-size: 7.6pt;
    line-height: 1.42;
    background: none;
    color: #1c2024;
    padding: 0;
    white-space: pre-wrap;
    word-break: break-word;
}
.codehilite { margin: 0 0 3.5mm 0; }
.codehilite pre { margin: 0; }

/* pygments-ish, tuned for print */
.codehilite .k, .codehilite .kd, .codehilite .kn, .codehilite .kc, .codehilite .kr, .codehilite .kt { color: #0b6d8c; font-weight: 600; }
.codehilite .s, .codehilite .s1, .codehilite .s2, .codehilite .sb, .codehilite .sd { color: #9b2c2c; }
.codehilite .c, .codehilite .c1, .codehilite .cm, .codehilite .cs { color: #6b7b86; font-style: italic; }
.codehilite .nf, .codehilite .fm { color: #2b4c9b; }
.codehilite .nc, .codehilite .nn, .codehilite .no { color: #7a4bad; }
.codehilite .mi, .codehilite .mf, .codehilite .mh, .codehilite .il { color: #a35400; }
.codehilite .o, .codehilite .ow { color: #3d4852; }
.codehilite .nb, .codehilite .bp { color: #0b6d8c; }
.codehilite .err { border: none; color: inherit; }

/* ---------- tables ---------- */
table {
    width: 100%;
    border-collapse: collapse;
    margin: 0 0 4mm 0;
    font-size: 8.4pt;
    break-inside: auto;
}
thead { display: table-header-group; }
th {
    font-family: "Poppins", sans-serif;
    font-weight: 600;
    font-size: 7.8pt;
    text-align: left;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #fff;
    background: var(--accent);
    padding: 1.8mm 2.2mm;
    border: none;
}
td {
    padding: 1.6mm 2.2mm;
    border-bottom: 0.6px solid var(--rule);
    vertical-align: top;
    line-height: 1.42;
}
tbody tr:nth-child(even) { background: #f7fafb; }
td code { font-size: 0.86em; background: #e9eef2; }
tr { break-inside: avoid; }

/* ---------- callouts ---------- */
.callout {
    background: #eaf7fb;
    border: 1px solid #bfe6f1;
    border-left: 3.5px solid var(--accent-2);
    border-radius: 3px;
    padding: 3mm 4mm;
    margin: 0 0 4mm 0;
    font-size: 8.8pt;
    line-height: 1.5;
    break-inside: avoid;
}
.callout strong { color: #045268; }
.callout code { background: #d8eef6; }

.closing {
    background: #f5f8fa;
    border-top: 2.5px solid var(--accent);
    padding: 5mm 6mm;
    margin-top: 6mm;
    font-size: 9.6pt;
    line-height: 1.62;
    break-inside: avoid;
}
.closing strong { font-family: "Poppins", sans-serif; color: var(--accent); }

blockquote {
    margin: 0 0 3.5mm 0;
    padding: 0 0 0 4mm;
    border-left: 2.5px solid #cfd7dd;
    color: var(--muted);
    font-style: italic;
}

hr { border: none; border-top: 1px solid var(--rule); margin: 5mm 0; }

.page-break { break-after: page; }

/* checklists */
.checklist { margin: 0 0 3.5mm 0; break-inside: avoid; }
.check {
    padding: 0.7mm 0 0.7mm 1mm;
    border-bottom: 0.5px solid #eef1f3;
    font-size: 9pt;
}
.check code { font-size: 0.85em; }
"""

COVER = """
<section class="cover">
  <div class="eyebrow">A Practical Roadmap</div>
  <h1>Go for Java<br>Developers</h1>
  <div class="rule"></div>
  <h2>Zero to Hero in 12 Weeks</h2>
  <p class="lede">The language, concurrency, web frameworks, databases,
  gRPC microservices, and cloud-native deployment &mdash; every concept mapped
  to the Java you already know.</p>
  <div class="meta">
    Written against <strong>Go 1.26</strong> &nbsp;·&nbsp; Gin &nbsp;·&nbsp; Echo &nbsp;·&nbsp; Fiber
    &nbsp;·&nbsp; Chi &nbsp;·&nbsp; sqlc &nbsp;·&nbsp; GORM &nbsp;·&nbsp; pgx &nbsp;·&nbsp; gRPC
    &nbsp;·&nbsp; Kafka &nbsp;·&nbsp; Kubernetes &nbsp;·&nbsp; OpenTelemetry<br>
    <strong>August 2026</strong>
  </div>
</section>
"""

html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Go for Java Developers — Zero to Hero in 12 Weeks</title></head>
<body>
{COVER}
<section class="toc-page">
<h1>Contents</h1>
{toc_html}
</section>
{body_html}
</body>
</html>
"""

BUILD = ROOT / ".build"
BUILD.mkdir(exist_ok=True)
with open(BUILD / "print.html", "w") as f:
    f.write(html)

HTML(string=html, base_url=str(ROOT)).write_pdf(
    str(PUBLIC / "Go-for-Java-Developers.pdf"),
    stylesheets=[CSS(string=CSS_TEXT)],
)
print("PDF ->", PUBLIC / "Go-for-Java-Developers.pdf")
