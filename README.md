# Claude Skills

Free, ready-to-use skills for [Claude Code](https://docs.claude.com/en/docs/claude-code/overview)
and [claude.ai](https://claude.ai). Each one came out of real client and engineering work,
and has been fixed after it went wrong in practice.

A skill is a folder with a `SKILL.md` file. It teaches Claude how to do one job well: what to
do, in what order, what to avoid, and when to stop and ask. Install it once and call it by
name, for example `/pimp-my-plan`.

More skills will be added over time. Watch or star the repo to see new ones.

## The skills

| Skill | What it does | Needs |
|---|---|---|
| [daily-chrome-tabs](skills/daily-chrome-tabs/) (`/daily-break-down` + `/daily-set-up`) | A pair of skills, installed together. At night, saves every open tab across your Chrome profiles to a private links doc and closes them, leaving one Google tab per profile. In the morning, reopens every link in its own profile, checks each one opened, then clears the doc and keeps a dated backup. Never force-closes a page with unsaved changes. `/daily-set-up --setup` asks which Chrome profiles to manage. | **macOS only** (not Windows or Linux), Google Chrome, Claude Code, `/usr/bin/python3` 3.9+ |
| [get-er-done](skills/get-er-done/) | Runs a finished plan end to end with Claude as the manager. It first checks the plan for decisions, logins and manual steps and asks you about them as multiple choice in one sitting. Then it delegates every phase to subagents, side by side in worktrees or back to back, answers their questions, and calls you back only for steps that need you in person. | Claude Code with subagents, a plan folder ([AgentKit](https://agentkit.best) `ak-plan` format); optional Claude mobile app for push notifications |
| [good-morning](skills/good-morning/) | Starts your day in a repo: pulls it, then reads your email, calendars, task app, Slack, CRMs and every other channel you set up, read-only, and briefs you on what is due, overdue and waiting on you, with project status and a plan of attack. `--setup` interviews you to write the config. | Claude Code; optional connectors (Gmail, Calendar, Trello, Slack…), `gh`, [Claude in Chrome](https://claude.com/chrome) for apps with no connector |
| [pimp-my-plan](skills/pimp-my-plan/) | Reviews an implementation plan phase by phase and writes down exactly which skill, subagent, MCP tool, or CLI to use at each step, so the agent that builds it never has to guess. | Claude Code, [AgentKit](https://agentkit.best) (`ak` CLI, `ak-plan`, `ak-cook`) |
| [wrap-it-up](skills/wrap-it-up/) | Ends a work session cleanly. Syncs your Trello or Task Manager board and Google Calendar with what was really done: it moves future blocks for finished work back to today, deletes obsolete ones and schedules open tasks. It also updates the plan and docs, records bugs and ideas it noticed, writes a handoff whose first step is to confirm those findings with you, sweeps staged files for secrets, then commits, pushes and reports. `/wrap-it-up --setup` confirms which board, calendar, plan and repos to use. | Claude Code, git; optional Trello, Task Manager and Google Calendar connectors, `gitleaks` |
| [zoom-gather-analytics](skills/zoom-gather-analytics/) | On a Zoom call where a client has granted Remote Control, drives the client's own browser to export their analytics (CRM, LinkedIn, Facebook, Instagram, TikTok, Google Business Profile, Search Console, GA4, newsletter) and delivers each file to your upload form, or by email from the client's own email to your address. | [Claude in Chrome](https://claude.com/chrome), Zoom web client, an upload form or an email address of your own |

Each skill's folder has its own README with the full details: purpose, how it works,
setup, usage, and safety rules.

## Install

### Claude Code

Copy a skill folder into your skills directory. User level makes it available in every
project; project level keeps it to one repository.

```bash
git clone https://github.com/TheOnlyDustin/claude-skills.git
cp -R claude-skills/skills/pimp-my-plan ~/.claude/skills/        # every project
# or
cp -R claude-skills/skills/pimp-my-plan your-project/.claude/skills/   # one project
```

Start a new Claude Code session, then run `/pimp-my-plan`. Claude also picks a skill
on its own when your request matches the skill's description.

`get-er-done` only runs when you type `/get-er-done`, because a run can launch many
subagents. Its `SKILL.md` names the model the main agent runs on; change that line if you
don't have access to it (see [its README](skills/get-er-done/)). It is also published as
`get-er-done.zip` on the [Releases](https://github.com/TheOnlyDustin/claude-skills/releases)
page: unzip it into your skills directory.

`good-morning` also only runs when you type `/good-morning`, inside the repo
you want briefed. Its first run creates a git-ignored `morning-ritual.md` in that repo, so
each repo has its own setup. If you have a Claude Code command with the same name in
`~/.claude/commands/`, remove or move it after installing so the two don't collide.

`wrap-it-up` commits, pushes and edits your board and calendar, so run
`/wrap-it-up --setup` once in each project first. Setup saves which board, calendar, plan
and repos to use in `~/.config/wrap-it-up/config.json`, outside your repos. Until a project
is set up, a wrap stops and offers setup instead of guessing. See
[its README](skills/wrap-it-up/).

`daily-chrome-tabs` is a bundle of two skills that share one helper script, so don't copy
its folder by hand. Run its installer, which checks your Mac, installs both skills and the
helper. Then run `/daily-set-up --setup` in a new Claude Code session to choose your Chrome profiles:

```bash
cd claude-skills/skills/daily-chrome-tabs && ./install.sh
```

It is also published as `daily-chrome-tabs.zip` on the
[Releases](https://github.com/TheOnlyDustin/claude-skills/releases) page: unzip it and run
`./install.sh`. It works only in Claude Code on macOS with Google Chrome, not on claude.ai,
Windows or Linux. See [its README](skills/daily-chrome-tabs/).

### claude.ai (and the Claude in Chrome extension)

Zip the skill folder, so the zip holds the folder itself rather than only its contents:

```bash
cd claude-skills/skills && zip -r zoom-gather-analytics.zip zoom-gather-analytics
```

`zoom-gather-analytics` is also published as `zoom-gather-analytics.zip` on the
[Releases](https://github.com/TheOnlyDustin/claude-skills/releases) page. Before uploading, unzip it and set
`FORM_LINK` or `DELIVERY_EMAIL` in its `SKILL.md` (see [its README](skills/zoom-gather-analytics/)), then zip the
folder again.

Then upload it in **Settings → Capabilities → Skills**. Skills uploaded to your account
also sync to Claude Code on the computers you sign in from. (Not for `daily-chrome-tabs`:
it must be installed with its `install.sh` on the Mac that runs Chrome. Not for
`get-er-done` either: it needs Claude Code's subagents.)

## Customizing

Skills are plain Markdown. Open `SKILL.md`, change what doesn't fit how you work, and
reinstall. A skill's README lists anything you must set before first use, such as the
form link or delivery email in `zoom-gather-analytics`.

## Contributing

Issues and pull requests are welcome: bug reports from real runs, clearer wording, or
fixes for platforms whose menus have moved. Please describe what happened and what you
expected, and keep changes focused on one skill.

## License

[MIT](LICENSE). Use, change, and share these skills freely, including commercially. Keep
the copyright notice.
