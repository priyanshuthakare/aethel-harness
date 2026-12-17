/**
 * Harness-owned tool-output index (context-mode algorithms, not the npm plugin).
 * Uses Node's experimental node:sqlite with FTS5 when available.
 */
import { mkdirSync } from "node:fs"
import { dirname } from "node:path"
import { DatabaseSync } from "node:sqlite"
import { CONTEXT_BUDGET } from "./constants.ts"
import { decidePreTool, presentToolResult, type PreToolDecision } from "./contextBudget.ts"

export type SearchHit = {
  callId: string
  snippet: string
}

export class ContextBudgetStore {
  readonly dbPath: string
  private readonly db: DatabaseSync
  private readonly fts: boolean

  constructor(dbPath: string) {
    this.dbPath = dbPath
    if (dbPath !== ":memory:") {
      mkdirSync(dirname(dbPath), { recursive: true })
    }
    this.db = new DatabaseSync(dbPath)
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS tool_results (
        call_id TEXT PRIMARY KEY,
        body TEXT NOT NULL,
        nbytes INTEGER NOT NULL
      )
    `)
    let fts = false
    try {
      this.db.exec(
        `CREATE VIRTUAL TABLE IF NOT EXISTS tool_results_fts USING fts5(call_id, body)`,
      )
      fts = true
    } catch {
      fts = false
    }
    this.fts = fts
  }

  close(): void {
    this.db.close()
  }

  decidePreTool(
    name: string,
    inputBytes: number,
    ranged: boolean,
  ): PreToolDecision {
    return decidePreTool(name, inputBytes, ranged)
  }

  /**
   * Index large bodies and return a stub; small bodies pass through unchanged.
   */
  presentToolResult(callId: string, text: string): string {
    const raw = typeof text === "string" ? text : String(text)
    const encoded = Buffer.from(raw, "utf8")
    if (encoded.length <= CONTEXT_BUDGET.REPLACE_TRIGGER_BYTES) {
      return raw
    }
    this.db
      .prepare(
        `INSERT INTO tool_results(call_id, body, nbytes) VALUES(?, ?, ?)
         ON CONFLICT(call_id) DO UPDATE SET body=excluded.body, nbytes=excluded.nbytes`,
      )
      .run(callId, raw, encoded.length)
    if (this.fts) {
      this.db
        .prepare(`DELETE FROM tool_results_fts WHERE call_id = ?`)
        .run(callId)
      this.db
        .prepare(`INSERT INTO tool_results_fts(call_id, body) VALUES(?, ?)`)
        .run(callId, raw)
    }
    return presentToolResult(callId, raw, true)
  }

  search(query: string, limit = CONTEXT_BUDGET.SEARCH_REPLY_HITS): SearchHit[] {
    const q = (query ?? "").trim()
    if (!q) {
      return []
    }
    if (this.fts) {
      try {
        const rows = this.db
          .prepare(
            `SELECT call_id AS callId,
                    snippet(tool_results_fts, 1, '', '', '…', 24) AS snippet
             FROM tool_results_fts
             WHERE tool_results_fts MATCH ?
             LIMIT ?`,
          )
          .all(q, limit) as Array<{ callId: string; snippet: string }>
        return rows.map((r) => ({ callId: r.callId, snippet: r.snippet }))
      } catch {
        // FTS5 rejects some punctuation (e.g. hyphens); fall through to LIKE.
      }
    }
    const rows = this.db
      .prepare(
        `SELECT call_id AS callId, body FROM tool_results WHERE body LIKE ? LIMIT ?`,
      )
      .all(`%${q}%`, limit) as Array<{ callId: string; body: string }>
    return rows.map((row) => {
      const idx = row.body.toLowerCase().indexOf(q.toLowerCase())
      const start = Math.max(0, (idx < 0 ? 0 : idx) - 40)
      return {
        callId: row.callId,
        snippet: row.body.slice(start, start + 120),
      }
    })
  }
}
