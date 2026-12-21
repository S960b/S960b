'use strict';

const RE = /^[A-Za-z0-9_-]{1,64}$/;

module.exports = (url, host) => {
  let p;
  try { p = new URL(url); } catch { return null; }
  if (p.protocol !== 'http:' || p.host !== host || p.pathname !== '/studio') return null;
  const k = [...p.searchParams.keys()];
  if (k.length !== 1 || k[0] !== 'team') return null;
  const t = p.searchParams.get('team');
  return RE.test(t) ? t : null;
};
