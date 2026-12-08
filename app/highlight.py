"""Python colouring and rainbow brackets for the code boxes (visual only).

Streamlit has no code editor of its own, so a coloured copy of the text is drawn
behind each text area and the typed text is made transparent. The text area is
still the real input; if the script does not run it simply stays one colour.
"""

CSS = """
<style>
.stTextArea [data-cm-lit] { position: relative; }
.stTextArea [data-cm-lit] textarea {
  position: relative; z-index: 1;
  color: transparent !important; -webkit-text-fill-color: transparent !important;
}
.stTextArea textarea::selection { background: rgba(234, 181, 60, 0.28); }
.cm-layer {
  position: absolute; z-index: 0; overflow: hidden; pointer-events: none;
  box-sizing: border-box; white-space: pre; color: #d9dadd;
}
.cm-layer > div { width: max-content; min-width: 100%; }
.tk-kw { color: #c792ea; }
.tk-fn { color: #6cb6ff; }
.tk-def { color: #ffd479; }
.tk-str { color: #9ece6a; }
.tk-num { color: #ff9e64; }
.tk-com { color: #6b717c; }
.tk-b0 { color: #ffd700; }
.tk-b1 { color: #e879d9; }
.tk-b2 { color: #3fc5ff; }
.tk-bad { color: #ff5c57; text-decoration: underline wavy; }
</style>
"""

# Streamlit drops a script containing anything that looks like a tag, so the
# JavaScript writes the less-than sign as an escape.
SCRIPT = r"""<script>
if (!window.cmPaint) {
  const KEYWORDS = new Set(('False None True and as assert async await break class continue def del ' +
    'elif else except finally for from global if import in is lambda nonlocal not or pass raise ' +
    'return try while with yield self').split(' '));
  const TOKEN = /(#[^\n]*)|((?:\b[rRbBuUfF]{1,2})?(?:"{3}[\s\S]*?(?:"{3}|$)|'{3}[\s\S]*?(?:'{3}|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?))|(\b\d[\w.]*)|(@?[A-Za-z_]\w*)|([()\[\]{}])/g;
  const PAIR = {')': '(', ']': '[', '}': '{'};
  const safe = (s) => s.replace(/&/g, '&amp;').replace(/\x3c/g, '&lt;').replace(/>/g, '&gt;');
  const span = (kind, s) => '\x3cspan class="tk-' + kind + '">' + safe(s) + '\x3c/span>';

  const colour = (code) => {
    const open = [];
    let out = '', done = 0, previous = '', match;
    TOKEN.lastIndex = 0;
    while ((match = TOKEN.exec(code))) {
      const [text, comment, string, number, word, bracket] = match;
      out += safe(code.slice(done, match.index));
      done = TOKEN.lastIndex;
      if (comment) out += span('com', text);
      else if (string) out += span('str', text);
      else if (number) out += span('num', text);
      else if (word) {
        if (KEYWORDS.has(word)) out += span('kw', word);
        else if (previous === 'def' || previous === 'class' || word[0] === '@') out += span('def', word);
        else if (/^[ \t]*\(/.test(code.slice(done))) out += span('fn', word);
        else out += safe(word);
        previous = word;
      } else if (!PAIR[bracket]) {
        out += span('b' + (open.length % 3), bracket);
        open.push(bracket);
      } else if (open[open.length - 1] === PAIR[bracket]) {
        open.pop();
        out += span('b' + (open.length % 3), bracket);
      } else {
        out += span('bad', bracket);
      }
    }
    return out + safe(code.slice(done));
  };

  const shift = (box) => {
    if (box.cmLayer) box.cmLayer.firstChild.style.transform =
      'translate(' + -box.scrollLeft + 'px, ' + -box.scrollTop + 'px)';
  };

  const paint = (box) => {
    const host = box.parentElement;
    let layer = box.cmLayer;
    if (!layer || layer.parentElement !== host) {
      layer = document.createElement('div');
      layer.className = 'cm-layer';
      layer.setAttribute('aria-hidden', 'true');
      layer.appendChild(document.createElement('div'));
      host.insertBefore(layer, box);
      box.cmLayer = layer;
      box.cmText = null;
      if (!box.cmBound) {
        box.cmBound = true;
        box.addEventListener('scroll', () => shift(box));
        box.addEventListener('input', () => paint(box));
      }
    }
    const style = getComputedStyle(box);
    for (const name of ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'letterSpacing',
                        'tabSize', 'paddingTop', 'paddingLeft', 'paddingRight', 'paddingBottom']) {
      layer.style[name] = style[name];
    }
    layer.style.left = box.offsetLeft + 'px';
    layer.style.top = box.offsetTop + 'px';
    layer.style.width = box.clientWidth + 'px';
    layer.style.height = box.clientHeight + 'px';
    if (box.value !== box.cmText) {
      box.cmText = box.value;
      layer.firstChild.innerHTML = colour(box.value) + '\n';
    }
    host.setAttribute('data-cm-lit', '');
    shift(box);
  };

  // Buttons such as "Load example" change the text without an input event.
  window.cmPaint = setInterval(
    () => document.querySelectorAll('.stTextArea textarea').forEach(paint), 120);
}

// A code box: Tab and Shift+Tab indent, Enter keeps the indentation, and
// Backspace removes one level. Esc and then Tab still moves to the next control.
if (!window.cmKeys) {
  window.cmKeys = true;
  const type = (text) => document.execCommand(text ? 'insertText' : 'delete', false, text);

  document.addEventListener('keydown', (event) => {
    const box = event.target;
    if (!box.matches || !box.matches('.stTextArea textarea')) return;
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (event.key === 'Shift') return;
    const leaving = box.cmLeave;
    box.cmLeave = event.key === 'Escape';

    const value = box.value, start = box.selectionStart, end = box.selectionEnd;
    const lineStart = start ? value.lastIndexOf('\n', start - 1) + 1 : 0;
    const before = value.slice(lineStart, start);

    if (event.key === 'Tab' && !leaving) {
      event.preventDefault();
      if (!event.shiftKey && !value.slice(start, end).includes('\n')) {
        type(' '.repeat(4 - before.length % 4));
        return;
      }
      const found = value.indexOf('\n', Math.max(end - 1, start));
      const blockEnd = found === -1 ? value.length : found;
      const block = value.slice(lineStart, blockEnd);
      const moved = event.shiftKey ? block.replace(/^ {1,4}/gm, '') : block.replace(/^/gm, '    ');
      if (moved === block) return;
      box.setSelectionRange(lineStart, blockEnd);
      type(moved);
      if (start === end) {
        const caret = Math.max(lineStart, start + moved.length - block.length);
        box.setSelectionRange(caret, caret);
      } else {
        box.setSelectionRange(lineStart, lineStart + moved.length);
      }
    } else if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      const code = before.replace(/#.*$/, '').trimEnd();
      type('\n' + before.match(/^ */)[0] + (code.endsWith(':') ? '    ' : ''));
    } else if (event.key === 'Backspace' && start === end && before && !before.trim()) {
      event.preventDefault();
      box.setSelectionRange(start - (before.length % 4 || 4), start);
      type('');
    }
  }, true);
}
</script>"""
