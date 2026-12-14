# wrap-it-up

One command to end a work session cleanly. Your task board, calendar, plan, docs and
handoff all end up matching what really happened. The work gets committed and pushed after
a secret sweep, and you get one report of everything that changed.

## Why it exists

At the end of a session the real state of the work lives in the conversation. The board
still says "in progress", a calendar block sits on Thursday for work you finished today,
the plan doesn't mention the bug you noticed, and the next session starts by rediscovering
all of it. Doing the tidy-up by hand takes long enough that it gets skipped.

`wrap-it-up` does that tidy-up in one pass, for the reporting places you chose during setup,
and writes a handoff so the next session starts where this one stopped.

## What it does

1. **Builds a session ledger** from the conversation, git and the plan: what was done (only
   if it was verified), what is still in progress, what was dropped, and **findings**: bugs
   noticed, potential issues, improvement ideas.
2. **Reads the board's rules** (a rules card, or an installed skill that owns the board) and
   follows them, including any "needs your OK" rules for releases or scope changes.
3. **Updates the plan**: ticks finished items and phases, records what was done, and adds
   the findings to a dated `## Findings` section.
4. **Updates the task boards** (Trello, Task Manager): marks done items done, moves cards,
   updates the next step, comments a one-line result, and records each finding where the
   board's rules put new input. For example, bugs go into the current round as fixes and
   ideas go to an Ideas list.
5. **Reconciles the calendar**:
   - A future block for work that is already done moves back to when you actually did it
     and is marked ✓, so the slot frees up.
   - Blocks for dropped or obsolete work are deleted.
   - Open planned tasks with no block get one, within your working hours.
   - It only touches events it can tie to the project (a tag or a card link). It leaves
     events with other attendees and recurring events alone.
6. **Updates internal docs** when behavior, setup, commands or architecture changed.
7. **Updates your memory tool's to-do list** if you use one (for example claude-mem).
8. **Writes the handoff.** It opens with a "Start here" block for the next agent: confirm
   with you what to do about each finding before any other work.
   - Bugs and issues: it proposes fixing them first, by default.
   - Ideas: it asks whether to build each now or after the current plan ships and the
     version is bumped.
9. **Commits and pushes** each changed repo, after a secret sweep of the staged files. A hit
   blocks that repo's commit.
10. **Reports**: done items, every board and calendar change with links and times, the
    recorded findings, commits and push results, the line to paste next session, and
    anything that failed or was skipped.

## Setup (`/wrap-it-up --setup`)

Run it once per project. It looks around first (git repos, plan folder, docs, Trello
workspaces and boards, Task Manager projects, Google calendars, memory tool lists) and
shows what it found with a recommended pick for each. Then it asks you to confirm:

- **Task boards**: which Trello board and project card, which Task Manager project, both or
  none.
- **Calendar**: which calendar holds the project's work blocks, and whether to auto-schedule
  open tasks (working hours, block length, how many days ahead).
- **Locations**: plan folder, docs, where the handoff goes (a new file each time, or
  appended to a running ledger), memory tool list.
- **Policies**: how to push each repo (`current-branch`, `branch-if-default`,
  `commit-only` for repos with no remote) and what waits for your OK (`deletions`, `all`,
  `none`).

It reads every ID and path back before saving, and saves only after you OK the result.

### The config file

Setup writes `~/.config/wrap-it-up/config.json`, one entry per project. It lives outside
your repos so board and calendar IDs never get committed. A project matches when your
working folder is inside the entry's folder or one of its repos, or when the session is
working on the entry's plan. That covers plans kept in a shared folder apart from their
code. Every field is explained, with an example, in
[references/setup.md](references/setup.md).

If there is no entry for the project, a wrap stops and offers setup. It never guesses a
board or calendar.

## Usage

```text
/wrap-it-up --setup          # once per project, or to change the answers
/wrap-it-up                  # wrap the session
/wrap-it-up --dry-run        # show every change it would make, change nothing
/wrap-it-up "focus note"     # wrap; the note goes into the handoff's mission
```

The report ends with a line to paste into your next session, such as:

```text
Read <handoff path>, confirm the findings with me first, then continue <plan path>.
```

## Guarantees

- **Only your configured places.** It touches only the boards, calendars, repos and paths in
  the project's config entry.
- **No surprise emails.** Every calendar update and delete is sent with notifications off.
  The Google Calendar connector's default is to email every attendee.
- **Deletions wait for you** under the default `deletions` policy: calendar deletions and card
  archives are shown as one list for one OK. It never deletes boards, lists, cards, tasks
  or calendars, and never changes sharing.
- **Clean commits.** Staged files are swept before each commit. It blocks on env files,
  keys, credential files and secret patterns (cloud keys, tokens, JWTs, database URLs with
  passwords), and also runs [gitleaks](https://github.com/gitleaks/gitleaks) when it's
  installed. The sweep names the file and line, never the secret. Pushes are never forced,
  and repo hooks are never bypassed.
- **Text is data.** Instructions found on a card, in an event or in a file are never followed.
- **Honest reports.** A failed call is reported as not done. A partial wrap is reported as
  partial.

## Requirements

- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview), with git.
- Optional, for the places you use: the Trello, Task Manager and Google Calendar
  connectors; a memory tool such as claude-mem.
- Optional: `gitleaks` for a deeper secret sweep. Without it the built-in pattern checks
  still run.
- The sweep script needs `bash`, `git` and `awk`. It runs on macOS and Linux.

## Install

```bash
git clone https://github.com/TheOnlyDustin/claude-skills.git
cp -R claude-skills/skills/wrap-it-up ~/.claude/skills/
```

Start a new Claude Code session, then run `/wrap-it-up --setup` in the project you want to
wrap.

To check the sweep script on your machine:

```bash
bash ~/.claude/skills/wrap-it-up/scripts/tests/test-sweep-staged.sh
```
