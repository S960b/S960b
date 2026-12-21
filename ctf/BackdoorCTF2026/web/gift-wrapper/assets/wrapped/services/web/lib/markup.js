const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img',
  'input', 'link', 'meta', 'param', 'source', 'track', 'wbr']);

const attrs = (n) => Array.from(n.attributes || []).map((a) => `${a.name}="${a.value}"`).join(' ');
const open = (t, a) => (a ? `<${t} ${a}>` : `<${t}>`);

export const render = (frag) => {
  let out = '';
  for (const n of frag.childNodes) {
    if (n.nodeType !== 1) continue;
    const t = n.tagName.toLowerCase();
    out += open(t, attrs(n));
    if (!VOID.has(t)) out += `</${t}>`;
  }
  return out;
};
