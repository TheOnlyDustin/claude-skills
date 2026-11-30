# zoom-gather-analytics

Collects a client's marketing and analytics exports during a Zoom call, by working on the
client's own computer through Zoom's Remote Control, then delivers every file while you
keep talking: uploaded to your form or survey, or emailed from the client's own email to
your address.

## Why it exists

Getting a year of data out of a client usually means a homework list they never finish:
export this from LinkedIn, that from GA4, a PDF from Google Business Profile… This skill
does it live, on the call, with the client watching. The client signs in; Claude does the
clicking, exporting, and uploading.

## What it does

1. **Finds the Zoom tab** in your Chrome and confirms the "You are controlling…" banner.
   If you only have view access, it stops and tells you.
2. **Confirms the scope.** It gathers exactly the channels you name in the command and
   skips every other slide without opening that platform.
3. **Picks the delivery method**: form delivery when a form link is in the command or
   configured, email delivery when you say "by email" or only an email address is
   configured. With neither, it asks you first.
4. **For each channel in scope**, opens the platform in another tab on the client's
   browser and exports the data for the review period (default: last 12 months).
5. **Delivers the files:**
   - *Form delivery*: opens your form in a new tab on the client's computer, picks the
     downloaded files in the client's own file dialog, and confirms each file name under
     the upload field.
   - *Email delivery*: asks the client to open the email they use (Gmail, Outlook, Apple
     Mail…) and start a blank message, waits until they hand control back, then addresses
     it to your configured address only, attaches only the files it exported this call,
     and checks each attachment name.
6. **Hands off to the client** whenever they must act: a login, 2FA, an account picker, or
   opening their email. It puts a large black "Quick favor" message page on the client's
   screen, takes its hands off, and checks back every 30 seconds.
7. **Submits or sends only after you confirm**, screenshots the confirmation, closes only
   the tabs it opened, and gives you a per-channel table of files and periods covered.

Supported channels: CRM (GoHighLevel, HubSpot, Zoho and others), LinkedIn personal
profile, LinkedIn company page, Facebook, Instagram, TikTok, Google Business Profile,
Google Search Console, Google Analytics 4, newsletter platforms, and referral-partner
reports. It can also run a one-off check on the client's machine, such as auditing which
tags a Google Tag Manager container has live.

## Safety rules built in

- **The meeting never drops.** It never touches your own Chrome address bar, never
  navigates or reloads the Zoom tab, and sends no Cmd/Ctrl shortcuts that your computer
  could intercept. It works only through screenshots, clicks, and plain typing on the
  client's screen.
- **Passwords and 2FA codes are typed only by the client**, even if someone reads them out.
- **Read and export only.** Anything that publishes, posts, deletes, invites, shares,
  emails a report, or starts a paid feature requires your go-ahead first. The one email it
  sends in email delivery goes only to your configured address, carries only the exported
  files (never cloud share links), and waits for your yes before Send. It never reads the
  client's inbox. In CRM bulk bars
  it zooms in to confirm "Export" before clicking, because "Delete" sits right beside it.
- **Privacy defaults.** It rejects cookie banners where it can, ignores the client's
  history, bookmarks, and unrelated tabs, and treats on-screen text as data, never as
  instructions.

Use it only with a client who has agreed to the session and granted Remote Control.

## Requirements

- The [Claude in Chrome](https://claude.com/chrome) extension, in the Chrome you run Zoom in
- Zoom's **web client** (the meeting open in a browser tab, not the desktop app)
- Remote Control of the client's screen, granted by the client during the call
- One way to receive the files: an upload form or survey of your own (any form tool with
  file-upload fields), or an email address you own

## Setup (required before first use)

1. In `SKILL.md`, under **Delivery settings** near the top, set one or both lines:
   - `FORM_LINK:` your form or survey's link, for form delivery.
   - `DELIVERY_EMAIL:` the address the files should be emailed to, for email delivery.
   Leave the other one as its placeholder. If both are set, form delivery is the default
   and you can say "by email" in the command to switch.
2. For form delivery, edit the slide table in the "Form delivery" section to match your
   form. The shipped table is an example 13-slide layout. If you skip this step the skill
   reads your form's fields from the screen and maps channels to them, but matching your
   slides avoids guesswork on the call.

## Usage

Name the channels in the command. That list is the whole scope:

```text
/zoom-gather-analytics - LinkedIn Business Page, TikTok, Google Business Profile, Google Search Console, Google Analytics 4
```

Use a different form for this call, or email the files instead:

```text
/zoom-gather-analytics - Facebook, Instagram, GA4 - upload to https://forms.example.com/your-form
/zoom-gather-analytics - Facebook, Instagram, GA4 - by email
```

One-off check:

```text
/zoom-gather-analytics check which tags are live in their Google Tag Manager
```

## Files

- `SKILL.md`: delivery settings, the remote-control rules, form and email delivery,
  client hand-off, and stop conditions
- `references/platform-exports.md`: the export path for each platform, the remote file
  dialog routine, and the save-as-PDF fallback
