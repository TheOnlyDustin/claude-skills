"""daily_tabs: save, close and reopen Chrome tabs across the registered profiles.

Run only as:  /usr/bin/python3 -I ~/.daily-chrome-tabs/helper/daily_tabs.py <command> [options]

Data lives in ~/.daily-chrome-tabs/: profiles.json (+ profiles.json.bak), state/, docs/daily-links.md
and docs/daily-links.backups/ (all mode 600). macOS + Google Chrome only. profiles.json is written by
`setup-write` (the /daily-set-up --setup interview), which only takes signed-in Chrome profiles.

Every command prints one JSON object. Exit codes: 0 success, 1 handled refusal
(JSON "error"), 2 unexpected failure. Output never holds full URLs; a blocked,
waiting or missing link is shown only as a trimmed title and host.

Python 3.9, standard library only. Chrome is driven through `osascript -l
JavaScript`; values travel as JSON in argv, never pasted into script text.
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from urllib.parse import urlsplit, urlunsplit

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
LOCAL_STATE = os.path.expanduser("~/Library/Application Support/Google/Chrome/Local State")

BUDGET_S = 90            # map/capture/open start no new work after this
FRESH_S = 12 * 3600      # run.json older than this needs a new map
BEACON_WAIT_S = 5        # wait for a beacon tab to appear
LAUNCH_WAIT_S = 10       # wait for the Chrome launcher to hand off
CLOSE_POLL_S = 3         # a tab still present this long after close is blocked
OPEN_WAIT_S = 30         # wait for a chunk of reopened tabs
OPEN_SETTLE_S = 3        # stop waiting early once new tabs stop changing
CHUNK = 15
KEEP_BACKUPS = 7
MAX_URL_RETRIES = 3
POLL_S = 0.5

BEACON_PREFIX = "https://www.google.com/?dailytabs_beacon="
INTERNAL_PREFIXES = ("chrome://newtab", "chrome://new-tab-page", "about:blank")
MARK_TEXT = {"waiting": "waiting for save", "opened": "opened", "dropped": "dropped", "left_open": "left open"}
TEXT_MARK = {v: k for k, v in MARK_TEXT.items()}
FINAL_MARKS = ("opened", "dropped", "left_open")
DOC_TITLE = "# Daily links"
DOC_NOTE = ("<!-- Managed by /daily-break-down and /daily-set-up. Holds private URLs: do not open it with agent "
            "tools. Edit only between runs; the helper refuses a doc it cannot parse. -->")
STATES = ("empty", "capturing", "captured")

LINE_RE = re.compile(r"^- L(\d+) (?:\((waiting for save|opened|dropped|left open)\) )?(\S+) \|(?: (.*))?$")
URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
PROFILE_DIR_RE = re.compile(r"^(Default|Profile \d+)$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+$")
NO_REGISTRY = "no profiles.json yet; run /daily-set-up --setup"
CTRL_RE = re.compile("[\x00-\x1f\x7f-\x9f  |]")
URLISH_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://\S+")


class Refusal(Exception):
    """A handled refusal: exit 1 with a JSON error."""


class ChromeError(Exception):
    """Chrome did not answer as expected."""


# --------------------------------------------------------------------------- JXA

_JXA_PRELUDE = (
    "const A=JSON.parse(argv[0]);const c=Application('Google Chrome');"
    "function win(id){try{const w=c.windows.byId(id);w.id();return w;}catch(e){return null;}}"
    "function tab(w,id){if(!w)return null;try{const t=w.tabs.byId(id);t.id();return t;}catch(e){return null;}}"
)

JXA = {
    "snapshot": (
        "function run(argv){const c=Application('Google Chrome');"
        "if(!c.running())return JSON.stringify({running:false});"
        "const ids=c.windows.id(),nm=c.windows.givenName(),md=c.windows.mode(),ix=c.windows.index(),"
        "ti=c.windows.tabs.id(),tu=c.windows.tabs.url();"
        "return JSON.stringify({running:true,windows:ids.map((id,i)=>({id:String(id),name:nm[i]||'',mode:md[i],"
        "index:ix[i],tabs:ti[i].map((t,j)=>({id:String(t),url:tu[i][j]||''}))})).sort((a,b)=>a.index-b.index)});}"
    ),
    "front": (
        "function run(argv){" + _JXA_PRELUDE +
        "const w=win(A.win);if(!w)return JSON.stringify({found:false});"
        "if(A.activate)c.activate();w.index=1;return JSON.stringify({found:true});}"
    ),
    "set_name": (
        "function run(argv){" + _JXA_PRELUDE +
        "const w=win(A.win);if(!w)return JSON.stringify({found:false});"
        "w.givenName=A.name;return JSON.stringify({found:true});}"
    ),
    "tab_read": (
        "function run(argv){" + _JXA_PRELUDE +
        "const t=tab(win(A.win),A.tab);if(!t)return JSON.stringify({found:false});"
        "return JSON.stringify({found:true,url:t.url()||'',title:t.title()||''});}"
    ),
    # Close only if the tab still shows the expected URL (A.url null = close regardless).
    "tab_close": (
        "function run(argv){" + _JXA_PRELUDE +
        "const t=tab(win(A.win),A.tab);if(!t)return JSON.stringify({status:'gone'});"
        "if(A.url!==null){const u=t.url()||'';if(u!==A.url)return JSON.stringify({status:'changed',url:u,"
        "title:t.title()||''});}t.close();return JSON.stringify({status:'closed'});}"
    ),
    "tab_ids": (
        "function run(argv){" + _JXA_PRELUDE +
        "const w=win(A.win);if(!w)return JSON.stringify({found:false,tabs:[]});"
        "return JSON.stringify({found:true,tabs:w.tabs.id().map(String)});}"
    ),
}


def real_jxa(name, args, timeout=20):
    try:
        p = subprocess.run(["osascript", "-l", "JavaScript", "-e", JXA[name], "--", json.dumps(args)],
                           capture_output=True, text=True, timeout=timeout, shell=False)
    except subprocess.TimeoutExpired:
        raise ChromeError("Chrome did not answer %s within %ss" % (name, timeout))
    if p.returncode != 0:
        raise ChromeError("osascript %s failed: %s" % (name, scrub(p.stderr.strip())[:200]))
    return json.loads(p.stdout)


def real_launcher(profile_dir, urls):
    """Hand URLs to the running Chrome for one profile. Never kills the launcher."""
    if not PROFILE_DIR_RE.fullmatch(profile_dir):
        raise Refusal("bad profile folder in profiles.json")
    for u in urls:
        if not valid_url(u):
            raise Refusal("refusing to launch a non-http(s) URL")
    argv = [CHROME_BIN, "--profile-directory=" + profile_dir, "--"] + list(urls)
    p = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    try:
        p.wait(timeout=LAUNCH_WAIT_S)
    except subprocess.TimeoutExpired:
        pass  # Slow hand-off is not a failure; callers look for the new tabs themselves.


# --------------------------------------------------------------------------- helpers

def scrub(text):
    return URLISH_RE.sub("<url>", text)


def clean_title(title):
    return " ".join(CTRL_RE.sub(" ", title or "").split())


def short(text, n=80):
    text = clean_title(text)
    return text if len(text) <= n else text[:n - 1] + "…"


def display_title(title, url):
    """Title for output. Untitled pages use their URL as the title, so never echo URL-like text."""
    t = clean_title(scrub(title or ""))
    try:
        s = urlsplit(url)
        host = (s.hostname or "").lower()
    except ValueError:
        return ""
    low = t.lower()
    carries_url = "<url>" in t or (host and low.lstrip("w.").startswith(host.lstrip("w."))) \
        or (len(s.path) > 1 and s.path in t) or (s.query and s.query in t)
    return short(host) if carries_url else short(t)


def host_of(url):
    try:
        return short(urlsplit(url).hostname or "")
    except ValueError:
        return ""


def valid_url(url):
    return bool(URL_RE.fullmatch(url or "")) and not url.startswith("-")


def is_beacon(url):
    return (url or "").startswith(BEACON_PREFIX)


def classify(url, safe_to_close):
    """internal: close with no line; http: save a line; unsupported: leave open."""
    if (url or "").startswith(INTERNAL_PREFIXES) or is_beacon(url) or url in safe_to_close:
        return "internal"
    return "http" if valid_url(url) else "unsupported"


def normalize(url):
    s = urlsplit(url)
    path = s.path[:-1] if s.path.endswith("/") else s.path
    return urlunsplit((s.scheme.lower(), s.netloc.lower(), path, s.query, ""))


def atomic_write(path, text, mode=0o600):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def ensure_dir(path, mode=0o700):
    os.makedirs(path, mode=mode, exist_ok=True)
    os.chmod(path, mode)


# --------------------------------------------------------------------------- context

class Ctx:
    def __init__(self, root, tool_dir, jxa=real_jxa, launcher=real_launcher, clock=time.time, sleep=time.sleep,
                 local_state=LOCAL_STATE):
        self.root, self.tool_dir = root, tool_dir
        self.jxa, self.launcher, self.clock, self.sleep = jxa, launcher, clock, sleep
        self.local_state = local_state
        self.doc_path = os.path.join(root, "docs", "daily-links.md")
        self.backup_dir = os.path.join(root, "docs", "daily-links.backups")
        self.state_dir = os.path.join(tool_dir, "state")
        self.run_path = os.path.join(self.state_dir, "run.json")
        self.lock_path = os.path.join(self.state_dir, ".lock")
        self.profiles_path = os.path.join(tool_dir, "profiles.json")
        self._lock_fd = None
        self._registry = None
        self._safe_list = []

    # registry
    def registry(self):
        if self._registry is None:
            if not os.path.exists(self.profiles_path):
                raise Refusal(NO_REGISTRY)
            try:
                with open(self.profiles_path, encoding="utf-8") as f:
                    data = json.load(f)
            except ValueError:
                raise Refusal("profiles.json is not valid JSON; run /daily-set-up --setup")
            if not isinstance(data, dict) or not isinstance(data.get("profiles", []), list):
                raise Refusal("profiles.json has the wrong shape; run /daily-set-up --setup")
            profiles = []
            for p in data.get("profiles", []):
                p = p if isinstance(p, dict) else {}
                email, pdir = p.get("email"), p.get("profile_dir")
                if not isinstance(email, str) or "@" not in email or not isinstance(pdir, str) \
                        or not PROFILE_DIR_RE.fullmatch(pdir):
                    raise Refusal("profiles.json has a bad profile entry")
                profiles.append({"email": email, "profile_dir": pdir})
            if not profiles or len({p["email"] for p in profiles}) != len(profiles):
                raise Refusal("profiles.json needs unique profile emails")
            safe = data.get("safe_to_close", [])
            if not isinstance(safe, list) or any(not isinstance(s, str) or not s.startswith("chrome-extension://")
                                                  for s in safe):
                raise Refusal("safe_to_close entries must be chrome-extension:// URLs")
            self._registry = (profiles, set(safe))
            self._safe_list = list(safe)
        return self._registry

    def emails(self):
        return [p["email"] for p in self.registry()[0]]

    def profile_dir(self, email):
        for p in self.registry()[0]:
            if p["email"] == email:
                return p["profile_dir"]
        raise Refusal("unknown profile")

    def now_iso(self):
        return datetime.datetime.fromtimestamp(self.clock()).astimezone().isoformat(timespec="seconds")

    # lock
    def lock(self):
        ensure_dir(self.tool_dir)
        ensure_dir(self.state_dir)
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise Refusal("run in progress")
        self._lock_fd = fd

    def unlock(self):
        if self._lock_fd is not None:
            fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            os.close(self._lock_fd)
            self._lock_fd = None

    # run state
    def load_run(self):
        if not os.path.exists(self.run_path):
            return None
        with open(self.run_path, encoding="utf-8") as f:
            return json.load(f)

    def save_run(self, run):
        ensure_dir(self.state_dir)
        atomic_write(self.run_path, json.dumps(run, indent=1, sort_keys=True) + "\n")

    # doc
    def load_doc(self):
        if not os.path.exists(self.doc_path):
            raise Refusal("no doc yet; run doc-init")
        with open(self.doc_path, encoding="utf-8") as f:
            return parse_doc(f.read(), self.emails())

    def save_doc(self, doc):
        atomic_write(self.doc_path, doc.render())

    # chrome
    def call(self, _script, **args):
        return self.jxa(_script, args)

    def snapshot(self):
        r = self.call("snapshot")
        if not r.get("running"):
            raise Refusal("Chrome is not running; open it first")
        return r["windows"]


# --------------------------------------------------------------------------- doc model

class Link:
    __slots__ = ("id", "url", "title", "mark")

    def __init__(self, lid, url, title, mark=None):
        self.id, self.url, self.title, self.mark = lid, url, clean_title(title), mark

    @property
    def lid(self):
        return "L%d" % self.id

    def render(self):
        mark = "(%s) " % MARK_TEXT[self.mark] if self.mark else ""
        return ("- L%d %s%s | %s" % (self.id, mark, self.url, self.title)).rstrip()

    def brief(self, email=None):
        out = {"link_id": self.lid, "title": display_title(self.title, self.url), "host": host_of(self.url)}
        if email:
            out["profile"] = email
        return out


class Doc:
    def __init__(self, emails):
        self.state, self.captured_at, self.next_id = "empty", "", 1
        self.sections = {e: [] for e in emails}

    def all(self):
        for email, links in self.sections.items():
            for link in links:
                yield email, link

    def find(self, lid):
        for email, link in self.all():
            if link.lid == lid:
                return email, link
        return None, None

    def add(self, email, url, title):
        if not valid_url(url) or is_beacon(url):
            raise ValueError("unsaveable URL")
        link = Link(self.next_id, url, title)
        self.next_id += 1
        self.sections[email].append(link)
        return link

    def render(self):
        out = [DOC_TITLE, "", "state: " + self.state, ("captured_at: " + self.captured_at).rstrip(),
               "next_id: %d" % self.next_id, "", DOC_NOTE]
        for email, links in self.sections.items():
            out += ["", "## " + email] + [l.render() for l in links]
        return "\n".join(out) + "\n"


def parse_doc(text, emails):
    doc = Doc(emails)
    seen = {"title": False, "state": False, "captured_at": False, "next_id": False}
    current, sections, ids = None, set(), set()

    def bad(n, why="is not valid"):
        raise Refusal("doc line %d %s; fix it by hand or restore a backup" % (n, why))

    for n, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip()
        if not line:
            continue
        if current is None:
            if line == DOC_TITLE and not seen["title"]:
                seen["title"] = True
                continue
            m = re.match(r"^state: (\S+)$", line)
            if m and not seen["state"] and m.group(1) in STATES:
                doc.state, seen["state"] = m.group(1), True
                continue
            m = re.match(r"^captured_at:(?: (\S+))?$", line)
            if m and not seen["captured_at"]:
                doc.captured_at, seen["captured_at"] = m.group(1) or "", True
                continue
            m = re.match(r"^next_id: (\d+)$", line)
            if m and not seen["next_id"]:
                doc.next_id, seen["next_id"] = int(m.group(1)), True
                continue
            if line.startswith("<!--") and line.endswith("-->"):
                continue
        if line.startswith("## "):
            email = line[3:]
            if email not in doc.sections or email in sections:
                bad(n, "names an unknown or repeated profile")
            current = email
            sections.add(email)
            continue
        m = LINE_RE.match(line)
        if m and current is not None:
            lid, mark, url, title = int(m.group(1)), m.group(2), m.group(3), m.group(4) or ""
            if not valid_url(url):
                bad(n, "has a URL that is not http(s)")
            if lid in ids:
                bad(n, "repeats a link ID")
            ids.add(lid)
            doc.sections[current].append(Link(lid, url, title, TEXT_MARK.get(mark)))
            continue
        bad(n)
    if not all(seen.values()):
        raise Refusal("doc header is incomplete; fix it by hand or restore a backup")
    if sections != set(doc.sections):
        raise Refusal("doc is missing a profile section; fix it by hand or restore a backup")
    if ids and max(ids) >= doc.next_id:
        raise Refusal("doc next_id is lower than a link ID; fix it by hand or restore a backup")
    return doc


# --------------------------------------------------------------------------- run state helpers

def windows_by_id(snap):
    return {w["id"]: w for w in snap}


def require_fresh_run(ctx, snap):
    run = ctx.load_run()
    if not run or run.get("map") or ctx.clock() - run.get("created_at", 0) > FRESH_S:
        raise Refusal("run map first")
    live = windows_by_id(snap)
    if not run.get("home") or any(h["window_id"] not in live for h in run["home"].values()):
        raise Refusal("run map first")
    return run


def prune_run(run, snap):
    """Drop windows, bindings and pauses whose window or tab no longer exists."""
    live = windows_by_id(snap)
    run["windows"] = {w: e for w, e in run.get("windows", {}).items() if w in live}
    tabs = {(w["id"], t["id"]) for w in snap for t in w["tabs"]}
    run["links"] = {l: b for l, b in run.get("links", {}).items() if (b["window_id"], b["tab_id"]) in tabs}
    if run.get("paused") != "all":
        run["paused"] = [w for w in run.get("paused", []) if w in live]


def is_paused(run, wid):
    return run.get("paused") == "all" or wid in run.get("paused", [])


def pause(run, wid):
    if run.get("paused") != "all" and wid not in run.setdefault("paused", []):
        run["paused"].append(wid)


def binding_for_tab(run, tid):
    for lid, b in run.get("links", {}).items():
        if b["tab_id"] == tid:
            return lid, b
    return None, None


def wait_tab_gone(ctx, wid, tid):
    deadline = ctx.clock() + CLOSE_POLL_S
    while True:
        r = ctx.call("tab_ids", win=wid)
        if not r.get("found") or tid not in r["tabs"]:
            return True
        if ctx.clock() >= deadline:
            return False
        ctx.sleep(POLL_S)


def find_url(snap, needle):
    return [(w["id"], t["id"]) for w in snap if w["mode"] == "normal" for t in w["tabs"] if needle in t["url"]]


def read_info_cache(ctx):
    """Chrome's Local State profile cache; a clean refusal when it is missing or unreadable."""
    try:
        with open(ctx.local_state, encoding="utf-8") as f:
            cache = json.load(f).get("profile", {}).get("info_cache", {})
    except FileNotFoundError:
        raise Refusal("Chrome's Local State not found; open Chrome once, then retry")
    except (ValueError, AttributeError):
        raise Refusal("Chrome's Local State could not be read; quit and reopen Chrome, then retry")
    return cache if isinstance(cache, dict) else {}


