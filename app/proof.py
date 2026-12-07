"""The run proof: a call, what it should return, and what the code returned."""
from html import escape


def proof(call, expected, got):
    return (f'<div class="cm-proof"><div class="cm-call">{escape(str(call))}</div><dl>'
            f'<div><dt>Expected</dt><dd class="cm-want">{escape(str(expected))}</dd></div>'
            f'<div><dt>Your code gave</dt><dd class="cm-got">{escape(str(got))}</dd></div>'
            "</dl></div>")
