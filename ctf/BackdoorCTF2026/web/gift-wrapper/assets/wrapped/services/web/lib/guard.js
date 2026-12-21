const BLOCK = [/<script\b/i, /javascript:/i, /\bdata:text\/html/i, /<\s*iframe\b/i];

export const reject = (raw) => BLOCK.some((re) => re.test(raw));
