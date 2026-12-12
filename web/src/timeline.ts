import { circa, h } from './dom';
import type { Dialect, Manifest, TimelineEvent, Word } from './types';

export const LANES: Dialect[] = ['epic', 'ionic', 'aeolic', 'doric', 'attic'];

const PERIODS = [
  { label: 'Geometric', start: -900, end: -750 },
  { label: 'Archaic', start: -750, end: -480 },
  { label: 'Classical', start: -480, end: -323 },
  { label: 'Hellenistic', start: -323, end: -31 },
];

export interface TimelineHandle {
  element: HTMLElement;
  /** Highlight the point containing ``eventId``; returns that point's events. */
  select(eventId: string | null): TimelineEvent[];
}

const CLUSTER_YEARS = 15;

export function renderTimeline(word: Word, manifest: Manifest, onSelect: (events: TimelineEvent[]) => void): TimelineHandle {
  const { start, end } = word.window;
  const span = end - start;
  const x = (year: number) => `${(((year - start) / span) * 100).toFixed(3)}%`;
  const label = (d: Dialect) => manifest.dialects[d]?.label ?? d;
  const sensesById = new Map(word.senses.map((s) => [s.id, s]));

  const canvas = h('div', { class: 'tl-canvas' });

  // Period bands and century ticks.
  const axis = h('div', { class: 'tl-axis', 'aria-hidden': 'true' });
  for (const p of PERIODS) {
    const a = Math.max(p.start, start), b = Math.min(p.end, end);
    if ((b - a) / span < 0.06) continue; // too narrow to label
    axis.append(h('span', { class: 'tl-period', style: `left:${x(a)};width:${(((b - a) / span) * 100).toFixed(3)}%` }, p.label));
  }
  const firstCentury = Math.ceil(start / 100) * 100;
  for (let y = firstCentury; y <= end; y += 100) {
    axis.append(h('span', { class: 'tl-tick', style: `left:${x(y)}` }, `${-y}`));
  }
  if (end % 100 !== 0) axis.append(h('span', { class: 'tl-tick tl-tick-end', style: `left:${x(end)}` }, `${-end} BC`));
  canvas.append(axis);

  // Lanes: one per dialect, with faint ticks for every dated attestation.
  const lanes = new Map<Dialect, HTMLElement>();
  for (const d of LANES) {
    const count = word.dialectCounts[d] ?? 0;
    const lane = h('div', { class: `tl-lane d-${d}${count ? '' : ' is-empty'}`, 'data-dialect': d },
      h('span', { class: 'tl-lane-label' }, label(d)),
    );
    lanes.set(d, lane);
    canvas.append(lane);
  }

  const ticks = new Map<string, { el: HTMLElement; senses: Set<string>; n: number }>();
  for (const s of word.senses) {
    for (const a of s.attestations) {
      const lane = lanes.get(a.dialect);
      if (!lane) continue;
      const k = `${a.dialect}|${a.year}`;
      let t = ticks.get(k);
      if (!t) {
        const el = h('span', { class: 'tl-attest', style: `left:${x(a.year)}`, 'aria-hidden': 'true' });
        t = { el, senses: new Set(), n: 0 };
        ticks.set(k, t);
        lane.append(el);
      }
      t.senses.add(s.id);
      t.n += 1;
    }
  }
  for (const t of ticks.values()) t.el.style.setProperty('--weight', String(Math.min(1, 0.25 + t.n / 12)));

  // Event nodes: where senses are first attested. Events in the same lane within
  // CLUSTER_YEARS of each other share one point (e.g. Plato, Isocrates, Xenophon).
  const clusters: { dialect: Dialect; events: TimelineEvent[] }[] = [];
  for (const d of LANES) {
    let current: TimelineEvent[] = [];
    for (const ev of word.timeline.filter((e) => e.dialect === d)) {
      if (current.length && ev.year - current[0].year > CLUSTER_YEARS) {
        clusters.push({ dialect: d, events: current });
        current = [];
      }
      current.push(ev);
    }
    if (current.length) clusters.push({ dialect: d, events: current });
  }
  clusters.sort((a, b) => a.events[0].year - b.events[0].year);

  const buttons: HTMLButtonElement[] = [];
  const clusterOf = new Map<string, TimelineEvent[]>();
  const lastByLane = new Map<Dialect, { year: number; flip: boolean }>();
  for (const { dialect, events } of [...clusters].sort((a, b) => a.events[0].year - b.events[0].year)) {
    const lane = lanes.get(dialect)!;
    const first = events[0];
    const senses = events.flatMap((e) => e.senseIds).map((id) => sensesById.get(id)!).filter(Boolean);
    const gloss = senses[0]?.glosses[0] ?? senses[0]?.definition ?? '';
    const year = Math.round(events.reduce((n, e) => n + e.year, 0) / events.length);
    const prev = lastByLane.get(dialect);
    const flip = prev && ((year - prev.year) / span) * 100 < 11 ? !prev.flip : false;
    lastByLane.set(dialect, { year, flip });
    const names = events.map((e) => shortName(e.author.name));
    const title = names.length > 1 ? `${names[0]} +${names.length - 1}` : names[0];
    for (const e of events) clusterOf.set(e.id, events);

    const btn = h('button', {
      type: 'button',
      class: `tl-event d-${dialect}${flip ? ' is-flipped' : ''}`,
      style: `left:${x(year)}`,
      'data-event': first.id,
      'aria-pressed': 'false',
      'aria-label': `${events.map((e) => `${e.author.name}, ${circa(e.year)}`).join('; ')}. ${label(dialect)}. ${senses.length} sense${senses.length === 1 ? '' : 's'} first attested: ${senses.map((s) => s.glosses[0] ?? s.definition).join('; ')}`,
      onclick: () => onSelect(events),
    },
      h('span', { class: 'tl-dot', 'aria-hidden': 'true' }, senses.length > 1 ? String(senses.length) : ''),
      h('span', { class: 'tl-label', 'aria-hidden': 'true' },
        h('span', { class: 'tl-author' }, title),
        h('span', { class: 'tl-gloss' }, truncate(gloss, 22)),
      ),
    );
    buttons.push(btn);
    lane.append(btn);
  }

  // Arrow keys move through events in time order.
  canvas.addEventListener('keydown', (e) => {
    const i = buttons.indexOf(document.activeElement as HTMLButtonElement);
    if (i < 0) return;
    let j = -1;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') j = Math.min(buttons.length - 1, i + 1);
    if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') j = Math.max(0, i - 1);
    if (e.key === 'Home') j = 0;
    if (e.key === 'End') j = buttons.length - 1;
    if (j >= 0) {
      e.preventDefault();
      buttons[j].focus();
      buttons[j].scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  });

  const scroller = h('div', { class: 'tl-scroll', tabindex: '-1' }, canvas);
  const element = h('figure', { class: 'timeline' },
    h('figcaption', { class: 'tl-caption' },
      word.timeline.length
        ? `Each point marks an author in whom a sense of ${word.lemma} first appears, placed by date and literary dialect. Faint marks show later uses. Select a point to read the evidence.`
        : `No sense of ${word.lemma} is attested in a dated author between ${-start} and ${-end} BC.`,
    ),
    scroller,
  );

  return {
    element,
    select(eventId) {
      const events = (eventId && clusterOf.get(eventId)) || [];
      const active = new Set(events.flatMap((e) => e.senseIds));
      for (const b of buttons) b.setAttribute('aria-pressed', String(!!events.length && b.dataset.event === events[0].id));
      for (const t of ticks.values()) t.el.classList.toggle('is-related', [...t.senses].some((s) => active.has(s)));
      canvas.classList.toggle('has-selection', events.length > 0);
      return events;
    },
  };
}

function shortName(name: string): string {
  return name.replace(/^Homeric Hymns$/, 'Hymns').replace(/^Hippocratic Corpus$/, 'Hippocratics').replace(/ the Sophist$/, ' (soph.)');
}

function truncate(s: string, n: number): string {
  return s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s;
}
