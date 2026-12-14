# Handoff template

After the "Start here" block below, the handoff has these sections: Mission and current
status; Scope and guardrails; Current state (branch, HEAD, changed files); Decisions and
rationale; Work performed; Verification; Open risks and blockers; Exact next actions;
Source pointers. A section with nothing trustworthy says `Not captured in this session`.
Redact secrets, tokens, private URLs and personal data. If a handoff skill with its own
format is installed, its format can replace this list; keep the additions below. Write to `handoff.dir/handoff-<YYMMDD-HHmm>.md`, or append to
`handoff.append_to` under a `## HANDOFF <date> <time> <zone>` heading.

Write it after boards and calendar are reconciled, so it describes their final state, and
before the commit, so it is included.

## Required additions

Put this block at the top of the handoff:

```markdown
## Start here (next agent)

1. Read this handoff and verify "Current state" against the repo before acting.
2. The findings below are already recorded in the plan and on the board. Before any
   other work, confirm with the user what to do about each one:
   - **Bugs and issues**: propose fixing them now, first, unless the user says otherwise
     or a finding is blocked. Confirm the order.
   - **Improvement ideas**: ask whether each goes in now (added to the current plan and
     round) or waits until the current plan is finished and the version released, then
     starts the next round.
   - Anything the user drops: mark it dropped with the reason, on the plan and the board.
3. Apply the answers: add "now" items to the plan's phases and the board's current round
   (that answer is the approval the board rules ask for), keep "later" items in the
   board's Ideas, then continue with the First safe step (or the first "now" fix).

### Findings from <date>
| # | Type | Finding | Seen where | Severity guess | Recorded at |
|---|---|---|---|---|---|
| 1 | bug / issue / improvement | one line | file:line, log, check name | high / medium / low | plan section, card checklist item |
```

The "Exact next actions" section's first item is the findings decisions; the second,
marked `**First safe step**`, is the first piece of real work.

Also include, inside the matching sections:

- **Current state**: board card and task URLs with their column or status, and the next
  scheduled calendar blocks (time, zone, title).
- **Verification**: what was verified this session and what still needs a live check.
- **Source pointers**: plan path, this handoff's path, config entry name.

## Resume line for the report

Give the user one line to paste into the next session, for example:

`Read <handoff path>, confirm the findings with me first, then continue <plan path>.`

When the project has a usual resume command (such as a plan-runner command), use it with
the handoff path.
