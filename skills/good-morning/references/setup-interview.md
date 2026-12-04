# Setup interview

Writes `morning-ritual.md` so the daily brief never misses a channel. Schema:
[config-schema.md](config-schema.md). Example: [morning-ritual-template.md](morning-ritual-template.md).

## When setup runs

| Situation | What to do |
|---|---|
| The command was typed with `--setup` | Run setup (update mode if the file exists), then ask "Run the brief now?" |
| No `morning-ritual.md` at the git root or in the main worktree | Say "No morning-ritual.md yet, running setup first", run setup, then run the brief. |
| File exists but its front matter does not parse, or `project_name` is empty | Say why, run setup in update mode, then run the brief. |
| Not a git repo | Setup still works. The file goes in the current directory; skip the `.gitignore` step and say so. |

## Rules for the whole interview

- Ask through `AskUserQuestion`, at most 4 questions per round. Free-text answers come in
  through "Other". Each question must make sense on its own.
- **Headless fallback:** if `AskUserQuestion` is not available, send the same round as a
  numbered list in one message and wait for the reply.
- **Update mode:** pre-fill every answer from the existing file (legacy keys read through the
  legacy table in `config-schema.md`). Offer "Keep as is" as the first option. Keep
  `## Notes for the agent` and `last_run` exactly as they are.
- **Detect, don't guess.** Before round 1, detect and show:
  `repo_url` (`git remote get-url origin`), `default_branch`
  (`git symbolic-ref --short refs/remotes/origin/HEAD`, minus `origin/`; else `main`),
  `timezone` (system), and `git config user.name` / `user.email` offered as "you".
  Never infer co-workers, clients, boards or calendars from commit history, CLAUDE.md or the web.
- Writes allowed during setup: `morning-ritual.md` and one line in `.gitignore`. Nothing else;
  no mail, calendar, task or chat writes.

## Rounds

1. **You and the project.** Project name. Your name, role and email addresses (confirm the
   detected ones; add others). Your GitHub handle. Confirm repo URL, default branch, timezone.
2. **People to watch.** "Who can ask you for something on this project? Managers, co-workers,
   clients, partners." For each person: name, role, email addresses, Slack handle (optional),
   high priority or not. Repeat with "Anyone else?" until the user says done.
3. **Email and calendar.** Email client: Gmail, Outlook, other, none. Extra search terms
   (product names, company names). Addresses or aliases to ignore. Lookback days (default 3).
   Which calendars to read (default: primary) and keywords to keep events by when a calendar
   is shared with other work.
4. **Task app.** Trello, Monday, Asana, Jira, Linear, GitHub Issues, other, none. Board or
   project URL. Lists, sections or statuses to watch (empty = all).
5. **Inbound channels.** "Do you use Slack for this project?" Then "Where else can someone ask
   you for something?" Offer: Microsoft Teams, Discord, a CRM (HubSpot, GoHighLevel,
   Salesforce, Monday CRM), a help desk (Zendesk, Intercom, Help Scout), SMS, client portal,
   other. For each: display name, URL or workspace, what to watch (channels, DMs, pipelines,
   inboxes).
6. **Extra checks and preferences.** Anything else to check each morning (deploys, failed
   payments, analytics, uptime). Pull the repo every morning (default yes; `--ff-only`, never
   stash or reset). Horizon days (default 7). Commits to list (default 10).

For every source (email, task app, each inbound channel), propose its `needs`, the data the
brief should pull from it, and let the user confirm or edit. Defaults:

| Source | Default needs |
|---|---|
| Email | threads from watched people waiting on my reply; deadlines |
| Task app | items overdue, due within the horizon, or blocked; open undated items in watched lists |
| Chat (Slack, Teams, Discord) | unanswered DMs and @mentions; messages from watched people |
| CRM | deals or contacts with an overdue next step; unread conversations; tasks assigned to me |
| Help desk | open tickets assigned to me; tickets waiting on me |
| SMS / other | unread messages from watched people |

## Access resolution

Run this after the answers, for every source: email, each calendar, the task app, each inbound
channel, and each extra check.

1. **MCP connector.** One batched `ToolSearch` over all source names (for example
   `gmail calendar trello slack hubspot`). Pick only read tools that cover the source's
   `needs`: search, list, get, read. Never record a send, create, update or delete tool.
2. **CLI / API.** If no connector covers it, check for an installed CLI with `command -v`
   (for example `gh` for GitHub Issues, `vercel` for deploy status). Record the read-only
   command.
3. **Browser control.** If neither works and a browser tool is available (Claude in Chrome),
   ask the user for the page URL that shows the needed data (inbox, pipeline, board view) and
   whether they are signed in there. Do one read-only test load in a new tab: navigate, read
   the page text, close the tab. If the page asks for sign-in, say "sign in at <url>" and do
   not type credentials.
4. **Record** the winner as `access` + `access_detail`. If nothing works, keep the entry with
   `access: auto`, tell the user what to connect, and note that the brief will list it under
   Skipped with its URL. If a better connector exists but is not installed, mention it once;
   never install anything.

GitHub Issues and project status default to `cli` with `gh` when `gh auth status` succeeds.

## Preview and write

1. Show the complete file (front matter and body) as a preview, with a short table of
   source → access path → detail, so the user can override any path.
2. Ask one question: "Write this to `<path>/morning-ritual.md`?" with options
   **Write it**, **Change something**, **Cancel**. On Cancel, write nothing and stop.
3. Write the file. In update mode replace only the front matter and keep the body; rewrite
   legacy keys into the new shape (`schema_version: 1`) only because the user confirmed this
   preview.
4. Git ignore: if `git check-ignore -q morning-ritual.md` fails, append the line
   `morning-ritual.md` to `.gitignore` at the git root (create it if missing). Never `git add`
   or commit either file.
5. Say what was written and where, and that the file is safe to edit by hand.
