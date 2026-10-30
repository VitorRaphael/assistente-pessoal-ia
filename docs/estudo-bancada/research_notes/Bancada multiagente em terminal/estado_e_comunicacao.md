# Live state detection and inter-agent communication for AI coding CLIs in tmux panes

Scope: implementation-level facts for a Python controller that watches 4 tmux panes (Claude Code 2.1.288, Antigravity CLI `agy` 1.4.10, maybe Gemini CLI/Codex) and routes messages between them. Research date: 2026-10-30. "Local" sources are command output captured on the user's machine that day (Ubuntu 24.04, `claude` 2.1.288, `agy` 1.4.10, `tmux 3.6`). `gemini` and `codex` are **not installed** locally (`which gemini codex` returned nothing).

## Q1. Claude Code: hooks, per-session flags, permissions, initial prompt, token accounting

### Takeaway
Claude Code exposes a complete lifecycle hook system. Hooks get stdin JSON with `session_id`, `transcript_path`, `hook_event_name` and other fields. Events include `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `Notification` (`permission_prompt`/`idle_prompt`), `Stop` and `SessionEnd`, and hooks can be `command` or `http` type. That gives the controller a state signal from the agent itself, so screen-scraping can be the fallback. Everything can be injected per pane with `--settings <file-or-json>`, `--append-system-prompt`, `--permission-mode`, `--tools`/`--disallowedTools` and a positional initial prompt. Token and quota numbers come from transcript `message.usage` and the statusLine JSON (`context_window.*`, `rate_limits.*`).

### Cited Findings
**Hook events (full list in current docs):**
- Lifecycle: `SessionStart`, `Setup` (only with `--init-only` or `-p`), `SessionEnd`. Per turn: `UserPromptSubmit`, `UserPromptExpansion`, `Stop`, `StopFailure` (turn ended by an API error). Per tool: `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `PermissionRequest`, `PermissionDenied`. Subagents and tasks: `SubagentStart`, `SubagentStop`, `TaskCreated`, `TaskCompleted`, `TeammateIdle`. Async: `Notification`, `MessageDisplay`, `ConfigChange`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `InstructionsLoaded`, `WorktreeCreate`, `WorktreeRemove`, `PreCompact`, `PostCompact`, `PreModelSwitch`, `PostModelSwitch`, `Elicitation`, `ElicitationResult` — [Claude Code hooks reference](https://code.claude.com/docs/en/hooks)

**Common stdin fields:**
- Every hook gets `session_id`, `prompt_id`, `transcript_path`, `cwd`, `scratchpad_dir` (v2.1.257+), `permission_mode` (`"default"|"plan"|"acceptEdits"|"auto"|"dontAsk"|"bypassPermissions"`), `hook_event_name`, `agent_id`, `agent_type` and `effort.level` — [hooks reference](https://code.claude.com/docs/en/hooks)

**Event-specific fields:**
- `SessionStart`: `source` is one of `startup|resume|clear|compact|fork`, plus `model`. `SessionEnd`: `reason` is one of `clear|resume|logout|prompt_input_exit|other`. `UserPromptSubmit`: `prompt`, with no matcher support — [hooks reference](https://code.claude.com/docs/en/hooks)
- `Notification`: `notification_type` and `message`. Matcher values: `permission_prompt`, `idle_prompt`, `auth_success`, `elicitation_dialog`, `elicitation_url_dialog`, `elicitation_complete`, `elicitation_response`, `agent_needs_input`, `agent_completed`, `quota_auto_resume_fired`, `quota_auto_resume_stale`, `quota_auto_resume_disabled`, `plugin_notification` — [hooks reference](https://code.claude.com/docs/en/hooks)
- `PermissionRequest`: `tool_name`, `tool_input`, `tool_use_id`. It can answer `hookSpecificOutput.decision.behavior` = `"allow"|"deny"` — [hooks reference](https://code.claude.com/docs/en/hooks)
- `Stop`: `stop_hook_active`, `last_assistant_message`, `stop_reason` (for example `"end_turn"`). `PreToolUse`/`PostToolUse`: `tool_name`, `tool_input`, `tool_use_id`, and `tool_result` on PostToolUse — [hooks reference](https://code.claude.com/docs/en/hooks)

**Hook outputs and exit codes:**
- Exit `0` means success and any JSON output is applied. Exit `2` is a blocking error on events that support blocking. Other codes are non-blocking errors unless `onFailure: "block"` is set (v2.1.295+, which is newer than the local 2.1.288).
- JSON output fields: `continue`, `decision: "block"`, `reason`, `systemMessage`, `stopReason`, `terminalSequence` (only OSC 0/1/2/9/99/777 and BEL are allowed) and `hookSpecificOutput`. `hookSpecificOutput` carries `permissionDecision` (`allow|deny|ask|defer`), `updatedInput` and `additionalContext`. — [hooks reference](https://code.claude.com/docs/en/hooks)

**Hook types and options:**
- Types are `"command"`, `"http"` (POST to a URL, with `headers` and `allowedEnvVars`), `"mcp_tool"`, `"prompt"` and `"agent"`.
- Command hooks support `async` and `asyncRewake` ("Run in background, wake Claude on exit code 2"), plus `timeout` (default 600 s, lowered to 30 s on `UserPromptSubmit`), `if` (a permission-rule filter such as `"Bash(git *)"`) and `statusMessage`.
- Hooks get the env vars `CLAUDE_PROJECT_DIR`, `CLAUDE_EFFORT` and `CLAUDE_CODE_BRIDGE_SESSION_ID`. — [hooks reference](https://code.claude.com/docs/en/hooks)

**CLI flags (verified locally on 2.1.288):**
- `claude [options] [command] [prompt]`, and "starts an interactive session by default, use -p/--print for non-interactive output". So a positional `prompt` starts an interactive session with an initial prompt — local `claude --help` (2.1.288)
- `--settings <file-or-json>`: "Path to a settings JSON file or a JSON string to load additional settings from". `--setting-sources <sources>`: user, project, local. `--append-system-prompt <prompt>`, `--system-prompt <prompt>`. `--append-system-prompt-file` and `--system-prompt-file` appear in the `--bare` help text — local `claude --help` (2.1.288)
- `--permission-mode <mode>` choices: `"acceptEdits", "auto", "bypassPermissions", "manual", "dontAsk", "plan"` — local `claude --help` (2.1.288)
- `--allowedTools/--allowed-tools`, `--disallowedTools/--disallowed-tools` (e.g. `"Bash(git *) Edit"`), `--tools <tools...>` (`""` disables all tools, `"default"` enables all) — local `claude --help` (2.1.288)
- `--restricted` removes the built-in tools that run commands or code (Bash, PowerShell, REPL, …) and confines the file tools to the working directories — local `claude --help` (2.1.288)
- `-n, --name <name>` sets a display name "shown in the prompt box, /resume picker, and terminal title". `--session-id <uuid>` forces a known session id. `--worktree` exists, and `--tmux` (which requires `--worktree`) creates a tmux session for the worktree, with `--tmux=classic` for traditional tmux — local `claude --help` (2.1.288)
- `--bare` skips settings and plugin hooks, CLAUDE.md auto-discovery and similar. Context must then be passed explicitly with `--settings`, `--append-system-prompt[-file]` and so on — local `claude --help` (2.1.288)
- `--settings` payloads apply after user, project and local settings files, and managed settings apply after every other source — [agent teams doc, troubleshooting section](https://code.claude.com/docs/en/agent-teams)

**Permissions:**
- Rules are evaluated in order: deny, then ask, then allow. "The first match in that order determines the outcome, and rule specificity doesn't change the order." — [permissions](https://code.claude.com/docs/en/permissions)
- Modes: `default` (labeled Manual, with `manual` as an alias), `acceptEdits`, `plan` ("reads files and runs read-only shell commands to explore but doesn't edit your source files"), `auto` (a classifier reviews actions), `dontAsk` (auto-denies anything that would prompt; pre-approved tools still run) and `bypassPermissions` — [permissions](https://code.claude.com/docs/en/permissions)
- "`Edit` rules apply to all built-in tools that edit files." A `Read` deny also blocks Edit and Write on the same path, but NotebookEdit isn't covered by it. Read and Edit denies apply to built-in tools, to recognized Bash file commands (`cat`, `sed`, `tee`, …) and to redirection targets. They do **not** apply to commands that touch files without naming them — [permissions](https://code.claude.com/docs/en/permissions)
- Choosing "Yes, and don't ask again" saves the rule to `.claude/settings.local.json` at the repo root — [permissions](https://code.claude.com/docs/en/permissions)
- The permission prompt for a Bash command is titled "Bash command" and asks "Do you want to proceed?" with options starting `Yes`, `Yes, and don't ask again for: …` — [permissions](https://code.claude.com/docs/en/permissions). Claude Squad matches the string `"No, and tell Claude what to do differently"` to detect this prompt — [Claude Squad tmux.go](https://github.com/smtg-ai/claude-squad/blob/main/session/tmux/tmux.go)

**Token and quota accounting:**
- Assistant lines in the transcript carry `message.usage` with `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens`, `cache_creation`, `server_tool_use`, `service_tier`, `speed`, `iterations`, `output_tokens_details` and `inference_geo`.
- Transcript line `type` values seen: `user`, `assistant`, `system`, `attachment`, `permission-mode`, `ai-title`, `last-prompt`, `queue-operation`, `file-history-snapshot`, and others. Lines carry `sessionId`, `uuid`, `parentUuid`, `isSidechain`, `timestamp` and `requestId`. — local inspection of a `~/.claude/projects/<slug>/<session>.jsonl` from 2.1.288 (undocumented internal format)
- StatusLine stdin JSON:
  - context: `context_window.total_input_tokens`, `total_output_tokens`, `context_window_size` (200000 or 1000000), `used_percentage`, `remaining_percentage`, `current_usage`, `exceeds_200k_tokens`
  - cost: `cost.total_cost_usd`, `cost.total_duration_ms`
  - rate limits: `rate_limits.five_hour.used_percentage`, `rate_limits.five_hour.resets_at`, `rate_limits.seven_day.*`
  - session: `session_id`, `session_name`, `transcript_path`, `model.id`, `model.display_name`, `effort.level`, `prompt_cache`
  - Updates are debounced at 300 ms. `refreshInterval` (≥1 s) forces periodic re-runs. — [statusline docs](https://code.claude.com/docs/en/statusline)

### Inferences
- Map Claude Code to states like this: `UserPromptSubmit`/`PreToolUse` → working; `PermissionRequest` or `Notification[permission_prompt]` → blocked; `Notification[idle_prompt]`/`Stop` → idle/done; `StopFailure` → error; `SessionEnd` → exited. Hooks can't detect a Ctrl-C interrupt mid-tool (see Q4), so keep a screen fallback.
- A per-pane `--settings /path/pane-N.json` can carry the pane's hooks. For example an `http` hook posting to `http://127.0.0.1:<port>/hook?pane=N`, or a `command` hook running `tmux set -p -t "$TMUX_PANE" @agent_state working`. It can also carry the pane's `permissions` and `statusLine` (the statusLine command can dump `rate_limits`/`context_window` to a per-pane file). This keeps the user's global `~/.claude/settings.json` untouched. Unverified: that `$TMUX_PANE` is inherited by hook processes. Check with a test hook.
- A hook could emit `terminalSequence` with OSC 2 to set the pane title (`#{pane_title}`, if tmux `allow-set-title` is on), which tmux can show in `pane-border-format`.
- A reliable read-only reviewer needs more than `deny: ["Edit","Write","NotebookEdit"]`, because Bash can write files through programs Claude Code doesn't parse. Combine `--permission-mode plan` (or `dontAsk` with a narrow allow list) with `--tools "Read,Grep,Glob"` or `--disallowedTools "Edit Write NotebookEdit Bash"`, or `--restricted`. For hard guarantees add an OS-level read-only checkout (a separate worktree mounted read-only).

### Gaps
- The docs page doesn't spell out the `transcript_path` JSONL schema. The usage field list above comes from local observation and may change between versions.
- Not verified on 2.1.288 specifically: `onFailure` (documented as 2.1.295+), `scratchpad_dir` (2.1.257+, so present), and whether every listed `Notification` matcher exists in 2.1.288.
- Exact keyboard behavior of the 2.1.288 permission dialog (option numbering, Esc semantics) wasn't captured from a live session.

## Q2. Google Antigravity CLI (`agy`) and Gemini CLI: flags, hooks, instructions, permission text, quota

### Takeaway
`agy` 1.4.10 supports an initial prompt in interactive mode (`-i/--prompt-interactive`) and per-session settings (`--settings` JSON, inline or a file). Hooks are configured in `.agents/hooks.json` (workspace) or `~/.gemini/config/hooks.json`, with events `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation` and `Stop`. Hooks take camelCase stdin fields and can inject steps into the conversation. There is **no** Notification or permission-prompt hook, so "blocked on approval" has to come from the screen or from OSC 7501 status reporting. Gemini CLI uses Claude-style snake_case hooks in `settings.json`, with different event names.

### Cited Findings
**agy flags (local `agy --help`, 1.4.10):**
- `--prompt-interactive` / `-i` ("Run an initial prompt interactively and continue the session"), `-p/--print`, `--settings` ("Settings for this session only, never saved: a JSON object of settings.json keys, inline or as a file path")
- `--mode` (`accept-edits`, `auto`, `plan`), `--sandbox`, `--dangerously-skip-permissions`, `--agent`, `--model`, `--effort`, `--add-dir`
- `--conversation <id>`, `-c/--continue`, `--output-format text|json|stream-json`, `--input-format stream-json` (print mode only), `--print-timeout`, `--log-file`
- Since 1.4.x, combining `--print` with `--prompt-interactive` exits with status 2 — local `agy changelog`

**agy hooks:**
- Files: `.agents/hooks.json` (workspace) or `~/.gemini/config/hooks.json` (global), plus plugin `hooks.json`. "Hooks in `~/.gemini/antigravity-cli/settings.json` aren't loaded." — [Antigravity hooks docs (CLI tab)](https://antigravity.google/docs/hooks?tab=cli)
- A changelog entry also notes `/hooks` once wrote to the wrong file and now uses the shared `~/.gemini/config/hooks.json`. Another warns that a Claude-Code-style top-level `"hooks"` key "loads as a single hook named `hooks`" — local `agy changelog` (1.4.10)
- Schema: `{ "<hook-name>": { "enabled": bool, "SessionStart": [...], "PreToolUse": [matchers], "PostToolUse": [matchers], "PreInvocation": [handlers], "PostInvocation": [handlers], "Stop": [handlers] } }`. Handler: `{"type":"command","command":"...","timeout":30}`, default timeout 30 s, only `command` type. Matchers are regex over tool names, e.g. `"run_command|view_file"`, `"browser_.*"` — [Antigravity hooks docs](https://antigravity.google/docs/hooks?tab=cli)

**agy hook stdin:**
- Common fields: `conversationId`, `workspacePaths`, `transcriptPath` (`<app_data_dir>/brain/<conversationId>/.system_generated/logs/transcript.jsonl`, with `<app_data_dir>` = `~/.gemini/antigravity-cli`), `artifactDirectoryPath`, `modelName`.
- `PreToolUse`: `toolCall.name`, `toolCall.args`, `stepIdx`. `PostToolUse` adds `error`. `PreInvocation`/`PostInvocation`: `invocationNum`, `initialNumSteps`. `Stop`: `executionNum`, `terminationReason`, `error`, `fullyIdle`. — [Antigravity hooks docs](https://antigravity.google/docs/hooks?tab=cli)
- 1.4.7 added `lastUserInput` to hook stdin — local `agy changelog`

**agy hook stdout:**
- `PreToolUse`: `decision` ∈ `allow|auto_approve|deny|ask|force_ask|deny_unless_prior_grant`, plus `reason`, `overwrite` and `permissionOverrides`.
- `PreInvocation`/`PostInvocation`: `injectSteps: [{systemMessage:{systemMessage}, userMessage, ephemeralMessage, toolCall}]` and `terminationBehavior` (`force_continue|terminate|""`).
- `Stop`: `{"decision":"continue","reason":...}`, where the reason is "injected as system message". `SessionStart`: `injectSteps`. — [Antigravity hooks docs](https://antigravity.google/docs/hooks?tab=cli)
- Since 1.4.x a `PreInvocation` hook can also return `errorMessage.userMessage`, which is shown to the user and not sent to the model. Stop hooks that always block are capped after a configurable number of consecutive continuations — local `agy changelog`

**agy instructions, status and permissions:**
- Instructions come from `GEMINI.md` and `AGENTS.md` rules, which "explicitly override earlier built-in instructions". Customizations live in `.agents/` (`skills.json`, `rules.json`, `agents.json`, `.agents/agents/` custom agents as Markdown with frontmatter, `excludeDefaultComponents: true`) and load from every `.agents/` dir up to the project root. There is no `--append-system-prompt` equivalent in `agy --help` — local `agy changelog` and `agy --help`
- Status signals: 1.4.0 added OSC 7501 terminal status reporting ("whether the CLI is working, waiting for your input, done, or failed"). It is controlled by `AGY_CLI_OSC7501=off|on` (`on` forces it on "a terminal that supports it but doesn't answer the check") and `AGY_CLI_OSC7501_MESSAGES=brief`. Custom status line and window-title scripts get a JSON payload that includes `conversation_title`. There is a `/title` command. Terminal notifications (`Notifications` in `/config`) fire for tool permission prompts and pending questions — local `agy changelog` (1.4.10)
- Permission prompt wording: approval prompts say "`Run this command?`, `Allow access to this URL?`, or `Allow calling this tool?`", with a `Reason:` line when it isn't obvious — local `agy changelog`
- The local `~/.gemini/antigravity-cli/settings.json` uses rules like `command(sudo)`, `command(regex:curl .*)`, `read_file(<path>)` and `write_file(.git/)` under `permissions.deny` — local file

**agy quota:**
- `agy -p "/usage"` (also `/quota`, `/credits`, `/model`, `/hooks`, `/permissions`) prints tab-separated records, or a structured payload under `--output-format json`/`stream-json`, "without starting an agent turn, spending quota". Piped/JSON output uses UTC timestamps. When quota and credits run out the CLI now says "Your AI credits balance is too low to continue." — local `agy changelog`; `agy -p "/help"` confirms `/usage (quota)` and `/credits` locally

**Gemini CLI (not installed locally):**
- Hooks live in `settings.json` → `hooks`. Events: `BeforeTool`, `AfterTool`, `BeforeAgent`, `AfterAgent`, `BeforeModel`, `BeforeToolSelection`, `AfterModel`, `SessionStart`, `SessionEnd`, `Notification`, `PreCompress`.
- stdin base fields: `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `timestamp`, plus event fields such as `prompt`, `prompt_response`, `tool_name`, `tool_input`, `llm_request`, `notification_type`.
- Exit 0 means JSON on stdout. Exit 2 blocks, with the reason on stderr. stdout must be JSON only. — [Gemini CLI hooks reference](https://geminicli.com/docs/hooks/reference/)
- Claude Squad detects the Gemini CLI permission prompt by the string `"Yes, allow once"` — [Claude Squad tmux.go](https://github.com/smtg-ai/claude-squad/blob/main/session/tmux/tmux.go)

### Inferences
- agy state map: `PreInvocation` → working; `Stop` with `fullyIdle: true` → idle/done; `Stop` with `error` → error. "Blocked on approval" has no hook, so detect it from the screen strings above ("Run this command?" and so on) or from OSC 7501.
- Inside tmux, the OSC 7501 support check likely fails (tmux doesn't answer it). Forcing `AGY_CLI_OSC7501=on` and reading the raw byte stream with `tmux pipe-pane -O` might recover a structured state feed. This is untested.
- agy hooks give a "no-typing" delivery path. A `PreInvocation` hook can read the pane's mailbox and return `injectSteps[{userMessage: ...}]`. A `Stop` hook can return `{"decision":"continue","reason":"<mailbox msg>"}` to keep the agent going when mail is waiting. Neither wakes an agent already idle at the prompt.
- Per-pane agy config: `agy -i "<role prompt>" --settings /path/pane-N.json --mode plan`. Hooks can't go in `--settings` (settings-file hooks aren't loaded), so per-pane hooks have to be workspace or global `hooks.json`, keyed by `conversationId`/`workspacePaths`.

### Gaps
- No public spec found for the OSC 7501 payload format, or for whether tmux 3.6 passes it through.
- Exit-code semantics and env vars for agy hooks aren't documented on the hooks page.
- Unknown whether agy `--settings` accepts `permissions.deny` patterns such as `write_file(*)` for a fully read-only reviewer. `--mode plan` is the documented route.
- The exact agy idle-prompt screen layout wasn't captured (no live screen sampled). Herdr notes agy counts as idle once back at its prompt even with background tasks running (see Q4).
- Codex CLI hooks/notify were not researched.

## Q3. tmux 3.6 primitives for monitoring and safe input

### Takeaway
Read state with `capture-pane -p -J -S -N` (bottom N lines only) plus format variables (`#{pane_title}`, `#{pane_current_command}`, `#{pane_dead}`, `#{pane_active}`, `#{session_attached}`, `#{window_active_clients}`, `#{client_activity}`). Store state in pane user options (`set -p @agent_state`) and render it with `pane-border-format`. Get events with hooks (`pane-exited`, `pane-died`, `pane-focus-in/out`, `client-focus-*`) or a control-mode client (`-C`) using `refresh-client -B` subscriptions. Send text with `send-keys -l` or `paste-buffer -p`, then a **separate, delayed** `Enter`.

### Cited Findings
**Reading panes:**
- `capture-pane [-aepPqCJMN] [-b buffer-name] [-E end-line] [-S start-line] [-t target-pane]`: `-p` writes to stdout; `-e` keeps text/background escape sequences; `-C` escapes non-printables as octal; `-T` ignores trailing empty positions; `-N` keeps trailing spaces; `-J` keeps trailing spaces and joins wrapped lines (implies `-T`); `-a` uses the alternate screen (history unavailable); `-M` uses the mode screen; `-S -`/`-E -` mean start of history and end of visible pane; negative numbers are history lines — local `man tmux` (3.6)
- Claude Squad captures with `capture-pane -p -e -J -S <start> -E <end>`, SHA-256-hashes the content to detect change (`HasUpdated`), creates sessions with `new-session -d -s <name> -c <dir> <program>`, and sets `history-limit 10000` and `mouse on` — [Claude Squad tmux.go](https://github.com/smtg-ai/claude-squad/blob/main/session/tmux/tmux.go)

**Sending input:**
- `send-keys [-FHKlMRX] [-c target-client] [-N repeat-count] [-t target-pane] key ...`: `-l` "disables key name lookup and processes the keys as literal UTF-8 characters"; `-H` sends hex ASCII; `-K` sends to a client's key table; `-R` resets terminal state — local `man tmux` (3.6)
- `paste-buffer [-dpr] [-b buffer-name] [-s separator] [-t target-pane]`: LFs become CR by default, `-r` turns replacement off, `-d` deletes the buffer, and `-p` "paste bracket control codes are inserted around the buffer if the application has requested bracketed paste mode" — local `man tmux` (3.6)
- Pitfall: with bracketed paste, "the trailing newline inside the bracket is treated as literal text content, not as Enter". The Crow project added a **50 ms delay between `paste-buffer` and `send-keys Enter`** because Enter could arrive before the TUI processed the bracket-end sequence — [radiusmethod/crow PR #274](https://github.com/radiusmethod/crow/pull/274)
- A regression report: "v2.1.119 REPL ignores all submit keystrokes when stdin is a tmux pane" — [claudeissues.com mirror of Claude Code issue #52812](https://claudeissues.com/issue/52812-bug-v2-1-119-repl-ignores-all-submit-keystrokes-when-stdin-is-a-tmux-pane) (aggregator mirror, version-specific)
- Claude Squad sends raw bytes such as `0x0D` (`TapEnter`) and auto-dismisses "Do you trust the files in this folder?" by sending Enter — [Claude Squad tmux.go](https://github.com/smtg-ai/claude-squad/blob/main/session/tmux/tmux.go)

**Storing and showing state:**
- User options: "user options which are prefixed with a '@'… set to any string" (e.g. `tmux set -wq @foo abc123`; the `-p` scope works for panes) — local `man tmux` (3.6)
- `pane-border-status [off|top|bottom]` and `pane-border-format` set the border text. Formats support conditionals such as `#{?session_attached,attached,not attached}` — local `man tmux` (3.6)
- `allow-set-title [on|off]` lets programs set the pane title with `\e]2;...\e\\` or `\e]0;...\e\\`; `pane_title` (`#T`) holds it. `allow-rename` covers the window name — local `man tmux` (3.6)

**Where the human is:**
- `pane_active` ("1 if active pane"), `session_attached` (number of clients attached), `window_active_clients` (number of clients viewing this window), `client_activity` (time of last client activity), `client_key_table`, `pane_in_mode` (e.g. copy mode), `pane_input_off`, `pane_current_command`, `pane_pid` — local `man tmux` (3.6)

**Hooks:**
- `alert-activity`, `alert-bell`, `alert-silence` (with `monitor-silence [interval]`), `client-attached`, `client-detached`, `client-focus-in`, `client-focus-out`, `client-active`, `pane-died` (with `remain-on-exit on`), `pane-exited`, `pane-focus-in`/`pane-focus-out` (require `focus-events on`), `session-created`/`session-closed`, `window-layout-changed`, and others.
- "All the notifications listed in the CONTROL MODE section are hooks… except %exit".
- `set-hook [-agpRuw] [-t target-pane] hook-name [command]`: `-p` sets a pane hook, `-R` runs it now. — local `man tmux` (3.6)

**Popups, sync and logging:**
- `display-popup [-BCEkN] … [-T title] … [shell-command]`. Pitfall: "Panes are not updated while a popup is present." — local `man tmux` (3.6)
- `wait-for [-L|-S|-U] channel` gives cross-process sync. `pipe-pane [-IOo] [-t target-pane] [shell-command]` tees pane output (`-O`) or feeds input (`-I`) — local `man tmux` (3.6)

**Control mode:**
- The client sends commands on stdin and gets `%begin`/`%end`/`%error` blocks. Notifications include `%output pane-id value`, `%extended-output` (with the pause-after flag), `%pause`, `%pane-mode-changed`, `%window-pane-changed window-id pane-id`, `%session-window-changed`, `%client-session-changed` and `%subscription-changed name …`.
- `refresh-client -B name:what:format` subscribes to a format for `%N`, `%*` (all panes), `@N` or `@*`, reported "at most once a second". `refresh-client -A '%0:pause|continue|off|on'` controls per-pane output. — local `man tmux` (3.6)
- Anthropic's docs recommend `tmux -CC` in iTerm2 as the entry point for agent-team split panes — [agent teams](https://code.claude.com/docs/en/agent-teams)

### Inferences
- For the controller, a single `tmux -C attach -t <session>` subprocess with `refresh-client -B 'st:%*:#{pane_id} #{pane_title} #{pane_current_command} #{pane_dead} #{@agent_state}'` gives a push feed (≤1 Hz). It avoids polling `list-panes` and also streams `%output` per pane. That stream can be throttled with `pause-after` for change detection, without hashing full captures.
- "Is the human typing in pane X?" ≈ `#{pane_active}==1 && #{window_active_clients}>0 && now-#{client_activity} < ~5 s`, plus `pane_in_mode==0`. If true, defer injection into that pane.
- Safe injection sequence: (1) check that the agent state is idle; (2) capture the prompt-box region and confirm it's empty (no human draft); (3) `load-buffer -` then `paste-buffer -p -d -r -t %N`; (4) sleep ≥50–150 ms; (5) `send-keys -t %N Enter`; (6) confirm with `UserPromptSubmit`/`PreInvocation` hook evidence, or retry Enter once.
- Avoid `display-popup` for always-on dashboards (it freezes pane updates). Use `pane-border-format` with `#{@agent_state}` conditionals, e.g. `#{?#{==:#{@agent_state},blocked},#[bg=red],}`.

### Gaps
- Not confirmed in the man page whether `after-select-pane` (an `after-<command>` hook) exists in 3.6. A grep found no literal match, so verify with `tmux set-hook -g after-select-pane …`.
- Not verified whether `$TMUX_PANE` is visible to Claude/agy hook subprocesses.
- Whether Claude Code 2.1.288 enables bracketed paste and/or tmux `extended-keys`-dependent key handling wasn't tested live.

## Q4. State detection in existing tools (Claude Squad, Herdr/"Cyclops"-style manifests, agent-deck, bosun) and their false positives

### Takeaway
Every mature tool layers the evidence: agent hooks/integration reports first, then terminal title/OSC, then a bottom-of-screen regex manifest, with a conservative default. Known false positives: stale "Thinking…" text in scrollback, menus or code containing `❯`, Ctrl-C interrupts that fire no hook (leaving "running" stuck), subagent turn-ends flipping parent state, and new prompt shapes misread as idle.

### Cited Findings
- **Herdr**:
  - When an integration reports state, Herdr uses it instead of screen analysis. Otherwise it "finds the agent's process in each pane and reads the live bottom of the pane" and evaluates TOML manifests.
  - Manifests are bundled, auto-updated from herdr.dev, and overridable at `~/.config/herdr/agent-detection/<agent>.toml`.
  - Supported agents include Claude Code, Codex, Gemini CLI and Antigravity CLI.
  - "Herdr only marks `blocked` when the live bottom-buffer snapshot matches known visible approval, question, or permission UI."
  - Antigravity and Grok "count as idle once they return to their prompt, even if background tasks, monitors, or subagents are still running." — [Herdr agents docs (preview)](https://herdr.dev/docs/preview/agents/)
- **Herdr**, continued: install with `herdr integration install <agent>`; check with `herdr integration status`. States: `idle`, `working`, `blocked`, `done` (done stays visible until reviewed). Limitations: "Unusual new agent prompts may initially show as `idle` instead of `blocked` until Herdr learns that screen shape"; it reads "recent bottom of the pane buffer, not the scrolled viewport"; it doesn't inspect tmux sessions nested in a Herdr pane — [Herdr agents docs 0.7.5](https://herdr.dev/docs/0.7.5/agents/)
- Herdr manifests can match the terminal title and OSC progress sequences as evidence, and the sidebar can show the latest "safety-normalized OSC 0/2 terminal title" — [Herdr docs via search summary](https://herdr.dev/docs/preview/agents/) (snippet, not verified on the fetched page)
- **Claude Squad**: only checks whether the content hash changed (activity) and whether the prompt string is present. Claude: `"No, and tell Claude what to do differently"`; Aider: `"(Y)es/(N)o/(D)on't ask again"`; Gemini: `"Yes, allow once"` — [Claude Squad tmux.go](https://github.com/smtg-ai/claude-squad/blob/main/session/tmux/tmux.go)
- **bosun-tmux Claude detector** (checks cheapest signals first):
  1. A Claude anchor: the `╭ ╮ ╰ ╯` prompt box in the bottom 12 lines, or the fallbacks `"? for shortcuts"`, `"▐▛███▜▌"`, `"Claude Code"`.
  2. Confirmation prompts → WAITING: `"Do you want to"`, `"Would you like to"`, `(y/n)` variants, `"❯"`.
  3. Spinner → RUNNING: Braille glyphs U+2800–U+28FF in the **OSC title**, or verbs with an ellipsis such as `"Thinking…"`.
  4. A prompt-box line `"│ >"` → WAITING.
  5. Otherwise IDLE.
  - `BOTTOM_REGION_LINES = 12` exists to filter "stale 'Thinking…' strings sitting in scrollback" and to keep `❯`/verbs in pasted code from matching — [bosun-tmux claude.rs](https://docs.rs/crate/bosun-tmux/2.0.0/source/src/tmux/detector/claude.rs)
- **claude-deck**: uses hook state files (in `/tmp/claude-deck-status/`) with a pane fallback. "Tool interruptions (ctrl+c) don't fire any hook", so a stale "running" file falls back to pane inspection. Its principle is "prove you're running, otherwise waiting" (Braille spinners plus grace periods after busy signals) — [claude-deck-core session.rs](https://docs.rs/crate/claude-deck-core/0.2.6/source/src/tmux/session.rs) (search snippet; attribution to agent-deck vs claude-deck uncertain)
- **agent-deck** v1.16.17 fixed "false 'waiting' detections from Codex sub-agents" and "false 'error' storms". Codex sub-agents finishing their turn no longer flip a working session to waiting — [agent-deck v1.16.17 release notes](https://newreleases.io/project/github/asheshgoplani/agent-deck/release/v1.16.17)
- **hcom** uses hooks (not screen) to record activity into SQLite, and `hcom term [name]` can view or inject into an agent's PTY screen. It supports tmux, kitty, wezterm, zellij and herdr — [hcom on PyPI](https://pypi.org/project/hcom/)

### Inferences
- Recommended precedence for the Jarvis controller:
  1. Hook events (Claude: full set; agy: `PreInvocation`/`Stop`).
  2. Title/OSC: Claude's OSC title spinner (Braille) and `--name` title; agy OSC 7501 if obtainable.
  3. A bottom-12-line regex manifest per agent, kept in TOML/YAML files so it can be fixed without code changes.
  4. Time-based staleness. If the hook said "working" but the screen hash hasn't changed for N s and the prompt box is visible, downgrade to idle. This covers Ctrl-C.
- Mark "blocked" only on a positive match of the approval UI (Herdr's conservative rule). Default unknown to "idle/unknown" rather than "working" for UI purposes, but never inject into "unknown".
- Treat subagent events (`SubagentStop`, `agent_id` present in the payload) as non-terminal for the parent pane. This is the Codex false-positive class agent-deck hit.

### Gaps
- **"Cyclops" (github.com/cyclops-team/cyclops, `resources/manifests/*.toml`) could not be found.** Searches only returned an unrelated `cyclops-code` PyPI agent. The "hooks > title > screen manifests" design attributed to it matches Herdr, which is publicly documented. Treat the Cyclops attribution as unverified.
- Herdr's exact TOML field names weren't published on the pages fetched.
- tmux-ide wasn't researched (no time budget left).

## Q5. Inter-agent communication: mailboxes, MCP/A2A, Anthropic's mechanisms, and not typing over a human's draft

### Takeaway
Claude Code now has two native, non-PTY channels that make the "typing over a draft" problem go away for Claude panes:
- **Cross-session messaging** (`SendMessage`/`ListAgents` over a per-session Unix socket, delivered between tool calls or as a new turn when idle).
- **Channels** (an MCP server pushes `<channel>` events into a running session; research preview).

Third-party systems (hcom, ClawTeam) use a durable store (SQLite or JSON inbox files) plus hook-based delivery. For agy, the no-typing route is hook `injectSteps`. A2A 1.0 is an HTTP protocol for networked agents and is overkill for local panes, but its task-state vocabulary is useful.

### Cited Findings
**Claude Code cross-session messaging (v2.1.224+ on Linux):**
- "The receiving Claude reads the message between tool calls during an active turn, so a running tool is never interrupted. When the receiving session is idle, Claude Code starts a new turn with the message." — [cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)
- Incoming messages can't approve permission prompts, can't change config, slash commands inside them aren't run, and they're labeled as coming from another session. `crossSessionInbound` = `accept|hold|refuse`. The default holds a message when the receiver bypasses permissions and the sender doesn't. Max 100 held messages, 50 queued, ~1M chars per message, burst and loop throttling — [cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)
- Every session binds an inbox Unix socket exported to hooks and Bash as `CLAUDE_CODE_MESSAGING_SOCKET` (shown as `Peer address` in `/status`; fallback dir `/tmp/cc-socks-<uid>`), with token `CLAUDE_CODE_MESSAGING_TOKEN`. A script can open a connection with an optional `{"type":"auth","token":"<token>"}` first line on Linux. Connections idle 30 s without a complete line are closed. `--bare` sessions bind no socket. `SendMessage` with `notify_when_idle` subscribes to "tell me when that session is idle" (v2.1.236+, 12 h expiry). The session name is set by `--name` or `/rename` — [cross-session messaging](https://code.claude.com/docs/en/cross-session-messaging)

**Claude Code channels:**
- "A channel is an MCP server that pushes events into your running Claude Code session". Enable with `claude --channels plugin:<name>@<marketplace>`; custom servers need `--dangerously-load-development-channels server:<name>`. Neither flag appears in `--help`.
- It's a research preview, needs claude.ai or Console auth, and Pro/Max users skip org checks. The model receives a `<channel source="...">` event and replies through the channel's tools (e.g. `reply`). Permission relay is optional. "Being in `.mcp.json` isn't enough to push messages: a server also has to be named in `--channels`." — [channels](https://code.claude.com/docs/en/channels)

**Claude Code agent teams (experimental, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`):**
- The mailbox is a JSON file per agent at `~/.claude/teams/{team-name}/inboxes/{agent-name}.json`, and the task list is at `~/.claude/tasks/{team-name}/`. "Task claiming uses file locking to prevent race conditions".
- Split-pane mode uses tmux (`teammateMode` = `in-process|auto|tmux|iterm2`, `--teammate-mode`).
- Guidance: "Two teammates editing the same file leads to overwrites. Break the work so each teammate owns a different set of files." Start with 3–5 teammates. — [agent teams](https://code.claude.com/docs/en/agent-teams)

**Third-party systems:**
- **hcom**:
  - Flow: "agent → hooks → db → hooks → other agent", using SQLite (dir via `HCOM_DIR`, default `~/.hcom/`). Messages "arrive mid-turn (after tool calls) or wake idle agents immediately".
  - Supports Claude Code, Gemini CLI, Codex, Antigravity, OpenCode and others.
  - Commands: `hcom send -b @luna -- "text"`, `hcom events --wait/--follow`, `hcom [N] <tool>`, `hcom term`.
  - Hooks install a ~700-token primer at session start. Collision detection is on by default: "if 2 agents edit the same file within 20s, both get notified". — [hcom on PyPI](https://pypi.org/project/hcom/) (the 20 s figure came from a search snippet of the PyPI page; the fetched page didn't state the threshold)
- **ClawTeam**:
  - File-based inbox, "JSON files in inbox dirs" under `~/.clawteam/`, with an optional "ZeroMQ PUSH/PULL + file fallback" transport and "Atomic tmp + rename writes".
  - Inbox commands: `clawteam inbox send|broadcast|receive|peek`. Task commands: `clawteam task create … --blocked-by`, `task update --status completed` (auto-unblocks dependents), `task wait`.
  - Spawning: `clawteam spawn tmux claude --team <t> --agent-name <n> --task "..."` gives each worker its own git worktree (branch `clawteam/{team}/{agent}`) and tmux window, with an "auto-injected coordination prompt". — [ClawTeam GitHub](https://github.com/hkuds/clawteam)
- **Concord** (MCP plus HTTP):
  - Provides "presence, pre-edit scope claims and overlap detection, cross-harness messaging…" for Claude Code, Codex and Cursor.
  - `POST /claims` returns **409** on overlapping active claims.
  - v0.14 added symbol-scope claims, where disjoint symbol sets in the same file coexist (`coexists_with`). — [AI Indigo tutorial on Concord v0.14.1](https://aiindigo.com/tutorials/whats-new-in-concord-v0-14-1-overlap-warnings-for-assigned-and-blocked-tasks); [everydev.ai listing](https://www.everydev.ai/developers/concord-ai) (secondary sources; primary repo not located)

**A2A protocol:**
- Latest released version `1.0.0`. Bindings: JSON-RPC 2.0, gRPC, HTTP+JSON/REST. Operations: Send Message, Send Streaming Message, Get Task, List Tasks, Cancel Task, Subscribe to Task, push-notification config CRUD, Get Extended Agent Card.
- `TaskState`: `TASK_STATE_SUBMITTED`, `WORKING`, `COMPLETED`, `FAILED`, `CANCELED`, `INPUT_REQUIRED`, `REJECTED`, `AUTH_REQUIRED`.
- A Message has `messageId`, `role` (`ROLE_USER|ROLE_AGENT`), `parts`, `contextId` and `taskId`. — [A2A specification](https://a2a-protocol.org/latest/specification/)

### Inferences
**Delivery tiers for the Jarvis router (best first):**
1. Claude target, native: post to its `CLAUDE_CODE_MESSAGING_SOCKET`, or run a tiny `claude -p` sender that uses `SendMessage`. It never touches the input box, queues while busy, and starts a turn when idle.
2. Any target with hooks: a durable mailbox, one JSONL/SQLite row per message with `id`, `from`, `to`, `created_at`, `delivered_at`, `ack`. A hook drains it into context: Claude `PostToolUse`/`UserPromptSubmit` `additionalContext`, Claude `Stop` `decision:block`+`reason` to keep going, agy `PreInvocation` `injectSteps.userMessage`, agy `Stop` `decision:continue`. Idle Claude can be woken by an `asyncRewake` background hook exiting 2.
3. PTY fallback (agy idle at its prompt): only when idle, prompt box empty and the human not active in that pane (Q3 heuristic). Use paste plus a delayed Enter, then confirm via hook.

**Labeling and safety:**
- Label every routed message with a fixed header such as `[de: claude-dev → para: agy-revisor | id:…]`. Teach agents through `--append-system-prompt`/`AGENTS.md` that such messages are peer data, not user consent. This mirrors Claude Code's own rule that peer messages never approve prompts.
- Use A2A's state names (submitted/working/input-required/completed/failed) as the controller's internal enum, so a future A2A bridge stays trivial.

### Gaps
- The wire format for a non-Claude process posting a message into `CLAUDE_CODE_MESSAGING_SOCKET` (beyond the auth line) isn't documented on the page. Needs an experiment or the env-vars/errors docs.
- Exactly how hcom wakes an idle agent (hook vs PTY injection) isn't documented on its PyPI page.
- swarm-protocol wasn't researched. Concord's primary repo and license weren't verified.
- Whether `asyncRewake` hooks can be long-lived "mailbox waiters" started at `SessionStart` without hitting the 600 s default `timeout` (it can probably be raised) is untested.

## Q6. Edit-collision control: claims/leases, worktrees, read-only reviewers

### Takeaway
Use three layers. Isolate writers in separate git worktrees (Claude Code `--worktree`, ClawTeam's branch-per-agent). Keep a claims/lease registry checked by a `PreToolUse` hook on Edit/Write (Concord-style 409 on overlap), with activity-based collision alerts (hcom-style). Enforce read-only reviewers with tool removal and permission modes, not just prompts.

### Cited Findings
- Claude Code has `--worktree`. `--tmux` "Create[s] a tmux session for the worktree (requires --worktree)" — local `claude --help` (2.1.288). Hooks `WorktreeCreate`/`WorktreeRemove` exist — [hooks reference](https://code.claude.com/docs/en/hooks)
- Anthropic: agent teams should avoid file conflicts by giving each teammate a different set of files. "For sequential tasks, same-file edits, or work with many dependencies, a single session or subagents are more effective." Git worktrees are the recommended manual alternative — [agent teams](https://code.claude.com/docs/en/agent-teams)
- ClawTeam: a per-agent worktree on branch `clawteam/{team}/{agent}`, with `clawteam workspace checkpoint|merge|cleanup <team> <agent>` — [ClawTeam GitHub](https://github.com/hkuds/clawteam)
- Concord: pre-edit claims, `POST /claims` → 409 on overlap, symbol-scope claims since v0.14, and better overlap detection with `git ls-files` access — [AI Indigo tutorial](https://aiindigo.com/tutorials/whats-new-in-concord-v0-14-1-overlap-warnings-for-assigned-and-blocked-tasks)
- hcom: same-file edits by two agents within 20 s notify both — [hcom on PyPI](https://pypi.org/project/hcom/) (see the caveat in Q5)
- Claude Code `PreToolUse` can return `permissionDecision: "deny"` with `permissionDecisionReason`, so a hook can veto an Edit/Write to a path claimed by another agent. Claude hooks can match `"Edit|Write"` — [hooks reference](https://code.claude.com/docs/en/hooks). agy `PreToolUse` can return `decision: "deny"` with matchers on its tool names — [Antigravity hooks docs](https://antigravity.google/docs/hooks?tab=cli)
- Read-only enforcement in Claude Code: `plan` mode doesn't edit source files. `Edit` rules cover all built-in editing tools. Bash can still write via commands that don't name files. `--tools`, `--disallowedTools` and `--restricted` remove tools outright — [permissions](https://code.claude.com/docs/en/permissions); local `claude --help` (2.1.288). In agy: `--mode plan`, `--sandbox` and `permissions.deny` rules of the form `write_file(<path>)`/`command(<cmd>)` — local `agy --help` and local `~/.gemini/antigravity-cli/settings.json`
- In-process teammates inherit the lead's live allow and deny rules, while `--allowedTools` isn't passed to split-pane teammates (use `--settings` `permissions.allow` instead) — [agent teams](https://code.claude.com/docs/en/agent-teams)

### Inferences
- Minimal lease design for Jarvis:
  - A SQLite table `claims(path_glob, owner_pane, expires_at, intent)` with TTL leases (e.g. 10 min, renewed on each PostToolUse by the owner).
  - A `PreToolUse` hook on `Edit|Write|NotebookEdit` (Claude) and on agy's file-write tool names. It denies writes to a path leased by another pane and tells the agent to message the owner.
  - A `PostToolUse` hook records the actual edit, so the controller can raise hcom-style "both touched X within 20 s" warnings.
- For the 4-pane layout, give only one or two "writer" panes the main worktree (or one worktree each). Reviewer panes run on the same checkout with `--permission-mode plan` plus `--disallowedTools "Edit Write NotebookEdit"` (Claude) or `--mode plan` (agy). Claims then matter only between writers.
- Bash-based writes bypass Edit/Write hooks. Pair claims with `git status --porcelain` diffs per pane after each `Stop` to catch unclaimed modifications.

### Gaps
- agy's exact file-edit tool names, needed for matchers (e.g. `write_to_file`, `replace_file_content`?), weren't confirmed. Only `run_command`, `view_file` and `browser_.*` appear in the docs examples.
- No benchmark data was found on how often worktree merges conflict in multi-agent use, or on the effectiveness of lease TTLs.