def folder_key(pdir):
    return (0, 0) if pdir == "Default" else (1, int(pdir.split(" ")[1]))


def chrome_profiles(ctx):
    """Profile folders in Chrome's Local State that exist on disk, by folder: [{profile_dir, name, email}].

    email is the signed-in account, or None. name is user-chosen text, trimmed and scrubbed."""
    cache = read_info_cache(ctx)
    base = os.path.dirname(ctx.local_state)
    rows = []
    for pdir, info in cache.items():
        if not PROFILE_DIR_RE.fullmatch(pdir) or not isinstance(info, dict) \
                or not os.path.isdir(os.path.join(base, pdir)):
            continue
        user, name = info.get("user_name"), info.get("name")
        rows.append({"profile_dir": pdir, "name": short(scrub(name if isinstance(name, str) else "")),
                     "email": user if isinstance(user, str) and EMAIL_RE.fullmatch(user) else None})
    return sorted(rows, key=lambda r: folder_key(r["profile_dir"]))


def read_doc_state(ctx):
    """Doc state for setup: "none" when missing, else the parsed state. Parses against the doc's own
    section headers, so a doc left over from an older or broken registry can still be checked."""
    if not os.path.exists(ctx.doc_path):
        return "none"
    with open(ctx.doc_path, encoding="utf-8") as f:
        text = f.read()
    heads = [line.rstrip()[3:] for line in text.split("\n") if line.startswith("## ")]
    if len(set(heads)) != len(heads):
        raise Refusal("doc repeats a profile section; fix it by hand or restore a backup")
    return parse_doc(text, heads).state


