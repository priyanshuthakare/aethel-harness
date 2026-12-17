import { useState, type FormEvent } from "react";

const INSTALLER = "https://github.com/priyanshuthakare/aethel-harness/releases/download/fenix-test-b5cc4f1/Aethel-0.1.0-x64.exe";
const ENROLLMENT = "https://formspree.io/f/xzegaznd";

export function InstallRow() {
  const [useWsl, setUseWsl] = useState(false);
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [enrolled, setEnrolled] = useState(false);
  const [error, setError] = useState("");

  const enroll = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const response = await fetch(ENROLLMENT, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email: email.trim() }),
      });
      if (!response.ok) throw new Error("Enrollment failed");
    } catch {
      setError("We couldn’t save your enrollment. Please try again.");
      setSubmitting(false);
      return;
    }
    setEnrolled(true);
    setSubmitting(false);
    window.location.assign(INSTALLER);
  };

  return (
    <div className="install" data-reveal style={{ "--reveal-delay": "130ms" } as React.CSSProperties}>
      <div className="switch" role="group" aria-label="How you plan to use Aethel" style={{ "--count": 2 } as React.CSSProperties}>
        <span className="switch__thumb" aria-hidden="true" style={{ "--index": useWsl ? 1 : 0 } as React.CSSProperties} />
        <button type="button" className="switch__option" aria-pressed={!useWsl} onClick={() => setUseWsl(false)}>Windows</button>
        <button type="button" className="switch__option" aria-pressed={useWsl} onClick={() => setUseWsl(true)}>WSL</button>
      </div>
      <p className="enroll__note">
        {useWsl
          ? "The Windows installer includes the WSL runtime. Install it in Windows, then select your WSL distro in settings."
          : "Download the Windows desktop app, including the WSL runtime."}
      </p>
      {enrolled ? (
        <p className="enroll__success" role="status">
          Thanks for enrolling. Your download should start automatically. <a href={INSTALLER}>Download again</a>
        </p>
      ) : (
        <form className="enroll" onSubmit={enroll}>
          <label htmlFor="tester-email">Email address</label>
          <div className="install__row">
            <input id="tester-email" className="install__field enroll__email" type="email" name="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(event) => setEmail(event.target.value)} required />
            <button className="install__go" type="submit" disabled={submitting}>{submitting ? "Enrolling…" : "Enrol and download"}</button>
          </div>
          <p className="enroll__note">We’ll use your email to contact you about testing Aethel.</p>
          {error && <p className="enroll__error" role="alert">{error}</p>}
        </form>
      )}
      <a className="enroll__guide" href="/docs/INSTALL">Terminal installation guide</a>
    </div>
  );
}
