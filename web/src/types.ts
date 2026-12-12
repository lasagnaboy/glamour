// Shapes of the static JSON produced by the pipeline (schema 1).

export type Dialect = 'epic' | 'ionic' | 'aeolic' | 'doric' | 'attic' | 'koine';

export interface Link {
  kind: 'scaife' | 'perseus' | 'lsj' | 'logeion' | 'wiktionary' | string;
  label: string;
  url: string;
  embeddable?: boolean;
}

export interface Passage {
  ref: string;
  urn: string;
  text: string;
  highlights: [number, number][];
  edition: string;
}

export interface Citation {
  label: string;
  lsjRef: string;
  author: { id: string; name: string; abbr: string; genre: string } | null;
  work: { urn: string | null; title: string | null } | null;
  inscription: {
    corpus: string;
    ref: string;
    label: string;
    region: string | null;
    place: string | null;
    dateLabel: string | null;
    aioTitle: string | null;
  } | null;
  year: number | null;
  dialect: Dialect | null;
  inWindow: boolean;
  plotted: boolean;
  quote: string | null;
  quoteGloss: string | null;
  passage: Passage | null;
  links: Link[];
}

export interface Attestation {
  year: number;
  dialect: Dialect;
  authorId: string;
}

export interface Sense {
  id: string;
  n: string;
  level: number;
  definition: string;
  glosses: string[];
  lsjText: string;
  firstAttested: { year: number; authorId: string; dialect: Dialect } | null;
  attestations: Attestation[];
  citationCount: number;
  citations: Citation[];
}

export interface TimelineEvent {
  id: string;
  year: number;
  dialect: Dialect;
  author: { id: string; name: string; genre: string };
  senseIds: string[];
}

export interface Word {
  schema: number;
  id: string;
  lemma: string;
  homograph: number | null;
  lsjKey: string;
  translit: string;
  searchKey: string;
  aliases: { form: string; key: string }[];
  summary: string;
  head: string;
  links: Link[];
  window: { start: number; end: number };
  dialectCounts: Partial<Record<Dialect, number>>;
  timeline: TimelineEvent[];
  senses: Sense[];
}

export interface IndexEntry {
  id: string;
  lemma: string;
  homograph: number | null;
  translit: string;
  key: string;
  /** Present when this row matches through a cross-referenced form, e.g. νοῦς → νόος. */
  via?: string;
  summary: string;
  earliest: number | null;
}

export interface Manifest {
  schema: number;
  builtAt: string;
  appVersion: string | null;
  window: { start: number; end: number };
  index: { shards: string[]; words: number };
  dialects: Record<Dialect, { label: string; note: string }>;
  authors: { id: string; name: string; year: number; dialect: Dialect; genre: string }[];
  sources: Record<string, { repo: string; commit: string | null; license: string }>;
  stats: Record<string, number>;
}
