# Harness desktop UI (composer chip, banners, settings)

After `scripts/setup_t3_harness.sh` installs server adapters:

1. Copy web modules into T3:
   ```bash
   AETHEL_WEB_SRC=docs/superpowers/patches/t3-apps-web-aethel
   mkdir -p vendor/t3code/apps/web/src/components/aethel
   cp -a $AETHEL_WEB_SRC/*.ts* vendor/t3code/apps/web/src/components/aethel/
   ```

2. Apply `server-aethel-harness-http.diff` and extended `effectworker-provider-turn-start.diff`.

3. Wire `ChatView`, `ComposerControlsBar`, and settings (see `t3-apps-web-harness-integration.patch`).

4. Ensure `apps/web` depends on `@aethel/harness` workspace package (same as server).