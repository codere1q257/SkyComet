/* Küçük, güvenli Markdown çizici ve sözdizimi renklendirici (dış kütüphane yok, önce her şey kaçırılır). */
(() => {
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const KW = {
    python: 'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield print',
    powershell: 'begin break catch class continue data do dynamicparam else elseif end exit filter finally for foreach from function if in param process return switch throw trap try until using var while -eq -ne -gt -lt -ge -le -like -notlike -match -notmatch -and -or -not',
    js: 'async await break case catch class const continue default delete do else export extends false finally for from function if import in instanceof let new null of return super switch this throw true try typeof undefined var void while yield',
    bash: 'if then else elif fi for while do done case esac function in echo export local return exit source',
  };
  const FAM = { python: 'python', py: 'python', powershell: 'powershell', ps1: 'powershell', pwsh: 'powershell', node: 'js', javascript: 'js', js: 'js', ts: 'js', typescript: 'js', bash: 'bash', sh: 'bash', cmd: 'bash', json: 'js' };

  function highlight(code, lang) {
    const fam = FAM[(lang || '').toLowerCase()] || 'js';
    const words = new Set(KW[fam].split(' ').map((w) => w.toLowerCase()));
    const comment = fam === 'js' ? /\/\/[^\n]*|\/\*[\s\S]*?\*\// : fam === 'powershell' ? /#[^\n]*|<#[\s\S]*?#>/ : /#[^\n]*/;
    const re = new RegExp([comment.source, /"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`/.source, /\$[\w:]+|\$\{[^}]+\}/.source, /\b\d+(?:\.\d+)?\b/.source, /-?[A-Za-z_][\w-]*(?=\s*\()|\b[A-Z][a-z]+-[A-Za-z]+\b/.source, /-?[A-Za-z_]\w*/.source].map((s) => `(${s})`).join('|'), 'g');
    let out = '';
    let last = 0;
    code.replace(re, (m, c, s, v, n, f, w, at) => {
      out += esc(code.slice(last, at));
      last = at + m.length;
      if (c) out += `<span class="c">${esc(m)}</span>`;
      else if (s) out += `<span class="s">${esc(m)}</span>`;
      else if (v) out += `<span class="v">${esc(m)}</span>`;
      else if (n) out += `<span class="n">${esc(m)}</span>`;
      else if (f) out += `<span class="f">${esc(m)}</span>`;
      else if (w && words.has(m.toLowerCase())) out += `<span class="k">${esc(m)}</span>`;
      else out += esc(m);
      return m;
    });
    return out + esc(code.slice(last));
  }

  function inline(s) {
    s = esc(s);
    const codes = [];
    s = s.replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`);
    s = s.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<i>$2</i>')
      .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[+i]}</code>`);
  }

  function render(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n');
    let html = '';
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const fence = line.match(/^\s*```\s*([\w+#-]*)/);
      if (fence) {
        const lang = fence[1];
        const body = [];
        i += 1;
        while (i < lines.length && !/^\s*```/.test(lines[i])) body.push(lines[i++]);
        i += 1;
        html += `<pre><button class="copy">Kopyala</button><code>${highlight(body.join('\n'), lang)}</code></pre>`;
        continue;
      }
      if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] || '')) {
        const row = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => inline(c.trim()));
        const head = row(line);
        i += 2;
        let body = '';
        while (i < lines.length && /^\s*\|/.test(lines[i])) body += `<tr>${row(lines[i++]).map((c) => `<td>${c}</td>`).join('')}</tr>`;
        html += `<table><thead><tr>${head.map((c) => `<th>${c}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table>`;
        continue;
      }
      const h = line.match(/^(#{1,4})\s+(.*)/);
      if (h) { html += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`; i += 1; continue; }
      if (/^\s*([-*+]|\d+[.)])\s+/.test(line)) {
        const ordered = /^\s*\d/.test(line);
        let items = '';
        while (i < lines.length && /^\s*([-*+]|\d+[.)])\s+/.test(lines[i])) items += `<li>${inline(lines[i++].replace(/^\s*([-*+]|\d+[.)])\s+/, ''))}</li>`;
        html += ordered ? `<ol>${items}</ol>` : `<ul>${items}</ul>`;
        continue;
      }
      if (/^>\s?/.test(line)) {
        const q = [];
        while (i < lines.length && /^>\s?/.test(lines[i])) q.push(lines[i++].replace(/^>\s?/, ''));
        html += `<blockquote>${inline(q.join(' '))}</blockquote>`;
        continue;
      }
      if (!line.trim()) { i += 1; continue; }
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^\s*(```|#{1,4}\s|[-*+]\s|\d+[.)]\s|>|\|)/.test(lines[i])) para.push(lines[i++]);
      if (!para.length) para.push(lines[i++]);
      html += `<p>${para.map(inline).join('<br>')}</p>`;
    }
    return html;
  }

  window.MD = { render, highlight, esc };
})();
