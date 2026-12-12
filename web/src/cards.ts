import { circa, h, highlighted } from './dom';
import type { Citation, Manifest, Sense, TimelineEvent, Word } from './types';

export type OpenPassage = (c: Citation) => void;

export function renderEventCards(word: Word, ev: TimelineEvent, manifest: Manifest, open: OpenPassage): HTMLElement {
  const dialect = manifest.dialects[ev.dialect]?.label ?? ev.dialect;
  const senses = ev.senseIds.map((id) => word.senses.find((s) => s.id === id)!).filter(Boolean);
  return h('section', { class: `event-cards d-${ev.dialect}`, 'aria-labelledby': `ev-${ev.id}` },
    h('header', { class: 'event-head' },
      h('h2', { id: `ev-${ev.id}` }, `First in ${ev.author.name}`),
      h('p', { class: 'event-meta' },
        h('span', { class: `pill d-${ev.dialect}` }, dialect),
        ` ${circa(ev.year)}, ${ev.author.genre}. `,
        senses.length === 1 ? 'One new sense appears here.' : `${senses.length} new senses appear here.`,
      ),
    ),
    h('div', { class: 'card-row' }, ...senses.map((s) => senseCard(s, ev, manifest, open))),
  );
}

export function senseCard(s: Sense, ev: TimelineEvent | null, manifest: Manifest, open: OpenPassage): HTMLElement {
  const first = ev ? s.citations.filter((c) => c.author?.id === ev.author.id) : [];
  const inWindow = s.citations.filter((c) => c.inWindow && !first.includes(c));
  const later = s.citations.filter((c) => !c.inWindow);
  const hidden = s.citationCount - s.citations.length;

  return h('article', { class: 'sense-card' },
    h('p', { class: 'sense-n' }, `LSJ ${s.n}`),
    h('h3', { class: 'sense-def' }, s.definition || 'Sense without a short gloss'),
    s.glosses.length > 1 ? h('p', { class: 'sense-glosses' }, `Also glossed: ${s.glosses.slice(1, 6).join('; ')}`) : null,
    first.length ? h('div', { class: 'cit-group' }, ...first.map((c) => citation(c, manifest, open, true))) : null,
    inWindow.length
      ? h('div', { class: 'cit-group' },
          h('h4', {}, ev ? 'Used this way by' : 'Attested in'),
          ...inWindow.map((c) => citation(c, manifest, open, false)))
      : null,
    later.length
      ? h('details', { class: 'cit-group later' },
          h('summary', {}, `Later or undated (${later.length})`),
          ...later.map((c) => citation(c, manifest, open, false)))
      : null,
    hidden > 0 ? h('p', { class: 'more-note' }, `LSJ cites ${hidden} more passage${hidden === 1 ? '' : 's'} for this sense.`) : null,
    h('details', { class: 'lsj-text' },
      h('summary', {}, 'LSJ entry text'),
      h('p', { lang: 'en' }, s.lsjText),
    ),
  );
}

function citation(c: Citation, manifest: Manifest, open: OpenPassage, isFirst: boolean): HTMLElement {
  const dialect = c.dialect ? manifest.dialects[c.dialect]?.label ?? c.dialect : null;
  const scaife = c.links.find((l) => l.kind === 'scaife');
  const others = c.links.filter((l) => l !== scaife);
  return h('div', { class: `cit${isFirst ? ' is-first' : ''}${c.dialect ? ` d-${c.dialect}` : ''}` },
    h('p', { class: 'cit-label' },
      h('span', { class: 'cit-source' }, c.label),
      h('span', { class: 'cit-date' }, [c.inscription?.dateLabel ?? circa(c.year), dialect].filter(Boolean).join(', ')),
    ),
    c.inscription && c.inscription.label !== c.inscription.ref
      ? h('p', { class: 'cit-gloss' }, `Cited in LSJ as ${c.inscription.ref}${c.inscription.aioTitle ? `: ${c.inscription.aioTitle}` : ''}`)
      : null,
    c.quote ? h('blockquote', { class: 'cit-quote', lang: 'grc' }, c.quote) : null,
    c.quoteGloss ? h('p', { class: 'cit-gloss' }, c.quoteGloss) : null,
    c.passage && c.passage.text && c.passage.text !== c.quote
      ? h('p', { class: 'cit-passage', lang: 'grc' }, highlighted(c.passage.text, c.passage.highlights))
      : null,
    c.links.length
      ? h('p', { class: 'cit-links' },
          scaife ? h('button', { type: 'button', class: 'link-button', onclick: () => open(c) }, 'Read in context') : null,
          ...others.map((l) => h('a', { href: l.url, target: '_blank', rel: 'noopener' }, l.label)))
      : null,
  );
}
