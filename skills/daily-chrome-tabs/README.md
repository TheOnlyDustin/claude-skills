# daily-chrome-tabs

Two skills that work as a pair, for people who end every day with dozens of Chrome tabs spread across several
Chrome profiles (personal, business, client…):

- **`/daily-break-down`** (night): saves every open tab of your registered Chrome profiles to a private links doc,
  grouped by profile, then closes them. Each profile ends with one window showing one Google home tab.
- **`/daily-set-up`** (morning): reopens every saved link in its own profile's window, checks that each one actually
  opened, then empties the doc and keeps a dated backup.
- **`/daily-set-up --setup`**: a short interview that chooses which Chrome profiles to manage and in what order.
  It runs by itself the first time you use `/daily-set-up`.

They share one helper script and one links doc, so they are packaged and installed together. Neither works without
the other.

## Requirements

| | Supported |
|---|---|
| **Operating system** | **macOS only.** Tested on macOS 26.6 (Intel) with Chrome 158. Should work on any macOS with Python 3.9+ at `/usr/bin/python3`. |
| **Browser** | **Google Chrome only**, installed at `/Applications/Google Chrome.app`. Not Brave, Edge, Arc, Chromium or Safari. |
| **Claude** | **Claude Code** (CLI, desktop app or IDE extension) running on that Mac. Not claude.ai on the web: the skills run local commands. |
| **Python** | `/usr/bin/python3` 3.9 or newer (comes with the Xcode Command Line Tools: `xcode-select --install`). Standard library only. |
| **Windows / Linux** | **Not supported.** The helper drives Chrome through AppleScript (`osascript -l JavaScript`), which exists only on macOS, and it reads Chrome's macOS profile folder. A port would need a different way to control Chrome. |

Each Chrome profile you register must be **signed in** to a Google account, because profiles are identified by
their account email.

## Install

```bash
git clone https://github.com/TheOnlyDustin/claude-skills.git
cd claude-skills/skills/daily-chrome-tabs
./install.sh
```

