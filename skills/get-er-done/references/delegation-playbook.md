# Delegation playbook

Load this once the Owner gate has closed and before the first build agent is
dispatched. Staffing authority and the model guide are in SKILL.md.

## Agent types

Pick the agent type from the live agent catalog by the stage of work. Use the
general-purpose agent when no listed type fits the stack or the task.

| Stage | Typical agent |
|---|---|
| Find files, map a module, gather logs | scout or Explore |
| Implement a phase | fullstack-developer for web stacks, otherwise general-purpose |
| Run and extend tests | tester |
| Diagnose a failure | debugger |
| Independent review of a finished phase | code-reviewer |
| Revise the plan | planner |
| Sync plan checkboxes and status | project-manager |
| Docs, commits and pull requests | docs-manager, git-manager |

When a phase file carries tooling directives (skills, tools or checks to use),
the brief tells the worker to follow them; they are part of the plan.

## The brief

Each brief carries:

- the goal and why it matters to the plan's outcome;
- the phase file and other exact paths to read, including the code root when it
  differs from the plan directory. Point at the phase file for requirements and
  acceptance criteria; do not restate them;
- the files or directories it may modify, and those it must leave alone;
- decisions already made that bear on the task, from the Validation Log or the
  ledger, including access the Owner granted and its limits;
- the working directory, timezone, branch or worktree;
- the return contract below.

Return contract, included verbatim in every brief:

```text
Write details to <plan-dir>/reports/<agent>-<date>-<slug>.md. Return at most 30
lines: what changed, evidence (commands run and their result, commit hash or
branch), anything you started that is still running, and open questions.
You cannot reach the Owner. If you hit a choice about money, legal exposure,
something destructive, something published outside the project, or access you
were not granted, stop that part and return the question instead of guessing.
Where the plan says to stop and ask, or a step needs the Owner (an administrator
command, a hardware action, a sign-in), do not attempt it: return the exact
command or step for the Owner and what you will check afterwards.
Stop any server, watcher or other long-running process you started.
End with: Status: DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT
```

## Parallel or back to back

Run phases side by side when the dependency map shows they own different files,
neither needs the other's result, and they do not contend for a single shared
resource. Work that drives one device, one installed service, one port or one
account runs one at a time even when the files are disjoint.

For isolation in a git repository, give each parallel worker its own worktree
and branch. The `Agent` tool's `isolation: "worktree"` applies to the session's
own repository; when the code root is a different repository, the brief tells
the worker to create a `git worktree` there and work inside it. Deliver each
branch as its own pull request when the Owner chose that. Where the code root is
not a git repository, run side by side only with disjoint file ownership.

Run back to back when a phase consumes another's output. Dispatch the successor
only after the predecessor's evidence has been checked by an agent other than
its builder. Shared files, project manifests, migrations, lockfiles and
generated artifacts get one owner at a time.

When parallel branches finish, one integration agent combines them in dependency
order on the run's working branch and runs the full checks on the result.

## Keeping workers moving

When a worker returns a question, continue that same worker with `SendMessage`
so it keeps its context. Answer from the plan, the Validation Log, the ledger,
project docs and what you know of the Owner's goals, and record any decision you
make in the ledger.

When the question belongs to the Owner, park only the work that depends on it,
keep everything else running, and ask through `AskUserQuestion` after writing the
options and reasoning in visible text. Collect Owner questions that arrive close
together into one call.

After two failed attempts at the same task, get a debugger's diagnosis or move
the task to a stronger model before a third.

## Calling the Owner back

When a presence step comes due, first dispatch everything that can run without
it. Then post what the Owner needs to do and ask, with `AskUserQuestion`:

> Are you ready to proceed with the manual steps that I need you for? (name the
> steps and how long they take)

Offer "Ready now", "Give me a few minutes" and "Skip for now, keep going on the
rest". Group manual steps into as few sittings as the dependencies and the
plan's own gates allow; a step the plan places behind a review or a stop is not
pulled forward to save a sitting. After "Ready now", give the exact steps or
commands in text and ask a follow-up question to confirm they are done; have an
agent verify the result from logs or state before dependent work starts.

When a step will end this session (a restart, a logout, relaunching the
terminal), bring the ledger up to date first and include the exact resume
command in the instructions: `/get-er-done <absolute plan path>`.

## The run ledger

Keep `<plan-dir>/reports/get-er-done-ledger.md`. Append with a shell `>>` so the
file never has to be re-read to write to it. Add a few lines at each event:

- gate answers and access grants;
- each dispatch: agent id, type, model, effort, scope, branch or worktree;
- each result with its status and report path;
- decisions you made for the Owner;
- parked questions, pending presence steps and waits in progress.

After context is summarized, or in a new session, the ledger plus the plan's
phase status is how the run resumes; read them instead of relying on recall. The
agent id is what lets a worker be continued after that.

## Finishing

Follow the plan's own finalization and, when AgentKit's cook skill is installed,
its finalize contract in `~/.claude/skills/ak-cook/references/workflow-steps.md`:
a worker reads that file and performs plan sync-back, docs impact and the journal
step according to the Owner's preferences. Plan status changes go through the
`ak plan` commands when available so files and index stay in sync.
