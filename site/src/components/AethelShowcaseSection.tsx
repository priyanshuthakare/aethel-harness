import { useEffect } from "react";
import { registerAethelShowcase } from "./aethelShowcaseElement";

declare global {
  namespace JSX {
    interface IntrinsicElements {
      "aethel-showcase": React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement> & {
          embedded?: boolean;
          "cta-href"?: string;
        },
        HTMLElement
      >;
    }
  }
}

/** Interactive harness walkthrough (shadow-DOM custom element). */
export function AethelShowcaseSection() {
  useEffect(() => {
    registerAethelShowcase();
  }, []);

  return <aethel-showcase embedded cta-href="/docs/INSTALL" />;
}