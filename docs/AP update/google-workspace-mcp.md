# Google Workspace MCP (`workspace-mcp`)

AP connects to **[workspace-mcp](https://pypi.org/project/workspace-mcp/)** (GitHub: [taylorwilsdon/google_workspace_mcp](https://github.com/taylorwilsdon/google_workspace_mcp)) over **stdio**, same pattern as Exa and the filesystem MCP.

## Install

- Declared in [backend/requirements.txt](../../backend/requirements.txt) as `workspace-mcp`, **or** run the server via **`uvx workspace-mcp`** without installing into the venv (set `GOOGLE_WORKSPACE_MCP_COMMAND=uvx` and args as below).

## Google Cloud (one-time)

1. Create a project in [Google Cloud Console](https://console.cloud.google.com/).
2. Enable the APIs you need (e.g. Gmail API, Drive API, Calendar API).
3. **Credentials** → Create **OAuth client ID** (Desktop app or Web application per upstream docs).
4. Add an authorized **redirect URI** matching what the MCP server expects (often `http://localhost:8000/oauth2callback` or a custom port — see upstream README).

## Environment variables (`backend/.env`)

| Variable | Required | Purpose |
|----------|----------|---------|
| `GOOGLE_WORKSPACE_MCP_ENABLED` | To connect | `true` to spawn the MCP server at AP startup |
| `GOOGLE_WORKSPACE_MCP_COMMAND` | No | Default `uvx`; or absolute path to `workspace-mcp` |
| `GOOGLE_WORKSPACE_MCP_ARGS` | No | Comma-separated CLI args, default `workspace-mcp,--tool-tier,core` |
| `GOOGLE_OAUTH_CLIENT_ID` | Yes (if enabled) | OAuth 2.0 client ID |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Yes (if enabled) | OAuth 2.0 client secret |
| `GOOGLE_OAUTH_REDIRECT_URI` | No | Override callback URL if defaults conflict |
| `GOOGLE_MCP_CREDENTIALS_DIR` | No | Where tokens are stored (upstream has a default under home) |
| `OAUTHLIB_INSECURE_TRANSPORT` | Dev only | Set to `1` in `.env` only if using `http://` redirect (not https) |
| `GOOGLE_WORKSPACE_DEFAULT_EMAIL` | No | Default Gmail address for `google.gmail.search` when the model omits `user_google_email` |

### Example block

```bash
GOOGLE_WORKSPACE_MCP_ENABLED=true
GOOGLE_WORKSPACE_MCP_COMMAND=uvx
GOOGLE_WORKSPACE_MCP_ARGS=workspace-mcp,--tool-tier,core

GOOGLE_OAUTH_CLIENT_ID=xxxxx.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=GOCSPX-xxxxx

# Optional: AP API often uses :8000; if OAuth callback clashes, pick another port and register it in GCP.
# GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8765/oauth2callback

# GOOGLE_MCP_CREDENTIALS_DIR=/home/you/.google_workspace_mcp/credentials
# GOOGLE_WORKSPACE_DEFAULT_EMAIL=you@gmail.com

# Dev-only for http:// redirects:
# OAUTHLIB_INSECURE_TRANSPORT=1
```

## OAuth and headless servers

First-time use usually opens a **browser** to complete consent. On a headless machine, run **`workspace-mcp` interactively once** (or complete OAuth on a desktop) so tokens exist under `GOOGLE_MCP_CREDENTIALS_DIR`, then start AP.

## AP wiring

- Connection: [backend/main.py](../../backend/main.py) — `_connect_google_workspace()`, server name **`google_workspace`**.
- Bridge: [backend/tools/mcp_google_gmail.py](../../backend/tools/mcp_google_gmail.py) — capability **`google.gmail.search`** → MCP tool **`search_gmail_messages`** (names from installed `workspace-mcp`).

After startup, check logs for `MCP connected: google_workspace` and the **tool list** from `list_tools`.

## Tool surface

Prefer **`--tool-tier core`** or **`--tools gmail,drive,...`** in `GOOGLE_WORKSPACE_MCP_ARGS` until you have reviewed [policy.json](../../backend/policy.json) for each capability.
