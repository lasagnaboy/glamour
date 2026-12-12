import { isStemQuery, searchKey } from './greek';
import type { IndexEntry } from './types';

export type SearchResult =
  | { kind: 'empty' }
  | { kind: 'exact'; entries: IndexEntry[] }
  | { kind: 'stem'; key: string; entries: IndexEntry[] }
  | { kind: 'none'; key: string };

/**
 * Exact matches on the lemma or a cross-referenced form win. A trailing "-" or
 * "*" asks for a stem search; otherwise we fall back to a stem search when
 * nothing matches exactly.
 */
export function search(query: string, index: IndexEntry[]): SearchResult {
  const key = searchKey(query);
  if (!key) return { kind: 'empty' };
  if (!isStemQuery(query)) {
    const exact = index.filter((w) => w.key === key || w.aliasKeys.includes(key));
    if (exact.length) return { kind: 'exact', entries: exact };
  }
  const stem = index.filter((w) => w.key.startsWith(key) || w.aliasKeys.some((a) => a.startsWith(key)));
  if (stem.length) return { kind: 'stem', key, entries: stem };
  return { kind: 'none', key };
}
