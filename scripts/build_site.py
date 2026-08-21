#!/usr/bin/env python3
"""Build public/index.html — a single self-contained page with no external requests."""
import os
from fontTools import subset
from fontTools.ttLib import TTFont
import re
import glob
import pathlib
import base64
import io
import html as ihtml
import markdown

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
PUBLIC = ROOT / "public"
PUBLIC.mkdir(exist_ok=True)
SRC = sorted(str(p) for p in CONTENT.glob("[0-9]*.md"))

raw = []
for path in SRC:
    with open(path) as f:
        raw.append(f.read())
source = "\n\n".join(raw)

# strip print-only page-break divs
source = source.replace('<div class="page-break"></div>', "")

# record fence languages in document order
LANGS = re.findall(r"^```([a-zA-Z0-9]+)?\s*$", source, flags=re.M)
LANGS = [l for l in LANGS if l]  # opening fences only carry a language


def inline(text: str) -> str:
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    return text


def checklists(src: str) -> str:
    out, buf = [], []

    def flush():
        if buf:
            out.append('<div class="checklist">')
            out.extend(f'<div class="check">CHECKBOX {inline(b)}</div>' for b in buf)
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


md = markdown.Markdown(
    extensions=["extra", "codehilite", "toc", "sane_lists"],
    extension_configs={
        "codehilite": {"guess_lang": False, "pygments_style": "friendly"},
        "toc": {"toc_depth": "1-2", "permalink": False},
    },
)
body = md.convert(checklists(source))

# ---- language labels on code blocks (fence order == output order) ----
PRETTY = {
    "go": "Go", "java": "Java", "bash": "Shell", "sql": "SQL", "yaml": "YAML",
    "protobuf": "Protobuf", "dockerfile": "Dockerfile", "makefile": "Makefile",
    "json": "JSON", "text": "Text",
}
_i = 0


def label_block(m):
    global _i
    lang = LANGS[_i] if _i < len(LANGS) else ""
    _i += 1
    cls = {"go": "lang-go", "java": "lang-java"}.get(lang, "lang-other")
    name = PRETTY.get(lang, lang.upper() if lang else "")
    tag = f'<span class="lang {cls}">{name}</span>' if name else ""
    return f'<div class="codewrap">{tag}<div class="codehilite">'


body = re.sub(r'<div class="codehilite">', label_block, body)
body = body.replace("</pre></div>", "</pre></div></div>")

# ---- tables get a horizontal scroll container ----
body = body.replace("<table>", '<div class="tablewrap"><table>').replace("</table>", "</table></div>")

# ---- checkboxes ----
_c = 0


def box(_m=None):
    global _c
    _c += 1
    return (f'<input type="checkbox" class="tick" id="tick-{_c}" '
            f'data-key="tick-{_c}" aria-label="mark complete">')


body = re.sub(r"CHECKBOX ", lambda m: box(), body)
body = body.replace("☐", "")
body = re.sub(r"<td>\s*</td>", lambda m: f"<td class='tickcell'>{box()}</td>", body)

# ---- wrap each h1 in a section, build sidebar ----
parts = re.split(r'(<h1 id="([^"]+)">(.*?)</h1>)', body, flags=re.S)
sections, nav = [], []
pre = parts[0]
i = 1
while i < len(parts):
    full, hid, htext = parts[i], parts[i + 1], parts[i + 2]
    content = parts[i + 3] if i + 3 < len(parts) else ""
    title = re.sub(r"<[^>]+>", "", htext)
    num, rest = "", title
    m = re.match(r"^(Week \d+|Appendix [A-H])\s*[—-]\s*(.*)$", title)
    if m:
        num, rest = m.group(1), m.group(2)
    sections.append(
        f'<section id="{hid}" class="sec">'
        f'<header class="sechead">'
        + (f'<span class="eyebrow">{ihtml.escape(num)}</span>' if num else "")
        + f'<h1>{ihtml.escape(rest)}</h1></header>{content}</section>'
    )
    nav.append(
        f'<a class="navlink" href="#{hid}">'
        + (f'<span class="navnum">{ihtml.escape(num)}</span>' if num else "")
        + f'<span class="navtxt">{ihtml.escape(rest)}</span></a>'
    )
    i += 4

