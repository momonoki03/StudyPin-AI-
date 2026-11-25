/* 대화창용 작은 마크다운 변환기 (외부 라이브러리 없이 동작).
 * 지원: 문단, 줄바꿈, 제목, 굵게/기울임/취소선, 인라인 코드, 코드 블록,
 *       목록(중첩/번호), 인용, 표, 구분선, 링크. HTML은 모두 이스케이프해요. */
(function (global) {
  'use strict';

  function esc(s) {
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function inline(src) {
    const codes = [];
    let s = String(src).replace(/`([^`\n]+)`/g, function (_, c) {
      codes.push('<code>' + esc(c) + '</code>');
      return '\u0000' + (codes.length - 1) + '\u0000';
    });
    s = esc(s);
    s = s.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" data-ext="1">$1</a>');
    s = s.replace(/\*\*(?=\S)([\s\S]*?\S)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/__(?=\S)([\s\S]*?\S)__/g, '<strong>$1</strong>');
    s = s.replace(/(^|[^*\w])\*(?=[^\s*])([^*\n]*?[^\s*])\*(?!\*)/g, '$1<em>$2</em>');
    s = s.replace(/~~(?=\S)([\s\S]*?\S)~~/g, '<del>$1</del>');
    s = s.replace(/\u0000(\d+)\u0000/g, function (_, i) { return codes[+i]; });
    return s;
  }

  function splitRow(line) {
    let s = line.trim();
    if (s.charAt(0) === '|') s = s.slice(1);
    if (s.charAt(s.length - 1) === '|' && s.charAt(s.length - 2) !== '\\') s = s.slice(0, -1);
    const cells = [];
    let cur = '';
    for (let i = 0; i < s.length; i++) {
      const ch = s.charAt(i);
      if (ch === '\\' && s.charAt(i + 1) === '|') { cur += '|'; i++; continue; }
      if (ch === '|') { cells.push(cur.trim()); cur = ''; continue; }
      cur += ch;
    }
    cells.push(cur.trim());
    return cells;
  }

  const RE = {
    fence: /^\s*(```|~~~)\s*([\w+-]*)\s*$/,
    head: /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/,
    hr: /^\s{0,3}([-*_])(\s*\1){2,}\s*$/,
    list: /^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/,
    quote: /^\s{0,3}>\s?(.*)$/,
    tableSep: /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/,
  };

  function isBlank(l) { return /^\s*$/.test(l); }

  function isTableStart(lines, i) {
    return lines[i].indexOf('|') >= 0 && i + 1 < lines.length &&
      lines[i + 1].indexOf('|') >= 0 && RE.tableSep.test(lines[i + 1]);
  }

  function startsBlock(lines, i) {
    const l = lines[i];
    return RE.fence.test(l) || RE.head.test(l) || RE.hr.test(l) || RE.list.test(l) || RE.quote.test(l) ||
      isTableStart(lines, i);
  }

  function buildList(items) {
    let html = '';
    const stack = [];
    items.forEach(function (it) {
      while (stack.length && it.indent < stack[stack.length - 1].indent) {
        html += '</li></' + (stack.pop().ordered ? 'ol' : 'ul') + '>';
      }
      const top = stack[stack.length - 1];
      const open = function () {
        html += it.ordered ? (it.start !== 1 ? '<ol start="' + it.start + '">' : '<ol>') : '<ul>';
        stack.push({ indent: it.indent, ordered: it.ordered });
      };
      if (!top || it.indent > top.indent) {
        open();
      } else if (top.ordered !== it.ordered) {
        html += '</li></' + (top.ordered ? 'ol' : 'ul') + '>';
        stack.pop();
        open();
      } else {
        html += '</li>';
      }
      html += '<li>' + inline(it.text).replace(/\n/g, '<br>');
    });
    while (stack.length) html += '</li></' + (stack.pop().ordered ? 'ol' : 'ul') + '>';
    return html;
  }

  function render(src) {
    const lines = String(src || '').replace(/\r\n?/g, '\n').split('\n');
    let html = '';
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      let m;
      if (isBlank(line)) { i++; continue; }

      if ((m = line.match(RE.fence))) {
        const fence = m[1];
        const buf = [];
        i++;
        while (i < lines.length && lines[i].trim().indexOf(fence) !== 0) { buf.push(lines[i]); i++; }
        i++;
        html += '<pre><code>' + esc(buf.join('\n')) + '</code></pre>';
        continue;
      }
      if ((m = line.match(RE.head))) {
        const level = Math.min(6, m[1].length + 2);
        html += '<h' + level + '>' + inline(m[2]) + '</h' + level + '>';
        i++;
        continue;
      }
      if (RE.hr.test(line)) { html += '<hr>'; i++; continue; }

      if (isTableStart(lines, i)) {
        const head = splitRow(line);
        const aligns = splitRow(lines[i + 1]).map(function (c) {
          const l = c.charAt(0) === ':', r = c.charAt(c.length - 1) === ':';
          return l && r ? 'center' : r ? 'right' : l ? 'left' : '';
        });
        i += 2;
        const rows = [];
        while (i < lines.length && !isBlank(lines[i]) && lines[i].indexOf('|') >= 0) { rows.push(splitRow(lines[i])); i++; }
        const cell = function (tag, c, k) {
          const a = aligns[k] ? ' style="text-align:' + aligns[k] + '"' : '';
          return '<' + tag + a + '>' + inline(c || '') + '</' + tag + '>';
        };
        html += '<div class="table-wrap"><table><thead><tr>' + head.map(function (c, k) { return cell('th', c, k); }).join('') +
          '</tr></thead><tbody>' + rows.map(function (r) {
            return '<tr>' + head.map(function (_, k) { return cell('td', r[k], k); }).join('') + '</tr>';
          }).join('') + '</tbody></table></div>';
        continue;
      }

      if (RE.quote.test(line)) {
        const buf = [];
        while (i < lines.length && (m = lines[i].match(RE.quote))) { buf.push(m[1]); i++; }
        html += '<blockquote>' + render(buf.join('\n')) + '</blockquote>';
        continue;
      }

      if (RE.list.test(line)) {
        const items = [];
        while (i < lines.length) {
          const l = lines[i];
          const mm = l.match(RE.list);
          if (mm) {
            items.push({
              indent: mm[1].replace(/\t/g, '    ').length,
              ordered: /\d/.test(mm[2]),
              start: parseInt(mm[2], 10) || 1,
              text: mm[3],
            });
            i++;
            continue;
          }
          if (isBlank(l)) {
            let k = i + 1;
            while (k < lines.length && isBlank(lines[k])) k++;
            if (k < lines.length && RE.list.test(lines[k])) { i = k; continue; }
            break;
          }
          if (items.length && /^\s+\S/.test(l) && !startsBlock(lines, i)) {
            items[items.length - 1].text += '\n' + l.trim();
            i++;
            continue;
          }
          break;
        }
        html += buildList(items);
        continue;
      }

      const para = [];
      while (i < lines.length && !isBlank(lines[i]) && (para.length === 0 || !startsBlock(lines, i))) {
        para.push(lines[i]);
        i++;
      }
      html += '<p>' + inline(para.join('\n')).replace(/\n/g, '<br>') + '</p>';
    }
    return html;
  }

  global.renderMarkdown = render;
  global.escapeHtml = esc;
})(typeof window !== 'undefined' ? window : globalThis);
