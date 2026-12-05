# get-er-done

Runs a finished plan from start to end with Claude acting as the manager: it asks you
everything it needs up front, then hands every piece of work to subagents and keeps them
moving until the plan is verified done.

## Why it exists

`ak-cook` builds a plan inside the session you typed it in. On a long plan that session
fills up with source files, logs and test output, and it stops to ask you things at
unpredictable moments, sometimes hours in.

`get-er-done` changes both. The main agent never does the work itself, so its context
lasts the whole plan and stays on goals, decisions and the state of each worker. And it
finds the questions, logins and manual steps before the build starts, so you answer them
in one sitting and then leave.

You are the Owner. The main agent is the CEO and reports only to you.

## What it does

1. **Asks you to stay close.** Its first message tells you to hang out for a few
   minutes while it checks the plan for open questions.
2. **Reviews the plan for blockers.** One or two reviewer subagents read the plan and
   the code it targets. They report decisions only you should make, every login or
   permission the work needs, steps that need you in person, and which phases depend on
   which.
3. **Asks you once, as multiple choice.** Each question has two to four options and a
   recommendation, and the reasoning is written out before the question appears.
   - **Decisions**: money, legal exposure, anything destructive or published, product
     direction.
   - **Delivery**: a pull request per phase, one pull request, or local commits only.
     Skipped when the plan already says.
   - **Logins and permissions**: one question per service. Open the page (Meta Business
     Suite, for example), sign in, leave it open, come back and pick "Done". Or grant
     permission now and sign in when called. Or skip that service.
   - **Manual steps**: it tells you what it will need you for later and roughly when.
4. **Delegates the plan.** Independent phases run side by side, each in its own git
   worktree or pull request. Phases that depend on each other run back to back, and the
   next one starts only after a second agent has checked the first one's evidence.
5. **Keeps workers moving.** Subagents cannot reach you, so they return questions to
   the CEO. It answers from the plan and your recorded decisions, and brings you only
   what is yours to decide.
6. **Calls you back for manual steps.** When one comes due it asks "Are you ready to
   proceed with the manual steps that I need you for?" With the Claude mobile app
   installed, that question arrives as a push notification.
7. **Reports.** A few lines at the end of each wave, and a final report that leads with
   the outcome and lists every decision it made on your behalf.

## How it chooses workers

The CEO has full discretion over how many subagents to run, which type, and which model
and effort each one gets. `SKILL.md` gives it starting points: a stronger model at higher
effort for reviews, architecture, hard bugs and risky changes; a cheaper one for routine
edits, docs and lookups. An agent other than the builder checks each phase.

## Guarantees

- **Your answer covers what the question named, nothing more.** A new service, a broader
  action or a different delivery route gets a new question.
- **A skipped question is never a yes.** The decision stays open and the work behind it
  waits.
- **No credentials in chat, briefs or files.** You sign in or run the privileged command;
  workers use the result and never type a password.
- **The plan's own gates win.** If the plan says to stop for a review or an Owner step
  before some action, that holds every time, even when it costs speed.
- **A run can be picked up again.** It keeps a short ledger in the plan's `reports/`
  folder: your answers, each worker it dispatched, each result, each decision it made.
  After a restart or a long wait, run the same command again and it resumes from there.
- **Honest end states.** Done means verified with evidence. A wait nobody can shorten
  (an overnight test, a week-long soak) is reported as paused, with the command to
  resume. Anything else is reported as incomplete.

## Requirements

- Claude Code, with subagents available
- A written plan: a folder with `plan.md` and `phase-*.md` files. It is built for
  [AgentKit](https://agentkit.best) `ak-plan` plans and uses the `ak` CLI, `ak-plan` and
  `ak-cook` when they are installed.
- Access to the model named in `SKILL.md` (see Customizing)
- Optional: the Claude mobile app, for push notifications when it needs you

It does not run on claude.ai, which has no subagents.

## Usage

```text
/get-er-done plans/261105-2113-v1-paid-launch/plan.md
/get-er-done            # uses the session's active plan
```

It only starts when you type the command. Claude will not pick it on its own, because a
run can launch many subagents and use a lot of tokens.

The intended flow is `/ak-plan` → (`/pimp-my-plan`) → `/get-er-done`. To write or rework
a plan use `/ak-plan`; for a small change you want built in the current session use
`/ak-cook`.

## Customizing

- **Main model.** The `model: fable` line in the `SKILL.md` frontmatter sets the model
  for the CEO. Change it to a model you have access to, or delete the line to use
  whatever your session is on.
- **Worker models.** The table under "Staffing authority" in `SKILL.md` is the guide the
  CEO staffs from. Edit it to match the models and budget you want.
- **What reaches you.** "Decision rights" in `SKILL.md` lists what the CEO decides alone
  and what it must bring to you. Move items between the two lists to taste.
- **Reviewer brief.** `references/readiness-review.md` holds the checklist the reviewers
  work from. Add anything your projects always need cleared first.