CSS = r"""
:root {
  --bg:        #f4f7f8;
  --surface:   #ffffff;
  --surface-2: #eef3f5;
  --code-bg:   #f3f7f9;
  --ink:       #0e1a1f;
  --ink-2:     #33474f;
  --muted:     #64797f;
  --rule:      #dbe4e7;
  --accent:    #007d9c;
  --accent-2:  #00add8;
  --accent-dim:#e2f2f7;
  --java:      #a75a10;
  --java-dim:  #f7ebdc;
  --shadow:    0 1px 2px rgba(12,40,50,.06), 0 8px 24px rgba(12,40,50,.05);
  --tok-key:   #0b6d8c;
  --tok-str:   #9b2c2c;
  --tok-com:   #6f8189;
  --tok-fn:    #2b4c9b;
  --tok-typ:   #7a4bad;
  --tok-num:   #a35400;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg:        #0b1418;
    --surface:   #101d22;
    --surface-2: #16262c;
    --code-bg:   #0d1a1f;
    --ink:       #e4eef1;
    --ink-2:     #b7c9cf;
    --muted:     #7e969e;
    --rule:      #1e333a;
    --accent:    #35c6ea;
    --accent-2:  #00add8;
    --accent-dim:#102c36;
    --java:      #e0a45c;
    --java-dim:  #2a2016;
    --shadow:    0 1px 2px rgba(0,0,0,.4), 0 10px 30px rgba(0,0,0,.28);
    --tok-key:   #63cfee;
    --tok-str:   #eda2a2;
    --tok-com:   #6f878f;
    --tok-fn:    #9db8f5;
    --tok-typ:   #c8a8f0;
    --tok-num:   #e5ad74;
  }
}
:root[data-theme="dark"] {
  --bg:        #0b1418;
  --surface:   #101d22;
  --surface-2: #16262c;
  --code-bg:   #0d1a1f;
  --ink:       #e4eef1;
  --ink-2:     #b7c9cf;
  --muted:     #7e969e;
  --rule:      #1e333a;
  --accent:    #35c6ea;
  --accent-2:  #00add8;
  --accent-dim:#102c36;
  --java:      #e0a45c;
  --java-dim:  #2a2016;
  --shadow:    0 1px 2px rgba(0,0,0,.4), 0 10px 30px rgba(0,0,0,.28);
  --tok-key:   #63cfee;
  --tok-str:   #eda2a2;
  --tok-com:   #6f878f;
  --tok-fn:    #9db8f5;
  --tok-typ:   #c8a8f0;
  --tok-num:   #e5ad74;
}

* { box-sizing: border-box; }

body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: "Source Serif 4", Georgia, serif;
  font-size: 17px;
  line-height: 1.62;
  -webkit-font-smoothing: antialiased;
}

/* ---------------- hero ---------------- */
.hero {
  background:
    radial-gradient(900px 380px at 82% -10%, rgba(0,173,216,.28), transparent 62%),
    linear-gradient(152deg, #04303c 0%, #075b71 52%, #00849c 100%);
  color: #eaf9fd;
  padding: 64px 32px 52px;
  border-bottom: 1px solid var(--rule);
}
.hero-in { max-width: 1180px; margin: 0 auto; }
.hero .kicker {
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 12px; letter-spacing: .22em; text-transform: uppercase;
  color: #8ce0f5; margin-bottom: 22px;
}
.hero h1 {
  font-family: "Familjen Grotesk", system-ui, sans-serif;
  font-size: clamp(38px, 6.2vw, 68px);
  line-height: 1.03; letter-spacing: -.025em; font-weight: 700;
  margin: 0 0 14px; color: #fff; text-wrap: balance;
}
.hero .sub {
  font-family: "Familjen Grotesk", system-ui, sans-serif;
  font-size: clamp(17px, 2.2vw, 22px); font-weight: 400;
  color: #b9ecfa; margin: 0 0 26px;
}
.hero .lede { max-width: 62ch; color: #dff5fb; margin: 0 0 30px; font-size: 18px; }
.stats { display: flex; flex-wrap: wrap; gap: 10px; }
.stat {
  background: rgba(255,255,255,.10);
  border: 1px solid rgba(255,255,255,.20);
  border-radius: 999px; padding: 7px 15px;
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 12px; letter-spacing: .04em; color: #d6f4fc;
}

/* ---------------- shell ---------------- */
.shell {
  max-width: 1180px; margin: 0 auto; padding: 0 32px 96px;
  display: grid; grid-template-columns: 258px minmax(0, 1fr); gap: 44px;
  align-items: start;
}
.side {
  position: sticky; top: 0; max-height: 100vh; overflow-y: auto;
  padding: 34px 0 40px; display: flex; flex-direction: column; gap: 2px;
  border-right: 1px solid var(--rule);
  margin-right: -12px; padding-right: 18px;
}
.side-title {
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 11px; letter-spacing: .18em; text-transform: uppercase;
  color: var(--muted); margin: 0 0 14px 10px;
}
.navlink {
  display: flex; flex-direction: column; gap: 1px;
  padding: 7px 10px; border-radius: 7px; text-decoration: none;
  border-left: 2px solid transparent; color: var(--ink-2);
}
.navlink:hover { background: var(--surface-2); }
.navlink.active { background: var(--accent-dim); border-left-color: var(--accent); }
.navnum {
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 10.5px; letter-spacing: .1em; text-transform: uppercase; color: var(--accent);
}
.navtxt { font-family: "Familjen Grotesk", system-ui, sans-serif; font-size: 14px; line-height: 1.3; }
.navlink.active .navtxt { color: var(--ink); font-weight: 600; }

main { padding-top: 34px; min-width: 0; }

/* ---------------- sections ---------------- */
.sec { margin-bottom: 76px; scroll-margin-top: 20px; }
.sechead { margin-bottom: 26px; padding-bottom: 16px; border-bottom: 2px solid var(--accent); }
.eyebrow {
  display: block; font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 12px; letter-spacing: .2em; text-transform: uppercase;
  color: var(--accent); margin-bottom: 8px;
}
.sec h1 {
  font-family: "Familjen Grotesk", system-ui, sans-serif;
  font-size: clamp(28px, 3.6vw, 40px); line-height: 1.08; letter-spacing: -.02em;
  font-weight: 700; margin: 0; color: var(--ink); text-wrap: balance;
}
h2 {
  font-family: "Familjen Grotesk", system-ui, sans-serif;
  font-size: 25px; font-weight: 600; letter-spacing: -.012em;
  margin: 46px 0 14px; color: var(--ink); text-wrap: balance;
}
h3 {
  font-family: "Familjen Grotesk", system-ui, sans-serif;
  font-size: 18.5px; font-weight: 600; margin: 32px 0 10px; color: var(--ink);
}
h4 { font-family: "Familjen Grotesk", system-ui, sans-serif; font-size: 16px; margin: 24px 0 8px; }
p { margin: 0 0 16px; max-width: 68ch; }
li { margin: 6px 0; max-width: 66ch; }
ul, ol { padding-left: 22px; margin: 0 0 18px; }
strong { font-weight: 700; color: var(--ink); }
a { color: var(--accent); }
hr { border: none; border-top: 1px solid var(--rule); margin: 40px 0; }
blockquote {
  margin: 0 0 20px; padding: 2px 0 2px 20px;
  border-left: 3px solid var(--rule); color: var(--muted); font-style: italic;
}

/* ---------------- code ---------------- */
code {
  font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, monospace;
  font-size: .82em; background: var(--surface-2); color: var(--accent);
  padding: 2px 5px; border-radius: 4px;
}
.codewrap { position: relative; margin: 0 0 22px; }
.lang {
  position: absolute; top: 9px; right: 12px; z-index: 2;
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 10px; letter-spacing: .13em; text-transform: uppercase;
  padding: 3px 8px; border-radius: 5px; pointer-events: none;
}
.lang-go    { background: var(--accent-dim); color: var(--accent); }
.lang-java  { background: var(--java-dim);   color: var(--java); }
.lang-other { background: var(--surface-2);  color: var(--muted); }
.codehilite {
  background: var(--code-bg);
  border: 1px solid var(--rule); border-left: 3px solid var(--accent-2);
  border-radius: 9px; overflow-x: auto;
}
.codehilite pre { margin: 0; padding: 18px 20px; }
.codehilite code {
  background: none; color: var(--ink); padding: 0;
  font-size: 13.4px; line-height: 1.62; white-space: pre;
}
.codehilite .k, .codehilite .kd, .codehilite .kn, .codehilite .kc, .codehilite .kr, .codehilite .kt,
.codehilite .nb, .codehilite .bp { color: var(--tok-key); font-weight: 600; }
.codehilite .s, .codehilite .s1, .codehilite .s2, .codehilite .sb, .codehilite .sd { color: var(--tok-str); }
.codehilite .c, .codehilite .c1, .codehilite .cm, .codehilite .cs { color: var(--tok-com); font-style: italic; }
.codehilite .nf, .codehilite .fm { color: var(--tok-fn); }
.codehilite .nc, .codehilite .nn, .codehilite .no { color: var(--tok-typ); }
.codehilite .mi, .codehilite .mf, .codehilite .mh, .codehilite .il { color: var(--tok-num); }
.codehilite .err { border: none; color: inherit; }

/* ---------------- tables ---------------- */
.tablewrap {
  overflow-x: auto; margin: 0 0 24px;
  border: 1px solid var(--rule); border-radius: 9px;
  background: var(--surface); box-shadow: var(--shadow);
}
table { border-collapse: collapse; width: 100%; font-size: 14.5px; }
thead th {
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 10.5px; letter-spacing: .12em; text-transform: uppercase;
  text-align: left; background: var(--accent); color: #fff;
  padding: 11px 14px; white-space: nowrap;
}
:root[data-theme="dark"] thead th { color: #06222b; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) thead th { color: #06222b; } }
td {
  padding: 10px 14px; border-top: 1px solid var(--rule);
  vertical-align: top; line-height: 1.5; color: var(--ink-2);
}
tbody tr:nth-child(even) { background: var(--surface-2); }
td code { font-size: .8em; }
.tickcell { text-align: center; }

/* ---------------- callouts + checklists ---------------- */
.callout {
  background: var(--accent-dim); border: 1px solid var(--rule);
  border-left: 3px solid var(--accent-2); border-radius: 9px;
  padding: 16px 20px; margin: 0 0 24px; font-size: 16px; max-width: 72ch;
}
.callout strong { color: var(--accent); }
.callout code { background: var(--surface); }
.closing {
  background: var(--surface); border: 1px solid var(--rule);
  border-top: 3px solid var(--accent); border-radius: 9px;
  padding: 26px 28px; margin-top: 40px; box-shadow: var(--shadow); max-width: 72ch;
}
.closing strong { font-family: "Familjen Grotesk", system-ui, sans-serif; color: var(--accent); }
.checklist {
  margin: 0 0 24px; border: 1px solid var(--rule); border-radius: 9px;
  background: var(--surface); overflow: hidden; max-width: 72ch;
}
.check {
  display: flex; align-items: baseline; gap: 11px;
  padding: 10px 16px; border-top: 1px solid var(--rule); font-size: 15.5px;
}
.check:first-child { border-top: none; }
.tick {
  appearance: none; width: 15px; height: 15px; flex: none;
  border: 1.5px solid var(--muted); border-radius: 4px;
  background: var(--surface); cursor: pointer; position: relative; top: 2px;
}
.tick:checked { background: var(--accent); border-color: var(--accent); }
.tick:checked::after {
  content: ""; position: absolute; left: 4px; top: 1px;
  width: 4px; height: 8px; border: solid #fff;
  border-width: 0 2px 2px 0; transform: rotate(43deg);
}
.tick:focus-visible, a:focus-visible { outline: 2px solid var(--accent-2); outline-offset: 3px; }

/* ---------------- responsive ---------------- */
@media (max-width: 940px) {
  .hero { padding: 46px 20px 38px; }
  .shell { grid-template-columns: 1fr; padding: 0 20px 72px; gap: 0; }
  .side {
    position: static; max-height: none; border-right: none;
    border-bottom: 1px solid var(--rule); margin: 0; padding: 22px 0;
    display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 4px;
  }
  .side-title { grid-column: 1 / -1; }
  main { padding-top: 26px; }
  body { font-size: 16px; }
  .codehilite code { font-size: 12.6px; }
}
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto !important; } }
html { scroll-behavior: smooth; }
"""

