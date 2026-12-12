/**
 * The strip under the panel: two rules running the full width of the page, and
 * a plus at each of the four points where they cross the rails. Cal.com puts
 * customer logos in here; we have a licence line and a few repository links.
 */
export function Band({ repo, version }: { repo: string; version: string }) {
  return (
    <footer className="band">
      <span className="cross cross--tl" aria-hidden="true" />
      <span className="cross cross--tr" aria-hidden="true" />
      <span className="cross cross--bl" aria-hidden="true" />
      <span className="cross cross--br" aria-hidden="true" />

      <div className="band__inner">
        <p className="band__legal">Aethel Harness &middot; v{version}</p>
        <nav className="band__links" aria-label="Documentation">
          <a className="band__link" href="/docs/DAILY_USE">Daily use</a>
          <a className="band__link" href="/docs/SECURITY">Security</a>
          <a className="band__link" href="/docs/PROJECT_STATE">Project state</a>
        </nav>
      </div>
    </footer>
  );
}
