/** Hardcoded mirrors of tests/fixtures/aethel_on_t3/*.json */

export const CONTEXT_BUDGET = {
  OUTPUT_CAP: 16384,
  REPLACE_TRIGGER_BYTES: 4096,
  REPLACE_RETURN_BYTES: 512,
  REPLACE_CHUNK_BYTES: 48,
  STATE_BUDGET: 2048,
  RRF_K: 60,
  SEARCH_REPLY_HITS: 5,
  EXEC_TIMEOUT_MS: 600000,
} as const

export const ADMISSION_LIMITS = {
  acting: 4,
  editor: 4,
  daily_turn: {
    acting: 1,
    editor: 0,
  },
} as const

export type Role = "acting" | "editor"
