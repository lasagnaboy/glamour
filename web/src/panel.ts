import { append, circa, clear, h, highlighted, throbber } from './dom';
import type { Citation } from './types';

/** Side panel that shows a citation in context, with the Scaife Viewer embedded. */
export function createPanel(): { open(c: Citation): void } {
  const body = h('div', { class: 'panel-body' });
  const title = h('h2', { id: 'panel-title' });
  const dialog = h('dialog', { class: 'panel', 'aria-labelledby': 'panel-title' },
    h('header', { class: 'panel-head' },
      title,
      h('button', { type: 'button', class: 'panel-close', 'aria-label': 'Close', onclick: () => dialog.close() }, '×'),
    ),
    body,
  );
  // Click on the backdrop closes the panel.
  dialog.addEventListener('click', (e) => {
    if (e.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', () => clear(body));
  document.body.append(dialog);

  return {
    open(c: Citation) {
      clear(body);
      title.textContent = c.label;
      const scaife = c.links.find((l) => l.kind === 'scaife');
      append(body, [
        h('p', { class: 'panel-meta' }, `${c.inscription?.dateLabel ?? circa(c.year)}. LSJ cites this as ${c.lsjRef}.`),
        c.passage ? h('p', { class: 'cit-passage', lang: 'grc' }, highlighted(c.passage.text, c.passage.highlights)) : null,
        h('p', { class: 'panel-links' },
          ...c.links.map((l) => h('a', { href: l.url, target: '_blank', rel: 'noopener' }, `Open in ${l.label}`))),
      ]);
      if (scaife) {
        const loading = throbber('Opening the scroll');
        const frame = h('iframe', {
          src: scaife.url, title: `Scaife Viewer: ${c.label}`, loading: 'lazy',
          referrerpolicy: 'no-referrer', sandbox: 'allow-scripts allow-same-origin allow-popups',
        });
        frame.addEventListener('load', () => loading.remove());
        body.append(
          h('div', { class: 'panel-frame' }, loading, frame),
          h('p', { class: 'panel-note' }, 'If the viewer stays blank, it does not allow embedding here. Use the links above to open it in a new tab.'),
        );
      }
      dialog.showModal();
    },
  };
}
