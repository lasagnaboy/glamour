import { describe, expect, it } from 'vitest';
import cases from '../../shared/search-key-cases.json';
import { isStemQuery, searchKey } from '../src/greek';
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
});

const entry = (id: string, lemma: string, key: string, aliasKeys: string[] = []): IndexEntry => ({
  id, lemma, homograph: null, translit: id, key, aliasKeys, aliases: [], summary: '', earliest: -750,
});
const INDEX = [entry('logos', 'λόγος', 'λογοσ'), entry('logismos', 'λογισμός', 'λογισμοσ'), entry('noos', 'νόος', 'νοοσ', ['νουσ'])];

describe('search', () => {
  it('finds exact matches from any script', () => {
    for (const q of ['λόγος', 'λογος', 'logos']) {
      const r = search(q, INDEX);
      expect(r.kind).toBe('exact');
      expect(r.kind === 'exact' && r.entries.map((e) => e.id)).toEqual(['logos']);
    }
  });

  it('matches cross-referenced forms', () => {
    const r = search('nous', INDEX);
    expect(r.kind === 'exact' && r.entries[0].id).toBe('noos');
  });

  it('lists stems for hyphenated queries', () => {
    const r = search('log-', INDEX);
    expect(r.kind).toBe('stem');
    expect(r.kind === 'stem' && r.entries.map((e) => e.id)).toEqual(['logos', 'logismos']);
  });

  it('reports when nothing matches', () => {
    expect(search('zzz', INDEX).kind).toBe('none');
  });
});
