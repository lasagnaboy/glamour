import { isGreek, isStemQuery, searchKey, shardName } from './greek';
import type { IndexEntry } from './types';

export const MAX_RESULTS = 200;

export type SearchResult =
  | { kind: 'empty' }
  | { kind: 'short'; key: string }
  | { kind: 'exact'; entries: IndexEntry[] }
  | { kind: 'stem'; key: string; entries: IndexEntry[]; total: number }
  | { kind: 'none'; key: string };

export type ShardLoader = (name: string) => Promise<IndexEntry[]>;

/** Entries whose key lives in more than one shard row (aliases) appear once. */
function unique(rows: IndexEntry[]): IndexEntry[] {
  const seen = new Set<string>();
  return rows.filter((r) => !seen.has(r.id) && (seen.add(r.id), true));
}

/**
 * Exact matches on the lemma or a cross-referenced form win. A trailing "-" or
 * "*" asks for a stem search; otherwise we fall back to a stem search when
 * nothing matches exactly. The index is sharded by the key's first two letters,
 * so only one small file is fetched per search.
 */
export async function search(query: string, loadShard: ShardLoader): Promise<SearchResult> {
  const key = searchKey(query);
  if (!key) return { kind: 'empty' };
  const stemOnly = isStemQuery(query);
  if (key.length < 2 && stemOnly) return { kind: 'short', key };
  const rows = await loadShard(shardName(key));
  if (!stemOnly) {
    const exact = unique(rows.filter((w) => w.key === key));
    // An accented Greek query that names one entry exactly (ἦθος, not ἔθος) goes straight to it.
    const typed = query.trim().normalize('NFC');
    const sameForm = isGreek(typed) ? exact.filter((w) => w.lemma.normalize('NFC') === typed) : [];
    if (sameForm.length === 1) return { kind: 'exact', entries: sameForm };
    if (exact.length) return { kind: 'exact', entries: exact };
  }
  if (key.length < 2) return { kind: 'none', key };
  const stem = unique(rows.filter((w) => w.key.startsWith(key)));
  stem.sort((a, b) => a.key.length - b.key.length || a.key.localeCompare(b.key));
  if (stem.length) return { kind: 'stem', key, entries: stem.slice(0, MAX_RESULTS), total: stem.length };
  return { kind: 'none', key };
}
