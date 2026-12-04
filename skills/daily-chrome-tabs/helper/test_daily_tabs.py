"""Unit tests for daily_tabs.py. No Chrome: JXA, the launcher and the clock are fakes.

Run: /usr/bin/python3 -m unittest discover -s helper -v
"""
import fcntl
import json
import os
import shutil
import stat
import tempfile
import unittest

import daily_tabs as dt

A, B, C = "a@x.com", "b@x.com", "c@x.com"
DIRS = {A: "Default", B: "Profile 4", C: "Profile 10"}
EXT_SAFE = "chrome-extension://safeext/home.html"


class FakeClock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def clock(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeChrome:
    """A small model of Chrome: windows (front first), tabs, profiles and beacon landing."""

    def __init__(self, clock):
        self.clock = clock
        self.wins = []
        self.nid = 100
        self.calls = []
        self.launches = []
        self.last = {}              # profile_dir -> last activated window id
        self.timeout_profiles = set()
        self.fail_urls = set()      # launched URLs that never open
        self.redirect = {}          # launched URL -> URL the tab shows
        self.foreign_on_launch = None
        self.on_close = None
        self.read_cost = 0
        self.launch_cost = 0
        self.lag = False            # a fronted window becomes last-active only at the next front call
        self.pending = None

    # model helpers
    def _id(self):
        self.nid += 1
        return str(self.nid)

    def add_window(self, profile, urls, mode="normal", name=""):
        w = {"id": self._id(), "profile": profile, "mode": mode, "name": name, "tabs": []}
        for u in urls:
            self.add_tab(w, u)
        self.wins.append(w)
        return w

    def add_tab(self, w, url, title=None, **kw):
        t = {"id": self._id(), "url": url, "title": title if title is not None else "Title " + url,
             "blocked": False, "changes": []}
        t.update(kw)
        w["tabs"].append(t)
        return t

    def win(self, wid):
        return next((w for w in self.wins if w["id"] == wid), None)

    def tab(self, wid, tid):
        w = self.win(wid)
        return w and next((t for t in w["tabs"] if t["id"] == tid), None)

    def find_tab(self, tid):
        for w in self.wins:
            for t in w["tabs"]:
                if t["id"] == tid:
                    return w, t
        return None, None

    def urls(self, w):
        return [t["url"] for t in w["tabs"]]

    # JXA
    def jxa(self, name, args):
        self.calls.append((name, dict(args)))
        return getattr(self, "j_" + name)(args)

    def j_snapshot(self, a):
        return {"running": True, "windows": [
            {"id": w["id"], "name": w["name"], "mode": w["mode"], "index": i + 1,
             "tabs": [{"id": t["id"], "url": t["url"]} for t in w["tabs"]]} for i, w in enumerate(self.wins)]}

    def j_front(self, a):
        w = self.win(a["win"])
        if not w:
            return {"found": False}
        self.wins.remove(w)
        self.wins.insert(0, w)
        if a.get("activate") and w["mode"] == "normal":
            if self.lag:
                if self.pending:
                    self.last[self.pending["profile"]] = self.pending["id"]
                self.pending = w
            else:
                self.last[w["profile"]] = w["id"]
        return {"found": True}

    def j_set_name(self, a):
        w = self.win(a["win"])
        if w:
            w["name"] = a["name"]
        return {"found": bool(w)}

    def j_tab_read(self, a):
        self.clock.t += self.read_cost
        t = self.tab(a["win"], a["tab"])
        return {"found": True, "url": t["url"], "title": t["title"]} if t else {"found": False}

    def j_tab_close(self, a):
        w, t = self.win(a["win"]), self.tab(a["win"], a["tab"])
        if not t:
            return {"status": "gone"}
        if t["changes"]:
            t["url"] = t["changes"].pop(0)
        if a["url"] is not None and t["url"] != a["url"]:
            return {"status": "changed", "url": t["url"], "title": t["title"]}
        if self.on_close:
            self.on_close(t)
        if not t["blocked"]:
            w["tabs"].remove(t)
            if not w["tabs"]:
                self.wins.remove(w)
        return {"status": "closed"}

    def j_tab_ids(self, a):
        w = self.win(a["win"])
        return {"found": bool(w), "tabs": [t["id"] for t in w["tabs"]] if w else []}

    # launcher
    def launcher(self, profile_dir, urls):
        for u in urls:
            assert dt.valid_url(u), u
        self.launches.append((profile_dir, list(urls)))
        self.clock.t += self.launch_cost
        if profile_dir in self.timeout_profiles:
            return
        target = self.win(self.last.get(profile_dir))
        if not target or target["mode"] != "normal":
            target = next((w for w in self.wins if w["profile"] == profile_dir and w["mode"] == "normal"), None)
        if not target:
            target = self.add_window(profile_dir, [])
            self.wins.remove(target)
            self.wins.insert(0, target)
        for u in urls:
            if u not in self.fail_urls:
                self.add_tab(target, self.redirect.get(u, u))
        if self.foreign_on_launch:
            self.add_tab(target, self.foreign_on_launch)
        self.last[profile_dir] = target["id"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.tool = os.path.join(self.tmp, "tools", "daily-tabs")
        os.makedirs(self.tool)
        os.makedirs(os.path.join(self.tmp, "docs"))
        self.write_profiles([EXT_SAFE])
        chrome_dir = os.path.join(self.tmp, "Chrome")
        for d in DIRS.values():
            os.makedirs(os.path.join(chrome_dir, d))
        self.local_state = os.path.join(chrome_dir, "Local State")
        self.write_local_state({d: {"user_name": e, "name": "x"} for e, d in DIRS.items()})
        self.clock = FakeClock()
        self.chrome = FakeChrome(self.clock)
        self.ctx = dt.Ctx(self.tmp, self.tool, jxa=self.chrome.jxa, launcher=self.chrome.launcher,
                          clock=self.clock.clock, sleep=self.clock.sleep, local_state=self.local_state)

    def write_profiles(self, safe):
        with open(os.path.join(self.tool, "profiles.json"), "w") as f:
            json.dump({"profiles": [{"email": e, "profile_dir": d} for e, d in DIRS.items()],
                       "safe_to_close": safe}, f)

    def write_local_state(self, cache):
        with open(self.local_state, "w") as f:
            json.dump({"profile": {"info_cache": cache}}, f)

    def cli(self, *argv, code=0):
        got, out = dt.run_cli(list(argv), self.ctx)
        self.assertEqual(got, code, out)
        return out

    @property
    def doc_path(self):
        return os.path.join(self.tmp, "docs", "daily-links.md")

    def doc_text(self):
        with open(self.doc_path) as f:
            return f.read()

    def doc(self):
        return dt.parse_doc(self.doc_text(), [A, B, C])

    def run_state(self):
        with open(os.path.join(self.tool, "state", "run.json")) as f:
            return json.load(f)

    def write_doc(self, doc):
        dt.atomic_write(self.doc_path, doc.render())

    def links(self, email=None):
        return [l for e, l in self.doc().all() if email is None or e == email]

    def standard_windows(self):
        """Two Default windows, one Profile 4 window, one out-of-scope window, one incognito window."""
        self.w1 = self.chrome.add_window("Default", ["https://a.com/1", "https://a.com/2"])
        self.w2 = self.chrome.add_window("Default", ["https://a.com/3"])
        self.w3 = self.chrome.add_window("Profile 4", ["https://b.com/1"])
        self.w4 = self.chrome.add_window("Profile 7", ["https://other.com/"])
        self.w5 = self.chrome.add_window("Default", ["https://private.com/"], mode="incognito")
        self.chrome.last = {"Default": self.w2["id"], "Profile 4": self.w3["id"], "Profile 7": self.w4["id"]}

    def ready_to_capture(self):
        self.cli("doc-init")
        self.cli("doc-begin")
        return self.cli("map")

    def home(self, email):
        return self.run_state()["home"][email]


# --------------------------------------------------------------------------- doc

class DocTests(Base):
    def sample(self):
        d = dt.Doc([A, B, C])
        d.add(A, "https://example.com/a", "Example A")
        d.add(A, "https://docs.google.com/document/d/x/edit", "Q4 | notes\nline")
        d.add(B, "http://example.com/b", "")
        d.sections[A][1].mark = "waiting"
        d.sections[B][0].mark = "opened"
        d.add(B, "https://example.com/c", "C").mark = "left_open"
        d.add(A, "https://example.com/old", "Old").mark = "dropped"
        return d

    def test_render_parse_round_trip(self):
        d = self.sample()
        text = d.render()
        again = dt.parse_doc(text, [A, B, C])
        self.assertEqual(again.render(), text)
        self.assertEqual([(l.lid, l.mark) for _, l in again.all()],
                         [("L1", None), ("L2", "waiting"), ("L5", "dropped"), ("L3", "opened"), ("L4", "left_open")])
        self.assertIn("- L2 (waiting for save) https://docs.google.com/document/d/x/edit | Q4 notes line", text)

    def test_doc_init_creates_once_with_mode_600(self):
        out = self.cli("doc-init")
        self.assertEqual(out["state"], "empty")
        self.assertEqual(stat.S_IMODE(os.stat(self.doc_path).st_mode), 0o600)
        d = self.doc()
        self.assertEqual((d.state, d.next_id, list(d.sections)), ("empty", 1, [A, B, C]))
        self.assertIn("refuses a doc it cannot parse", self.doc_text())
        self.assertEqual(self.cli("doc-init", code=1)["error"], "doc already exists")

    def test_next_id_increments(self):
        d = dt.Doc([A, B, C])
        self.assertEqual([d.add(A, "https://x.com/%d" % i, "").id for i in range(3)], [1, 2, 3])
        self.assertEqual(d.next_id, 4)

    def test_url_validation_rejections(self):
        for bad in ("file:///etc/passwd", "javascript:alert(1)", "-https://x.com", "https://a b"):
            with self.subTest(bad=bad):
                d = dt.Doc([A, B, C])
                text = d.render().replace("## " + A, "## %s\n- L1 %s | t" % (A, bad)).replace("next_id: 1",
                                                                                              "next_id: 2")
                with self.assertRaises(dt.Refusal):
                    dt.parse_doc(text, [A, B, C])
                with self.assertRaises(ValueError):
                    d.add(A, bad, "t")
        self.assertFalse(dt.valid_url("-https://x.com"))

    def test_bad_line_exits_1_naming_line_and_leaves_file_identical(self):
        self.cli("doc-init")
        text = self.doc_text().replace("## " + A, "## " + A + "\nthis is not a link line")
        with open(self.doc_path, "w") as f:
            f.write(text)
        bad_line = text.split("\n").index("this is not a link line") + 1
        before = self.doc_text()
        for cmd in (["doc-begin"], ["doc-status"], ["doc-finish"], ["doc-clear"]):
            out = self.cli(*cmd, code=1)
            self.assertIn("line %d" % bad_line, out["error"])
        self.assertEqual(self.doc_text(), before)

    def test_unknown_profile_section_and_low_next_id_refused(self):
        d = dt.Doc([A, B, C])
        with self.assertRaises(dt.Refusal):
            dt.parse_doc(d.render().replace("## " + C, "## evil@x.com"), [A, B, C])
        d.add(A, "https://x.com", "")
        with self.assertRaises(dt.Refusal):
            dt.parse_doc(d.render().replace("next_id: 2", "next_id: 1"), [A, B, C])

    def test_title_sanitising(self):
        self.assertEqual(dt.clean_title("a|b\nc\x07d e   f"), "a b c d e f")
        self.assertEqual(len(dt.short("x" * 200)), 80)

    def test_output_titles_never_carry_the_url(self):
        url = "https://x.com/reset?token=SECRET"
        for title in (url, "x.com/reset?token=SECRET", "www.x.com/reset", "Reset /reset page",
                      "see https://evil.com/?t=1 now", "token=SECRET"):
            with self.subTest(title=title):
                brief = dt.Link(1, url, title).brief()
                self.assertNotIn("SECRET", json.dumps(brief))
                self.assertNotIn("://", json.dumps(brief))
        self.assertEqual(dt.Link(1, url, "Password reset").brief()["title"], "Password reset")
        self.assertEqual(dt.Link(1, url, url).brief()["title"], "x.com")

    def test_url_with_trailing_newline_rejected(self):
        self.assertFalse(dt.valid_url("https://x.com/a\n"))
        with self.assertRaises(dt.Refusal):
            dt.real_launcher("Default\n", ["https://x.com"])

    def test_beacon_urls_never_saved(self):
        with self.assertRaises(ValueError):
            dt.Doc([A, B, C]).add(A, dt.BEACON_PREFIX + "abc", "")
        self.assertEqual(dt.classify(dt.BEACON_PREFIX + "abc", set()), "internal")
        self.assertEqual(dt.classify("https://example.com/?dailytabs_beacon=x", set()), "http")


class LockAndStateTests(Base):
    def test_lock_held_refuses_mutating_commands(self):
        self.cli("doc-init")
        os.makedirs(os.path.join(self.tool, "state"), exist_ok=True)
        fd = os.open(os.path.join(self.tool, "state", ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            self.assertEqual(self.cli("doc-begin", code=1)["error"], "run in progress")
            self.assertEqual(self.cli("map", code=1)["error"], "run in progress")
            self.cli("doc-status")                      # read-only commands still work
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        self.cli("doc-begin")

    def test_state_transitions(self):
        self.cli("doc-begin", code=1)                   # no doc yet
        self.cli("doc-init")
        self.cli("doc-finish", code=1)                  # empty -> finish refused
        self.cli("doc-clear", code=1)                   # empty -> clear refused
        self.assertFalse(self.cli("doc-begin")["resumed"])
        self.assertTrue(self.cli("doc-begin")["resumed"])
        self.cli("doc-clear", code=1)                   # capturing -> clear refused
        self.cli("open", "--profile", A, code=1)        # capturing -> open refused
        self.assertEqual(self.cli("doc-finish")["state"], "captured")
        self.assertIn("--append", self.cli("doc-begin", code=1)["error"])
        out = self.cli("doc-begin", "--append")
        self.assertTrue(out["appended"])
        self.assertEqual(self.doc().state, "capturing")

    def test_doc_finish_refused_while_waiting(self):
        self.cli("doc-init")
        self.cli("doc-begin")
        d = self.doc()
        d.add(A, "https://x.com", "").mark = "waiting"
        self.write_doc(d)
        self.assertIn("L1", self.cli("doc-finish", code=1)["error"])

    def test_usage_errors_exit_1(self):
        self.assertIn("usage", self.cli("resolve", "--link", "L1", code=1)["error"])
        self.assertIn("usage", self.cli("nope", code=1)["error"])


# --------------------------------------------------------------------------- map

class MapTests(Base):
    def test_map_identifies_windows_and_homes(self):
        self.standard_windows()
        out = self.cli("map")
        run = self.run_state()
        self.assertEqual(run["windows"][self.w1["id"]], A)
        self.assertEqual(run["windows"][self.w2["id"]], A)
        self.assertEqual(run["windows"][self.w3["id"]], B)
        self.assertEqual(run["windows"][self.w4["id"]], "skip")
        self.assertNotIn(self.w5["id"], run["windows"])
        self.assertEqual(out["profiles"][A]["windows"], 2)
        self.assertEqual(out["profiles"][C]["windows"], 1)      # new window for the profile with none
        self.assertEqual((out["skipped_windows"], out["incognito_windows"], out["needs_confirm"]), (1, 1, []))
        for email in (A, B, C):
            h = run["home"][email]
            self.assertTrue(self.chrome.tab(h["window_id"], h["tab_id"])["url"].startswith(dt.BEACON_PREFIX))
            beacons = [t for w in self.chrome.wins if w["profile"] == DIRS[email] for t in w["tabs"]
                       if t["url"].startswith(dt.BEACON_PREFIX)]
            self.assertEqual(len(beacons), 1, email)
        self.assertEqual(self.w1["name"], A)
        self.assertEqual(self.w4["name"], "skip:other-profile")
        self.assertEqual(self.chrome.urls(self.w4), ["https://other.com/"])   # other profile never gets a tab

    def test_incognito_window_never_touched(self):
        self.standard_windows()
        self.chrome.wins.remove(self.w5)
        self.chrome.wins.insert(0, self.w5)                      # incognito in front
        self.cli("map")
        touched = [n for n, a in self.chrome.calls if a.get("win") == self.w5["id"]]
        self.assertEqual(touched, [])
        self.assertEqual(self.chrome.urls(self.w5), ["https://private.com/"])

    def test_existing_beacon_tab_adopted_as_home(self):
        self.standard_windows()
        old = self.chrome.add_tab(self.w1, dt.BEACON_PREFIX + "yesterday")
        self.cli("map")
        self.assertEqual(self.home(A), {"window_id": self.w1["id"], "tab_id": old["id"]})
        beacons = [t for w in self.chrome.wins if w["profile"] == "Default" for t in w["tabs"]
                   if t["url"].startswith(dt.BEACON_PREFIX)]
        self.assertEqual([t["id"] for t in beacons], [old["id"]])

    def test_extra_beacon_closes_are_url_guarded(self):
        self.standard_windows()
        start = len(self.chrome.calls)
        self.cli("map")
        closes = [c for n, c in self.chrome.calls[start:] if n == "tab_close"]
        self.assertTrue(closes)
        self.assertTrue(all(c["url"] and c["url"].startswith(dt.BEACON_PREFIX) for c in closes))

    def test_skip_named_window_is_retested(self):
        self.standard_windows()
        self.w2["name"] = "skip:other-profile"
        self.cli("map")
        self.assertEqual(self.run_state()["windows"][self.w2["id"]], A)
        self.assertEqual(self.w2["name"], A)

    def test_lagging_front_does_not_mislabel_or_strand_beacons(self):
        self.standard_windows()
        self.chrome.lag = True              # beacons can land in the previously fronted window
        out = self.cli("map")
        run = self.run_state()
        self.assertEqual(run["windows"][self.w1["id"]], A)
        self.assertEqual(run["windows"][self.w2["id"]], A)
        self.assertEqual(run["windows"][self.w3["id"]], B)
        self.assertEqual(run["windows"][self.w4["id"]], "skip")
        self.assertEqual(out["skipped_windows"], 1)
        self.assertEqual(self.w1["name"], A)
        self.assertEqual(self.chrome.urls(self.w4), ["https://other.com/"])
        for email in (A, B, C):
            beacons = [t for w in self.chrome.wins if w["profile"] == DIRS[email] for t in w["tabs"]
                       if t["url"].startswith(dt.BEACON_PREFIX)]
            self.assertEqual(len(beacons), 1, email)

    def test_beacon_landing_relabels_a_skip_window(self):
        self.standard_windows()
        state = os.path.join(self.tool, "state")
        os.makedirs(state)
        dt.atomic_write(os.path.join(state, "run.json"), json.dumps({
            "map": {"ruled_out": {}, "timed_out": [], "beacons": [], "preexisting": []},
            "windows": {self.w1["id"]: A, self.w2["id"]: "skip"}, "home": {}, "attempted": [],
            "run_id": "r", "created_at": self.clock.t}))
        self.chrome.last["Default"] = self.w2["id"]   # the next Default beacon lands in the skip window
        self.cli("map")
        run = self.run_state()
        self.assertEqual(run["windows"][self.w2["id"]], A)
        self.assertEqual(self.w2["name"], A)
        beacons = [t for w in self.chrome.wins if w["profile"] == "Default" for t in w["tabs"]
                   if t["url"].startswith(dt.BEACON_PREFIX)]
        self.assertEqual(len(beacons), 1)

    def test_unrecorded_beacons_from_a_killed_pass_are_closed(self):
        self.standard_windows()
        state = os.path.join(self.tool, "state")
        os.makedirs(state)
        dt.atomic_write(os.path.join(state, "run.json"), json.dumps({
            "map": {"ruled_out": {}, "timed_out": [], "beacons": [], "preexisting": []},
            "windows": {}, "home": {}, "attempted": [], "run_id": "r", "created_at": self.clock.t}))
        self.chrome.add_tab(self.w1, dt.BEACON_PREFIX + "killed1")      # fired, then the process was killed
        self.chrome.add_tab(self.w3, dt.BEACON_PREFIX + "killed2")
        self.cli("map")
        for email in (A, B, C):
            beacons = [t for w in self.chrome.wins if w["profile"] == DIRS[email] for t in w["tabs"]
                       if t["url"].startswith(dt.BEACON_PREFIX)]
            self.assertEqual(len(beacons), 1, email)
        self.assertEqual(self.chrome.urls(self.w4), ["https://other.com/"])

    def test_unrecorded_beacon_is_adopted_when_it_is_the_only_one(self):
        self.standard_windows()
        state = os.path.join(self.tool, "state")
        os.makedirs(state)
        dt.atomic_write(os.path.join(state, "run.json"), json.dumps({
            "map": {"ruled_out": {}, "timed_out": [], "beacons": [], "preexisting": []},
            "windows": {self.w1["id"]: A, self.w2["id"]: A, self.w3["id"]: B, self.w4["id"]: "skip"},
            "home": {}, "attempted": [], "run_id": "r", "created_at": self.clock.t}))
        stray = self.chrome.add_tab(self.w3, dt.BEACON_PREFIX + "killed")   # B's only beacon, never recorded
        out = self.cli("map")
        self.assertEqual(self.home(B), {"window_id": self.w3["id"], "tab_id": stray["id"]})
        self.assertEqual(out["missing_home"], [])

    def test_timeout_gives_needs_confirm_not_skip(self):
        self.standard_windows()
        self.chrome.timeout_profiles = {"Profile 4"}
        out = self.cli("map")
        self.assertEqual(self.run_state()["windows"][self.w3["id"]], "needs_confirm")
        self.assertEqual(out["needs_confirm"], [{"window_id": self.w3["id"], "tabs": 1, "host": "b.com"},
                                                {"window_id": self.w4["id"], "tabs": 1, "host": "other.com"}])
        self.assertNotIn("skip", self.run_state()["windows"].values())
        self.assertEqual(out["missing_home"], [B])
        self.assertEqual(self.w3["name"], "")
        out = self.cli("label", "--window", self.w3["id"], "--profile", B)
        self.assertEqual(self.run_state()["windows"][self.w3["id"]], B)
        self.assertEqual(self.w3["name"], B)
        self.cli("label", "--window", self.w3["id"], "--skip")
        self.assertEqual(self.run_state()["windows"][self.w3["id"]], "skip")

    def test_merge_keeps_live_links_and_paused(self):
        self.standard_windows()
        self.cli("map")
        run = self.run_state()
        live_tab = self.w1["tabs"][0]["id"]
        run["links"] = {"L1": {"tab_id": live_tab, "window_id": self.w1["id"], "retries": 0},
                        "L2": {"tab_id": "999", "window_id": self.w1["id"], "retries": 0}}
        run["paused"] = [self.w1["id"], "888"]
        dt.atomic_write(os.path.join(self.tool, "state", "run.json"), json.dumps(run))
        self.cli("map")
        run = self.run_state()
        self.assertEqual(list(run["links"]), ["L1"])
        self.assertEqual(run["paused"], [self.w1["id"]])

    def test_map_time_budget_returns_more_then_finishes(self):
        self.standard_windows()
        self.chrome.launch_cost = 40
        first = self.cli("map")
        self.assertTrue(first["more"])
        self.assertIn("map", self.run_state())
        for _ in range(10):
            out = self.cli("map")
            if not out["more"]:
                break
        self.assertFalse(out["more"])
        run = self.run_state()
        self.assertNotIn("map", run)
        self.assertEqual(run["windows"][self.w1["id"]], A)
        self.assertEqual(run["windows"][self.w4["id"]], "skip")
        self.assertEqual(sorted(run["home"]), sorted([A, B, C]))

    def test_chrome_not_running(self):
        self.chrome.j_snapshot = lambda a: {"running": False}
        self.assertIn("not running", self.cli("map", code=1)["error"])


# --------------------------------------------------------------------------- capture

class CaptureTests(Base):
    def setUp(self):
        super().setUp()
        self.standard_windows()
        self.ready_to_capture()

    def test_capture_saves_then_closes_everything(self):
        out = self.cli("capture", "--profile", A)
        self.assertEqual((out["saved"], out["blocked"], out["left_windows"], out["more"]), (3, [], 0, False))
        self.assertEqual(sorted(l.url for l in self.links(A)),
                         ["https://a.com/1", "https://a.com/2", "https://a.com/3"])
        h = self.home(A)
        remaining = [w for w in self.chrome.wins if w["profile"] == "Default" and w["mode"] == "normal"]
        self.assertEqual([[t["id"] for t in w["tabs"]] for w in remaining], [[h["tab_id"]]])
        self.assertEqual(self.chrome.urls(self.w5), ["https://private.com/"])
        self.assertEqual(self.run_state()["links"], {})
        win = self.cli("windows")
        self.assertNotIn("http", json.dumps(win))
        homes = [r for r in win["windows"] if r["profile"] == A]
        self.assertEqual([r["home_only"] for r in homes], [True])

    def test_line_and_binding_written_before_close(self):
        seen = []

        def on_close(tab):
            if tab["url"].startswith("https://a.com"):
                lids = {l.url: l.lid for l in self.links(A)}
                self.assertIn(tab["url"], lids)
                self.assertEqual(self.run_state()["links"][lids[tab["url"]]]["tab_id"], tab["id"])
                seen.append(tab["url"])
        self.chrome.on_close = on_close
        start = len(self.chrome.calls)
        self.cli("capture", "--profile", A)
        self.assertEqual(len(seen), 3)
        names = [n for n, _ in self.chrome.calls[start:]]
        self.assertLess(names.index("tab_read"), names.index("tab_close"))

    def test_url_change_updates_line_then_closes(self):
        self.w2["tabs"][0]["changes"] = ["https://a.com/3-moved"]
        self.cli("capture", "--profile", A)
        self.assertIn("https://a.com/3-moved", [l.url for l in self.links(A)])
        self.assertNotIn("https://a.com/3", [l.url for l in self.links(A)])
        self.assertEqual(len(self.links(A)), 3)

    def test_four_url_changes_mark_waiting(self):
        t = self.w2["tabs"][0]
        t["changes"] = ["https://a.com/v%d" % i for i in range(1, 5)]
        out = self.cli("capture", "--profile", A)
        link = [l for l in self.links(A) if l.url == "https://a.com/v4"][0]
        self.assertEqual(link.mark, "waiting")
        self.assertEqual(out["blocked"], [link.brief()])
        self.assertIn(self.w2["id"], self.run_state()["paused"])
        self.assertIsNotNone(self.chrome.tab(self.w2["id"], t["id"]))

    def test_three_url_changes_still_close(self):
        self.w2["tabs"][0]["changes"] = ["https://a.com/v%d" % i for i in range(1, 4)]
        out = self.cli("capture", "--profile", A)
        self.assertEqual(out["blocked"], [])
        self.assertIn("https://a.com/v3", [l.url for l in self.links(A)])

    def test_blocked_tab_marks_same_line_and_pauses_only_its_window(self):
        blocked = self.w1["tabs"][0]
        blocked["blocked"] = True
        out = self.cli("capture", "--profile", A)
        lines = [l for l in self.links(A) if l.url == blocked["url"]]
        self.assertEqual([l.mark for l in lines], ["waiting"])
        self.assertEqual(out["blocked"][0]["host"], "a.com")
        self.assertEqual(out["blocked"][0]["link_id"], lines[0].lid)
        self.assertEqual(self.run_state()["paused"], [self.w1["id"]])
        self.assertIn("https://a.com/2", self.chrome.urls(self.w1))       # rest of the paused window untouched
        self.assertIsNone(self.chrome.win(self.w2["id"]))                 # other window still closed
        self.assertEqual(out["left_windows"], 1)

    def test_same_url_twice_gives_two_lines_and_drop_leaves_the_other(self):
        self.w2["tabs"][0]["url"] = "https://a.com/1"        # same URL in a second window
        self.w1["tabs"][0]["blocked"] = self.w2["tabs"][0]["blocked"] = True
        self.cli("capture", "--profile", A)
        dup = [l for l in self.links(A) if l.url == "https://a.com/1"]
        self.assertEqual([l.mark for l in dup], ["waiting", "waiting"])
        self.assertNotEqual(dup[0].lid, dup[1].lid)
        first = dup[0]
        tab = self.chrome.find_tab(self.run_state()["links"][first.lid]["tab_id"])[1]
        tab["blocked"] = False
        out = self.cli("resolve", "--link", first.lid, "--drop")
        self.assertEqual(out["result"], "closed")
        dup = {l.lid: l for l in self.links(A) if l.url == "https://a.com/1"}
        self.assertEqual(len(dup), 2)
        self.assertEqual(dup[first.lid].mark, "dropped")
        self.assertTrue(all(l.mark != "dropped" for lid, l in dup.items() if lid != first.lid))

    def test_internal_closed_and_unsupported_left_open(self):
        for u in ("chrome://newtab/", "about:blank", EXT_SAFE, dt.BEACON_PREFIX + "stale",
                  "file:///Users/x/notes.txt", "chrome-extension://otherext/page.html"):
            self.chrome.add_tab(self.w1, u)
        out = self.cli("capture", "--profile", A)
        self.assertEqual((out["internal_closed"], out["unsupported_left_open"]), (4, 2))
        self.assertEqual(len(self.links(A)), 3)
        self.assertEqual(sorted(self.chrome.urls(self.w1))[:2],
                         ["chrome-extension://otherext/page.html", "file:///Users/x/notes.txt"])
        self.assertEqual(out["left_windows"], 1)

    def test_interrupted_run_resumes_without_duplicates(self):
        calls = {"n": 0}

        def crash(tab):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("killed")
        self.chrome.on_close = crash
        self.assertEqual(self.cli("capture", "--profile", A, code=2)["ok"], False)
        self.assertEqual(len(self.links(A)), 1)
        self.assertEqual(len(self.run_state()["links"]), 1)
        self.chrome.on_close = None
        self.cli("map")
        self.assertEqual(len(self.run_state()["links"]), 1)       # binding survived the new map
        out = self.cli("capture", "--profile", A)
        self.assertEqual(out["saved"], 3)
        self.assertEqual(sorted(l.url for l in self.links(A)),
                         ["https://a.com/1", "https://a.com/2", "https://a.com/3"])

    def test_time_budget_returns_more_and_continues(self):
        for i in range(4):
            self.chrome.add_tab(self.w1, "https://a.com/extra%d" % i)
        self.chrome.read_cost = 40
        first = self.cli("capture", "--profile", A)
        self.assertTrue(first["more"])
        total = first["saved"]
        for _ in range(10):
            out = self.cli("capture", "--profile", A)
            total += out["saved"]
            if not out["more"]:
                break
        self.assertEqual(total, 7)
        self.assertEqual(len(self.links(A)), 7)
        self.assertEqual(len({l.url for l in self.links(A)}), 7)

    def test_capture_requires_capturing_state(self):
        self.cli("doc-finish")
        self.assertIn("doc-begin", self.cli("capture", "--profile", A, code=1)["error"])


class ResolveTests(Base):
    def setUp(self):
        super().setUp()
        self.standard_windows()
        self.ready_to_capture()
        self.tab = self.w1["tabs"][0]
        self.tab["blocked"] = True
        self.cli("capture", "--profile", A)
        self.lid = [l for l in self.links(A) if l.mark == "waiting"][0].lid

    def mark(self):
        return self.doc().find(self.lid)[1].mark

    def test_keep_after_save_closes_and_unpauses(self):
        self.tab["blocked"] = False
        self.tab["url"] = "https://a.com/1?saved=1"
        out = self.cli("resolve", "--link", self.lid, "--keep")
        self.assertEqual(out["result"], "closed")
        link = self.doc().find(self.lid)[1]
        self.assertEqual((link.mark, link.url), (None, "https://a.com/1?saved=1"))
        self.assertEqual(self.run_state()["paused"], [])
        out = self.cli("capture", "--profile", A)
        self.assertEqual(out["left_windows"], 0)
        self.cli("doc-finish")

    def test_keep_blocked_again(self):
        out = self.cli("resolve", "--link", self.lid, "--keep")
        self.assertEqual(out["result"], "blocked")
        self.assertEqual(self.mark(), "waiting")

    def test_drop(self):
        self.tab["blocked"] = False
        self.assertEqual(self.cli("resolve", "--link", self.lid, "--drop")["result"], "closed")
        self.assertEqual(self.mark(), "dropped")

    def test_leave_open_is_kept_and_not_recaptured(self):
        out = self.cli("resolve", "--link", self.lid, "--leave-open")
        self.assertEqual(out["result"], "left_open")
        self.assertEqual(self.mark(), "left_open")
        self.tab["blocked"] = False
        out = self.cli("capture", "--profile", A)
        self.assertIsNotNone(self.chrome.tab(self.w1["id"], self.tab["id"]))
        self.assertEqual(sum(1 for l in self.links(A) if l.url == "https://a.com/1"), 1)
        self.cli("doc-finish")

    def test_gone_tab_gives_closed_externally_and_applies_choice(self):
        self.w1["tabs"].remove(self.tab)
        out = self.cli("resolve", "--link", self.lid, "--drop")
        self.assertEqual(out["result"], "closed_externally")
        self.assertEqual(self.mark(), "dropped")

    def test_no_close_never_calls_chrome(self):
        n = len(self.chrome.calls)
        out = self.cli("resolve", "--link", self.lid, "--keep", "--no-close")
        self.assertEqual(out["result"], "marked")
        self.assertEqual(len(self.chrome.calls), n)
        self.assertIsNone(self.mark())
        self.assertIsNotNone(self.chrome.tab(self.w1["id"], self.tab["id"]))


# --------------------------------------------------------------------------- open, tidy, clear

class OpenTests(Base):
    def setUp(self):
        super().setUp()
        self.w1 = self.chrome.add_window("Default", ["https://keep.com/"])
        self.cli("doc-init")
        self.chrome.wins.remove(self.w1)

    def captured(self, urls, marks=None):
        d = dt.Doc([A, B, C])
        for i, u in enumerate(urls):
            link = d.add(A, u, "T%d" % i)
            if marks:
                link.mark = marks[i]
        d.state = "captured"
        self.write_doc(d)
        self.chrome.wins.clear()
        self.home_win = self.chrome.add_window("Default", [])
        self.chrome.add_tab(self.home_win, dt.BEACON_PREFIX + "home")
        self.cli("map")

    def test_exact_match_marks_opened(self):
        self.captured(["https://x.com/1", "https://x.com/2"])
        out = self.cli("open", "--profile", A)
        self.assertEqual((out["opened"], out["missing"], out["more"]), (2, [], False))
        self.assertEqual([l.mark for l in self.links(A)], ["opened", "opened"])
        self.assertIn("https://x.com/1", self.chrome.urls(self.chrome.win(self.home(A)["window_id"])))

    def test_normalized_match(self):
        self.captured(["https://x.com/a/", "https://X.com/b#frag", "https://x.com/c"])
        self.chrome.redirect = {"https://x.com/a/": "https://x.com/a", "https://X.com/b#frag": "https://x.com/b",
                                "https://x.com/c": "https://x.com/c/"}
        out = self.cli("open", "--profile", A)
        self.assertEqual(out["opened"], 3)

    def test_different_query_does_not_match(self):
        self.captured(["https://x.com/p?a=1", "https://x.com/q?a=1"])
        self.chrome.redirect = {"https://x.com/p?a=1": "https://x.com/p?a=2", "https://x.com/q?a=1": "https://x.com/q?a=2"}
        out = self.cli("open", "--profile", A)
        self.assertEqual(out["opened"], 0)
        self.assertEqual([m["link_id"] for m in out["missing"]], ["L1", "L2"])
        self.assertEqual(self.cli("doc-clear", code=1)["missing"][0]["link_id"], "L1")
        self.assertEqual(self.doc().state, "captured")

    def test_single_leftover_matched_by_order(self):
        self.captured(["https://x.com/1", "https://x.com/login-redirect"])
        self.chrome.redirect = {"https://x.com/login-redirect": "https://accounts.x.com/signin"}
        self.assertEqual(self.cli("open", "--profile", A)["opened"], 2)

    def test_foreign_tab_blocks_order_match(self):
        self.captured(["https://x.com/1", "https://x.com/login-redirect"])
        self.chrome.redirect = {"https://x.com/login-redirect": "https://accounts.x.com/signin"}
        self.chrome.foreign_on_launch = "https://foreign.com/"
        out = self.cli("open", "--profile", A)
        self.assertEqual(out["opened"], 1)
        self.assertEqual([m["link_id"] for m in out["missing"]], ["L2"])

    def test_preexisting_tab_with_same_url_not_counted(self):
        self.captured(["https://x.com/1"])
        self.chrome.add_tab(self.home_win, "https://x.com/1")
        self.chrome.fail_urls = {"https://x.com/1"}
        out = self.cli("open", "--profile", A)
        self.assertEqual((out["opened"], len(out["missing"])), (0, 1))

    def test_dropped_and_left_open_not_launched(self):
        self.captured(["https://x.com/1", "https://x.com/2", "https://x.com/3"], [None, "dropped", "left_open"])
        self.cli("open", "--profile", A)
        launched = [u for _, urls in self.chrome.launches for u in urls if not u.startswith(dt.BEACON_PREFIX)]
        self.assertEqual(launched, ["https://x.com/1"])
        self.assertEqual([l.mark for l in self.links(A)], ["opened", "dropped", "left_open"])

    def test_subset_retry_with_link(self):
        self.captured(["https://x.com/1", "https://x.com/2", "https://x.com/3"])
        self.chrome.fail_urls = {"https://x.com/2", "https://x.com/3"}
        out = self.cli("open", "--profile", A)
        self.assertEqual([m["link_id"] for m in out["missing"]], ["L2", "L3"])
        before = len(self.chrome.launches)
        again = self.cli("open", "--profile", A)
        self.assertEqual((again["opened"], again["remaining"]), (0, 0))
        self.assertEqual(len(self.chrome.launches), before)              # attempted links not relaunched
        self.chrome.fail_urls = set()
        out = self.cli("open", "--profile", A, "--link", "L2", "L3")
        self.assertEqual(out["opened"], 2)
        self.assertEqual(self.chrome.launches[-1][1], ["https://x.com/2", "https://x.com/3"])
        self.cli("open", "--profile", A, "--link", "L1", code=1)         # already opened

    def test_chunks_of_15_and_time_budget(self):
        self.captured(["https://x.com/%d" % i for i in range(40)])
        self.chrome.launch_cost = 50
        out = self.cli("open", "--profile", A)
        self.assertTrue(out["more"])
        self.assertTrue(all(len(urls) <= 15 for _, urls in self.chrome.launches))
        while out["more"]:
            out = self.cli("open", "--profile", A)
        self.assertTrue(all(l.mark == "opened" for l in self.links(A)))

    def test_tidy_and_clear(self):
        self.captured(["https://x.com/1"])
        self.cli("open", "--profile", A)
        self.assertTrue(self.cli("tidy", "--profile", A)["closed"])
        self.assertFalse(any(u.startswith(dt.BEACON_PREFIX) for u in self.chrome.urls(self.home_win)))
        out = self.cli("doc-clear")
        self.assertTrue(out["backup"].startswith(os.path.join("docs", "daily-links.backups")))
        d = self.doc()
        self.assertEqual((d.state, d.next_id, sum(1 for _ in d.all())), ("empty", 1, 0))

    def test_tidy_leaves_home_tab_the_user_navigated(self):
        self.captured(["https://x.com/1"])
        self.cli("open", "--profile", A)
        home = self.chrome.tab(self.home(A)["window_id"], self.home(A)["tab_id"])
        home["url"] = "https://my-real-work.com/"
        self.assertFalse(self.cli("tidy", "--profile", A)["closed"])
        self.assertIn("https://my-real-work.com/", self.chrome.urls(self.home_win))

    def test_tidy_keeps_home_when_it_is_the_only_tab(self):
        self.captured([])
        self.assertFalse(self.cli("tidy", "--profile", A)["closed"])


class ClearTests(Base):
    def test_backups_dated_mode_600_and_only_7_kept(self):
        self.cli("doc-init")
        for i in range(9):
            d = dt.Doc([A, B, C])
            d.add(A, "https://x.com/%d" % i, "").mark = "opened"
            d.add(B, "https://y.com/%d" % i, "").mark = ["dropped", "left_open"][i % 2]
            d.state = "captured"
            self.write_doc(d)
            out = self.cli("doc-clear")
            self.clock.t += 61
        bdir = os.path.join(self.tmp, "docs", "daily-links.backups")
        files = sorted(os.listdir(bdir))
        self.assertEqual(len(files), 7)
        self.assertEqual(stat.S_IMODE(os.stat(bdir).st_mode), 0o700)
        for f in files:
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(bdir, f)).st_mode), 0o600)
        with open(os.path.join(self.tmp, out["backup"])) as f:
            self.assertIn("https://x.com/8", f.read())
        self.assertEqual(stat.S_IMODE(os.stat(self.doc_path).st_mode), 0o600)
        self.assertEqual(self.doc().state, "empty")

    def test_same_minute_backup_gets_suffix(self):
        self.cli("doc-init")
        names = []
        for _ in range(2):
            d = dt.Doc([A, B, C])
            d.state = "captured"
            self.write_doc(d)
            names.append(self.cli("doc-clear")["backup"])
        self.assertNotEqual(names[0], names[1])

    def test_clear_refused_with_unfinished_link(self):
        self.cli("doc-init")
        d = dt.Doc([A, B, C])
        d.add(A, "https://x.com/1", "").mark = "opened"
        d.add(A, "https://x.com/2", "two")
        d.state = "captured"
        self.write_doc(d)
        before = self.doc_text()
        out = self.cli("doc-clear", code=1)
        self.assertEqual(out["missing"], [{"link_id": "L2", "title": "two", "host": "x.com", "profile": A}])
        self.assertEqual(self.doc_text(), before)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "docs", "daily-links.backups")))


