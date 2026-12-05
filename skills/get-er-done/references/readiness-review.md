# Readiness review and the Owner gate

Load this at step 3 of every run. It covers the brief for the readiness
reviewers, how to turn their findings into Owner questions, and how to record the
answers.

## Brief the reviewers

One reviewer is enough when one to four phases remain. With more, run two in
parallel so the Owner waits less: one on decisions, one on access, presence and
the dependency map. Use the general-purpose agent on Opus at high effort; a
missed blocker here costs a stalled build later, and the reviewer needs to write
its report file.

Give each reviewer the plan directory, the phases still to run, the reports path
(`<plan-dir>/reports/`), any ledger entries already answered, and this
assignment.

```text
Read plan.md and the remaining phase-*.md files in <plan-dir>, including any
Validation Log, Red Team Review and recorded decisions. Identify the code
root(s) the plan builds in; they may differ from the plan directory. Check the
plan's claims against those roots where a claim decides whether work can start.
Modify nothing except your report. Write it to
<plan-dir>/reports/readiness-<slug>.md and return only the summary below, under
60 lines.

Report five lists:

1. OWNER DECISIONS. Choices still open that the plan cannot proceed past, or that
   would be expensive to reverse once built: money, pricing, legal or compliance,
   anything destructive or irreversible, anything published or sent to people
   outside the project, product or brand direction, and anything that contradicts
   a decision already recorded. For each: the question in one sentence that makes
   sense with no other context, two to four concrete options, the option you
   recommend and why, the phase it blocks, and what goes wrong if it is guessed.
   Skip decisions the plan, its Validation Log or the ledger already answers.
   Note any phase whose details the plan says will only be known after earlier
   work; its decisions cannot be cleared now.

2. MANAGER DECISIONS. Open choices that are reversible and technical. List them
   with your recommendation; the manager will decide these without the Owner.

3. ACCESS. Every account, service, device, system permission, repository or tool
   the work touches: what it is, the exact actions agents will take, the phase
   that first needs it, what is required (a signed-in browser session, a CLI
   login, an API key, an operating-system permission, an administrator command
   the Owner must run), whether you could confirm access exists now, and whether
   granting it would end or restart this session. Name the page or settings pane
   the Owner would open.

4. OWNER PRESENCE. Steps only the Owner can perform and that cannot be done at
   the start: administrator password prompts, two-factor codes, hardware actions,
   restarts, payments, approvals inside another company's product, and any point
   where the plan itself says to stop and ask. For each: what the Owner does,
   after which phase it comes due, how long it takes, whether it ends the
   session, and what can keep moving without it. List waits nobody can shorten
   (soak periods, overnight tests) separately.

5. DEPENDENCY MAP. Remaining phases grouped into waves. For each phase: what it
   depends on, the files or directories it owns, any single shared resource it
   needs (one device, one installed service, one port, one account), whether it
   can run beside its wave-mates, how its completion is verified, and any skills
   or tools the plan directs for it. Say whether each code root is a git
   repository and whether it has a remote. Flag plan claims you checked and
   found false.

End with: Status: DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT
```

## Turn findings into Owner questions

Lists 1, 3 and 4 go to the Owner. List 2 is yours to decide; record each choice in
the ledger so the Owner can audit it later.

Before the dialog opens, post the findings as visible text: each question, its
options, the recommendation and the reasoning. The Owner may answer from a phone
where only the dialog is visible, so each question must also stand alone: name the
plan, the thing being decided and what each option leads to.

Ask with `AskUserQuestion`, at most four questions per call, two to four options
each, recommended option first and labelled "(Recommended)". Ask in this order so
that an answer which changes the plan arrives before questions that depend on it:
decisions, then delivery, then access, then presence.

The dialog lets the Owner skip a question or type something else. A skipped or
empty answer is never a yes: the decision stays open and the work behind it
stays parked, access counts as not granted, and a presence check counts as not
ready. Follow typed answers as given, and ask again only if one is unclear.

**Delivery.** Skip this question when the plan already records how work lands or
the code root has no remote; confirm what you will do in one line instead.
Otherwise ask once: a pull request per phase, one pull request for the plan, or
local commits only. That answer authorizes pushes and pull requests for this run.
Merging a pull request into the remote default branch stays with the Owner unless
they choose an option that says otherwise; combining the run's own local branches
is part of the work.

**Access.** Ask one question per service or permission. The question names it,
the actions agents will take and the phase that needs it. Offer:

- For a web service, "Done, I'm signed in and left it open": the question text
  asks the Owner to open the named page in the browser the agents will drive,
  sign in, leave the tab open, then come back and pick this. For anything else
  (a system permission, a CLI login), "Done, granted now" with the exact step in
  the question text.
- "Yes, agents may do this; I'll sign in or grant it when asked": permission
  now, action later. Add it to the presence list.
- "Skip this": work that needs it is deferred and reported as not done.

If granting something would end this session, say so in the question, update the
ledger first and give the resume command.

An answer authorizes exactly the actions the question named, for this plan.
Passwords, codes and keys never go in chat, in briefs or in the ledger. When a
tool can confirm access is live, have a quick agent check it before treating it
as ready. The harness may still show its own permission prompts for individual
tools; an Owner answer here does not suppress them.

**Presence.** Tell the Owner in text what they will be needed for and roughly
when. When the plan needs the Owner at every phase, give that schedule plainly
instead of implying they can leave. Ask only to confirm they have seen it, or to
choose between doing a step now and being called back.

**Phases not yet specified.** Where the plan leaves a phase's details to be
settled by earlier work, run a small gate of the same kind before that phase:
a reviewer on that phase alone, then any new Owner questions.

If the reviewers find the plan itself is wrong (false claims, missing phases,
contradictions), ask the Owner whether to have a planner agent revise it first or
proceed with the known gaps.

When there is nothing to ask, say so in one line and start delegating.

## Record the answers

Have an agent append the session to the `## Validation Log` in `plan.md` and carry
each decision into the phase files it affects, then re-read the plan for
statements the decisions made stale. When AgentKit's plan skill is installed, the
agent follows its log format in
`~/.claude/skills/ak-plan/references/validate-question-framework.md`; otherwise it
records the full question, every option, the answer verbatim and the affected
phases. Access grants are recorded as service, permitted actions and date, with
no secrets. Note the same answers briefly in the ledger.