Or download `daily-chrome-tabs.zip` from the repo's
[Releases](https://github.com/TheOnlyDustin/claude-skills/releases), unzip it, and run `./install.sh` inside the
`daily-chrome-tabs` folder.

The installer:

1. checks macOS, Google Chrome and `/usr/bin/python3`, and runs the helper's unit tests;
2. copies the helper to `~/.daily-chrome-tabs/helper/`;
3. keeps an existing `~/.daily-chrome-tabs/profiles.json`; otherwise your first `/daily-set-up --setup` creates it;
4. installs both skills into `~/.claude/skills/` (or `$CLAUDE_SKILLS_DIR`) with the helper's path filled in.

Then start a new Claude Code session and run `/daily-set-up --setup` to choose your profiles (see
[Setup](#setup)). On the first break-down, approve macOS's prompt to let your terminal (or Claude)
control Google Chrome. If you denied it, enable it in System Settings → Privacy & Security → Automation.

To update, pull and run `./install.sh` again; your `profiles.json` and saved links are kept. If you installed an
earlier version, your existing `profiles.json` keeps working; run `/daily-set-up --setup` any time to change it.
To remove, run `./install.sh --uninstall`. That removes both skills and the helper, but not your saved links.

The skills only run when you type them (`disable-model-invocation`). Claude never starts a break-down on its own.

**Never turn on Chrome's "Allow JavaScript from Apple Events".** The tool doesn't need it.

## Setup

`/daily-set-up --setup` writes `profiles.json` for you. It reads Chrome's profile list (Local State) and shows every
profile with its name, its signed-in email and whether it is managed now. Then it asks:

1. **How many** profiles to manage: all signed-in ones, the current list, "pick some", or a number. If you name more
   than Chrome has signed in, it says so: sign the missing profile in and rerun, or continue with the signed-in ones.
2. **Which** ones (skipped when you manage all signed-in profiles or keep the current list).
3. **In what order**. Break-down and set-up process profiles in this order.
4. **Confirm**, then it saves.

Only signed-in profiles can be managed, because each profile is identified by its account email. Setup refuses to
change the list while a break-down's links are still saved (run `/daily-set-up` first), because the doc is grouped by
profile. The previous file is kept as `profiles.json.bak`. Setup never opens, closes or reads Chrome tabs.

Plain `/daily-set-up` runs setup first when there is no `profiles.json`, and offers it when the file no longer
matches Chrome (for example after you delete or sign out of a profile).

## Recommended Chrome settings

These settings make Chrome restore **all** profiles after Cmd+Q and a relaunch. Both are needed:

1. In each profile: Settings → On startup → **Continue where you left off**.
2. In the "Who's using Chrome?" window (Profiles menu → Manage profiles): untick **Show on startup**.

With only the first setting, the profile picker blocks the restore. With neither, only the last-used profile comes
back. Quit with Cmd+Q while the windows are open: closing a profile's last window first drops it from the restore.

The daily flow does not depend on this. `/daily-set-up` reopens links from the doc and opens every profile itself,
so a Chrome restart (or a reboot) between break-down and set-up loses nothing.

## How it works

- A stdlib-only Python helper (`daily_tabs.py`) does all the Chrome and doc work. The skills only call it and relay
  its counts and questions. Page titles and URLs never pass through commands the agent writes.
- Setup uses two helper commands: `setup-scan` (Chrome's profiles, the current list and the doc's state; no URLs) and
  `setup-write --profile <email> ...` (takes the folder for each email from Local State and writes the file).
- `map` finds which profile owns each window by opening a `google.com/?dailytabs_beacon=…` tab for each profile and
  checking where it lands. That tab becomes the profile's home tab; beacon URLs are never saved.
- Every tab gets its own line in the doc, with an ID, **before** it is closed. The URL is re-read just before the
  close. An interrupted run resumes without duplicates.
- A page with unsaved changes ("Leave site?") is never force-closed. You are asked to save it, then keep, drop or
  leave it open.
- Windows of unregistered profiles and incognito windows are never touched.
- Set-up clears the doc only after the helper has matched a new tab to every link.

## Files

Everything lives in `~/.daily-chrome-tabs/` (folders mode 700, files mode 600):

| Path | What |
|---|---|
| `profiles.json` | The profiles to manage, plus optional `safe_to_close` extension pages |
| `profiles.json.bak` | The previous `profiles.json`, kept by the last setup that changed it |
| `docs/daily-links.md` | The living links doc |
| `docs/daily-links.backups/` | Dated copies of the last 7 cleared docs |
| `state/run.json`, `state/.lock` | Run state and the lock that stops two runs at once |
| `helper/daily_tabs.py` | The helper |

### `profiles.json`

```json
{
  "profiles": [
    {"email": "you@gmail.com", "profile_dir": "Default"},
    {"email": "you@yourcompany.com", "profile_dir": "Profile 2"}
  ],
  "safe_to_close": []
}
```

Setup writes this file; rerun `/daily-set-up --setup` to change the profiles or their order. You can still edit
`safe_to_close` by hand (setup keeps it). `profile_dir` is the folder name under
`~/Library/Application Support/Google/Chrome/`. The order is the order
profiles are processed. Check it with `/usr/bin/python3 -I ~/.daily-chrome-tabs/helper/daily_tabs.py profiles`.

`safe_to_close` lists `chrome-extension://…` pages to close without saving, such as a tab-manager extension's
dashboard. Other non-web pages are left open and counted.

## Doc states and marks

| State | Meaning |
|---|---|
| `empty` | Nothing saved. Set-up says "Nothing to open". |
| `capturing` | A break-down started and hasn't finished. Rerun `/daily-break-down`. |
| `captured` | Links saved, waiting for `/daily-set-up`. A second break-down offers set-up first, or append. |

- `(waiting for save)`: the page had unsaved changes; the command asks you about it.
- `(dropped)`: you chose to drop it. Kept in the doc and backup, not reopened.
- `(left open)`: you left the tab open overnight. Not reopened.
- `(opened)`: set-up matched a new tab to it.

To bring a dropped or left-open link back, delete its mark between runs.

## What is and isn't saved

- http(s) pages are saved and closed.
- New-tab pages, blank pages, old home tabs and `safe_to_close` pages are closed without a line, and counted.
- Other non-web pages (local files, extension pages) are left open and counted.
- Not saved: pinned state, tab groups, scroll position, form contents, window size or position, and which window a
  tab was in. Each profile's links reopen in one window.

## Recovery

- **Interrupted run** (Esc, error, closed session): rerun the same command. It resumes; nothing is saved twice and
  links already opened are not reopened.
- **`run in progress`**: another helper call holds the lock. Wait for it. Never delete `state/.lock`.
- **The helper can't parse a line**: it refuses and never rewrites the doc. Between runs, fix or delete that line.
- **Set-up reports missing links**: the doc is not cleared. Rerun `/daily-set-up`.
- **Backups**: `docs/daily-links.backups/` keeps the last 7 cleared docs.
- **Window names**: the helper names windows with their profile email, and other profiles' windows
  `skip:other-profile`. To clear a name: Chrome → Window → Name Window.
- **Last resort**: Chrome's History → Recently closed, or Cmd+Shift+T.

## Privacy

- URLs are saved as-is, including one-time links such as password resets and OAuth codes, in mode-600 files outside
  any git repo.
- Helper output shows counts, and only trimmed titles and hosts when it must ask about a page. Never full URLs.
- **Never ask Claude to open the links doc, its backups or `state/run.json`.** Anything it reads goes into the
  session transcript.

## Tests

```bash
/usr/bin/python3 -m unittest discover -s helper -v
```

The tests use a fake Chrome and need no browser.