class FreshnessTests(Base):
    def setUp(self):
        super().setUp()
        self.standard_windows()
        self.ready_to_capture()

    def test_old_run_refused(self):
        self.clock.t += 13 * 3600
        self.assertEqual(self.cli("capture", "--profile", A, code=1)["error"], "run map first")
        self.cli("map")
        self.cli("capture", "--profile", A)

    def test_gone_home_window_refused(self):
        h = self.home(B)
        self.chrome.wins.remove(self.chrome.win(h["window_id"]))
        self.assertEqual(self.cli("capture", "--profile", A, code=1)["error"], "run map first")
        self.cli("doc-finish")
        self.assertEqual(self.cli("open", "--profile", A, code=1)["error"], "run map first")

    def test_missing_run_refused(self):
        os.unlink(os.path.join(self.tool, "state", "run.json"))
        self.assertEqual(self.cli("capture", "--profile", A, code=1)["error"], "run map first")


class ProfilesTests(Base):
    def test_profiles_match(self):
        out = self.cli("profiles")
        self.assertTrue(all(p["folder_exists"] and p["user_name_matches"] for p in out["profiles"]))

    def test_profiles_mismatch(self):
        self.write_local_state({"Default": {"user_name": "someone@else.com"}, "Profile 4": {"user_name": B}})
        out = self.cli("profiles", code=1)
        self.assertFalse(out["ok"])
        self.assertEqual([p["user_name_matches"] for p in out["profiles"]], [False, True, False])

    def test_safe_to_close_must_be_extension_url(self):
        self.write_profiles(["https://example.com/"])
        self.assertIn("chrome-extension", self.cli("profiles", code=1)["error"])



