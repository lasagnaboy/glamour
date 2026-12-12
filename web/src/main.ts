// Self-hosted fonts (OFL), split by unicode-range so only the needed subsets load.
import '@fontsource/gfs-didot/400.css';
import '@fontsource/noto-serif/400.css';
import '@fontsource/noto-serif/400-italic.css';
import '@fontsource/noto-serif/600.css';
import './styles.css';
import { renderEventCards, senseCard } from './cards';
import { loadIndexShard, loadManifest, loadWord } from './data';
import { circa, clear, h, throbber } from './dom';
import { createPanel } from './panel';
import { MAX_RESULTS, search } from './search';
import { LANES, renderTimeline } from './timeline';
import type { IndexEntry, Manifest, TimelineEvent, Word } from './types';

declare const __APP_VERSION__: string;

const EXAMPLES = ['λόγος', 'ἀρετή', 'ψυχή', 'ὕβρις', 'physis', 'charis', 'dik-'];

const $ = <T extends Element>(sel: string) => document.querySelector(sel) as T;
const form = $<HTMLFormElement>('#search');
const input = $<HTMLInputElement>('#q');
const results = $<HTMLElement>('#results');
const panel = createPanel();

// Version badge: major.minor from package.json.
$<HTMLElement>('#version').textContent = `v${__APP_VERSION__.split('.').slice(0, 2).join('.')}`;
$<HTMLElement>('#version').title = `glamour ${__APP_VERSION__}`;

$<HTMLElement>('#examples').append(
  ...EXAMPLES.map((w) => h('li', {}, h('a', { href: `#/q/${encodeURIComponent(w)}`, lang: /[a-z]/.test(w) ? 'en' : 'grc' }, w))),
);

form.addEventListener('submit', (e) => {
  e.preventDefault();
  const q = input.value.trim();
  if (q) navigate(`#/q/${encodeURIComponent(q)}`);
});

function navigate(hash: string) {
  if (location.hash === hash) route();
  else location.hash = hash;
}

let routeToken = 0;

window.addEventListener('hashchange', route);
route();

