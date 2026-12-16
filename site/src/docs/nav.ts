/**
 * The information architecture, declared.
 *
 * Order matters and cannot be derived — alphabetical would put "Reference"
 * before "Getting started", and a directory listing has no opinion about
 * whether approval modes come before reviewing diffs. So the tree is written
 * out here, and the renderer checks it against what actually exists in `docs/`.
 *
 * Two rules from site/design/system.md that this file enforces:
 *
 *  - **Two levels, never three.** A section holds pages; a page may hold
 *    children only where the children are instances of one thing (the tools).
 *    Anything wanting a third level is a table on a page, not a nav entry.
 *
 *  - **Configuration appears once.** It is Reference — keys, types, defaults.
 *    Its task-shaped counterpart is the "Configuring providers" guide. Two
 *    entries with the same name is the ambiguity that makes people give up on
 *    navigation and use search instead.
 *
 * Pages listed here that have no markdown file yet render as `planned`: visible
 * in the nav, greyed, not a link. That keeps the shape of the docs honest while
 * they are being written, rather than shipping a sidebar full of 404s.
 */

import { TOOL_PAGES } from "./pages";

export interface NavEntry {
  /** Site path, without `/docs`. Matches the file path under `docs/`. */
  slug: string;
  title: string;
  children?: NavEntry[];
}

export interface NavSection {
  title: string;
  entries: NavEntry[];
}

export const NAV: NavSection[] = [
  { title: "Getting started", entries: [
    { slug: "OVERVIEW", title: "What is Aethel?" },
    { slug: "INSTALL", title: "Install and start" },
    { slug: "DESKTOP", title: "Windows desktop" },
    { slug: "DAILY_USE", title: "Daily use" },
  ] },
  { title: "Project", entries: [
    { slug: "ARCHITECTURE", title: "Architecture" },
    { slug: "SECURITY", title: "Security" },
    { slug: "PROJECT_STATE", title: "Project state" },
  ] },
];

/** Every entry, depth-first, in reading order. Prev/next walks this. */
export function flatten(sections: NavSection[] = NAV): NavEntry[] {
  const out: NavEntry[] = [];

  for (const section of sections) {
    for (const entry of section.entries) {
      out.push(entry);
      if (entry.children) out.push(...entry.children);
    }
  }

  return out;
}

/** The section an entry belongs to, for breadcrumbs. */
export function sectionOf(slug: string): NavSection | undefined {
  return NAV.find((section) =>
    section.entries.some(
      (entry) =>
        entry.slug === slug ||
        entry.children?.some((child) => child.slug === slug),
    ),
  );
}

export function titleOf(slug: string): string | undefined {
  return flatten().find((entry) => entry.slug === slug)?.title;
}
