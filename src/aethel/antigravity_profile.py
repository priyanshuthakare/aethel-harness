"""Model-free Antigravity context-only policy candidate and readiness evidence."""
import hashlib
import json

RULES = ("command(*)", "unsandboxed(*)", "read_file(*)", "write_file(*)",
         "read_url(*)", "execute_url(*)", "mcp(*)")
DISABLED_TOOLS = (
    "run_command", "bash", "shell", "execute_command",
    "read_file", "view_file", "write_file", "edit_file",
    "replace_file_content", "multi_replace_file_content",
    "list_dir", "find_by_name", "grep_search",
    "read_url", "read_url_content", "browser_subagent", "mcp",
)


def context_only_settings():
    """Return fresh CLI settings. No credential paths or project settings are accepted."""
    return {
        "agentMode": "plan",
        "enableTerminalSandbox": True,
        "disableBuiltInTools": True,
        "disabledTools": list(DISABLED_TOOLS),
        "browserEnabled": False,
        "useG1Credits": False,
        "allowNonWorkspaceAccess": False,
        "permissionPresetLocked": True,
        "hooks": {},
        "mcpServers": {},
        "permissions": {"allow": [], "ask": [], "deny": list(RULES)},
    }


def settings_sha256():
    return hashlib.sha256(json.dumps(context_only_settings(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def readiness(report, *, authenticated, discovered):
    checks = report.get("checks") or {}
    offline = checks.get("context_only_probe") or {}
    return {
        "discovered": bool(discovered),
        "authenticated": bool(authenticated),
        "profile": "context_only_candidate",
        "profile_sha256": settings_sha256(),
        "native_acp_discovered": bool(offline.get("acp_help")),
        "native_acp_initialize_verified_offline": offline.get("protocol_version") == 1,
        "native_tool_permission_enforcement_verified": False,
        "context_only_security_verified": False,
        "read_only_workspace_security_verified": False,
        "persistent_transport_verified": False,
        "live_execution_verified": False,
        "structured_patch_generation_verified": False,
        "credential_isolation": "blocked",
        "billing_policy": "Google subscription only; candidate disables AI credit fallback",
        "blocker": "No verified native boundary preventing all agent-controlled paths from reading the CLI OAuth store",
    }