# --------------------------------------------------------------------------- commands

def cmd_profiles(ctx, a):
    profiles, safe = ctx.registry()
    cache = read_info_cache(ctx)
    base = os.path.dirname(ctx.local_state)
    rows = []
    for p in profiles:
        rows.append({"email": p["email"], "profile_dir": p["profile_dir"],
                     "folder_exists": os.path.isdir(os.path.join(base, p["profile_dir"])),
                     "user_name_matches": (cache.get(p["profile_dir"]) or {}).get("user_name") == p["email"]})
    ok = all(r["folder_exists"] and r["user_name_matches"] for r in rows)
    out = {"ok": ok, "profiles": rows, "safe_to_close": len(safe)}
    if not ok:
        out["error"] = "profiles.json does not match Chrome's Local State"
    return out


def cmd_setup_scan(ctx, a):
    chrome = chrome_profiles(ctx)
    out = {"ok": True, "registry_exists": os.path.exists(ctx.profiles_path), "registry_count": None}
    emails = []
    if out["registry_exists"]:
        try:
            emails = ctx.emails()
            out["registry_count"] = len(emails)
        except Refusal as e:
            out["registry_error"] = str(e)
    try:
        out["doc_state"] = read_doc_state(ctx)
    except Refusal as e:
        out["doc_state"], out["doc_error"] = None, str(e)
    for r in chrome:
        r["registered"] = r["email"] is not None and r["email"] in emails
        r["order"] = emails.index(r["email"]) + 1 if r["registered"] else None
    chrome.sort(key=lambda r: (r["order"] is None, r["order"] or 0, folder_key(r["profile_dir"])))
    out["chrome_profiles"] = chrome
    out["signed_in"] = sum(1 for r in chrome if r["email"])
    out["not_signed_in"] = len(chrome) - out["signed_in"]
    return out


