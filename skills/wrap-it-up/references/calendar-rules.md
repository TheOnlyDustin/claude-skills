# Calendar reconciliation

Purpose: the configured calendar shows when project work really happened and when open
work is planned, with no future block held for finished work.

## Scope: which events this skill may change

Only events on the configured calendar that are **linked**: the description contains the
config's `event_tag`, or the URL of a card or task from a configured board. Read events
from 14 days back through `window_days` ahead.

Leave alone, and list in the report instead: unlinked events, events with attendees other
than the user, recurring series (an instance may be listed but never edit the series),
and events on any other calendar.

## Rules, by ledger state

| Ledger state of the linked task | Event in the past | Event in the future |
|---|---|---|
| Done this session | Keep; append a one-line result to the description | **Move** to the time the work was actually done today (see below), mark the title done; if the board dates cards per task, update that card's due |
| In progress, continuing | Keep; note progress in the description | Keep |
| Not finished, block passed | Keep as the record; give the task a new future block | n/a |
| Dropped or obsolete | Keep as the record | **Delete** (confirmation policy applies) |
| Open, planned, no event | Create a block when `auto_schedule` is true | n/a |

**Moving done work.** New start: when work on the task began this session if known,
otherwise end-of-work minus the original duration. Keep it within today and not in the
future. Prefix the title with `✓ ` once. Do not leave a copy on the old future slot.

**Creating blocks.** Use `suggest_time` or free/busy within working hours and the window,
`block_minutes` long, titled per the board's rules (some boards want an owner prefix such as `AB:`).
Description: the card or task URL, the `event_tag`, one line of what the block is for.
Prefix the title with the config's `title_prefix` when set. Then put the event link on
the card or task. Set its due to the event start only when the board dates cards per task
(a board with one card per project does not).

**Deleting.** Only linked, attendee-free, non-recurring events for work that is dropped,
obsolete, or duplicated by another block for the same task. Under `confirm: deletions`
show the list (title, time, reason) and wait for one OK. Read the calendar back after.

## Every write

- `notificationLevel: "NONE"` on `update_event` and `delete_event`; the default is `ALL`.
- Times without offset in the user's time zone, as the connector expects.
- Read each changed event back with `get_event`; record its link for the report.
- An event someone else changed since it was read: stop on that event and report it.
