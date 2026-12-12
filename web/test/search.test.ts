import { describe, expect, it } from 'vitest';
import cases from '../../shared/search-key-cases.json';
import { isStemQuery, searchKey, shardName } from '../src/greek';
import { search } from '../src/search';
import type { IndexEntry } from '../src/types';

describe('searchKey', () => {
  it.each(cases as [string, string][])('%s → %s', (text, key) => {
    expect(searchKey(text)).toBe(key);
  });

  it('detects stem queries', () => {
    expect(isStemQuery('log-')).toBe(true);
    expect(isStemQuery('logos')).toBe(false);
  });

  it('names shards like the pipeline', () => {
    expect(shardName('λογοσ')).toBe('lo');
    expect(shardName('θεοσ')).toBe('qe');
    expect(shardName('ξενοσ')).toBe('ce');
    expect(shardName('ο')).toBe('o');
  });
});

const entry = (id: string, lemma: string, key: string, via?: string): IndexEntry => ({
  id, lemma, homograph: null, translit: id, key, via, summary: '', earliest: -750,
});
const SHARDS: Record<string, IndexEntry[]> = {
  lo: [entry('logos', 'λόγος', 'λογοσ'), entry('logismos', 'λογισμός', 'λογισμοσ')],
  eq: [entry('ethos', 'ἔθος', 'εθοσ'), entry('ethos-2', 'ἦθος', 'εθοσ')],
  no: [entry('noos', 'νόος', 'νοοσ'), entry('noos', 'νόος', 'νουσ', 'νοῦς')],
};
const load = async (name: string) => SHARDS[name] ?? [];

describe('search', () => {
  it('finds exact matches from any script', async () => {
    for (const q of ['λόγος', 'λογος', 'logos']) {
      const r = await search(q, load);
      expect(r.kind === 'exact' && r.entries.map((e) => e.id)).toEqual(['logos']);
    }
  });

  it('prefers the exact accented form, but lists homonyms for unaccented input', async () => {
    const accented = await search('ἦθος', load);
    expect(accented.kind === 'exact' && accented.entries.map((e) => e.id)).toEqual(['ethos-2']);
    const plain = await search('ethos', load);
    expect(plain.kind === 'exact' && plain.entries.length).toBe(2);
  });

  it('matches cross-referenced forms', async () => {
    const r = await search('nous', load);
    expect(r.kind === 'exact' && r.entries[0].id).toBe('noos');
  });

  it('lists stems for hyphenated queries, shortest first', async () => {
    const r = await search('log-', load);
    expect(r.kind === 'stem' && r.entries.map((e) => e.id)).toEqual(['logos', 'logismos']);
  });

  it('asks for more letters for one-letter stems', async () => {
    expect((await search('l-', load)).kind).toBe('short');
  });

  it('reports when nothing matches', async () => {
    expect((await search('zzz', load)).kind).toBe('none');
  });
});
