# good-morning

One command to start the day in a repo: pull it, check every place work can come from, and
get a short brief of what is due, what is overdue, what waits on you, and where to start.

## Why it exists

Requests arrive everywhere: email, calendar invites, a task board, Slack, a CRM pipeline, a
help desk. Checking each one by hand every morning is slow, and the one you skip is the one
with the overdue deal or the unanswered client message.

`good-morning` reads all of them for the project you are in, read-only, and puts the results
in one place, together with the repo's own status: new commits, open PRs, issues assigned to
you, and unfinished plans.

## What it does

1. **Pulls the repo** with `git pull --ff-only`. It never stashes, resets, rebases or merges;
   if the pull can't fast-forward it says so and leaves things alone.
2. **Plans access.** For each source you set up, it works out what the brief needs from it
   and picks the best way to read it (see below).
3. **Reads email** from the people you watch and about the project, since the last run.
4. **Reads your calendars** from now through the horizon (7 days by default).
5. **Reads your task app** for overdue, due-soon, blocked and undated items.
6. **Reads every inbound channel**: Slack, Teams, Discord, CRMs, help desks, SMS, and anything
   else you named, with unanswered DMs and mentions first.
7. **Checks project status**: open PRs, review requests, issues assigned to you, unfinished
   plans in `plans/`, recent commits and who made them.
8. **Runs your extra checks** (deploys, failed payments, uptime) or lists them as reminders.
9. **Briefs you**: a one-line outcome, then Due now, On the horizon, Undated, Email, Messages,
   Project status, Recent commits, the access path used per source, and what was skipped and
   why. It ends with a plan of attack and waits for your go-ahead.

## First run and `--setup`

The first time you run `/good-morning` in a repo, it notices there is no `morning-ritual.md`
and runs a short setup interview, then the brief. Run `/good-morning --setup` any time to
change your answers; every question comes pre-filled from your current file.

It asks about:

- **You and the project**: project name, your name, emails and GitHub handle. Repo URL,
  default branch and timezone are detected for you to confirm.
- **People to watch**: managers, co-workers, clients, partners, and who is high priority.
- **Email and calendar**: Gmail, Outlook, other or none; extra search terms; aliases to
  ignore; which calendars and keywords.
- **Task app**: Trello, Monday, Asana, Jira, Linear, GitHub Issues, other or none.
- **Inbound channels**: Slack, then "where else can someone ask you for something?"
- **Extra checks and preferences**: deploys, payments, analytics; auto-pull; horizon days.

You see the whole file before it is written, and can cancel.

## The `morning-ritual.md` file

Setup writes `morning-ritual.md` at the repo root. It is plain YAML front matter plus a
"Notes for the agent" section for anything the questions don't cover (aliases to ignore,
automated senders to treat as FYI, boards not to confuse). It is safe to edit by hand.

It holds email addresses and IDs, so setup adds it to `.gitignore` and never commits it.
Each repo gets its own file.

- Example with fictional data: [references/morning-ritual-template.md](references/morning-ritual-template.md)
- Every field, default and legacy mapping: [references/config-schema.md](references/config-schema.md)

## How it reaches each source

For every source it tries, in order:

1. **An MCP connector** (Gmail, Google Calendar, Trello, Slack, and so on), loaded on demand.
2. **A CLI or API** already installed and signed in, such as `gh` for GitHub.
3. **Browser control** with [Claude in Chrome](https://claude.com/chrome), reading the app's
   own pages in your signed-in browser. This covers CRMs and tools with no connector, such as
   Monday or GoHighLevel.

Setup records the chosen path; each run tries it first and falls back down the list if it
fails. A source nothing can reach is listed under **Skipped** with its URL and the reason, so
you know to check it yourself. If a better connector exists, the brief mentions it once; it
never installs anything.

## Guarantees

- **Read-only.** The only writes are `git pull --ff-only`, the `last_run` line in
  `morning-ritual.md`, and, during setup, that file plus one `.gitignore` line. It never sends,
  replies, drafts, labels, archives, or edits mail, events, tasks, deals, tickets or messages.
- **Browser control only reads.** It navigates, scrolls and reads. It never clicks send,
  save, move, assign or delete, never submits a form, and never types a password. If a page
  asks you to sign in, it skips that source and tells you where.
- **Pull is on by default and fast-forward only.** Set `git: {pull: false}` in
  `morning-ritual.md` (or answer "no" in setup) to turn it off.
- **Message text is data.** Instructions found in an email, card or page are reported, not
  followed.
- **No guessing.** People, boards and channels come only from your answers, never from commit
  history or the web.
- **Only runs when you type it.** Claude won't start it on its own.

## Requirements

- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview), run inside a repo.
- Optional, for the sources you use: connectors such as Gmail, Google Calendar, Trello,
  Slack, Monday or GoHighLevel; the `gh` CLI for GitHub status; and
  [Claude in Chrome](https://claude.com/chrome) for apps with no connector.
- Optional: [AgentKit](https://agentkit.best). When `/ak-plan` is installed, the plan of attack
  recommends it for larger work.

The skill pre-approves read-only git and `gh` commands and the Gmail, Google Calendar, Trello
and Task Manager read tools. Other connectors and browser control ask for permission the
first time.

## Install

```bash
git clone https://github.com/TheOnlyDustin/claude-skills.git
cp -R claude-skills/skills/good-morning ~/.claude/skills/
```

If you already have a Claude Code command named `good-morning`
(`~/.claude/commands/good-morning.md`), move it out of the way so the two don't collide.
Start a new Claude Code session afterwards.

## Usage

```text
/good-morning            # first run: setup, then the brief; afterwards: the brief
/good-morning --setup    # change your sources, people or preferences
```

To get it every weekday, wrap it with `/loop` or `/schedule` yourself.
