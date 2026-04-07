"""
Configuration loaded from environment / .env file.
Kept separate so every module can import settings without circular deps.

Note: governance defaults (model, temperatures, permissions) live in policy.json.
This file only holds environment-specific secrets and overrides.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load secrets from backend/.env even when uvicorn's cwd is the repo root.
_BACKEND_DIR = Path(__file__).resolve().parent
_ENV_BACKEND = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    openai_api_key: str = ""
    dashscope_api_key: str = ""
    log_level: str = "INFO"

    # API authentication (optional — leave empty to disable)
    ap_api_key: str = ""

    # MCP — Exa web search
    exa_api_key: str = ""
    exa_mcp_command: str = "npx"
    exa_mcp_args: str = "-y,exa-mcp-server"

    # MCP — Filesystem
    filesystem_mcp_command: str = "npx"
    filesystem_mcp_args: str = "-y,@modelcontextprotocol/server-filesystem"
    filesystem_mcp_allowed_dirs: str = ""

    # MCP — Tree-sitter code analysis
    treesitter_mcp_command: str = "mcp-server-tree-sitter"
    treesitter_mcp_args: str = ""
    treesitter_mcp_project_dir: str = ""

    # Absolute path to AP repo root (folder that contains backend/). Optional; defaults from mem_config.
    ap_code_root: str = ""

    # MCP — Git
    git_mcp_command: str = "uvx"
    git_mcp_args: str = "mcp-server-git"
    git_mcp_repo_dir: str = ""

    # MCP — Google Workspace (PyPI: workspace-mcp, CLI: workspace-mcp)
    google_workspace_mcp_enabled: bool = False
    google_workspace_mcp_command: str = "uvx"
    google_workspace_mcp_args: str = "workspace-mcp,--tool-tier,core"
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_uri: str = ""
    google_mcp_credentials_dir: str = ""
    oauthlib_insecure_transport: bool = False
    # Optional default for google.gmail.search when the model omits user_google_email
    google_workspace_default_email: str = ""

    # MCP — Runway API (npm: runway-api-mcp-server, dev.runwayml.com)
    runway_mcp_enabled: bool = False
    runway_mcp_command: str = "npx"
    runway_mcp_args: str = "-y,runway-api-mcp-server"
    # Child process expects RUNWAYML_API_SECRET; RUNWAY_API_KEY accepted as alias in .env
    runwayml_api_secret: str = Field(
        default="",
        validation_alias=AliasChoices("RUNWAYML_API_SECRET", "RUNWAY_API_KEY"),
    )
    # Passed to MCP server as MCP_TOOL_TIMEOUT (ms); long video jobs need a high value
    runway_mcp_tool_timeout: str = "1000000"

    # browser-use — web automation
    browser_use_headless: bool = False
    browser_use_model: str = "gpt-5.4-mini"
    browser_use_cdp_url: str = ""
    # CDP Page.bringToFront on first agent step so the tab/browser is focused (headed / CDP).
    browser_use_bring_to_front: bool = True

    # GPT-5.4 Computer Use — real desktop control via scrot + xdotool
    computer_use_enabled: bool = True
    computer_use_display_width: int = 1920
    computer_use_display_height: int = 1080
    computer_use_max_steps: int = 50

    # Ignore keys meant for discord-bridge/.env when users keep one shared .env in backend/
    model_config = SettingsConfigDict(
        env_file=str(_ENV_BACKEND) if _ENV_BACKEND.is_file() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
