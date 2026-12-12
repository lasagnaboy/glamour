import type { IndexEntry, Manifest, Word } from './types';

// Data lives next to the app (static JSON). A future API can replace these three
// functions without touching the UI.
const BASE = new URL('data/', document.baseURI).toString();

const cache = new Map<string, Promise<unknown>>();

function getJSON<T>(path: string): Promise<T> {
  let p = cache.get(path) as Promise<T> | undefined;
  if (!p) {
    p = fetch(BASE + path).then((r) => {
      if (!r.ok) throw new Error(`${r.status} ${r.statusText} loading ${path}`);
      return r.json() as Promise<T>;
    });
    p.catch(() => cache.delete(path));
    cache.set(path, p);
  }
  return p;
}

export const loadIndex = () => getJSON<{ schema: number; words: IndexEntry[] }>('index.json').then((d) => d.words);
export const loadManifest = () => getJSON<Manifest>('manifest.json');
export const loadWord = (id: string) => getJSON<Word>(`words/${encodeURIComponent(id)}.json`);