JS = r"""
(function () {
  var boxes = document.querySelectorAll('.tick');
  var store = null;
  try { store = window.localStorage; } catch (e) { store = null; }

  boxes.forEach(function (b) {
    var key = 'goguide:' + b.dataset.key;
    try { if (store && store.getItem(key) === '1') b.checked = true; } catch (e) {}
    b.addEventListener('change', function () {
      try { if (store) store.setItem(key, b.checked ? '1' : '0'); } catch (e) {}
    });
  });

  var links = Array.prototype.slice.call(document.querySelectorAll('.navlink'));
  var secs = links.map(function (l) { return document.querySelector(l.getAttribute('href')); });

  function spy() {
    var best = 0;
    for (var i = 0; i < secs.length; i++) {
      if (secs[i] && secs[i].getBoundingClientRect().top <= 120) best = i;
    }
    links.forEach(function (l, i) { l.classList.toggle('active', i === best); });
  }
  var ticking = false;
  window.addEventListener('scroll', function () {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(function () { spy(); ticking = false; });
  }, { passive: true });
  spy();
})();
"""

HERO = """
<header class="hero">
  <div class="hero-in">
    <div class="kicker">go 1.26 &nbsp;·&nbsp; 12-week roadmap</div>
    <h1>Go for Java Developers</h1>
    <p class="sub">Zero to hero in 12 weeks — every concept mapped to the Java you already know.</p>
    <p class="lede">The language, concurrency, web frameworks, databases, gRPC microservices, and
    cloud-native deployment, taught for engineers who already read stack traces at 2&nbsp;a.m.
    Read a week, type the samples by hand, build the exercise, tick the box.</p>
    <div class="stats">
      <span class="stat">12 weeks · 6–8 hrs/week</span>
      <span class="stat">Gin · Echo · Fiber · Chi</span>
      <span class="stat">sqlc · pgx · GORM</span>
      <span class="stat">gRPC · Kafka · Kubernetes</span>
      <span class="stat">OpenTelemetry · pprof</span>
    </div>
  </div>
</header>
"""


