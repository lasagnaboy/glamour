// Tiny DOM helpers. All data goes in through textContent or attributes, never innerHTML.

type Child = Node | string | null | undefined | false;
type Attrs = Record<string, string | number | boolean | EventListener | null | undefined>;

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Attrs = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    if (name.startsWith('on') && typeof value === 'function') {
      el.addEventListener(name.slice(2).toLowerCase(), value as EventListener);
    } else if (name === 'class') {
      el.className = String(value);
    } else if (value === true) {
      el.setAttribute(name, '');
    } else {
      el.setAttribute(name, String(value));
    }
  }
  append(el, children);
  return el;
}

export function append(el: Element, children: Child[]): void {
  for (const c of children) {
    if (c == null || c === false) continue;
    el.append(typeof c === 'string' ? document.createTextNode(c) : c);
  }
}

export function clear(el: Element): void {
  while (el.firstChild) el.removeChild(el.firstChild);
}

/** Text with highlighted [start, end) spans rendered as <mark>. */
export function highlighted(text: string, spans: [number, number][]): DocumentFragment {
  const frag = document.createDocumentFragment();
  let pos = 0;
  for (const [a, b] of [...spans].sort((x, y) => x[0] - y[0])) {
    if (a < pos) continue;
    frag.append(text.slice(pos, a));
    frag.append(h('mark', {}, text.slice(a, b)));
    pos = b;
  }
  frag.append(text.slice(pos));
  return frag;
}

export function formatYear(year: number | null): string {
  if (year == null) return 'undated';
  return year < 0 ? `${-year} BC` : `AD ${year}`;
}

export function circa(year: number | null): string {
  return year == null ? 'undated' : `c. ${formatYear(year)}`;
}

/** Inline "thinking" indicator: "Searching the library" with a gently animated ellipsis. */
export function throbber(message: string): HTMLElement {
  return h('p', { class: 'throbber', role: 'status', 'aria-live': 'polite' },
    message,
    h('span', { class: 'dots', 'aria-hidden': 'true' }, h('span', {}, '.'), h('span', {}, '.'), h('span', {}, '.')),
  );
}