def cmd_setup_write(ctx, a):
    emails = a.profile
    if len(set(emails)) != len(emails):
        raise Refusal("a profile is listed more than once")
    found = {}
    for r in chrome_profiles(ctx):
        if r["email"]:
            found.setdefault(r["email"], []).append(r["profile_dir"])
    unknown = [e for e in emails if e not in found]
    if unknown:
        raise Refusal("not the signed-in account of any Chrome profile: %s" % ", ".join(short(e) for e in unknown))
    shared = [e for e in emails if len(found[e]) > 1]
    if shared:
        raise Refusal("signed in to more than one Chrome profile: %s" % ", ".join(shared))
    state = read_doc_state(ctx)
    if state not in ("none", "empty"):
        raise Refusal("links are still saved; run /daily-set-up first")
    new = [{"email": e, "profile_dir": found[e][0]} for e in emails]

    old_profiles, safe, exists = None, [], os.path.exists(ctx.profiles_path)
    if exists:
        try:
            old_profiles = ctx.registry()[0]
            safe = ctx._safe_list
        except Refusal:
            pass
    if old_profiles == new:
        return {"ok": True, "profiles": new, "backup": None, "doc_reset": False, "map_reset": False,
                "unchanged": True}

    ensure_dir(ctx.tool_dir)
    backup = None
    if exists:
        backup = ctx.profiles_path + ".bak"
        with open(ctx.profiles_path, encoding="utf-8", errors="replace") as f:
            atomic_write(backup, f.read())
    atomic_write(ctx.profiles_path, json.dumps({"profiles": new, "safe_to_close": safe}, indent=2) + "\n")
    ctx._registry = None
    doc_reset = state == "empty"
    if doc_reset:
        ctx.save_doc(Doc(emails))
    map_reset = os.path.exists(ctx.run_path)
    if map_reset:
        os.unlink(ctx.run_path)
    return {"ok": True, "profiles": new, "backup": backup, "doc_reset": doc_reset, "map_reset": map_reset,
            "unchanged": False}


def cmd_doc_init(ctx, a):
    if os.path.exists(ctx.doc_path):
        raise Refusal("doc already exists")
    os.makedirs(os.path.dirname(ctx.doc_path), exist_ok=True)
    ctx.save_doc(Doc(ctx.emails()))
    return {"ok": True, "state": "empty"}