# ---------------------------------------------------------------- assemble
GOOGLE_FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    'family=Familjen+Grotesk:wght@400;500;600;700&'
    'family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;1,8..60,400&'
    'family=JetBrains+Mono:wght@400;500;600&display=swap">'
)

doc = f"""<title>Go for Java Developers</title>
<style>{CSS}</style>
{HERO}
<div class="shell">
  <nav class="side" aria-label="Contents">
    <p class="side-title">Contents</p>
    {''.join(nav)}
  </nav>
  <main>
    {pre}
    {''.join(sections)}
  </main>
</div>
<script>{JS}</script>
"""

# ---------- characters actually used on the page ----------

text = re.sub(r"<style>.*?</style>", " ", doc, flags=re.S)
text = re.sub(r"<script>.*?</script>", " ", text, flags=re.S)
text = re.sub(r"<[^>]+>", " ", text)
chars = set(text)
chars |= set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    " !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    "→←↔↑↓·—–…“”‘’✓✗☐≥≤≠×°"
    "─│┌┐└┘├┤┬┴┼▶▼◄►"
)
UNICODES = sorted(ord(c) for c in chars if ord(c) > 31)

FONTS = [
    # (path, css family, weight, style, variable-instance weight or None)
    ("/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf", "Poppins", 400, "normal", None),
    ("/usr/share/fonts/truetype/google-fonts/Poppins-Medium.ttf", "Poppins", 500, "normal", None),
    ("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", "Poppins", 700, "normal", None),
    ("/usr/share/fonts/truetype/google-fonts/Lora-Variable.ttf", "Lora", 400, "normal", 400),
    ("/usr/share/fonts/truetype/google-fonts/Lora-Variable.ttf", "Lora", 700, "normal", 700),
    ("/usr/share/fonts/truetype/google-fonts/Lora-Italic-Variable.ttf", "Lora", 400, "italic", 400),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "DejaVu Sans Mono", 400, "normal", None),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "DejaVu Sans Mono", 700, "normal", None),
]

