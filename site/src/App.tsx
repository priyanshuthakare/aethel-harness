import { Backdrop } from "./components/Backdrop";
import { Band } from "./components/Band";
import { InstallRow } from "./components/CopyCommand";
import { Nav } from "./components/Nav";
import { AethelShowcaseSection } from "./components/AethelShowcaseSection";
import { Scene } from "./components/Scene";

const VERSION = "0.1.0";
const REPO = "/docs";

export function App() {
  return (
    <div className="shell">
      <div className="frame">
        <Nav repo={REPO} />

        <main className="page">
          {/* One field across the whole panel, ramping from a whisper on the
              left to full strength under the artwork on the right. */}
          {/* The left stays well below the right because the pitch and the
              install field are read on top of it. The glyphs themselves carry
              far more colour now, so a low multiplier here still lands well
              clear of the old near-invisible field. */}
          <Backdrop strengthLeft={0.34} strengthRight={1} focusX={0.74} />

          <section className="pane">
            <div className="lede">
              <h2 data-reveal>One harness for your AI agents.</h2>

              <p
                className="lede__sub"
                data-reveal
                style={{ "--reveal-delay": "70ms" } as React.CSSProperties}
              >
                Use the Windows desktop app, or the terminal, for provider work with project memory and a bounded, inspectable foundation.
              </p>

              <InstallRow />

              <p
                className="lede__note"
                data-reveal
                style={{ "--reveal-delay": "180ms" } as React.CSSProperties}
              >
                Windows desktop installer &middot; Terminal from a checkout &middot; Provider availability varies.
              </p>
            </div>
          </section>

          <Scene />
        </main>
      </div>

      <div className="home-content">
        <section className="intro-section" aria-labelledby="features-title">
          <div className="section-heading" data-reveal>
            <span className="eyebrow">THE HARNESS</span>
            <h2 id="features-title">A little more structure for work with agents.</h2>
            <p>From choosing a route to carrying context forward, Aethel keeps the pieces of a task together.</p>
          </div>
          <div className="feature-grid">
            <article className="feature" data-reveal>
              <span className="feature__number">01 / ROUTING</span>
              <h3>Choose your path</h3>
              <p>Pick a provider and model, or let Smart Mode select a qualified route and explain its decision.</p>
              <a href="/docs/OVERVIEW">Explore providers <span aria-hidden="true">&rarr;</span></a>
            </article>
            <article className="feature" data-reveal>
              <span className="feature__number">02 / CONTEXT</span>
              <h3>Keep the thread</h3>
              <p>Bring project-scoped memory, skills, and portable session handoffs into your workflow.</p>
              <a href="/docs/DAILY_USE">See daily use <span aria-hidden="true">&rarr;</span></a>
            </article>
            <article className="feature" data-reveal>
              <span className="feature__number">03 / CONTROL</span>
              <h3>Work within bounds</h3>
              <p>Isolation checks, execution limits, and reviewable results give each task a clear boundary.</p>
              <a href="/docs/SECURITY">Read about security <span aria-hidden="true">&rarr;</span></a>
            </article>
          </div>
        </section>

        <section
          id="showcase"
          className="showcase-section"
          aria-labelledby="showcase-title"
          data-reveal
        >
          <div className="section-heading">
            <span className="eyebrow">INTERACTIVE</span>
            <h2 id="showcase-title">What happens around a turn.</h2>
            <p>
              Step through context folding, verified memory and lessons, and harness guardrails—the same lifecycle on the desktop app and the terminal, shown here with sample data.
            </p>
          </div>
          <AethelShowcaseSection />
        </section>

        <section className="workflow" aria-labelledby="workflow-title" data-reveal>
          <div className="workflow__intro">
            <span className="eyebrow">GET STARTED</span>
            <h2 id="workflow-title">A desktop or a terminal. A clearer way to work.</h2>
            <p>Open the Windows app or the terminal, bring the right context, and inspect the result before deciding what comes next.</p>
            <a className="workflow__link" href="/docs/INSTALL">Get started <span aria-hidden="true">&rarr;</span></a>
          </div>
          <ol className="workflow__steps">
            <li><span>01</span><div><h3>Set up your workspace</h3><p>Install the Windows desktop app, or run Aethel from your checkout, and verify your provider.</p></div></li>
            <li><span>02</span><div><h3>Choose how to route</h3><p>Select a provider manually or use Smart Mode for an eligible route.</p></div></li>
            <li><span>03</span><div><h3>Continue with context</h3><p>Review the output, keep useful project memory, and pick up the next task.</p></div></li>
          </ol>
        </section>

        <section className="foundation" data-reveal>
          <div><span className="eyebrow">BUILT ON RESEARCH</span><h2>Grounded in the harness ecosystem.</h2></div>
          <div><p>Aethel integrates Hermit and Google's Harness&sup2; in its bounded evaluation work. DeepSeek Harness is being studied for a future integration.</p><a href="/docs/OVERVIEW">Read the project overview <span aria-hidden="true">&rarr;</span></a></div>
        </section>
      </div>

      <Band repo={REPO} version={VERSION} />
    </div>
  );
}
