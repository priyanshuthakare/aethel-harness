# Patch note: `aethelHarness.enabled`

**Logical key:** `aethelHarness.enabled`  
**Package:** `packages/aethel-harness/src/aethelHarnessSettings.ts`  
**T3 adapter:** [t3-apps-server-aethel/AethelHarnessSettings.ts](./t3-apps-server-aethel/AethelHarnessSettings.ts)

## Intent

Feature-flag all T3 harness I/O. Resolution order:

1. `AETHEL_HARNESS=1|true|yes` → **on** (local force)
2. Aethel overlay `{ "enabled": true }` → **on**
3. Else → **off** (default)

v1 stores the overlay at `.aethel/t3-harness-settings.json` (or `AETHEL_HARNESS_SETTINGS_PATH`) so we do **not** fork T3 `@t3tools/contracts` `ServerSettings` yet. A future contracts field can replace the overlay without changing the logical key.

## Usage from EffectWorker / ProviderSessionManager

```ts
import * as AethelHarnessSettings from "../aethel/AethelHarnessSettings.ts";

const on = AethelHarnessSettings.isEnabled();
```

## Apply status

- [x] Setting key constant + `resolveAethelHarnessEnabled` + tests
- [x] T3 adapter with overlay read/write (aspects: protect / remember / check)
- [x] Desktop UI: Settings → **Tools** → Harness (Tools nav is always shown on the desktop app); composer shield + hover; review banner
- [x] HTTP: `/api/aethel/harness/*` (`AETHEL_APPLY_HARNESS_HTTP_PATCH=1` + web modules via `setup_t3_harness.sh`)
- [ ] Optional: add `aethelHarness` to T3 contracts `ServerSettings` (Node 26 / `vp`)
- [ ] Wire ChatView / ComposerControlsBar in T3 upstream via merge (see `t3-harness-desktop-ui.md`)
