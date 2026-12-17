import { useEffect, useRef, useState } from "react";
import { Check, Copy } from "./Icons";
import { ScrambleText } from "./ScrambleText";

/** Bun first: it is what the CLI is built on and what the note below asks for. */
const MANAGERS = [
  { id: "windows", label: "Windows", command: ".\\aethel.cmd" },
  { id: "wsl", label: "WSL", command: "sh bin/aethel" },
] as const;

async function writeClipboard(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Clipboard API needs a secure context; fall back to a throwaway textarea.
    const field = document.createElement("textarea");
    field.value = text;
    field.setAttribute("readonly", "");
    field.style.position = "fixed";
    field.style.opacity = "0";
    document.body.appendChild(field);
    field.select();
    const ok = document.execCommand("copy");
    field.remove();
    return ok;
  }
}

/**
 * The install command sitting in a field, with the copy action as the primary
 * button beside it, and a pill above that switches which package runner the
 * command is written for. Clicking either half of the field copies.
 */
export function InstallRow() {
  const [managerIndex, setManagerIndex] = useState(0);
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [enrolled, setEnrolled] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const command = MANAGERS[managerIndex]!.command;

  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async () => {
    if (!(await writeClipboard(command))) return;
    setCopied(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setCopied(false), 1800);
  };

  const select = (index: number) => {
    setManagerIndex(index);
    // The old command is no longer what is on the clipboard's label, so drop
    // the confirmation rather than let it describe the wrong thing.
    setCopied(false);
    clearTimeout(timer.current);
  };

  const installer = "https://github.com/priyanshuthakare/aethel-harness/releases/download/fenix-test-b5cc4f1/Aethel-0.1.0-x64.exe";

  const enroll = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError("");
    try {
      const response = await fetch("https://formspree.io/f/xzegaznd", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email: email.trim() }),
      });
      if (!response.ok) throw new Error("Enrollment failed");
      setEnrolled(true);
      window.location.assign(installer);
    } catch {
      setError("We couldn’t save your enrollment. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="install"
      data-reveal
      style={{ "--reveal-delay": "130ms" } as React.CSSProperties}
    >
      <div
        className="switch"
        role="tablist"
        aria-label="Operating system"
        style={{ "--count": MANAGERS.length } as React.CSSProperties}
      >
        <span
          className="switch__thumb"
          aria-hidden="true"
          style={{ "--index": managerIndex } as React.CSSProperties}
        />

        {MANAGERS.map((manager, index) => (
          <button
            key={manager.id}
            type="button"
            role="tab"
            className="switch__option"
            aria-selected={index === managerIndex}
            onClick={() => select(index)}
          >
            {manager.label}
          </button>
        ))}
      </div>

      {managerIndex === 0 ? (
        <form className="enroll" onSubmit={enroll}>
          <label htmlFor="tester-email">Join the Windows test</label>
          <div className="install__row">
            <input id="tester-email" className="install__field enroll__email" type="email" name="email" autoComplete="email" placeholder="Your email address" value={email} onChange={(event) => setEmail(event.target.value)} required />
            <button className="install__go" type="submit" disabled={submitting}>{submitting ? "Enrolling…" : "Enrol and download"}</button>
          </div>
          <p className="enroll__note">We’ll use your email to contact you about testing Aethel.</p>
          {error && <p className="enroll__error" role="alert">{error}</p>}
          {enrolled && <p className="enroll__note" role="status">Thanks for enrolling. <a href={installer}>Download again</a></p>}
        </form>
      ) : <div className="install__row">
        <button
          type="button"
          className="install__field"
          onClick={copy}
          aria-label={`Copy ${command} to clipboard`}
        >
          <span className="install__prompt">$</span>
          {/* Hidden from assistive tech: mid-morph this is deliberate noise,
              and the button's aria-label already carries the real command. */}
          <span className="install__command" aria-hidden="true">
            <ScrambleText value={command} />
          </span>
          <span className="install__hint" data-copied={copied}>
            {copied ? <Check size={14} /> : <Copy size={14} />}
          </span>
        </button>

        <button type="button" className="install__go" onClick={copy}>
          {copied ? "Copied !" : "Copy"}
        </button>
      </div>}
    </div>
  );
}
