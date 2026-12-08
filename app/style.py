"""Page styling (visual only). Colours and fonts also come from .streamlit/config.toml.

The look: a quiet dark workbench. Monospace for the chrome, one amber accent,
red and green only for what failed and what passed.
"""
from urllib.parse import quote

import streamlit as st

from app import highlight

# Line numbers for the code boxes, drawn as a background that scrolls with the
# text. Spacing must match the textarea's 22px line height and 16px top padding.
_GUTTER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="22000" '
    'font-family="Menlo, Consolas, monospace" font-size="12" fill="#555b66" '
    'text-anchor="end">'
    + "".join(f'<text x="30" y="{32 + 22 * n}">{n + 1}</text>' for n in range(999))
    + "</svg>"
)

_CSS = """
<style>
:root {
  --cm-page: 1280px;
  --cm-gutter: max(1.25rem, calc((100vw - var(--cm-page)) / 2 + 1.25rem));
  --cm-bar: 60px;
  --cm-bg: #212327;
  --cm-panel: #1b1d20;
  --cm-line: #34373e;
  --cm-text: #d9dadd;
  --cm-muted: #9aa0aa;
  --cm-accent: #eab53c;
  --cm-bad: #f0635a;
  --cm-good: #68c991;
  --cm-mono: 'JetBrains Mono', 'SF Mono', Menlo, Consolas, monospace;
}
[data-testid="stAppViewContainer"] { overflow-x: hidden; }
[data-testid="stDecoration"], [data-testid="stAppDeployButton"],
[data-testid="stHeaderActionElements"] { display: none; }

/* Top bar: the brand and the tabs, on the page itself */
[data-testid="stHeader"] { height: var(--cm-bar); background: var(--cm-bg); }
.cm-topbar {
  position: fixed; inset: 0 0 auto 0; height: var(--cm-bar);
  padding: 0 var(--cm-gutter); display: flex; align-items: center;
  z-index: 999991; pointer-events: none;
}
.cm-brand {
  display: inline-flex; align-items: center; gap: 0.7rem; white-space: nowrap;
  font: 600 1.05rem var(--cm-mono); color: var(--cm-text);
}
.cm-brand::before {
  content: ""; width: 12px; height: 12px; border-radius: 50%; background: var(--cm-bad);
}
[data-testid="stElementContainer"]:has(.cm-topbar) { position: absolute; height: 0; margin: 0; }
[data-testid="stMainBlockContainer"] {
  max-width: var(--cm-page); padding: calc(var(--cm-bar) + 1rem) 1.25rem 2rem;
}

[data-testid="stTabs"] :is([data-baseweb="tab-list"], [role="tablist"]) {
  position: fixed; top: 0; left: calc(var(--cm-gutter) + 220px); height: var(--cm-bar);
  z-index: 999992; gap: 0.25rem; background: transparent; overflow: visible;
}
[data-testid="stTabs"] [data-baseweb="tab-border"],
[data-testid="stTabs"] [role="tablist"]::after { display: none; }
[data-testid="stTab"] {
  height: var(--cm-bar); padding: 0 0.9rem; margin: 0; background: transparent;
  color: var(--cm-muted); transition: color 0.12s ease;
}
[data-testid="stTab"] p { font: 500 0.86rem var(--cm-mono); }
[data-testid="stTab"]:hover { color: var(--cm-text); }
[data-testid="stTab"][aria-selected="true"],
[data-testid="stTab"][aria-selected="true"]:hover { color: var(--cm-accent); }
[data-testid="stTab"]:focus-visible { outline: 2px solid var(--cm-accent); outline-offset: -8px; }
[data-testid="stTabs"] :is([data-baseweb="tab-highlight"], .react-aria-SelectionIndicator) {
  background: transparent !important; border-color: transparent !important;
}
[data-testid="stTabs"] :is([data-baseweb="tab-panel"], [role="tabpanel"]) { padding-top: 0; }

/* Headings are quiet labels; the code and the result are the page */
h1, h2, h3, [data-testid="stWidgetLabel"] p { font-family: var(--cm-mono) !important; }
h3 { font-size: 1rem !important; font-weight: 600 !important; }
[data-testid="stWidgetLabel"] p { font-size: 0.8rem; color: var(--cm-muted); }
.cm-page-head { margin: 0 0 0.75rem; }
.cm-page-head h1 { font-size: 1.25rem; font-weight: 600; margin: 0 0 0.25rem; padding: 0; }
.cm-page-head p, .cm-note { color: var(--cm-muted); font-size: 0.9rem; margin: 0; }

/* Editor */
.stTextArea :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"]) {
  background: var(--cm-panel) !important;
  border: 1px solid var(--cm-line) !important;
  border-radius: 10px; overflow: hidden;
}
.stTextArea :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"]):focus-within {
  border-color: var(--cm-accent) !important;
}
.stTextArea [data-baseweb="base-input"] { background: transparent !important; }
.stTextArea textarea {
  font-family: var(--cm-mono) !important;
  font-size: 14px !important; line-height: 22px !important;
  color: var(--cm-text) !important; -webkit-text-fill-color: var(--cm-text);
  caret-color: var(--cm-accent);
  padding: 16px 14px 16px 50px !important;
  white-space: pre; overflow-wrap: normal; tab-size: 4;
  background-color: transparent !important;
  background-image: url("data:image/svg+xml,__GUTTER__");
  background-repeat: no-repeat; background-attachment: local;
}
.stTextArea textarea::placeholder { color: #5f6570 !important; -webkit-text-fill-color: #5f6570; }

/* Buttons */
.stButton button { min-height: 2.3rem; padding: 0 1rem; transition: background-color 0.12s ease, color 0.12s ease; }
.stButton button p { font: 500 0.84rem var(--cm-mono); }
[data-testid="stBaseButton-secondary"] {
  background: transparent; border: 1px solid #454952; color: var(--cm-text);
}
[data-testid="stBaseButton-secondary"]:hover {
  border-color: var(--cm-muted); color: var(--cm-text); background: transparent;
}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primary"]:hover {
  color: #1b1d20; border-color: var(--cm-accent); background: var(--cm-accent);
}
[data-testid="stBaseButton-primary"]:hover { filter: brightness(1.08); }

/* Messages: a coloured edge, no boxes inside boxes */
[data-testid="stAlertContainer"] { border-radius: 8px; border-left: 3px solid currentColor; padding: 0.65rem 0.9rem; }
[data-testid="stAlertContainer"] p { font-size: 0.92rem; line-height: 1.5; }
[data-testid="stCode"] pre { background: var(--cm-panel) !important; border-radius: 8px; }
[data-testid="stExpander"] details { border-color: var(--cm-line); }

/* The run proof: what the call should return next to what it did return */
.cm-proof { background: var(--cm-panel); border: 1px solid var(--cm-line); border-radius: 10px; padding: 1.1rem 1.25rem 1.2rem; }
.cm-proof .cm-call { font: 500 0.95rem/1.4 var(--cm-mono); color: var(--cm-text); overflow-wrap: anywhere; }
.cm-proof dl { display: flex; flex-wrap: wrap; gap: 0.75rem 3.5rem; margin: 1rem 0 0; }
.cm-proof dt { font-size: 0.8rem; color: var(--cm-muted); font-weight: 400; }
.cm-proof dd {
  margin: 0.2rem 0 0; font: 600 2.6rem/1.1 var(--cm-mono);
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere;
}
.cm-proof dd.cm-want { color: var(--cm-good); }
.cm-proof dd.cm-got { color: var(--cm-bad); }
.cm-proof dd.cm-none { color: var(--cm-muted); }
.cm-examples { display: grid; gap: 0.5rem; }
.cm-examples .cm-proof { padding: 0.7rem 1rem; }
.cm-examples .cm-proof dl { margin-top: 0.4rem; }
.cm-examples .cm-proof dd { font-size: 1.35rem; }

.cm-progress { font: 400 0.8rem var(--cm-mono); color: var(--cm-muted); margin: 0; }
.cm-progress b { color: var(--cm-accent); font-weight: 600; }

/* The editor reads as a file: a tab strip joined to the text box */
.cm-filebar {
  display: flex; justify-content: space-between; align-items: center;
  background: #2a2d33; border: 1px solid var(--cm-line); border-bottom: 0;
  border-radius: 10px 10px 0 0; padding-right: 0.9rem;
  font: 500 0.78rem var(--cm-mono); color: var(--cm-muted);
}
.cm-filebar .cm-file {
  background: var(--cm-panel); color: var(--cm-text); padding: 0.5rem 1rem;
  border-radius: 9px 0 0 0; border-top: 2px solid var(--cm-accent);
}
[data-testid="stElementContainer"]:has(.cm-filebar) { margin-bottom: -1rem; }
.st-key-code_input :is([data-testid="stTextAreaRootElement"], [data-baseweb="textarea"]) {
  border-radius: 0 0 10px 10px;
}

/* How a review works, one cell per actor */
.cm-steps {
  display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0.5rem;
  list-style: none; margin: 0 0 0.25rem !important; padding: 0 !important;
}
.cm-steps li {
  margin: 0 !important; padding: 0.55rem 0.75rem; background: var(--cm-panel);
  border-radius: 8px; border-top: 2px solid var(--cm-step);
}
.cm-steps b { display: block; font: 600 0.8rem var(--cm-mono); color: var(--cm-step); }
.cm-steps span { display: block; font-size: 0.8rem; line-height: 1.35; color: var(--cm-muted); }
.cm-rules { --cm-step: #6cb6ff; }
.cm-ai { --cm-step: #c792ea; }
.cm-run { --cm-step: var(--cm-bad); }
.cm-you { --cm-step: var(--cm-accent); }
.cm-done { --cm-step: var(--cm-good); }

/* Mistake types so far */
.cm-spots { background: var(--cm-panel); border: 1px solid var(--cm-line); border-radius: 10px; padding: 0.8rem 1.1rem; }
.cm-spots h4 { font: 600 0.85rem var(--cm-mono); margin: 0 0 0.5rem; padding: 0; }
.cm-spot { display: grid; grid-template-columns: 8rem 1fr 2rem; align-items: center; gap: 0.75rem; font: 400 0.8rem/1.7 var(--cm-mono); color: var(--cm-muted); }
.cm-spot i { height: 7px; background: var(--cm-line); border-radius: 4px; overflow: hidden; }
.cm-spot em { display: block; height: 100%; background: var(--cm-accent); }
.cm-spot b { text-align: right; color: var(--cm-text); font-weight: 600; }

/* Dashboard numbers */
[data-testid="stMetric"] { padding: 0.5rem 0; }
[data-testid="stMetricLabel"] p { font: 400 0.8rem var(--cm-mono); color: var(--cm-muted); }
[data-testid="stMetricValue"] { font: 600 2.6rem var(--cm-mono); color: var(--cm-accent); }

/* Narrow screens: stack the columns, put the tabs under the bar */
@media (max-width: 900px) {
  :is(.st-key-workbench, .st-key-practice_bench) [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  :is(.st-key-workbench, .st-key-practice_bench) [data-testid="stColumn"] { min-width: 100% !important; flex: 1 1 100% !important; }
}
@media (max-width: 720px) {
  .cm-steps { grid-template-columns: 1fr 1fr; }
  [data-testid="stTabs"] :is([data-baseweb="tab-list"], [role="tablist"]) {
    position: relative; top: auto; left: auto; width: 100%; height: 2.75rem; margin: 0 0 1rem;
  }
  [data-testid="stTab"] { flex: 1 1 0; height: 2.75rem; padding: 0 0.25rem; justify-content: center; }
  [data-testid="stTab"] p { white-space: nowrap; }
}
</style>
""".replace("__GUTTER__", quote(_GUTTER_SVG))

# The browser spell-checks text boxes, which puts red lines under variable names.
_NO_SPELLCHECK = """<script>
if (!window.cmNoSpell) {
  window.cmNoSpell = true;
  const calm = () => document.querySelectorAll('textarea').forEach((box) => {
    box.spellcheck = false;
    box.setAttribute('autocorrect', 'off');
    box.setAttribute('autocapitalize', 'off');
  });
  new MutationObserver(calm).observe(document.body, {childList: true, subtree: true});
  calm();
}
</script>"""

_TOPBAR = '<div class="cm-topbar"><span class="cm-brand">codementor</span></div>'


def apply():
    st.html(_CSS + highlight.CSS)
    st.html(_NO_SPELLCHECK, unsafe_allow_javascript=True)
    st.html(highlight.SCRIPT, unsafe_allow_javascript=True)


def topbar():
    st.html(_TOPBAR)
