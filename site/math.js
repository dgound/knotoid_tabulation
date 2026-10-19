(() => {
  'use strict';
  // Convert only the catalogue's small polynomial notation. Input is escaped by
  // KaTeX (trust:false); unsupported text remains ordinary text.
  function toTex(value) {
    let s = String(value ?? '').trim();
    if (!s || /[<>\\{}]/.test(s)) return null;
    s = s.replace(/([A-Za-z0-9]+)\^\(([^()]*)\)/g, '$1^{$2}')
      .replace(/([A-Za-z])_(\d+)/g, '$1_{$2}')
      .replace(/([A-Za-z])(\d+)/g, '$1_{$2}')
      .replace(/\*/g, ' ');
    if (!/^[A-Za-z0-9+\-={}_^().,\s]+$/.test(s)) return null;
    return s;
  }
  function render(node, value, explicitTex) {
    const tex = explicitTex || toTex(value);
    if (!tex || !globalThis.katex) return;
    try { node.innerHTML = globalThis.katex.renderToString(tex, {throwOnError:false, strict:'ignore', trust:false, output:'htmlAndMathml'}); }
    catch { /* Keep the original text if rendering fails. */ }
  }
  if (typeof window !== 'undefined') window.KnotoidMath = {toTex, render};
  if (typeof module !== 'undefined' && module.exports) module.exports = {toTex};
})();