def cmd_doc_begin(ctx, a):
    doc = ctx.load_doc()
    resumed = appended = False
    if doc.state == "captured":
        if not a.append:
            raise Refusal("doc holds captured links that were never reopened; run /daily-set-up or use --append")
        appended = True
    elif doc.state == "capturing":
        resumed = True
    if doc.state == "empty":
        run = ctx.load_run()
        if run is not None and run.get("links"):
            run["links"] = {}
            ctx.save_run(run)
    doc.state = "capturing"
    ctx.save_doc(doc)
    return {"ok": True, "state": doc.state, "resumed": resumed, "appended": appended}


def cmd_map(ctx, a):
    emails = ctx.emails()
    snap = ctx.snapshot()
    start = ctx.clock()
    run = ctx.load_run() or {}
    m = run.get("map")
    if not m:
        prune_run(run, snap)
        m = run["map"] = {"ruled_out": {}, "timed_out": [], "beacons": [],
                          "preexisting": find_url(snap, BEACON_PREFIX)}
        run.update(windows={}, home={}, attempted=[], run_id=uuid.uuid4().hex[:12])
        ctx.save_run(run)
    windows = run["windows"]

    def fire(email, front=None):
        """Launch one beacon for email (optionally after fronting a window); return (win, tab) or None."""
        nonce = uuid.uuid4().hex[:16]
        if front is not None:
            if not ctx.call("front", win=front, activate=True).get("found"):
                return "gone"
            ctx.sleep(POLL_S)
        ctx.launcher(ctx.profile_dir(email), [BEACON_PREFIX + nonce])
        deadline = ctx.clock() + BEACON_WAIT_S
        while True:
            s = ctx.snapshot()
            hits = find_url(s, nonce)
            if hits:
                wid, tid = hits[0]
                m["beacons"].append({"email": email, "window_id": wid, "tab_id": tid})
                # A landing proves the window's profile. It overrides "skip", which is only an inference.
                if windows.get(wid) in (None, "needs_confirm", "skip") and windows_by_id(s)[wid]["mode"] == "normal":
                    windows[wid] = email
                return hits[0]
            if ctx.clock() >= deadline:
                return None
            ctx.sleep(POLL_S)

    more = False
    for w in snap:
        wid = w["id"]
        if w["mode"] != "normal" or wid in windows:
            continue
        ruled = m["ruled_out"].setdefault(wid, [])
        for email in emails:
            if wid in windows or email in ruled:
                continue
            hit = None
            # Chrome can lag in taking the fronted window as last-active, so a beacon that lands in
            # another window is retried once before it rules the profile out.
            for _ in range(2):
                if ctx.clock() - start > BUDGET_S:
                    more = True
                    break
                hit = fire(email, front=wid)
                if hit == "gone" or hit is None or hit[0] == wid:
                    break
            else:
                ruled.append(email)
            if more or hit == "gone":
                break
            if hit is None and wid not in m["timed_out"]:
                m["timed_out"].append(wid)
            ctx.save_run(run)
        if more:
            break
        if wid not in windows:
            windows[wid] = "needs_confirm" if wid in m["timed_out"] else "skip"
            ctx.save_run(run)

    missing_home = []
    if not more:
        for email in emails:
            if email in windows.values():
                continue
            if ctx.clock() - start > BUDGET_S:
                more = True
                break
            if not fire(email):
                missing_home.append(email)
            ctx.save_run(run)
    if more:
        ctx.save_run(run)
        return {"ok": True, "more": True}

    # Home tab: an existing beacon tab in the profile's windows wins, else the first beacon of this run.
    snap = ctx.snapshot()
    live_tabs = {(w["id"], t["id"]) for w in snap for t in w["tabs"]}
    beacon_tabs = [tuple(x) for x in m["preexisting"]] + [(b["window_id"], b["tab_id"]) for b in m["beacons"]]
    beacon_tabs += [(w["id"], t["id"]) for w in snap for t in w["tabs"] if is_beacon(t["url"])]   # unrecorded last
    beacon_tabs = [b for i, b in enumerate(beacon_tabs) if b in live_tabs and b not in beacon_tabs[:i]]
    home = {}
    for wid, tid in beacon_tabs:
        email = windows.get(wid)
        if email in emails and email not in home:
            home[email] = {"window_id": wid, "tab_id": tid}
    # Close every other beacon in the registered profiles' windows, including ones fired by a pass that was
    # killed before it could record them.
    for w in snap:
        email = windows.get(w["id"])
        if email not in emails:
            continue
        for t in w["tabs"]:
            if is_beacon(t["url"]) and home[email]["tab_id"] != t["id"]:
                ctx.call("tab_close", win=w["id"], tab=t["id"], url=t["url"])   # closes only if still the beacon
    run["home"] = home

    snap = ctx.snapshot()
    prune_run(run, snap)
    for wid, label in run["windows"].items():
        name = label if label in emails else ("skip:other-profile" if label == "skip" else "")
        ctx.call("set_name", win=wid, name=name)
    del run["map"]
    run["created_at"] = ctx.clock()
    ctx.save_run(run)

    live = windows_by_id(snap)
    per = {}
    for email in emails:
        wins = [w for w, e in run["windows"].items() if e == email]
        h = home.get(email)
        per[email] = {"windows": len(wins), "home_window": h and h["window_id"], "home_tab": h and h["tab_id"]}
    needs = []
    for wid, label in run["windows"].items():
        if label == "needs_confirm":
            w = live[wid]
            r = ctx.call("tab_read", win=wid, tab=w["tabs"][0]["id"]) if w["tabs"] else {}
            needs.append({"window_id": wid, "tabs": len(w["tabs"]), "host": host_of(r.get("url", ""))})
    return {"ok": True, "more": False, "profiles": per,
            "skipped_windows": sum(1 for e in run["windows"].values() if e == "skip"),
            "incognito_windows": sum(1 for w in snap if w["mode"] != "normal"),
            "needs_confirm": needs, "missing_home": missing_home}


