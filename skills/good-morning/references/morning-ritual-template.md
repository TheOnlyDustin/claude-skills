---
# Safe to edit by hand. Re-run `/good-morning --setup` to change it with guided questions.
# Keep this file out of git: it holds personal emails and IDs.
schema_version: 1
project_name: "Acme Co Website"
repo_url: "https://github.com/example/acme-website"
default_branch: "main"
git:
  pull: true
people:
  - name: "Jordan Lee"
    role: "me"
    emails: ["jordan@example.com"]
    github: "jordan-example"
    slack: "@jordan"
  - name: "Sam Rivera"
    role: "client"
    emails: ["sam@acme.example.com"]
    slack: ""
    priority: high
  - name: "Priya Shah"
    role: "manager"
    emails: ["priya@example.com"]
    github: "priya-example"
    slack: "@priya"
email:
  client: gmail
  query: ""                  # empty = built from people and project_name
  lookback_days: 3
  ignore: ["jordan+test@example.com"]
calendars:
  - provider: google
    name: "Work"
    id: "primary"
    keyword_filters: ["Acme", "Sam"]
task_app:
  type: trello
  url: "https://trello.com/b/AbCd1234/acme-website"
  board_or_project_id: "AbCd1234"
  lists_to_watch: ["To Do", "Doing", "Blocked"]
  access: mcp
  access_detail: "mcp__claude_ai_Trello__"
inbound_channels:
  - type: slack
    name: "Slack"
    workspace_or_url: "acme-team"
    watch: ["#acme-website", "DMs"]
    needs: ["unanswered DMs and @mentions"]
    access: mcp
    access_detail: "mcp__claude_ai_Slack__"
  - type: crm
    name: "Example CRM"
    workspace_or_url: "https://app.example-crm.com"
    watch: ["Website Leads pipeline"]
    needs: ["deals whose next step is overdue", "unread conversations"]
    access: browser
    access_detail: "https://app.example-crm.com/pipelines/website-leads"
extra_checks:
  - "Vercel deploy status for acme-website"
project_status:
  open_prs: true
  open_issues: true
  plans_dir: "plans"
commits:
  count: 10
horizon_days: 7
timezone: "America/New_York"
last_run: ""
---

# Morning Ritual – Acme Co Website

## Notes for the agent
- `jordan+test@example.com` is my own test alias; ignore mail to it.
- Mail from `noreply@acme.example.com` is automated. Summarize it as FYI unless it asks for something.
- The Trello board "Acme Internal" is a different project; do not confuse it with "Acme Website".
- The pricing page redesign is on hold until Sam signs off on copy.
