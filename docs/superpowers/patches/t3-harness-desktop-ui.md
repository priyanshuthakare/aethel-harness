# Harness desktop UI (composer chip, banners, settings)

After `scripts/setup_t3_harness.sh` installs server adapters:

1. Copy web modules into T3:
   ```bash
   AETHEL_WEB_SRC=docs/superpowers/patches/t3-apps-web-aethel
   mkdir -p vendor/t3code/apps/web/src/components/aethel
   cp -a $AETHEL_WEB_SRC/*.ts* vendor/t3code/apps/web/src/components/aethel/
   ```

2. Apply `server-aethel-harness-http.diff` and extended `effectworker-provider-turn-start.diff`.

3. Apply web wiring:
   ```bash
   AETHEL_APPLY_WEB_HARNESS_UI=1 AETHEL_APPLY_HARNESS_TURN_HOOKS_PATCH=1 bash scripts/setup_t3_harness.sh
   ```
   (applies `t3-apps-web-chatview-harness.diff` and `effectworker-harness-turn-hooks.diff` after EffectWorker gate patch)

4. Ensure `apps/web` depends on `@aethel/harness` workspace package (same as server).