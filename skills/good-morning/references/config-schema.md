# `morning-ritual.md` schema

`morning-ritual.md` lives at the git root of the repo you run `/good-morning` in. It is
YAML front matter followed by a free-text body. It holds personal email addresses and IDs,
so it is git-ignored and never committed.

Safe to edit by hand. Re-run `/good-morning --setup` to change it with guided questions.
A filled-in example with fictional data is in
[morning-ritual-template.md](morning-ritual-template.md).

## Front matter

Every field is optional unless marked required. "Step" names the brief step in `SKILL.md`
that reads the field.

| Field | Type | Default | Step | Meaning |
|---|---|---|---|---|
| `schema_version` | int | missing = legacy | all | `1` for this schema. A missing value means a legacy file; it is still valid (see below). |
| `project_name` | string | **required** | all | Used in email search, calendar filtering and the brief title. Empty means setup runs in update mode. |
| `repo_url` | string | from `git remote` | 7 | Link target for PRs, issues and commits. |
| `default_branch` | string | `main` | 1 | The brief says whether you are on it. |
| `git.pull` | bool | `true` | 1 | Only an explicit `false` turns the pull off. The pull is always `--ff-only`. |
| `people[]` | list | `[]` | 3, 5, 6, 7 | You first (`role: me`), then everyone whose messages matter. |
| `people[].name` | string | | | Display name. |
| `people[].role` | string | | | `me`, `manager`, `co-worker`, `client`, `partner`, or any label. |
| `people[].emails` | list | `[]` | 3 | Addresses to match. Your own addresses are not searched as senders (they would match all your sent mail). |
| `people[].github` | string | | 7 | Handle used to mark their commits and PRs. |
| `people[].slack` | string | | 6 | Handle or member ID. |
| `people[].priority` | `high` \| `normal` | `normal` | all | `high` people surface first in every section. |
| `email.client` | `gmail` \| `outlook` \| `other` \| `none` | `none` | 3 | Which mailbox to search. |
| `email.query` | string | built | 3 | Search query in the client's own syntax. Empty = built from `people[].emails` (excluding `me`) and `project_name`. |
| `email.lookback_days` | int | `3` | 3 | Minimum window. The real window is the larger of this and the days since `last_run`, capped at 14. |
| `email.ignore` | list | `[]` | 3 | Addresses or aliases to drop, e.g. your own test aliases. |
| `email.access`, `email.access_detail` | | `auto` | 2 | See "Access" below. |
| `calendars[]` | list | `[]` | 4 | Every calendar to read. |
| `calendars[].provider` | `google` \| `outlook` \| `other` | `google` | 4 | |
| `calendars[].name` | string | | 4 | Display name. |
| `calendars[].id` | string | `primary` | 4 | Calendar ID. |
| `calendars[].keyword_filters` | list | `[]` | 4 | On a shared calendar, keep only events matching these, `project_name`, or a person. Empty on a project-only calendar = keep everything. |
| `calendars[].access`, `.access_detail` | | `auto` | 2 | See "Access". |
| `task_app.type` | `trello` \| `monday` \| `asana` \| `jira` \| `linear` \| `github-issues` \| `task-manager` \| `other` \| `none` | `none` | 5 | |
| `task_app.url` | string | | 5 | Board or project URL; shown under Skipped if it cannot be read. |
| `task_app.board_or_project_id` | string | | 5 | ID the connector needs. `all` (task-manager) = every active project. |
| `task_app.lists_to_watch` | list | `[]` | 5 | Lists, sections or statuses. Empty = all. |
| `task_app.access`, `.access_detail` | | `auto` | 2 | See "Access". |
| `inbound_channels[]` | list | `[]` | 6 | Every other place a request can arrive. |
| `inbound_channels[].type` | `slack` \| `teams` \| `discord` \| `crm` \| `helpdesk` \| `sms` \| `other` | | 6 | |
| `inbound_channels[].name` | string | | 6 | Display name, e.g. "GoHighLevel". |
| `inbound_channels[].workspace_or_url` | string | | 6 | Workspace name or the app URL. |
| `inbound_channels[].watch` | list | `[]` | 6 | Channels, DMs, pipelines, inboxes. |
| `inbound_channels[].needs` | list | `[]` | 6 | What to pull, e.g. "unanswered DMs", "deals with an overdue next step". Empty = "messages and requests waiting on me". |
| `inbound_channels[].access`, `.access_detail` | | `auto` | 2 | See "Access". |
| `extra_checks` | list of strings | `[]` | 8 | Free text, e.g. "Vercel deploy status". |
| `project_status.open_prs` | bool | `true` | 7 | Open PRs by you or waiting on your review. |
| `project_status.open_issues` | bool | `true` | 7 | Open issues assigned to you. |
| `project_status.plans_dir` | string | `plans` | 7 | Plans whose `plan.md` status is not completed. `""` skips. |
| `commits.count` | int | `10` | 7 | Commits listed. |
| `horizon_days` | int | `7` | 4, 5 | How far ahead "On the horizon" looks. |
| `timezone` | IANA name | system | all | "Today" is computed in this zone. |
| `last_run` | ISO-8601 with offset | `""` | 3, 6, finish | Written by the brief only when every source was checked. |

## Access

`access` says how the agent reads a source; `access_detail` says where.

| `access` | Meaning | `access_detail` example |
|---|---|---|
| `auto` (or missing) | Resolve at run time. | `""` |
| `mcp` | An MCP connector or deferred MCP tool. | `mcp__claude_ai_Slack__` (tool prefix) |
| `cli` | An installed CLI or API the session can call. | `gh issue list` |
| `browser` | Browser control (e.g. Claude in Chrome), read-only. | `https://app.example-crm.com/pipeline` |

A recorded value is a hint, not a lock. Each run tries it first; if it fails the run falls
back in the order MCP → CLI/API → browser. A source that no path can reach is listed under
"Skipped" with its URL and the reason.

## Body

```markdown
# Morning Ritual – <project_name>

## Notes for the agent
- Free text the brief reads every run: aliases to ignore, automated senders to treat as FYI,
  boards not to confuse with others, work on hold.
```

Setup preserves the "Notes for the agent" section byte for byte.

## Legacy files

Files without `schema_version` are legacy and still valid. Read them with these rules;
setup rewrites them into the new shape only after you confirm the preview.

| Legacy | Read as |
|---|---|
| `gmail: {query, lookback_days}` | `email: {client: gmail, query, lookback_days}` |
| `calendar: {name, id, keyword_filters}` | `calendars: [{provider: google, name, id, keyword_filters}]` |
| missing `git` / `git.pull` | `git.pull: true` |
| `task_app.type: ghl` | `task_app.type: other`, `access: browser`, `access_detail: task_app.url` |
| missing `inbound_channels`, `extra_checks`, `project_status` | empty / defaults |
| missing `people[].priority` | `normal` |

Notes in the body still apply. For example, a note saying "also check the primary calendar"
adds `primary` to the calendars read, and a note listing aliases to ignore acts like
`email.ignore`.
