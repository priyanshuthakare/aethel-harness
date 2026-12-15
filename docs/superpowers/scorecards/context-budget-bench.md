# Context budget microbench (model-free)

**Target:** p95 ≤ 40ms to present a 256 KiB tool body via `presentToolResult`.  
**Date:** 2026-12-15  
**Machine:** cloud agent VM (Node ≥ 22)

## Method

```bash
cd packages/aethel-harness
node --experimental-strip-types -e '
import { presentToolResult } from "./src/contextBudget.ts"
const text = "x".repeat(256 * 1024)
const times = []
for (let i = 0; i < 50; i++) {
  const t0 = performance.now()
  presentToolResult("bench", text)
  times.push(performance.now() - t0)
}
times.sort((a,b)=>a-b)
const p95 = times[Math.floor(times.length * 0.95)]
console.log(JSON.stringify({ n: times.length, p50: times[25], p95, max: times[times.length-1] }))
'
```

## Result

Recorded on this overnight pass (`n=50`, 256 KiB body):

| Metric | ms |
|---|---|
| p50 | 0.187 |
| p95 | 0.334 |
| max | 0.358 |

**Pass** against ≤40ms p95 target (in-process stub only — not FTS index write path).

Honesty rule: if p95 > 40ms, document the actual and do not claim a pass.