FONTS = [f for f in FONTS if os.path.exists(f[0])]
faces, total = [], 0
if not FONTS:
    print('  no local font files found — falling back to the Google Fonts link')
for path, family, weight, style, instance in FONTS:
    font = TTFont(path)
    if instance is not None and "fvar" in font:
        from fontTools.varLib import instancer
        font = instancer.instantiateVariableFont(font, {"wght": instance}, inplace=False)

    opts = subset.Options()
    opts.flavor = "woff2"
    opts.desubroutinize = True
    opts.layout_features = ["kern", "liga", "calt"]
    opts.notdef_outline = False
    opts.drop_tables += ["DSIG"]
    subsetter = subset.Subsetter(options=opts)
    subsetter.populate(unicodes=UNICODES)
    subsetter.subset(font)

    buf = io.BytesIO()
    font.flavor = "woff2"
    font.save(buf)
    data = buf.getvalue()
    total += len(data)
    b64 = base64.b64encode(data).decode()
    faces.append(
        f'@font-face{{font-family:"{family}";font-style:{style};font-weight:{weight};'
        f'font-display:swap;src:url(data:font/woff2;base64,{b64}) format("woff2");}}'
    )
    print(f"  {family} {weight} {style}: {len(data)//1024} KB")

print(f"embedded fonts: {total//1024} KB total")

