"""The run proof: a call, what it should return, and what the code returned."""
from html import escape


def proof(call, expected, got, ok=False):
    """got is None when the code has not been run; ok shows it matched."""
    kind = "cm-none" if got is None else "cm-want" if ok else "cm-got"
    got = "not run" if got is None else got
    return (f'<div class="cm-proof"><div class="cm-call">{escape(str(call))}</div><dl>'
            f'<div><dt>Expected</dt><dd class="cm-want">{escape(str(expected))}</dd></div>'
            f'<div><dt>Your code gave</dt><dd class="{kind}">{escape(str(got))}</dd></div>'
            "</dl></div>")