class SetupTests(Base):
    D = "d@x.com"

    def setUp(self):
        super().setUp()
        chrome_dir = os.path.dirname(self.local_state)
        for d in ("Profile 2", "Profile 7", "Guest Profile"):
            os.makedirs(os.path.join(chrome_dir, d))
        cache = {d: {"user_name": e, "name": "Name " + d} for e, d in DIRS.items()}
        cache["Profile 2"] = {"user_name": self.D, "name": "Work https://evil.com/x"}
        cache["Profile 7"] = {"user_name": "", "name": "Kids"}
        cache["Guest Profile"] = {"user_name": "g@x.com", "name": "Guest"}
        cache["Profile 9"] = {"user_name": "gone@x.com", "name": "Deleted"}   # no folder on disk
        self.write_local_state(cache)

    @property
    def profiles_path(self):
        return os.path.join(self.tool, "profiles.json")

    def registry_file(self):
        with open(self.profiles_path) as f:
            return json.load(f)

    # scan
    def test_scan_lists_existing_folders_registered_first(self):
        out = self.cli("setup-scan")
        rows = out["chrome_profiles"]
        self.assertEqual([r["profile_dir"] for r in rows], ["Default", "Profile 4", "Profile 10", "Profile 2",
                                                             "Profile 7"])
        self.assertEqual([r["order"] for r in rows], [1, 2, 3, None, None])
        self.assertEqual([r["registered"] for r in rows], [True, True, True, False, False])
        self.assertEqual(rows[4]["email"], None)
        self.assertEqual((out["signed_in"], out["not_signed_in"]), (4, 1))
        self.assertEqual((out["registry_exists"], out["registry_count"], out["doc_state"]), (True, 3, "none"))
        self.assertNotIn("evil.com", json.dumps(out))

    def test_scan_sorts_unregistered_folders_numerically(self):
        os.unlink(self.profiles_path)
        out = self.cli("setup-scan")
        self.assertEqual([r["profile_dir"] for r in out["chrome_profiles"]],
                         ["Default", "Profile 2", "Profile 4", "Profile 7", "Profile 10"])
        self.assertEqual((out["registry_exists"], out["registry_count"]), (False, None))
        self.assertNotIn("registry_error", out)

    def test_scan_reports_broken_registry_and_doc(self):
        with open(self.profiles_path, "w") as f:
            f.write("{not json")
        with open(self.doc_path, "w") as f:
            f.write("garbage\n")
        out = self.cli("setup-scan")
        self.assertIn("not valid JSON", out["registry_error"])
        self.assertIsNone(out["doc_state"])
        self.assertIn("doc_error", out)
        self.assertFalse(any(r["registered"] for r in out["chrome_profiles"]))

    def test_scan_reports_doc_state(self):
        self.cli("doc-init")
        self.assertEqual(self.cli("setup-scan")["doc_state"], "empty")
        self.cli("doc-begin")
        self.assertEqual(self.cli("setup-scan")["doc_state"], "capturing")

    def test_unreadable_local_state_is_a_clean_refusal(self):
        with open(self.local_state, "w") as f:
            f.write("{truncated")
        for cmd in ("setup-scan", "profiles"):
            self.assertIn("Local State could not be read", self.cli(cmd, code=1)["error"])
        os.unlink(self.local_state)
        for cmd in ("setup-scan", "profiles"):
            self.assertIn("Local State not found", self.cli(cmd, code=1)["error"])

    def test_write_creates_data_folder_private(self):
        shutil.rmtree(self.tool)
        out = self.cli("setup-write", "--profile", A)
        self.assertIsNone(out["backup"])
        self.assertEqual(stat.S_IMODE(os.stat(self.tool).st_mode), 0o700)

    def test_missing_registry_refusal_names_setup(self):
        os.unlink(self.profiles_path)
        self.assertIn("/daily-set-up --setup", self.cli("profiles", code=1)["error"])

    # write
    def test_write_happy_path(self):
        out = self.cli("setup-write", "--profile", self.D, A)
        self.assertFalse(out["unchanged"])
        self.assertEqual(out["profiles"], [{"email": self.D, "profile_dir": "Profile 2"},
                                           {"email": A, "profile_dir": "Default"}])
        data = self.registry_file()
        self.assertEqual(data["profiles"], out["profiles"])
        self.assertEqual(data["safe_to_close"], [EXT_SAFE])
        self.assertEqual(stat.S_IMODE(os.stat(self.profiles_path).st_mode), 0o600)
        self.assertEqual(out["backup"], self.profiles_path + ".bak")
        self.assertEqual(stat.S_IMODE(os.stat(out["backup"]).st_mode), 0o600)
        with open(out["backup"]) as f:
            self.assertEqual([p["email"] for p in json.load(f)["profiles"]], [A, B, C])
        self.assertEqual((out["doc_reset"], out["map_reset"]), (False, False))
        self.assertFalse(os.path.exists(self.doc_path))
        self.assertTrue(self.cli("profiles")["ok"])
        self.assertEqual([r["order"] for r in self.cli("setup-scan")["chrome_profiles"][:2]], [1, 2])

    def test_write_without_old_registry_has_no_backup(self):
        os.unlink(self.profiles_path)
        out = self.cli("setup-write", "--profile", B)
        self.assertIsNone(out["backup"])
        self.assertEqual(self.registry_file(), {"profiles": [{"email": B, "profile_dir": "Profile 4"}],
                                                "safe_to_close": []})

    def test_write_repairs_broken_registry(self):
        with open(self.profiles_path, "w") as f:
            f.write("{not json")
        out = self.cli("setup-write", "--profile", A)
        with open(out["backup"]) as f:
            self.assertEqual(f.read(), "{not json")
        self.assertEqual(self.registry_file()["safe_to_close"], [])

    def test_write_unchanged_is_a_no_op(self):
        before = os.stat(self.profiles_path).st_mtime_ns
        out = self.cli("setup-write", "--profile", A, B, C)
        self.assertTrue(out["unchanged"])
        self.assertIsNone(out["backup"])
        self.assertEqual(os.stat(self.profiles_path).st_mtime_ns, before)
        self.assertFalse(os.path.exists(self.profiles_path + ".bak"))

    def test_write_reorder_is_a_change(self):
        out = self.cli("setup-write", "--profile", C, B, A)
        self.assertFalse(out["unchanged"])
        self.assertEqual([p["email"] for p in self.registry_file()["profiles"]], [C, B, A])

    def test_write_refusals(self):
        for argv, why in ((["nobody@x.com"], "not the signed-in"),
                          (["gone@x.com"], "not the signed-in"),        # folder missing on disk
                          (["g@x.com"], "not the signed-in"),           # not a Default/Profile N folder
                          ([A, B, A], "more than once")):
            self.assertIn(why, self.cli("setup-write", "--profile", *argv, code=1)["error"])
        self.assertIn("usage", self.cli("setup-write", "--profile", code=1)["error"])
        self.assertIn("usage", self.cli("setup-write", code=1)["error"])
        self.assertEqual([p["email"] for p in self.registry_file()["profiles"]], [A, B, C])
        self.assertFalse(os.path.exists(self.profiles_path + ".bak"))

    def test_write_refuses_email_signed_in_twice(self):
        cache = {d: {"user_name": e} for e, d in DIRS.items()}
        cache["Profile 2"] = {"user_name": A}
        self.write_local_state(cache)
        self.assertIn("more than one Chrome profile", self.cli("setup-write", "--profile", A, code=1)["error"])

    def test_write_refused_while_links_are_saved(self):
        self.cli("doc-init")
        for state in ("capturing", "captured"):
            d = dt.Doc([A, B, C])
            d.state = state
            d.add(A, "https://example.com/a", "A")
            self.write_doc(d)
            out = self.cli("setup-write", "--profile", self.D, code=1)
            self.assertIn("run /daily-set-up first", out["error"])
        self.assertEqual([p["email"] for p in self.registry_file()["profiles"]], [A, B, C])

    def test_write_refused_when_doc_does_not_parse(self):
        with open(self.doc_path, "w") as f:
            f.write("garbage\n")
        self.assertIn("doc", self.cli("setup-write", "--profile", A, code=1)["error"])

    def test_write_resets_empty_doc_and_run_map(self):
        self.cli("doc-init")
        os.makedirs(os.path.join(self.tool, "state"), exist_ok=True)
        dt.atomic_write(os.path.join(self.tool, "state", "run.json"), json.dumps({"windows": {"1": A}}))
        out = self.cli("setup-write", "--profile", B, self.D)
        self.assertEqual((out["doc_reset"], out["map_reset"]), (True, True))
        self.assertFalse(os.path.exists(os.path.join(self.tool, "state", "run.json")))
        doc = dt.parse_doc(self.doc_text(), [B, self.D])
        self.assertEqual((doc.state, list(doc.sections)), ("empty", [B, self.D]))
        self.assertEqual(self.cli("doc-status")["ok"], True)

    def test_write_refused_while_another_run_holds_the_lock(self):
        os.makedirs(os.path.join(self.tool, "state"), exist_ok=True)
        fd = os.open(os.path.join(self.tool, "state", ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertIn("run in progress", self.cli("setup-write", "--profile", A, code=1)["error"])
        finally:
            os.close(fd)

class LauncherTests(unittest.TestCase):
    def test_real_launcher_refuses_bad_input_before_spawning(self):
        for pdir, urls in (("Default", ["file:///etc/passwd"]), ("Default", ["--no-sandbox"]),
                           ("../x", ["https://x.com"]), ("Default", ["javascript:alert(1)"])):
            with self.assertRaises(dt.Refusal):
                dt.real_launcher(pdir, urls)

    def test_scrub_hides_urls(self):
        self.assertEqual(dt.scrub("failed at https://secret.com/x?t=1 now"), "failed at <url> now")


if __name__ == "__main__":
    unittest.main()
