# AGENTS.md

## Cursor Cloud specific instructions

### Project overview
`x-tweet-monitor` is a single Python 3.13 daemon (managed by **uv**) that polls the
X (Twitter) API for new tweets from configured accounts and pushes them to a
DingTalk (钉钉) robot webhook. It is outbound-only: no web server, no listening
ports, and no database. Cursor state lives in `run/state.json` and logs in `logs/`
(both gitignored).

### Tooling / PATH
- Package manager is **uv**, installed at `~/.local/bin`. Interactive shells get it
  on `PATH` via `~/.local/bin/env` (already sourced from `~/.bashrc`). In a
  non-interactive shell where `uv` is not found, call it by full path
  (`~/.local/bin/uv`) or run `source ~/.local/bin/env` first.
- Dependencies are installed by the startup update script (`uv sync`). Python 3.13
  is provisioned automatically by uv.

### Run / build / test
- Run (foreground): `uv run x-tweet-monitor`
- Run (managed daemon): `./service.sh {start|stop|restart|status}` (writes PID to
  `run/`, logs to `logs/`).
- There is **no build step** (it's a runnable Python package) and **no test suite
  or lint config** committed in this repo. For a quick sanity check use
  `uv run python -m compileall -q src`.

### Configuration (required to actually run)
The app reads a `.env` at the repo root (template: `.env.example`). It fails fast at
startup unless these are set: `X_BEARER_TOKEN`, `DINGTALK_WEBHOOK`, `MONITOR_USERS`.
A real end-to-end run therefore needs real external credentials (a valid X API
bearer token and a real DingTalk robot webhook) — these are external SaaS with no
local/mock equivalent bundled in the repo.

### Non-obvious behavior
- The **first poll for each account only establishes a baseline cursor and sends no
  notifications**; DingTalk messages are only pushed for tweets that appear on
  subsequent polls. Don't expect a notification on the very first run.
- To exercise the real poller + notifier pipeline without external SaaS, stub the
  `tweepy.Client` (the only X-API surface used is `get_users` and
  `get_users_tweets`) and point `DINGTALK_WEBHOOK` at a local HTTP server that
  returns `{"errcode":0}`. This drives the genuine new-tweet detection, markdown
  formatting, optional HMAC signing, `httpx` POST, and `run/state.json` cursor
  persistence.
