# Setup (`/wrap-it-up --setup`)

Goal: a saved, verified config entry for the current project, so a later wrap writes to
the right places without asking. Rerunning setup edits the existing entry; show the
current values as the defaults.

## 1. Discover before asking

Gather candidates read-only, in parallel where possible:

- **Project root and repos**: `git rev-parse --show-toplevel` here; repos the plan or
  recent sessions point at (a plan can live in one folder and its code in another).
- **Plan**: `plans/*/plan.md` under the project, the session's active plan, or a memory
  tool's to-do item that points at a plan.
- **Docs**: `docs/` and the root README; the project's handoff convention if one exists
  (for example a ledger file that already carries HANDOFF entries).
- **Trello**: `trelloReadWorkspace list`, then boards per workspace; search for a card
  named after the project. Look for a rules card on the board (often pinned at the top of
  the first list) and for an installed skill that owns the board's conventions.
- **Task Manager**: `list_projects`; `search_tasks` for the project name.
- **Calendar**: `list_calendars`; note each calendar's id, name and time zone.
- **Memory tool** (if one is installed, such as claude-mem's `work_state_read`): a to-do
  list matching the project.
- **Git policy**: default branch (`git symbolic-ref refs/remotes/origin/HEAD`), remote.

A missing connector or empty result is a finding to show, not a reason to stop.

## 2. Confirm with the user

Show what was found as a short list first, with your recommended pick for each, then
ask. Group questions (at most four per question dialog), each standing on its own:

1. Which task board(s): the found Trello board and card, a Task Manager project, both,
   or none. Name the board and the card or project in the option.
2. Which calendar holds this project's work blocks, and whether to auto-schedule open
   tasks (with working hours, default block length, and how many days ahead to look).
3. Plan folder, docs folder, handoff location, and work_state list: confirm or correct.
4. Push policy per repo (`current-branch`, `branch-if-default`, `commit-only`) and the
   confirmation policy (`deletions`, `all`, `none`).

Recommended defaults: `push: current-branch` for solo personal repos,
`branch-if-default` for shared repos; `confirm: deletions`; working hours 09:00-17:00;
60-minute blocks; 14-day window.

## 3. Verify, then save

Read back every id before saving: read the board and card, get the Task Manager project,
list one week of events on the calendar, check each path exists. Drop or re-ask anything
that fails. Show the final entry and save it only after the user's OK. Write to
`~/.config/wrap-it-up/config.json`, creating the folder if needed and keeping other
projects' entries unchanged.

## Schema

```json
{
  "version": 1,
  "projects": {
    "/abs/project/root": {
      "name": "ExampleApp",
      "repos": [{ "path": "/abs/repo", "push": "current-branch" }],
      "plan_dir": "/abs/plans/<plan-folder>",
      "docs_dir": "/abs/repo/docs",
      "handoff": { "dir": "/abs/plans/<plan-folder>/handoffs", "append_to": null },
      "boards": [
        { "type": "trello", "board_id": "ari:cloud:trello::board/...", "card_id": "ari:cloud:trello::card/...", "rules_skill": null, "rules_card": "https://trello.com/c/<rules card>" },
        { "type": "taskmanager", "project_id": "<id>" }
      ],
      "calendar": {
        "calendar_id": "<id>@group.calendar.google.com",
        "name": "Main calendar",
        "time_zone": "America/Los_Angeles",
        "event_tag": "[wrap:ExampleApp]",
        "title_prefix": "ExampleApp: ",
        "auto_schedule": true,
        "working_hours": "09:00-17:00",
        "block_minutes": 60,
        "window_days": 14
      },
      "work_state_list": "exampleapp-build",
      "confirm": "deletions"
    }
  }
}
```

Field notes:

- The key is the project's home folder, usually the plan folder when plans live in a
  shared hub such as `temp/plans`; `repos` and `plan_dir` let sessions started elsewhere
  find the entry too.
- `title_prefix`: optional text that starts every block title, matching the calendar's
  existing style (for example `ExampleApp: `).
- `push: commit-only` is the right policy for a repo with no remote.
- `handoff.append_to`: a file to append the handoff to instead of creating a new one
  (for projects that keep handoffs in a running ledger). Null means a new file in `dir`.
- `rules_skill`: an installed skill that owns the board's conventions; `rules_card`: a card
  that holds them. Either, both or neither may be set.
- `event_tag`: written into the description of every event this skill creates, so later
  runs can tell their own events from the user's. Events linked by task or card URL
  count as linked too.
- `card_id` is optional; when set, that card is the project's card (one card per project).
- Omit `calendar` or set `boards: []` for projects that use neither.