FACE_CSS = "\n".join(faces)


# ---------- three-tier font stacks: web font -> embedded -> system ----------
doc = doc.replace(
    '"Familjen Grotesk", system-ui, sans-serif',
    '"Familjen Grotesk", "Poppins", system-ui, -apple-system, "Segoe UI", sans-serif',
)
doc = doc.replace(
    '"Source Serif 4", Georgia, serif',
    '"Source Serif 4", "Lora", Georgia, "Times New Roman", serif',
)
doc = doc.replace(
    '"JetBrains Mono", ui-monospace, SFMono-Regular, monospace',
    '"JetBrains Mono", "DejaVu Sans Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
)
doc = doc.replace(
    '"JetBrains Mono", ui-monospace, monospace',
    '"JetBrains Mono", "DejaVu Sans Mono", ui-monospace, Menlo, Consolas, monospace',
)

doc = doc.replace("<style>", f"<style>\n{FACE_CSS}\n", 1)

title = re.search(r"<title>(.*?)</title>", doc).group(1)
head_bits = [f"<title>{title}</title>"]
if not faces:                      # no embedded fonts -> fetch them from Google instead
    head_bits.append(GOOGLE_FONTS)
doc = re.sub(r"<title>.*?</title>", "", doc, count=1)

style = re.search(r"<style>.*?</style>", doc, flags=re.S).group(0)
doc = doc.replace(style, "", 1)
FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E"
    "%3Ctext y='.9em' font-size='90'%3E%F0%9F%90%B9%3C/text%3E%3C/svg%3E"
)

OFFLINE_NOTE = """
<style>
  .localbar{
    display:flex;flex-wrap:wrap;align-items:center;gap:10px;
    justify-content:space-between;
    padding:10px 32px;font-family:"Familjen Grotesk","Poppins",system-ui,sans-serif;
    font-size:12.5px;background:var(--surface);color:var(--muted);
    border-bottom:1px solid var(--rule);
  }
  .localbar b{color:var(--accent);font-weight:600;}
  .localbar button{
    font:inherit;font-size:12px;padding:5px 12px;border-radius:999px;cursor:pointer;
    border:1px solid var(--rule);background:var(--surface-2);color:var(--ink);
  }
  .localbar button:hover{border-color:var(--accent);color:var(--accent);}
  @media print{.localbar,.side{display:none;}.shell{display:block;padding:0;}}
</style>
<div class="localbar">
  <span><b>Offline copy</b> &nbsp;·&nbsp; everything is in this one file — fonts, styles, code highlighting. No internet needed.</span>
  <span>
    <button type="button" id="themeBtn">Toggle theme</button>
    <button type="button" id="resetBtn">Reset progress</button>
  </span>
</div>
"""

LOCAL_JS = """
<script>
(function(){
  var root=document.documentElement, S=null;
  try{S=window.localStorage;}catch(e){}
  try{var t=S&&S.getItem('goguide:theme'); if(t) root.setAttribute('data-theme',t);}catch(e){}

  document.getElementById('themeBtn').addEventListener('click',function(){
    var cur=root.getAttribute('data-theme');
    if(!cur){
      var dark=window.matchMedia('(prefers-color-scheme: dark)').matches;
      cur=dark?'dark':'light';
    }
    var next=cur==='dark'?'light':'dark';
    root.setAttribute('data-theme',next);
    try{if(S)S.setItem('goguide:theme',next);}catch(e){}
  });

  document.getElementById('resetBtn').addEventListener('click',function(){
    if(!window.confirm('Clear every ticked checkbox on this page?')) return;
    document.querySelectorAll('.tick').forEach(function(b){
      b.checked=false;
      try{if(S)S.removeItem('goguide:'+b.dataset.key);}catch(e){}
    });
  });
})();
</script>
"""

out = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="A 12-week roadmap that teaches Go to Java developers.">
<link rel="icon" href="{FAVICON}">
{''.join(head_bits)}
{style}
</head>
<body>
{OFFLINE_NOTE}
{doc.strip()}
{LOCAL_JS}
</body>
</html>
"""


OUT = PUBLIC / "index.html"
with open(OUT, "w") as f:
    f.write(out)
print("site ->", OUT, f"({len(out)//1024} KB)")