async function route() {
  const token = ++routeToken;
  const [, kind, arg = '', extra] = location.hash.match(/^#\/(q|w)\/([^/]*)(?:\/(.*))?$/) ?? [];
  const value = decodeURIComponent(arg);
  if (!kind) {
    clear(results);
    document.title = 'glamour: Greek words through time';
    return;
  }
  if (kind === 'q') {
    input.value = value;
    await runSearch(value, token);
  } else {
    await showWord(value, extra ? decodeURIComponent(extra) : null, token);
  }
}

async function withLoading<T>(message: string, work: Promise<T>, token: number): Promise<T | null> {
  clear(results);
  // Only show the indicator if the work takes a moment, so fast loads don't flicker.
  const timer = window.setTimeout(() => token === routeToken && results.append(throbber(message)), 120);
  try {
    const value = await work;
    return token === routeToken ? value : null;
  } catch (err) {
    if (token === routeToken) {
      clear(results);
      results.append(h('p', { class: 'notice' }, `The library could not be reached (${(err as Error).message}). Check your connection and search again.`));
    }
    return null;
  } finally {
    window.clearTimeout(timer);
  }
}

async function runSearch(query: string, token: number) {
  const found = await withLoading('Searching the library', Promise.all([search(query, loadIndexShard), loadManifest()]), token);
  if (!found) return;
  const [r, manifest] = found;
  clear(results);
  if (r.kind === 'exact' && r.entries.length === 1) {
    history.replaceState(null, '', `#/w/${r.entries[0].id}`);
    return showWord(r.entries[0].id, null, token);
  }
  if (r.kind === 'empty') {
    results.append(h('p', { class: 'notice' }, 'Type a Greek word or a transliteration, such as λόγος or logos.'));
    return;
  }
  if (r.kind === 'short') {
    results.append(h('p', { class: 'notice' }, 'Type at least two letters before the hyphen to search a stem, such as lo- or λο-.'));
    return;
  }
  if (r.kind === 'none') {
    results.append(
      h('div', { class: 'notice' },
        h('p', {}, `No entry among the ${manifest.index.words.toLocaleString('en')} words in this edition matches “${query}”.`),
        h('p', {}, 'Try another spelling, or a shorter stem ending in a hyphen (log-). ',
          h('a', { href: `https://logeion.uchicago.edu/${encodeURIComponent(query)}`, target: '_blank', rel: 'noopener' }, 'Look it up on Logeion'), '.'),
      ),
    );
    return;
  }
  const stemText = query.replace(/[-*…]\s*$/, '');
  const head = r.kind === 'stem'
    ? (r.total > r.entries.length
        ? `Words beginning ${stemText}-: the first ${MAX_RESULTS} of ${r.total.toLocaleString('en')}. Add letters to narrow the list.`
        : `Words beginning ${stemText}-`)
    : `Words matching ${query}`;
  results.append(h('h2', { class: 'results-head' }, head), wordList(r.entries));
}

function wordList(entries: IndexEntry[]): HTMLElement {
  return h('ul', { class: 'word-list' },
    ...entries.map((w) => h('li', {},
      h('a', { href: `#/w/${w.id}` },
        h('span', { class: 'wl-lemma', lang: 'grc' }, w.lemma + (w.homograph ? ` (${w.homograph})` : '')),
        h('span', { class: 'wl-translit' }, w.translit, w.via ? h('span', { class: 'wl-via', lang: 'grc' }, ` from ${w.via}`) : null),
        h('span', { class: 'wl-summary' }, w.summary),
      ))),
  );
}

async function showWord(id: string, eventId: string | null, token: number) {
  const data = await withLoading('Searching the library', Promise.all([loadWord(id), loadManifest()]), token);
  if (!data) return;
  const [word, manifest] = data;
  clear(results);
  document.title = `${word.lemma}: glamour`;
  if (!input.value) input.value = word.lemma;
  results.append(wordView(word, manifest, eventId));
}

function wordView(word: Word, manifest: Manifest, initialEvent: string | null): HTMLElement {
  const cardsRegion = h('div', { class: 'cards-region', 'aria-live': 'polite' });
  const timeline = renderTimeline(word, manifest, (events) => selectEvent(events[0], true));

  function selectEvent(ev: TimelineEvent | null, scroll: boolean) {
    const events = timeline.select(ev?.id ?? null);
    clear(cardsRegion);
    if (!events.length) return;
    history.replaceState(null, '', `#/w/${word.id}/${events[0].id}`);
    cardsRegion.append(...events.map((e) => renderEventCards(word, e, manifest, panel.open)));
    if (scroll) cardsRegion.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'nearest' });
  }

  const dated = new Set(word.timeline.flatMap((e) => e.senseIds));
  const undated = word.senses.filter((s) => !dated.has(s.id) && s.citationCount > 0);
  const total = LANES.reduce((n, d) => n + (word.dialectCounts[d] ?? 0), 0);

  const view = h('article', { class: 'word' },
    h('header', { class: 'word-head' },
      h('h1', { class: 'lemma', lang: 'grc' }, word.lemma),
      h('p', { class: 'translit' }, word.translit, word.aliases.length ? h('span', { class: 'aliases' }, ` also ${word.aliases.map((a) => a.form).join(', ')}`) : null),
      h('p', { class: 'summary' }, word.summary),
      h('p', { class: 'word-links' }, ...word.links.map((l) => h('a', { href: l.url, target: '_blank', rel: 'noopener' }, l.label))),
    ),
    h('section', { class: 'tl-section', 'aria-label': 'Timeline of senses' },
      h('div', { class: 'tl-stats' },
        h('p', {}, word.timeline.length
          ? `${dated.size} of ${word.senses.length} LSJ senses are first attested between ${circa(word.timeline[0].year)} and ${-word.window.end} BC, across ${total} dated citations.`
          : `LSJ gives no dated citation for ${word.lemma} before ${-word.window.end} BC.`),
        h('ul', { class: 'legend' },
          ...LANES.map((d) => h('li', { class: `d-${d}`, title: manifest.dialects[d]?.note ?? '' },
            h('span', { class: 'swatch', 'aria-hidden': 'true' }), `${manifest.dialects[d]?.label ?? d} ${word.dialectCounts[d] ?? 0}`))),
      ),
      timeline.element,
    ),
    cardsRegion,
    undated.length
      ? h('details', { class: 'undated' },
          h('summary', {}, `${undated.length} sense${undated.length === 1 ? '' : 's'} first cited after ${-word.window.end} BC or by undated sources`),
          h('div', { class: 'card-row' }, ...undated.map((s) => senseCard(s, null, manifest, panel.open))))
      : null,
  );

  const initial = word.timeline.find((e) => e.id === initialEvent) ?? null;
  if (initial) queueMicrotask(() => selectEvent(initial, false));
  return view;
}

// Footer: data provenance from the manifest (loaded lazily, no indicator needed).
loadManifest().then((m) => {
  const lsj = m.sources.lsj, corpus = m.sources.corpus;
  $<HTMLElement>('#provenance').textContent =
    `Data built ${m.builtAt.slice(0, 10)} from ${lsj.repo.replace('https://github.com/', '')}` +
    `${lsj.commit ? ` @ ${lsj.commit.slice(0, 7)}` : ''} and ${corpus.repo.replace('https://github.com/', '')}` +
    `${corpus.commit ? ` @ ${corpus.commit.slice(0, 7)}` : ''}.`;
}).catch(() => {});