def cmd_label(ctx, a):
    snap = ctx.snapshot()
    run = ctx.load_run()
    if not run or run.get("map"):
        raise Refusal("run map first")
    if a.window not in windows_by_id(snap):
        raise Refusal("no such window")
    if a.profile is not None and a.profile not in ctx.emails():
        raise Refusal("unknown profile")
    label = a.profile if a.profile is not None else "skip"
    run.setdefault("windows", {})[a.window] = label
    ctx.call("set_name", win=a.window, name=a.profile if a.profile is not None else "skip:other-profile")
    ctx.save_run(run)
    return {"ok": True, "window_id": a.window, "label": label}


def cmd_capture(ctx, a):
    email = a.profile
    if email not in ctx.emails():
        raise Refusal("unknown profile")
    doc = ctx.load_doc()
    if doc.state != "capturing":
        raise Refusal("doc is not capturing; run doc-begin")
    snap = ctx.snapshot()
    run = require_fresh_run(ctx, snap)
    home = run["home"].get(email)
    if not home:
        raise Refusal("profile has no home tab; run map first")
    safe = ctx.registry()[1]
    start = ctx.clock()
    stats = {"saved": 0, "internal_closed": 0}
    unsupported, handled = set(), set()
    more = False

    def unbind(lid):
        run["links"].pop(lid, None)

    def close_step(wid, tid, link):
        retries = run["links"][link.lid].get("retries", 0)
        while True:
            r = ctx.call("tab_close", win=wid, tab=tid, url=link.url)
            if r["status"] == "gone":
                unbind(link.lid)
                stats["saved"] += 1
                return
            if r["status"] == "changed":
                if classify(r["url"], safe) != "http":
                    unbind(link.lid)         # old URL stays saved; the tab is handled afresh next pass
                    stats["saved"] += 1
                    handled.discard(tid)
                    return
                link.url, link.title = r["url"], clean_title(r.get("title", ""))
                retries += 1
                run["links"][link.lid]["retries"] = retries
                if retries > MAX_URL_RETRIES:
                    link.mark = "waiting"
                    pause(run, wid)
                ctx.save_run(run)
                ctx.save_doc(doc)
                if link.mark == "waiting":
                    return
                continue
            if wait_tab_gone(ctx, wid, tid):
                unbind(link.lid)
                stats["saved"] += 1
            else:
                link.mark = "waiting"
                pause(run, wid)
                ctx.save_doc(doc)
            ctx.save_run(run)
            return

    def process(wid, tid):
        lid, _ = binding_for_tab(run, tid)
        link = doc.find(lid)[1] if lid else None
        if lid and (link is None or doc.find(lid)[0] != email):
            unbind(lid)
            link = None
        if link is not None:
            if link.mark is not None:
                return                       # waiting, dropped or left open: the user decides via resolve
            return close_step(wid, tid, link)
        r = ctx.call("tab_read", win=wid, tab=tid)
        if not r.get("found"):
            return
        kind = classify(r["url"], safe)
        if kind == "internal":
            if ctx.call("tab_close", win=wid, tab=tid, url=r["url"])["status"] == "closed":
                stats["internal_closed"] += 1
            return
        if kind == "unsupported":
            unsupported.add(tid)
            return
        lid = "L%d" % doc.next_id
        run["links"][lid] = {"tab_id": tid, "window_id": wid, "retries": 0}
        ctx.save_run(run)                    # bind first: a crash here never yields a duplicate line
        link = doc.add(email, r["url"], r["title"])
        ctx.save_doc(doc)
        close_step(wid, tid, link)

    while not more:
        snap = ctx.snapshot()
        prune_run(run, snap)
        work = [(w["id"], t["id"]) for w in snap if run["windows"].get(w["id"]) == email
                for t in w["tabs"] if t["id"] != home["tab_id"] and t["id"] not in handled]
        if not work:
            break
        for wid, tid in work:
            if is_paused(run, wid):
                handled.add(tid)
                continue
            if ctx.clock() - start > BUDGET_S:
                more = True
                break
            handled.add(tid)
            process(wid, tid)
    ctx.save_run(run)

    snap = ctx.snapshot()
    left = sum(1 for w in snap if run["windows"].get(w["id"]) == email
               and any(t["id"] != home["tab_id"] for t in w["tabs"]))
    blocked = [l.brief() for e, l in doc.all() if e == email and l.mark == "waiting"]
    return {"ok": True, "profile": email, "saved": stats["saved"], "internal_closed": stats["internal_closed"],
            "unsupported_left_open": len(unsupported), "blocked": blocked, "left_windows": left,
            "unmapped_windows": sum(1 for w in snap if w["mode"] == "normal" and w["id"] not in run["windows"]),
            "more": more}


def cmd_resolve(ctx, a):
    choice = "keep" if a.keep else "drop" if a.drop else "left_open"
    doc = ctx.load_doc()
    email, link = doc.find(a.link)
    if link is None:
        raise Refusal("no such link")
    if link.mark == "opened":
        raise Refusal("link is already opened")
    link.mark = {"keep": None, "drop": "dropped", "left_open": "left_open"}[choice]
    if a.no_close:
        ctx.save_doc(doc)
        return {"ok": True, "link_id": link.lid, "choice": choice, "result": "marked"}

    snap = ctx.snapshot()
    run = require_fresh_run(ctx, snap)
    b = run.get("links", {}).get(link.lid)
    live = b and any(w["id"] == b["window_id"] and any(t["id"] == b["tab_id"] for t in w["tabs"]) for w in snap)

    def unpause(wid):
        others = [l for l, bb in run.get("links", {}).items() if bb["window_id"] == wid and l != link.lid
                  and (doc.find(l)[1] is not None and doc.find(l)[1].mark == "waiting")]
        if not others and run.get("paused") != "all" and wid in run.get("paused", []):
            run["paused"].remove(wid)

    if not live:
        if b:
            unpause(b["window_id"])
            run["links"].pop(link.lid, None)
        ctx.save_doc(doc)
        ctx.save_run(run)
        return {"ok": True, "link_id": link.lid, "choice": choice, "result": "closed_externally"}

    wid, tid = b["window_id"], b["tab_id"]
    result = "left_open"
    if choice == "left_open":
        b["left_open"] = True
    else:
        if choice == "keep":
            r = ctx.call("tab_read", win=wid, tab=tid)
            if r.get("found") and classify(r["url"], ctx.registry()[1]) == "http" and not is_beacon(r["url"]):
                link.url, link.title = r["url"], clean_title(r.get("title", ""))
        ctx.save_doc(doc)
        ctx.call("tab_close", win=wid, tab=tid, url=None)
        if wait_tab_gone(ctx, wid, tid):
            result = "closed"
            run["links"].pop(link.lid, None)
        else:
            result = "blocked"
            if choice == "keep":
                link.mark = "waiting"
    if result != "blocked":
        unpause(wid)
    ctx.save_doc(doc)
    ctx.save_run(run)
    return {"ok": True, "link_id": link.lid, "choice": choice, "result": result}


