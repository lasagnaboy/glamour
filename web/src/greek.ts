// Search-key normalization. Mirrors pipeline/glamour_pipeline/greek.py;
// shared/search-key-cases.json is tested against both implementations.

const GREEK_RE = /[Ͱ-Ͽἀ-῿]/;

const LATIN_RULES: [string, string][] = [
  ['nch', 'γχ'], ['nkh', 'γχ'],
  ['rh', 'ρ'], ['th', 'θ'], ['ph', 'φ'], ['ch', 'χ'], ['kh', 'χ'], ['ps', 'ψ'], ['ks', 'ξ'],
  ['ng', 'γγ'], ['nk', 'γκ'], ['nx', 'γξ'],
  ['a', 'α'], ['b', 'β'], ['g', 'γ'], ['d', 'δ'], ['e', 'ε'], ['z', 'ζ'], ['i', 'ι'],
  ['j', 'ι'], ['k', 'κ'], ['c', 'κ'], ['q', 'κ'], ['l', 'λ'], ['m', 'μ'], ['n', 'ν'],
  ['x', 'ξ'], ['o', 'ο'], ['p', 'π'], ['r', 'ρ'], ['s', 'σ'], ['t', 'τ'], ['u', 'υ'],
  ['y', 'υ'], ['f', 'φ'], ['v', 'β'], ['w', 'ω'], ['h', ''],
];

const COLLAPSE: Record<string, string> = { 'η': 'ε', 'ω': 'ο', 'ς': 'σ', 'ϐ': 'β', 'ϑ': 'θ', 'ϕ': 'φ' };

export function isGreek(text: string): boolean {
  return GREEK_RE.test(text);
}

export function stripDiacritics(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '');
}

function latinToGreek(text: string): string {
  const s = stripDiacritics(text).toLowerCase();
  let out = '';
  let i = 0;
  outer: while (i < s.length) {
    for (const [latin, greek] of LATIN_RULES) {
      if (s.startsWith(latin, i)) {
        out += greek;
        i += latin.length;
        continue outer;
      }
    }
    i += 1;
  }
  return out;
}

/** Normalize polytonic/monotonic Greek or Latin transliteration to the pipeline's lookup key. */
export function searchKey(text: string): string {
  const t = text.trim();
  const greek = isGreek(t) ? stripDiacritics(t).toLowerCase() : latinToGreek(t);
  let out = '';
  for (const ch of greek) {
    const c = COLLAPSE[ch] ?? ch;
    if (c >= 'α' && c <= 'ω') out += c;
  }
  return out;
}

/** "log-", "log*" or "log…" ask for a stem (prefix) search. */
export function isStemQuery(text: string): boolean {
  return /[-*…]\s*$/.test(text.trim());
}

const SHARD_ASCII: Record<string, string> = {
  'α': 'a', 'β': 'b', 'γ': 'g', 'δ': 'd', 'ε': 'e', 'ζ': 'z', 'θ': 'q', 'ι': 'i', 'κ': 'k', 'λ': 'l', 'μ': 'm',
  'ν': 'n', 'ξ': 'c', 'ο': 'o', 'π': 'p', 'ρ': 'r', 'σ': 's', 'τ': 't', 'υ': 'u', 'φ': 'f', 'χ': 'x', 'ψ': 'y',
};

/** Index shard holding a search key: its first two letters in ASCII (mirrors build.shard_name). */
export function shardName(key: string): string {
  return [...key.slice(0, 2)].map((c) => SHARD_ASCII[c] ?? '').join('') || '_';
}
