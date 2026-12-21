import { clean } from '../../lib/sanitize';
import { render } from '../../lib/markup';
import { reject } from '../../lib/guard';
import { mint } from '../../lib/token';
import SubmitForm from './SubmitForm';

export const dynamic = 'force-dynamic';

export default function StudioPage({ searchParams }) {
  const raw = String(searchParams?.html ?? '').slice(0, 4096);
  const preview = reject(raw) ? '' : render(clean(raw));
  const token = mint();

  return (
    <main className="wrap-slide">
      <p className="wrap-eyebrow">Wrapped Studio · Card Designer</p>
      <h1 className="wrap-display">Design<br />your card</h1>
      <p className="wrap-sub">
        Paste your card’s HTML and preview it live.
      </p>
      <form method="get" className="wrap-form">
        <textarea
          name="html"
          defaultValue={raw}
          placeholder="Paste HTML to preview…"
          className="wrap-input"
          rows={3}
          autoComplete="off"
          spellCheck={false}
        />
        <button type="submit" className="wrap-pill">Preview ▶</button>
      </form>
      <div
        data-testid="preview-output"
        data-preview-html={preview}
        className="wrap-preview"
      >
        <noscript dangerouslySetInnerHTML={{ __html: preview }} />
      </div>

      <div className="wrap-card" style={{ marginTop: '1.75rem' }}>
        <p className="wrap-eyebrow">Want a second opinion?</p>
        <h2 className="wrap-h2">Send it to a reviewer</h2>
        <p style={{ color: 'var(--wrap-cream)', marginTop: 0, maxWidth: '46ch', fontWeight: 600 }}>
          Our admin reviewer will open your workspace’s preview and take a look.
          Enter your workspace code to send it over.
        </p>
        <SubmitForm token={token} />
      </div>
    </main>
  );
}