def cmd_doc_finish(ctx, a):
    doc = ctx.load_doc()
    if doc.state != "capturing":
        raise Refusal("doc is not capturing")
    waiting = [l.brief(e) for e, l in doc.all() if l.mark == "waiting"]
    if waiting:
        raise Refusal("links still wait for a save: " + ", ".join(w["link_id"] for w in waiting))
    doc.state, doc.captured_at = "captured", ctx.now_iso()
    ctx.save_doc(doc)
    return {"ok": True, "state": doc.state, "links": sum(1 for _ in doc.all())}


def cmd_doc_status(ctx, a):
    doc = ctx.load_doc()
    per = {}
    for email, links in doc.sections.items():
        marks = [l.mark for l in links]
        per[email] = {"links": len(links), "to_open": marks.count(None), "waiting": marks.count("waiting"),
                      "opened": marks.count("opened"), "dropped": marks.count("dropped"),
                      "left_open": marks.count("left_open")}
    return {"ok": True, "state": doc.state, "captured_at": doc.captured_at, "profiles": per,
            "opened": sum(p["opened"] for p in per.values()),
            "waiting": [l.brief(e) for e, l in doc.all() if l.mark == "waiting"]}


def cmd_open(ctx, a):
    email = a.profile
    if email not in ctx.emails():
        raise Refusal("unknown profile")
    doc = ctx.load_doc()
    if doc.state != "captured":
        raise Refusal("doc is not captured")
    snap = ctx.snapshot()
    run = require_fresh_run(ctx, snap)
    home = run["home"].get(email)
    if not home:
        raise Refusal("profile has no home tab; run map first")
    links = [l for e, l in doc.all() if e == email and l.mark is None]
    attempted = run.setdefault("attempted", [])
    if a.link:
        wanted = set(a.link)
        if not wanted <= {l.lid for l in links}:
            raise Refusal("--link names a link that is not waiting to open in this profile")
        targets = [l for l in links if l.lid in wanted]
    else:
        targets = [l for l in links if l.lid not in attempted]
    start = ctx.clock()
    opened, missing, more = 0, [], False

    for i in range(0, len(targets), CHUNK):
        if ctx.clock() - start > BUDGET_S:
            more = True
            break
        chunk = targets[i:i + CHUNK]
        before = {t["id"] for w in ctx.snapshot() for t in w["tabs"]}
        ctx.call("front", win=home["window_id"], activate=True)
        ctx.sleep(POLL_S)
        ctx.launcher(ctx.profile_dir(email), [l.url for l in chunk])
        for l in chunk:
            if l.lid not in attempted:
                attempted.append(l.lid)
        ctx.save_run(run)
        matched, used = {}, set()
        t0 = last_change = ctx.clock()
        last_seen = -1
        fresh = []
        while True:
            ctx.sleep(1)
            fresh = [(t["id"], t["url"]) for w in ctx.snapshot() if w["mode"] == "normal"
                     and run["windows"].get(w["id"], email) == email for t in w["tabs"] if t["id"] not in before]
            for key in (lambda u: u, normalize):
                for l in chunk:
                    if l.lid in matched:
                        continue
                    for tid, url in fresh:
                        if tid not in used and valid_url(url) and key(url) == key(l.url):
                            matched[l.lid] = tid
                            used.add(tid)
                            break
            now = ctx.clock()
            if len(fresh) != last_seen:
                last_seen, last_change = len(fresh), now
            if len(matched) == len(chunk) or now - t0 >= OPEN_WAIT_S or \
                    (len(fresh) >= len(chunk) and now - last_change >= OPEN_SETTLE_S):
                break
        left_links = [l for l in chunk if l.lid not in matched]
        left_tabs = [tid for tid, _ in fresh if tid not in used]
        if len(left_links) == 1 and len(left_tabs) == 1:
            matched[left_links[0].lid] = left_tabs[0]
        for l in chunk:
            if l.lid in matched:
                l.mark = "opened"
                opened += 1
            else:
                missing.append(l.brief())
        ctx.save_doc(doc)
    ctx.save_run(run)
    remaining = sum(1 for l in links if l.mark is None and l.lid not in attempted)
    return {"ok": True, "profile": email, "opened": opened, "missing": missing, "remaining": remaining,
            "more": more}


def cmd_tidy(ctx, a):
    email = a.profile
    if email not in ctx.emails():
        raise Refusal("unknown profile")
    snap = ctx.snapshot()
    run = require_fresh_run(ctx, snap)
    home = run["home"].get(email)
    if not home:
        return {"ok": True, "profile": email, "closed": False}
    others = sum(1 for w in snap if run["windows"].get(w["id"]) == email
                 for t in w["tabs"] if t["id"] != home["tab_id"])
    url = next((t["url"] for w in snap for t in w["tabs"] if t["id"] == home["tab_id"]), "")
    if not others or not is_beacon(url):
        return {"ok": True, "profile": email, "closed": False}
    if ctx.call("tab_close", win=home["window_id"], tab=home["tab_id"], url=url)["status"] != "closed":
        return {"ok": True, "profile": email, "closed": False}
    del run["home"][email]
    if not run["home"]:
        run["created_at"] = 0                # no home left: the next command needs a new map
    ctx.save_run(run)
    return {"ok": True, "profile": email, "closed": True}


