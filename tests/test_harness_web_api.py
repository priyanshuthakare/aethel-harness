"""Checks that harness web API modules use authenticated environment HTTP."""
from pathlib import Path
import unittest


WEB_AETHEL = (
    Path(__file__).resolve().parents[1] / "docs/superpowers/patches/t3-apps-web-aethel"
)


class TestHarnessWebApi(unittest.TestCase):
    def test_api_uses_authenticated_environment_http(self) -> None:
        api = (WEB_AETHEL / "aethelHarnessApi.ts").read_text(encoding="utf-8")
        self.assertIn("executeAuthenticatedEnvironmentHttpRequest", api)
        self.assertNotIn("credentials: \"include\"", api)
        self.assertNotIn("@t3tools/client-runtime/rpc/http", api)
        self.assertIn("authorization/service", api)
        self.assertIn("Cause.findErrorOption", api)
        self.assertNotIn(
            'import * as RemoteEnvironmentAuthorization from "@t3tools/client-runtime/authorization"',
            api,
        )

    def test_save_feedback_helper_exists(self) -> None:
        feedback = (WEB_AETHEL / "aethelHarnessSaveFeedback.ts").read_text(
            encoding="utf-8"
        )
        self.assertIn("saveHarnessSettingsWithFeedback", feedback)
        self.assertIn("toastManager", feedback)

    def test_hook_uses_prepared_connection(self) -> None:
        hook = (WEB_AETHEL / "useAethelHarnessDesktop.ts").read_text(encoding="utf-8")
        self.assertIn("usePreparedConnection", hook)
        self.assertIn("useEnvironmentSessionState", hook)
        self.assertIn("SETTINGS_LOAD_RETRY_MS", hook)
        self.assertIn("runEnvironmentHarness", hook)
        self.assertNotIn("useEnvironmentHttpBaseUrl", hook)
        self.assertIn("Could not load harness settings", hook)

    def test_overlay_project_root_prefers_worktree(self) -> None:
        root = (WEB_AETHEL / "harnessProjectRoot.ts").read_text(encoding="utf-8")
        self.assertIn("resolveHarnessOverlayProjectRoot", root)
        self.assertIn("threadWorktreePath", root)

    def test_runner_mirrors_speech_pattern(self) -> None:
        runner = (WEB_AETHEL / "runEnvironmentHarness.ts").read_text(encoding="utf-8")
        self.assertIn("connectionAtomRuntime", runner)
        self.assertIn("runEnvironmentHarness", runner)


if __name__ == "__main__":
    unittest.main()