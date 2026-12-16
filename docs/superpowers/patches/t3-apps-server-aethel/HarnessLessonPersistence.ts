// oxlint-disable effecttsgo/node-builtin-import -- JSON lesson store under .aethel.
import * as NodeFS from "node:fs";
import * as NodePath from "node:path";

import {
  buildLessonDraft,
  createEvidenceRecord,
  shouldStoreLesson,
  type HarnessLesson,
  type LessonEvidence,
  type OwnerMark,
  type ValidatorRecord,
} from "@aethel/harness";
import { randomUUID } from "node:crypto";

type StoreFile = {
  lessons: HarnessLesson[];
  evidence: Record<string, LessonEvidence>;
};

function storePath(projectRoot: string): string {
  return NodePath.join(projectRoot, ".aethel", "harness-lessons.json");
}

function readStore(projectRoot: string): StoreFile {
  const path = storePath(projectRoot);
  try {
    if (!NodeFS.existsSync(path)) {
      return { lessons: [], evidence: {} };
    }
    const raw = JSON.parse(NodeFS.readFileSync(path, "utf8")) as StoreFile;
    return {
      lessons: Array.isArray(raw.lessons) ? raw.lessons : [],
      evidence: raw.evidence && typeof raw.evidence === "object" ? raw.evidence : {},
    };
  } catch {
    return { lessons: [], evidence: {} };
  }
}

function writeStore(projectRoot: string, store: StoreFile): void {
  const path = storePath(projectRoot);
  NodeFS.mkdirSync(NodePath.dirname(path), { recursive: true });
  NodeFS.writeFileSync(path, `${JSON.stringify(store, null, 2)}\n`, "utf8");
}

/** Durable lesson store scoped per project root (desktop harness). */
export class FileLessonStore {
  list(projectKey: string): HarnessLesson[] {
    const store = readStore(projectKey);
    return store.lessons
      .filter((lesson) => lesson.projectKey === projectKey)
      .sort((a, b) => (a.updated < b.updated ? 1 : -1));
  }

  keep(args: {
    projectKey: string;
    lessonBody: string;
    validator: ValidatorRecord;
    ownerMark: OwnerMark | null;
  }): HarnessLesson | null {
    const store = readStore(args.projectKey);
    const evidence = createEvidenceRecord({
      validator: args.validator,
      ownerMark: args.ownerMark,
    });
    store.evidence[args.validator.digest] = evidence;
    if (!shouldStoreLesson(args.validator.outcome, args.ownerMark)) {
      writeStore(args.projectKey, store);
      return null;
    }
    const draft = buildLessonDraft({
      projectKey: args.projectKey,
      body: args.lessonBody,
    });
    const lesson: HarnessLesson = { ...draft, id: randomUUID().replace(/-/g, "") };
    store.lessons.push(lesson);
    writeStore(args.projectKey, store);
    return lesson;
  }

  getEvidence(digest: string, projectKey: string): LessonEvidence | undefined {
    return readStore(projectKey).evidence[digest];
  }
}