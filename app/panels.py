"""Small HTML blocks around the editor (visual only)."""
from html import escape

# Who does each step: this is the point of the app, so it is on the page.
_STEPS = [
    ("rules", "Python + Ruff", "find syntax and lint errors"),
    ("ai", "AI", "proposes a test of what you meant"),
    ("run", "Your code", "is run to see if it fails"),
    ("you", "You", "fix it, one hint at a time"),
    ("done", "Run again", "proves the fix"),
]

PIPELINE = ('<ol class="cm-steps">' + "".join(
    f'<li class="cm-{kind}"><b>{who}</b><span>{what}</span></li>'
    for kind, who, what in _STEPS) + "</ol>")

FILE_BAR = '<div class="cm-filebar"><span class="cm-file">main.py</span><span>Python · Tab indents</span></div>'


def weak_spots(rows):
    """Bars for the mistake types this student makes most. rows come from the tracker."""
    if not rows:
        body = '<p class="cm-note">Nothing tracked yet. Review some code and it shows up here.</p>'
    else:
        most = max(row["mistakes"] for row in rows)
        body = "".join(
            f'<div class="cm-spot"><span>{escape(str(row["category"]))}</span>'
            f'<i><em style="width:{100 * row["mistakes"] / most:.0f}%"></em></i>'
            f'<b>{int(row["mistakes"])}</b></div>'
            for row in rows[:4])
    return f'<section class="cm-spots"><h4>Your weak spots</h4>{body}</section>'