def cmd_doc_clear(ctx, a):
    doc = ctx.load_doc()
    if doc.state != "captured":
        raise Refusal("doc is not captured")
    unfinished = [l.brief(e) for e, l in doc.all() if l.mark not in FINAL_MARKS]
    if unfinished:
        out = {"ok": False, "error": "some links are not opened, dropped or left open", "missing": unfinished}
        raise RefusalWith(out)
    ensure_dir(ctx.backup_dir)
    stamp = datetime.datetime.fromtimestamp(ctx.clock()).strftime("%Y-%m-%d-%H%M")
    path, n = os.path.join(ctx.backup_dir, stamp + ".md"), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(ctx.backup_dir, "%s-%d.md" % (stamp, n))
    atomic_write(path, doc.render())
    os.utime(path, (ctx.clock(), ctx.clock()))
    backups = sorted((os.stat(os.path.join(ctx.backup_dir, f)).st_mtime, f) for f in os.listdir(ctx.backup_dir)
                     if f.endswith(".md"))
    for _, f in backups[:-KEEP_BACKUPS]:
        os.unlink(os.path.join(ctx.backup_dir, f))
    ctx.save_doc(Doc(ctx.emails()))
    run = ctx.load_run()
    if run is not None:
        run["links"], run["attempted"] = {}, []
        ctx.save_run(run)
    return {"ok": True, "state": "empty", "backup": os.path.relpath(path, ctx.root),
            "backups_kept": min(len(backups), KEEP_BACKUPS)}


def cmd_windows(ctx, a):
    snap = ctx.snapshot()
    run = ctx.load_run() or {}
    homes = {h["tab_id"] for h in run.get("home", {}).values()}
    rows = []
    for w in snap:
        only = len(w["tabs"]) == 1 and (w["tabs"][0]["id"] in homes or is_beacon(w["tabs"][0]["url"]))
        rows.append({"id": w["id"], "mode": w["mode"], "name": w["name"], "tabs": len(w["tabs"]),
                     "profile": run.get("windows", {}).get(w["id"]), "home_only": only})
    return {"ok": True, "count": len(rows), "windows": rows}


class RefusalWith(Refusal):
    def __init__(self, payload):
        super().__init__(payload["error"])
        self.payload = payload


# --------------------------------------------------------------------------- CLI

MUTATING = {"setup-write", "doc-init", "doc-begin", "map", "label", "capture", "resolve", "doc-finish", "open",
            "tidy", "doc-clear"}
COMMANDS = {"profiles": cmd_profiles, "setup-scan": cmd_setup_scan, "setup-write": cmd_setup_write,
            "doc-init": cmd_doc_init, "doc-begin": cmd_doc_begin, "map": cmd_map,
            "label": cmd_label, "capture": cmd_capture, "resolve": cmd_resolve, "doc-finish": cmd_doc_finish,
            "doc-status": cmd_doc_status, "open": cmd_open, "tidy": cmd_tidy, "doc-clear": cmd_doc_clear,
            "windows": cmd_windows}


class ArgError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ArgError(message)


def build_parser():
    p = Parser(prog="daily_tabs.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    sub.add_parser("profiles", help="check profiles.json against Chrome's Local State")
    sub.add_parser("setup-scan", help="list Chrome's profiles and the current registry (no URLs)")
    sub.add_parser("setup-write", help="write profiles.json in the given order").add_argument(
        "--profile", nargs="+", required=True, metavar="EMAIL")
    sub.add_parser("doc-init", help="create the empty link doc")
    sub.add_parser("doc-begin", help="start or resume capturing").add_argument("--append", action="store_true")
    sub.add_parser("map", help="identify every window's profile and the home tabs")
    lab = sub.add_parser("label", help="record the user's answer for a needs_confirm window")
    lab.add_argument("--window", required=True)
    g = lab.add_mutually_exclusive_group(required=True)
    g.add_argument("--profile")
    g.add_argument("--skip", action="store_true")
    sub.add_parser("capture", help="save and close one profile's tabs").add_argument("--profile", required=True)
    res = sub.add_parser("resolve", help="apply the user's answer for a waiting link")
    res.add_argument("--link", required=True)
    g = res.add_mutually_exclusive_group(required=True)
    g.add_argument("--keep", action="store_true")
    g.add_argument("--drop", action="store_true")
    g.add_argument("--leave-open", action="store_true")
    res.add_argument("--no-close", action="store_true")
    sub.add_parser("doc-finish", help="mark the capture finished")
    sub.add_parser("doc-status", help="counts and waiting links (no URLs)")
    op = sub.add_parser("open", help="reopen one profile's links")
    op.add_argument("--profile", required=True)
    op.add_argument("--link", nargs="+")
    sub.add_parser("tidy", help="close the profile's home tab if other tabs exist").add_argument("--profile",
                                                                                                  required=True)
    sub.add_parser("doc-clear", help="back up and empty the doc once every link is final")
    sub.add_parser("windows", help="list windows with tab counts (no URLs)")
    return p


def run_cli(argv, ctx):
    """Return (exit_code, output_dict)."""
    try:
        a = build_parser().parse_args(argv)
    except ArgError as e:
        return 1, {"ok": False, "error": "usage: " + str(e)}
    except SystemExit:  # --help
        return 0, None
    locked = False
    try:
        if a.cmd in MUTATING:
            ctx.lock()
            locked = True
        out = COMMANDS[a.cmd](ctx, a)
        return (0 if out.get("ok") else 1), out
    except RefusalWith as e:
        return 1, e.payload
    except Refusal as e:
        return 1, {"ok": False, "error": str(e)}
    except Exception as e:  # noqa: BLE001 - report, never leak URLs
        return 2, {"ok": False, "error": "unexpected %s: %s" % (type(e).__name__, scrub(str(e))[:200])}
    finally:
        if locked:
            ctx.unlock()


def main():
    data_dir = os.path.expanduser("~/.daily-chrome-tabs")
    ctx = Ctx(root=data_dir, tool_dir=data_dir)
    code, out = run_cli(sys.argv[1:], ctx)
    if out is not None:
        print(json.dumps(out))
    sys.exit(code)


if __name__ == "__main__":
    main()
