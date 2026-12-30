#!/usr/bin/env python3
"""Windstorm Mirror for GitHub: a second, always-current copy of all your GitHub projects on a computer you own.

One script, Python standard library only. It installs stock Gitea at a pinned version as the person's own
service, reachable from this computer only, and (in later genes) keeps a copy of every repository in it.
The plan this is built from: DNA-STRAND-MASTER-PLAN.md. Run with `python3 -I mirror.py <command>`.
"""
# G1.12: the lowest Python this names is checked first, before anything else is read or made. These lines, and the
# whole file, stay readable by an older Python's grammar, so that an older Python reaches them and stops here.
import sys
if sys.version_info < (3, 9):
    try:
        sys.stdout.write(
            "Stopped: this is Python %d.%d.%d (%s), and this skill needs Python 3.9 or newer. Nothing was made. Run it "
            "with a python3 of 3.9 or newer (on Linux or a Mac, python3 --version says which one runs); its tests pass on "
            "3.9, 3.10 and 3.13.\n" % (sys.version_info[0], sys.version_info[1], sys.version_info[2], sys.executable or "python3"))
        sys.stdout.flush()
    except Exception:
        # G6.39 (M232): no reader (a closed pipe), or no standard output at all: the words go nowhere, and the stop
        # still ends with 3, with nothing on stderr. What was not written goes to the null device at the exit.
        try:
            import os
            os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
        except Exception:
            pass
    sys.exit(3)
import argparse
import contextlib
import errno
try:
    import fcntl
except ImportError:            # G1.28 (M208): Windows has none; main() stops first there, in words
    fcntl = None
import base64
import calendar
import fnmatch
import plistlib
import xml.parsers.expat
import shlex
import unicodedata
import getpass
import urllib.parse
import gzip
import hashlib
import random
import functools
import json
import os
import platform
import re
import secrets
import shutil
import signal
import socket
import threading
import stat
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zlib

VERSION = "0.1.5"
USER_AGENT = f"windstorm-mirror-for-github/{VERSION} (+https://github.com/TheWindstorm/windstorm-mirror-for-github)"

# G1.1: the forge is stock Gitea at one pinned version. The checksums were read on 2026-11-22 from Gitea's own
# download site and from its GitHub release, and the two agreed. A new pin comes only in a new release of this
# skill (plan: "How the pin moves").
GITEA_VERSION = "28.4.0"
GITEA_BASE = "https://dl.gitea.com/gitea"
# M271 (G9.35): the form of what setup writes for the services and the forge (the units, the timer, the launch agents,
# app.ini). It goes up by one in a release that writes any of them otherwise than the release before: a newer copy of
# this file is put in the syncs' place by itself only where its number is the same, and else it waits for setup.
SERVICE_FORM = 1
PINS = {
    ("linux", "x86_64"): ("linux-amd64", "154e775bd6bb589fc14cd93a689d8fbc64090aaa3ec537f0e3af298b13c6d386"),
    ("darwin", "x86_64"): ("darwin-amd64", "c9538783c9df22d3527ba53ce2a14646fe9cd9dfa579829c51a9cf147c1f03fd"),
    ("darwin", "arm64"): ("darwin-arm64", "6c098261255badcfd2ae4c532ae5e388b475d80af728788474bf8270335a6d32"),
}
# G1.29 (M242): each pinned file's length in bytes, read from Gitea's download site's Content-Length on 2026-12-10,
# so setup can say how big the download is before it starts.
PIN_SIZES = {("linux", "x86_64"): 119980192, ("darwin", "x86_64"): 123879744, ("darwin", "arm64"): 116128002}
DOWNLOAD_MINUTES = 30                     # the limit on the whole download; setup --download-minutes N raises it
DOWNLOAD_LIMIT_S = DOWNLOAD_MINUTES * 60

SERVICE = "windstorm-mirror-forge"
LAUNCHD_LABEL = "com.thewindstorm.mirror.forge"
MIRROR_USER = "mirror"
MIRROR_SCOPES = "write:repository,write:user"      # contract C6: both are needed to create a repository
NO_LOGIN_NOTE = "after a restart, the copy stands still until you log in"


# ---------------------------------------------------------------- where things live

def system():
    return platform.system().lower(), platform.machine().lower().replace("amd64", "x86_64").replace("aarch64", "arm64")


def paths(root="from WSM_HOME"):
    """Everything the skill writes, in two folders of the person's own. WSM_HOME moves both (the person's setting,
    named in the README; the suite gives each test a home of its own with it). paths(None): where they are with no
    WSM_HOME."""
    home = os.path.expanduser("~")
    if root == "from WSM_HOME":
        root = os.environ.get("WSM_HOME")
    if root:
        data, conf = os.path.join(root, "data"), os.path.join(root, "config")
    elif system()[0] == "darwin":
        data = conf = os.path.join(home, "Library", "Application Support", "windstorm-mirror")
        conf = os.path.join(conf, "config")
    else:
        data = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "windstorm-mirror")
        conf = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "windstorm-mirror")
    forge = os.path.join(data, "forge")
    return {
        "data": data, "conf": conf, "forge": forge,
        "bin": os.path.join(data, "bin", f"gitea-{GITEA_VERSION}"),
        "app_ini": os.path.join(forge, "custom", "conf", "app.ini"),
        "script": os.path.join(data, "mirror.py"),
        "state": os.path.join(data, "state.json"),
        "first_copy_list": os.path.join(data, "first-copy-list.txt"),
        "password": os.path.join(conf, "forge-password"),
        "mirror_key": os.path.join(conf, "forge-mirror-key"),
        "keys": os.path.join(conf, "keys"),
        "cache": os.path.join(data, "cache"),
        "settings": os.path.join(conf, "settings.json"),
        "unit": os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"),
                             "systemd", "user", SERVICE + ".service"),
        "plist": os.path.join(home, "Library", "LaunchAgents", LAUNCHD_LABEL + ".plist"),
    }


SECRETS = set()          # every key and password this process has read; say() never prints one (G6.4)


def secret(value):
    if value and len(value) >= 8:
        SECRETS.add(value)
    return value


def say(msg=""):
    put(sys.stdout, str(msg) + "\n")


def put(stream, text):
    """G6.4, G6.11 (M49), G6.39 (M232): the one way the tool writes to its own output, its --version and --help
    (argparse's words) included, so no key or password it has read is ever written (G6.4). When the reader stopped
    reading (`status | head`), the work goes on to its end and the rest of its words go nowhere, rather than a
    traceback, a sync stopped halfway through, or another exit code at Python's own exit. A closed pipe is
    BrokenPipeError on Linux and macOS and OSError 22 on Windows (22 is taken only there). A stream that is not there (closed before the run)
    takes nothing, and its words are never moved to the other stream."""
    if stream is None:
        return
    for s in SECRETS:
        text = text.replace(s, "<a key>")
    # M120: a character this terminal's language cannot write (the bytes of a name that are not UTF-8, as run()
    # reads them) is written as a backslash form; the print never raises, whatever the language.
    enc = getattr(stream, "encoding", None) or "utf-8"
    text = text.encode(enc, "backslashreplace").decode(enc)
    try:
        print(text, end="", file=stream, flush=True)
    except OSError as e:
        # A closed pipe: EPIPE everywhere; EINVAL (22) only on Windows, where a write to a pipe whose reader has
        # gone gives it. On Linux and macOS a write's EINVAL is another fault, and raises.
        if not (isinstance(e, BrokenPipeError) or e.errno == errno.EPIPE
                or (e.errno == errno.EINVAL and os.name == "nt")):
            raise
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())
        except (OSError, ValueError):
            pass


class Parser(argparse.ArgumentParser):
    """G6.39 (M232): argparse's own words (--version, --help, a usage error) go out the tool's one way, put()."""

    def _print_message(self, message, file=None):
        if message:
            put(file, message)


def tell(lines, to_the_person=False):
    """G10.5: what the person must hear goes out as one numbered block, "tell the person 1 of N: ..." to "N of N",
    so a line dropped, shortened or merged on its way to the person shows (a cold start saw the smallest model
    shorten the dry run to one line and drop a sentence of the privacy line). G3.13: in the person's own terminal
    the same lines go out numbered "1 of N: ...", to them directly."""
    lines = [x for x in lines if x]
    for i, x in enumerate(lines, 1):
        say(f"{'' if to_the_person else 'tell the person '}{i} of {len(lines)}: {x}")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


class Unsaved(OSError):
    """M377 (G6.74): the state was not saved: the file there could not be read (it is never written over then), or another
    command of the mirror held the record for the whole wait. `path` and `said` as KeptUnread has them."""

    def __init__(self, path, said, held=False):
        super().__init__(f"{path} {said}")
        self.path, self.said, self.held = path, said, held


class KeptUnread(Exception):
    """A file the tool keeps that is there and could not be read (its third answer): the command stops before it
    changes anything, naming the file, where the read stopped, and one step a person can take."""

    def __init__(self, path, why):
        # why None: a file the command needs that is not there (the system said so); said as that, never as a read
        self.said = "is not there" if why is None else f"could not be read: {why}"
        super().__init__(f"{path} {self.said}")
        self.path, self.why = path, why


def json_kind(v):
    return {list: "list", str: "string", bool: "true or false", type(None): "null"}.get(type(v), "number")


def blocked_folder(path):
    """The first folder on a path's road that this account may not enter (search), or None. Named in a failed read's
    why, so a folder at mode 000, or one another account owns, is said as that."""
    road, d = [], os.path.dirname(os.path.abspath(path))
    while True:
        road.append(d)
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    for d in reversed(road):
        if not os.path.isdir(d):
            return None
        if not os.access(d, os.X_OK):
            return d
    return None


def opened_why(path, e):
    """Why a kept file could not be opened: the error's class, and the folder that could not be entered when that is
    the cause; never a byte of the file."""
    why = f"it could not be opened ({type(e).__name__})"
    d = blocked_folder(path) if isinstance(e, PermissionError) else None
    return why + (f": the folder {d} could not be entered" if d else "")


def open_kept(path):
    """A kept file's bytes with its three answers: ('read', the bytes); ('not there', None) only when the system
    itself said the name is not there (the open's own FileNotFoundError, and no link by that name); else ('could not
    be read', why). Any other error (a folder that cannot be entered, a name that is a folder) is never said as an
    absence."""
    try:
        with open(path, "rb") as f:
            return "read", f.read()
    except FileNotFoundError:
        try:
            os.lstat(path)
        except FileNotFoundError:
            return "not there", None
        except OSError as e:
            return "could not be read", opened_why(path, e)
        return "could not be read", "it is a link to a file that is not there"
    except OSError as e:
        return "could not be read", opened_why(path, e)


def kept_read(path):
    """M151, M154, M157 (G3.19, G6.21, G6.24): a kept JSON file's three answers: ('read', the object), ('not
    there', None), or ('could not be read', why). Never taken as empty, never written over on that answer. The why
    names the error's class or where the parser stopped (line, column), never a byte or a value of the file."""
    answer, data = open_kept(path)
    if answer != "read":
        return answer, data
    if not data.strip():
        return "could not be read", "it is empty (0 bytes)" if not data else "it holds only blank space"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "could not be read", "it is not text (UnicodeDecodeError)"
    try:
        v = json.loads(text)
    except ValueError as e:
        return "could not be read", ("it is not well-formed JSON (cut short, or changed by hand; the read stopped at "
                                     f"line {getattr(e, 'lineno', '?')}, column {getattr(e, 'colno', '?')})")
    if not isinstance(v, dict):
        return "could not be read", f"its top is a JSON {json_kind(v)}, where the tool keeps an object"
    return "read", v


def load_kept(path, check=None):
    """The object a kept JSON file holds; {} when it is not there; KeptUnread when it could not be read, or when
    `check` finds an entry of a kind the tool never writes there (its name only, never its value)."""
    answer, got = kept_read(path)
    if answer == "not there":
        return {}
    if answer == "could not be read":
        raise KeptUnread(path, got)
    wrong = check(got) if check else None
    if wrong:
        raise KeptUnread(path, f"its {wrong} is not of the kind the tool writes there")
    return got


def settings_wrong(s):
    owners = s.get("owners")
    if owners is not None and not (isinstance(owners, dict) and all(isinstance(v, dict) for v in owners.values())):
        return "'owners' entry"
    for k in ("include", "exclude"):
        v = s.get(k)
        if v is not None and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            return f"'{k}' entry"
    return None


def state_wrong(st):
    for k in ("repos",):
        v = st.get(k)
        if v is not None and not (isinstance(v, dict) and all(isinstance(x, dict) for x in v.values())):
            return f"'{k}' entry"
    v = st.get("way_back")                          # M103: the mark of an upgrade's way back that is still owed
    if v is not None and not (isinstance(v, dict) and all(isinstance(v.get(k), str) for k in ("from", "to", "why"))):
        return "'way_back' entry"
    v = st.get("github_list")                       # M257: the count sync kept, which status reads
    if v is not None and not (isinstance(v, dict) and isinstance(v.get("owners"), list) and
                              all(isinstance(x, str) for x in v["owners"]) and
                              all(isinstance(v.get(k), int) for k in ("shown", "left_out")) and
                              isinstance(v.get("names", {}), dict) and all(isinstance(x, str) for x in v.get("names", {}).values())):
        return "'github_list' entry"
    return None


def load_settings(p):
    return load_kept(p["settings"], settings_wrong)


class State(dict):
    """M377 (G6.74): the state as one run read it, with each entry as it stood then (`was`), so that save_state writes
    only what this run changed, over the file as it stands at that moment."""
    was = None

    def noted(self):
        self.was = {k: json.dumps(v, sort_keys=True) for k, v in self.items()}
        return self


def load_state(p):
    return State(load_kept(p["state"], state_wrong)).noted()


def write_private(path, text):
    """A file only the person's account and the computer's administrators can read: made 0600 before anything is written into it."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    write_file(path, text, 0o600)


def put_whole(path, text, mode):
    """M161 (G4.10): written whole under a temporary name of this write's own, then put in place, so two writes of
    one file at once never meet in one temporary file: the file holds one writer's bytes, whole. Whatever the umask, the
    temporary file is made new (never one left by an earlier run) with its own mode, before a byte is written, so no
    other account but this computer's administrators can read a key in it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), mode)
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def copy_whole(src, path, mode=0o644):
    """M161 (G4.10): the skill's own copy put in place as put_whole does it: copied under a temporary name of this
    copy's own, then renamed whole, so two setups at once never meet in one temporary file; noted in the record."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        os.close(fd)
        shutil.copyfile(src, tmp)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise
    claim(path)


def write_file(path, text, mode=0o644):
    """Written whole, then put in place (put_whole), and noted in the skill's record."""
    put_whole(path, text, mode)
    claim(path)


# ---------------------------------------------------------------- G9.12 / rule 23: only what the skill wrote
# A folder a setting names (WSM_HOME, XDG_*) may hold a person's things, and so may a folder of the skill's own name.
# The skill keeps a record of every file and folder it writes in its own folders, as it writes it, and setup,
# uninstall and the delete read the folders against that record at the moment they run: an entry the record does not
# hold stops setup, and is named and left by uninstall and the delete, which go on for the rest (rule 8). Trees a
# program the skill runs writes into (Gitea's forge, git's cache repositories) are recorded whole and known by their
# exact top-level names; a folder goes only when it is empty.
MADE_RECORD = "windstorm-mirror-made.json"
FORGE_NAMES = {"custom", "data", "log"}
GIT_NAMES = {"HEAD", "config", "description", "hooks", "info", "objects", "refs", "packed-refs", "FETCH_HEAD", "lfs",
             "logs", "shallow", "branches", "ORIG_HEAD", "gc.log", "gc.pid", "index"}
# M301 (G9.37): what stock Gitea makes in its own data folder (seen with the pinned one, and the folder names its settings
# give the parts this mirror leaves off); its database is there under its name and SQLite's own three beside it
FORGE_DATA_NAMES = {"attachments", "avatars", "gitea-repositories", "home", "indexers", "jwt", "lfs", "packages", "queues",
                    "repo-archive", "repo-avatars", "actions_artifacts", "actions_log", "sessions", "tmp", "https", "ssh",
                    "gitea.db", "gitea.db-journal", "gitea.db-wal", "gitea.db-shm"}
_made_cache = {}


def own_roots(p):
    """The folders that are the skill's own places: its data and settings folders, and WSM_HOME around them."""
    roots = [os.path.abspath(p["data"]), os.path.abspath(p["conf"])]
    h = os.environ.get("WSM_HOME")
    if h:
        roots.append(os.path.abspath(h))
    return roots


def inside(path, folder):
    return (path + os.sep).startswith(folder + os.sep) and path != folder


# M158 (G6.25): read once as a command starts, before it writes anything: whether the skill's own folders hold
# nothing yet. Only then may a command start a record where none is; else only setup --use-this-folder makes one.
_made_start = {"data": None, "fresh": None, "use": False}


def home_fresh(p, but=()):
    """The skill's own folders hold nothing yet (each is not there, or holds only another of them and the suite's
    marker), and there is no record."""
    roots = own_roots(p)
    if os.path.lexists(os.path.join(p["data"], MADE_RECORD)):
        return False
    for r in roots:
        try:
            names = os.listdir(r)
        except FileNotFoundError:
            continue
        except OSError:
            return False
        for n in names:
            if n in but:
                continue
            e = os.path.join(r, n)
            if n == SUITE_MARKER or (e in roots and os.path.isdir(e) and not os.path.islink(e)):
                continue
            return False
    return True


class Why(str):
    """A failed read's words, with its answer handed on as a value ("not there" or "could not be read"), so a
    decision is never made from how a sentence ends (found 2026-11-26 in a read of the code: a link to a file that is
    not there ends in the same words as an absence)."""
    def __new__(cls, text, answer):
        s = super().__new__(cls, text)
        s.answer = answer
        return s


def read_made(p):
    """(record, None) or (None, why): what the skill wrote in its own folders, path to kind ("file", "dir",
    "tree:<forge|git|other>", "service:<SHA-256>", or "set-aside record"). M158 (G6.25): the file has three answers;
    "not there" is an empty record only in folders that held nothing as the command started (or once setup
    --use-this-folder made a new one); a record that could not be read is never taken as empty, and its why names
    where the read stopped, never a byte of it."""
    f = os.path.join(p["data"], MADE_RECORD)
    answer, got = kept_read(f)
    if answer == "not there":
        if (_made_start["fresh"] is False and not _made_start["use"]
                and _made_start["data"] == os.path.abspath(p["data"])):
            return None, Why(f"{f} is not there", "not there")
        return {}, None
    if answer != "read":
        return None, Why(f"{f} could not be read: {got}", "could not be read")
    made = got.get("made") or {}
    if got.get("written_by") != "windstorm-mirror" or not isinstance(made, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in made.items()):
        return None, Why(f"{f} could not be read: it is not the record the skill writes (its 'written_by' or 'made' "
                         "entry)", "could not be read")
    return dict(made), None


def holds_mirror(p):
    """M158: by paths, the skill's data folder holds a mirror: the forge's own settings file, or its data folder
    (where the copies are)."""
    return os.path.lexists(p["app_ini"]) or os.path.isdir(os.path.join(p["forge"], "data"))


CACHE_REPO = re.compile(r"[0-9]+\.git")


def service_expected(p):
    """Each service file this home's setup writes, and the text it writes there now (None for one whose text needs a
    setting that could not be read)."""
    try:
        minutes = int(setting(load_settings(p), "interval_min"))
    except (KeptUnread, TypeError, ValueError):
        minutes = None
    if system()[0] == "darwin":
        return {p["plist"]: plist_text(p), os.path.join(os.path.dirname(p["plist"]), SYNC_LABEL + ".plist"):
                sync_plist_text(p, minutes) if minutes else None}
    base = os.path.dirname(p["unit"])
    return {p["unit"]: unit_text(p), os.path.join(base, SYNC_UNIT + ".service"): sync_unit_text(p),
            os.path.join(base, SYNC_UNIT + ".timer"): sync_timer_text(minutes) if minutes else None}


def service_as_written(p, f):
    """True when the service file is byte for byte what this home's setup writes there now (so it runs this home's
    own copy, and is the skill's), False when it is not, None when its bytes could not be read."""
    want = service_expected(p).get(f)
    if want is None or os.path.islink(f) or not os.path.isfile(f):
        return False
    try:
        with open(f, "rb") as fh:
            return fh.read() == want.encode("utf-8")
    except OSError:
        return None


def made_by_place(p):
    """M158 (G6.25), on the person's own word (setup --use-this-folder): a record built anew from what stands at the
    skill's own places in the form the skill writes there: a file by its path (a plain file, never a link), a folder
    a real one, the forge's tree and each cache's git tree by their top-level names, and a service file only while
    it is byte for byte what setup writes there now. Anything else is left off it, and so is named, never taken.
    Never by a name alone (the owner's ruling, 11-26): the forge's program only under the pinned version's name and
    with the pin's own SHA-256; a key file only under a name the skill gives (each owner's in the settings, the
    'mirror' account's key, the password), mode 0600, one line of text (and the forge's key in the form the forge
    gives); none of it read out or printed."""
    rec = {}

    def key_(x, form=None):
        try:
            mode = stat.S_IMODE(os.lstat(x).st_mode)
        except OSError:
            return
        if (os.path.isfile(x) and not os.path.islink(x) and mode == 0o600
                and key_file_read(x, form)[0] == "read"):
            rec[os.path.abspath(x)] = "file"

    def file_(x):
        if os.path.isfile(x) and not os.path.islink(x):
            rec[os.path.abspath(x)] = "file"

    def dir_(x):
        ok = os.path.isdir(x) and not os.path.islink(x)
        if ok:
            rec[os.path.abspath(x)] = "dir"
        return ok

    def names(x):
        try:
            return sorted(os.listdir(x))
        except OSError:
            return []
    if dir_(p["data"]):
        for x in (p["script"], p["state"], p["first_copy_list"], os.path.join(p["data"], SERVICE_MEANT),
                  os.path.join(p["data"], "sync.lock")):
            file_(x)
        if dir_(os.path.dirname(p["bin"])) and os.path.isfile(p["bin"]) and not os.path.islink(p["bin"]):
            try:
                if sha256_of(p["bin"]) == pin_for_this_system()[1]:
                    file_(p["bin"])
            except (OSError, SystemExit):
                pass
        if os.path.isdir(p["forge"]) and not os.path.islink(p["forge"]) and set(names(p["forge"])) & FORGE_NAMES:
            rec[os.path.abspath(p["forge"])] = "tree:forge"
        if dir_(p["cache"]):
            for n in names(p["cache"]):
                c = os.path.join(p["cache"], n)
                inner = names(c)
                if (CACHE_REPO.fullmatch(n) and os.path.isdir(c) and not os.path.islink(c) and "HEAD" in inner
                        and all(x in GIT_NAMES or x.endswith(".lock") for x in inner)):
                    rec[os.path.abspath(c)] = "tree:git"
        for n in ("backups", "upgrade-rollback"):
            c = os.path.join(p["data"], n)
            if os.path.isdir(c) and not os.path.islink(c):
                rec[os.path.abspath(c)] = "tree:other"
    if dir_(p["conf"]):
        file_(p["settings"])
        key_(p["mirror_key"], FORGE_KEY_FORM)
        key_(p["password"])
        if dir_(p["keys"]):
            try:
                owners = load_settings(p).get("owners") or {}
            except KeptUnread:
                owners = {}
            for owner in owners:
                key_(key_path(p, owner))
    for f in service_files(p):
        if service_as_written(p, f):
            rec[f] = "service:" + sha256_of(f)
    return rec


def setup_writes(p):
    """Every place in the skill's own folders that setup, sync, key set or config writes a file of its own at."""
    owners = []
    with contextlib.suppress(KeptUnread):
        owners = list(load_settings(p).get("owners") or {})
    return {os.path.abspath(x) for x in (
        p["bin"], p["script"], p["state"], p["first_copy_list"], os.path.join(p["data"], SERVICE_MEANT),
        os.path.join(p["data"], "sync.lock"), os.path.join(p["data"], "backups"),
        os.path.join(p["data"], "upgrade-rollback"), p["settings"], p["mirror_key"], p["password"],
        os.path.join(p["data"], MADE_RECORD), *[key_path(p, o) for o in owners])}


def writes_there(p, x):
    """An entry at a place the skill writes: one of setup_writes, a cache in the form the sync names one, or the
    forge's own folders (a name Gitea writes there)."""
    x = os.path.abspath(x.split(" (could not be read", 1)[0])
    return (x in setup_writes(p) or (os.path.dirname(x) == os.path.abspath(p["cache"])
                                     and CACHE_REPO.fullmatch(os.path.basename(x)) is not None)
            or (os.path.dirname(x) == os.path.abspath(p["forge"]) and os.path.basename(x) in FORGE_NAMES)
            or x in (os.path.abspath(p["data"]), os.path.abspath(p["conf"]), os.path.abspath(p["keys"]),
                     os.path.abspath(p["cache"]), os.path.abspath(p["forge"]), os.path.dirname(os.path.abspath(p["bin"]))))


def take_folder_on(p, lost, rec):
    """setup --use-this-folder on a folder that holds a mirror whose record is lost, once every check before setup's
    first write has passed against `rec` (made_by_place's): the record that could not be read is set aside under a
    name of its own (kept, never deleted or written over), and `rec` is written as the new record, with the
    set-aside one on it as its own kind. Says what it did."""
    f = os.path.join(p["data"], MADE_RECORD)
    with made_lock(p):
        aside = None
        if os.path.lexists(f):
            name = aside = f + ".could-not-be-read-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
            n = 1
            while os.path.lexists(aside):           # M370: two runs in one second, one after the other (made_lock)
                n += 1
                aside = f"{name}-{n}"
            os.rename(f, aside)
            rec[aside] = "set-aside record"
        _made_start["use"] = True
        write_made(p, rec)
    say(f"Taken on again, on your word (--use-this-folder): {lost}. "
        + (f"It is set aside, as it was, as {aside}. " if aside else "")
        + "A new record holds what setup can show by its place and its form to be the skill's own here. Nothing was "
        "deleted or written over.")
    took = sorted(k for k, v in rec.items() if v != "dir" and v != "set-aside record")
    mine = os.path.join(os.path.abspath(p["data"]), "sync.lock") if _setup_held[0] else ""      # M423: this setup's own lock
    left = [x for x in not_ours(p, rec) if x != mine]
    say(f"Taken on as the skill's ({len(took)}), each named here, and each goes with uninstall as the skill's own:")
    for k in took:
        say(f"  {k}" + (" (the forge's own folder, with the copies)" if rec[k] == "tree:forge" else
                        " (a cache of one copy)" if rec[k] == "tree:git" else ""))
    say(f"Not taken ({len(left)}): " + ("none." if not left else "they stay where they are (nothing here "
                                                               "shows that the skill made them):"))
    for k in left:
        say(f"  {k}")


def service_files(p):
    """The service manager's files the skill writes, outside its own folders: each is recorded with its SHA-256, and
    is written over or removed only while it is still exactly as the skill wrote it."""
    if system()[0] == "darwin":
        return [p["plist"], os.path.join(os.path.dirname(p["plist"]), SYNC_LABEL + ".plist")]
    base = os.path.dirname(p["unit"])
    return [p["unit"], os.path.join(base, SYNC_UNIT + ".service"), os.path.join(base, SYNC_UNIT + ".timer")]


def service_file_state(p, rec, f):
    """M150 (a reviewer's trial, 11-26): is this service file exactly as this home wrote it (its recorded SHA-256):
    ('yes', None), ('no', None), or ('could not be read', why) when its bytes could not be read (mode 000, an error
    in the read). The third is never this home's (never written over, never removed) and never "not there"."""
    if os.path.islink(f) or not os.path.isfile(f):
        return "no", None
    try:
        got = sha256_of(f)
    except OSError as e:
        return "could not be read", f"it could not be opened ({type(e).__name__})"
    return ("yes" if rec is not None and rec.get(f) == "service:" + got else "no"), None


def service_file_ours(p, rec, f):
    return service_file_state(p, rec, f)[0] == "yes"


def write_made(p, rec):
    f = os.path.join(p["data"], MADE_RECORD)
    os.makedirs(p["data"], mode=0o700, exist_ok=True)
    put_whole(f, json.dumps({"written_by": "windstorm-mirror", "made": rec}, indent=1), 0o600)


_made_held = [0]
RECORD_WAIT = 60        # seconds a command waits for another's write of the record: a write takes thousandths of one


def flock_within(fd, p, seconds):
    """Three answers: held; Unsaved once the wait is over; or the system's own refusal (a disk that knows no locks)."""
    end = time.monotonic() + seconds
    while True:
        try:
            return fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() >= end:
                raise Unsaved(p["data"], f"is where another command of the mirror has been writing its record for {seconds} "
                                         "seconds", held=True) from None
        time.sleep(0.01)


@contextlib.contextmanager
def made_lock(p, make=True):
    """M162 (G4.11): the record is read and written under one lock, so an entry one command notes is never lost to
    another's write (a key set while the first sync runs, the day a person sets up). The lock is the data folder's
    own (flock on the folder itself: no file is added); it is held once per process (a claim inside a write takes
    no second lock), and only while the record is read and written. With no data folder and make False, there is
    no record to keep, and nothing is locked."""
    if _made_held[0]:
        _made_held[0] += 1
        try:
            yield
        finally:
            _made_held[0] -= 1
        return
    if make:
        os.makedirs(p["data"], mode=0o700, exist_ok=True)
    try:
        fd = os.open(p["data"], os.O_RDONLY)
    except FileNotFoundError:
        if make:
            raise
        yield
        return
    try:
        flock_within(fd, p, RECORD_WAIT)
        _made_held[0] = 1
        try:
            yield
        finally:
            _made_held[0] = 0
    finally:
        os.close(fd)


def claim(path, kind="file"):
    """Note in the record that the skill wrote `path` (and made each folder between it and its own folders), or,
    for a service file, its SHA-256. Anything else outside the skill's own folders (a backup the person asked for)
    is not recorded."""
    p = paths()
    path = os.path.abspath(path)
    roots = own_roots(p)
    if path in service_files(p):
        with made_lock(p):
            rec, why = read_made(p)
            if rec is not None:
                rec[path] = "service:" + sha256_of(path)
                write_made(p, rec)
        return
    if not any(inside(path, r) for r in roots) or os.path.basename(path) == MADE_RECORD:
        return
    with made_lock(p):
        claim_noted(p, path, kind, roots)


def claim_noted(p, path, kind, roots):
    """claim's own read and write of the record, under made_lock."""
    rec, why = read_made(p)
    if rec is None:
        return                       # never written over: an unreadable record stays as it is, and is said
    want = {path: kind}
    d = os.path.dirname(path)
    while any(inside(d, r) for r in roots):
        want.setdefault(d, "dir")
        d = os.path.dirname(d)
    if all(rec.get(k) == v or (v == "dir" and k in rec) for k, v in want.items()):
        return
    for k, v in want.items():
        if not (v == "dir" and k in rec):
            rec[k] = v
    write_made(p, rec)


def unclaim(p, gone):
    with made_lock(p, make=False):
        rec, why = read_made(p)
        if rec is None or not any(g in rec for g in gone):
            return
        for g in gone:
            rec.pop(g, None)
        if os.path.exists(p["data"]):
            write_made(p, rec)


def not_ours(p, rec=None, unread=None):
    """Every entry in the skill's own folders that its record does not hold (at most 50), or [why] when the record
    cannot be read. Checked at the moment a command runs: a person's file may have arrived since setup. `rec`: a
    record to read the folders against (setup --use-this-folder --dry-run's own, never written). `unread`: a list
    that takes each folder of the skill's that could not be read, as its error, in place of a line here (M264)."""
    why = None
    if rec is None:
        rec, why = read_made(p)
    if rec is None:
        return [why]
    found = []
    record_file = os.path.join(os.path.abspath(p["data"]), MADE_RECORD)

    def names_in(folder):
        try:
            return sorted(os.listdir(folder))
        except FileNotFoundError:
            pass
        except OSError as e:
            if unread is None:
                found.append(f"{folder} (could not be read: {e})")
            else:
                unread.append(e)
        return []

    def look(folder):
        for n in names_in(folder):
            e = os.path.join(folder, n)
            kind = rec.get(e)
            if e == record_file or e in roots or (n == SUITE_MARKER and folder == wsm):
                if e in roots and e != folder:
                    continue          # an own folder inside another (a Mac's config inside data) is looked at on its own
                continue
            if kind is None and e == bin_dir and empty_dir(e):
                continue          # M242: the download's own folder, made before it (by 0.1.1 too, never recorded)
            if kind is None:
                found.append(e)
            elif kind == "dir" and os.path.isdir(e) and not os.path.islink(e):
                look(e)
            elif kind in ("tree:forge", "tree:git") and os.path.isdir(e):
                allowed = FORGE_NAMES if kind == "tree:forge" else GIT_NAMES
                found.extend(os.path.join(e, x) for x in names_in(e)
                             if x not in allowed and not x.endswith(".lock"))
            if len(found) >= 50:
                return
    roots = own_roots(p)
    bin_dir = os.path.dirname(os.path.abspath(p["bin"]))
    wsm = os.path.abspath(os.environ.get("WSM_HOME") or "") if os.environ.get("WSM_HOME") else None
    for r in roots:
        look(r)
    return sorted(set(found))[:50]


def empty_dir(x):
    """A real folder (never a link) that holds nothing; False when it cannot be read."""
    try:
        return os.path.isdir(x) and not os.path.islink(x) and not os.listdir(x)
    except OSError:
        return False


STRANGER = ("", -1, frozenset())     # an account in no group of any folder: only the "others" bits let it in


def accounts():
    """Rule 28: every account on this computer but the person's own and the administrator's, as (name, uid, its
    group ids); None when the list cannot be read (rule 6: then that is said, never taken as nobody)."""
    try:
        import pwd
        rows = pwd.getpwall()
    except Exception:
        return None
    me, out = os.getuid(), []
    for u in rows:
        if u.pw_uid in (me, 0):
            continue
        try:
            out.append((u.pw_name, u.pw_uid, groups_of(u.pw_name, u.pw_gid)))
        except Exception:           # this one account's groups could not be read: said for it, the rest go on
            out.append((u.pw_name, u.pw_uid, None))
    return out


def groups_of(name, gid):
    """An account's group numbers, as a folder's group reads. On a Mac, the system's call takes a signed number, so
    the group of nobody (4294967294 in the account list, -2 there) is passed as -2, and what comes back is read as
    the folder reads it (seen on macOS 13: the call answered 2**64 - 2 for it)."""
    try:
        got = os.getgrouplist(name, gid)
    except OverflowError:
        got = os.getgrouplist(name, gid - 2 ** 32)
    return frozenset(g % 2 ** 32 for g in got) | {gid}


def may(acct, s_, bit):
    """What the system asks: the owner's bits for the owner, the group's for a member of the group, else the others'.
    None when it turns on groups that could not be read for this account (its group's bits and the others' differ)."""
    name, uid, groups = acct
    if uid == s_.st_uid:
        return bool(s_.st_mode >> 6 & bit)
    if groups is None:
        g, o = bool(s_.st_mode >> 3 & bit), bool(s_.st_mode & bit)
        return g if g == o else None
    if s_.st_gid in groups:
        return bool(s_.st_mode >> 3 & bit)
    return bool(s_.st_mode & bit)


def account_name(uid, accts=()):
    """The name of the account with this number: from the accounts read, else the system's list, else the number."""
    for a in accts or []:
        if a[1] == uid:
            return a[0]
    try:
        import pwd
        return pwd.getpwuid(uid).pw_name
    except (ImportError, KeyError):
        return f"number {uid}"


def group_name(gid):
    try:
        import grp
        return grp.getgrgid(gid).gr_name
    except (ImportError, KeyError):
        return str(gid)


def loose(path, accts=()):
    """Rule 28 (when a person's folder is named): why another account can really reach this folder and write in it,
    "could not be read (...)", or None. Reach: every folder above it lets that account pass. Write: its bits for
    that account, or it owns the folder. A 775 folder in the person's own group with nobody else in it is not
    named; accts None (the list of accounts could not be read) is said as that when a group could write."""
    up = []
    d = os.path.dirname(os.path.abspath(path))
    while True:
        up.append(d)
        if os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
    try:
        s_ = os.stat(path)
        chain = [os.stat(x) for x in up]
    except FileNotFoundError:
        return None
    except OSError as e:
        return f"could not be read ({e.strerror or e})"
    pool = [STRANGER] + list(accts or [])
    if s_.st_uid not in (os.getuid(), 0):
        owner = next((a for a in pool if a[1] == s_.st_uid), ("", s_.st_uid, frozenset()))
        if all(may(owner, c, 1) for c in chain):
            return "another account owns it"
    def can(a):                 # True, False, or None (it turns on groups that could not be read)
        said = [may(a, c, 1) for c in chain] + [may(a, s_, 2)]
        return False if False in said else None if None in said else True
    writers = [a for a in pool if can(a) is True]
    unsure = [a for a in pool if can(a) is None]
    if STRANGER in writers:
        return "every account on this computer can write in it"
    if writers:
        return ("another account on this computer can write in it ("
                + ", ".join(sorted(a[0] for a in writers)[:3]) + (", and more" if len(writers) > 3 else "") + ")")
    if accts is None and s_.st_mode & 0o020:
        return f"writable by group {group_name(s_.st_gid)}; who is in that group could not be read"
    if unsure:
        return (f"not fully known: the groups of {len(unsure)} account{'s' if len(unsure) > 1 else ''} on this "
                "computer could not be read")
    return None


def folders_above(p):
    """Rule 28 (a file is only as closed as the folders above it): every folder from the home (or from the skill's
    own root, for what is not under the home) down to each thing of the skill's that runs, and to what decides what
    runs (what runs includes what decides what runs): the service's files, the installed copy of the tool, the
    forge's program and the state that picks it, the forge's settings (app.ini), the tool's settings, and the Python
    the service's files name (as named, and the file it leads to)."""
    home = os.path.abspath(os.path.expanduser("~"))
    out = []
    py = [sys.executable, os.path.realpath(sys.executable)] if sys.executable else []
    for f in service_files(p) + [p["script"], p["bin"], p["state"], p["app_ini"], p["settings"]] + py:
        d = os.path.dirname(os.path.abspath(f))
        top = home if (d == home or inside(d, home)) else next(
            (r for r in sorted(own_roots(p), key=len) if d == r or inside(d, r)), d)
        chain = [d]
        while chain[-1] != top and os.path.dirname(chain[-1]) != chain[-1]:
            chain.append(os.path.dirname(chain[-1]))
        out += [c for c in reversed(chain) if c not in out]
    return out


def open_folders(p, close=False):
    """Rule 28: each folder above what the skill runs that another account can write in, as a line for the person.
    The skill's own (one of its roots, on its record, or made by setup) setup closes (`close`); a folder it cannot
    know it made is never changed (rule 23), only named, with what that means and, when it is the person's, the one
    command that closes it; one that is not theirs, with whose it is and no command."""
    rec, why = read_made(p)
    own = set(own_roots(p)) | set(rec or {}) | set(load_json(p["state"], {}).get("made_folders") or [])
    lines, accts = [], accounts()
    # G1.27 (M218): the data and settings folders hold the forge's data, the copies, the keys and the forge's own
    # secrets, so they are this account's alone (700), not only closed to writing. One of them that is this account's
    # and open to group or others in any way setup closes, and says so; status names it, with the one step.
    tight = {os.path.abspath(p["data"]), os.path.abspath(p["conf"])}
    for d in folders_above(p):
        if d in tight:
            try:
                st_ = os.stat(d)
                wide = st_.st_mode & 0o777 if st_.st_uid == os.getuid() and st_.st_mode & 0o077 else 0
            except OSError:
                wide = 0
            if wide:
                if close:
                    os.chmod(d, 0o700)
                    lines.append(f"{d} was open to other accounts on this computer (mode {wide:o}): setup closed it to "
                                 "this account alone (700).")
                else:
                    lines.append(f"{d} is open to other accounts on this computer (mode {wide:o}), and what it holds is "
                                 f"this account's alone. The one next step: chmod 700 {shlex.quote(d)}")
                continue
        try:
            mine = d in own and os.stat(d).st_uid == os.getuid() and os.stat(d).st_mode & 0o022
        except OSError:
            mine = False
        if mine:                    # the skill's own: closed for group and others, without asking who is there
            if close:
                os.chmod(d, os.stat(d).st_mode & 0o7755)
            else:
                lines.append(f"{d} is a folder of the skill's own that others may write in: setup closes it "
                             "(chmod go-w).")
            continue
        why = loose(d, accts)
        if not why:
            continue
        try:
            uid = os.stat(d).st_uid
        except OSError:
            uid = os.getuid()
        # Rule 28 (how it is worked out): a folder that is not the person's gets no command, since the person
        # cannot change it and a printed command that fails is a false next step; its line says whose it is.
        who = account_name(uid, accts) if uid != os.getuid() else ""
        not_yours = (f" It belongs to {who}, not to you: only the computer's administrator can change it. The skill "
                     "leaves it as it is.")
        if why.startswith("could not be read"):
            lines.append(f"{d} {why}, so whether another account can write in it is not known; the skill's service "
                         "or program is in it, or below it.")
        elif why == "another account owns it":
            lines.append(f"{d} belongs to the account {who}, which could replace the skill's service or program in "
                         "it, or below it. You cannot change a folder that is not yours: only the computer's "
                         "administrator can hand it back to you. The skill leaves it as it is.")
        elif why.startswith("not fully known"):
            lines.append(f"{d}: whether another account can write in it is {why}; the skill's service or program is "
                         "in it, or below it."
                         + (not_yours if who else f" If it is not only yours: chmod go-w {shlex.quote(d)}"))
        elif why.startswith("writable by group"):
            lines.append(f"{d} is {why}, so whether another account can write in it is not known; the skill's "
                         "service or program is in it, or below it."
                         + (not_yours if who else f" If it is not only yours: chmod g-w {shlex.quote(d)}"))
        else:
            lines.append(f"{d} is open: {why}, so another account could replace the skill's service or program in it, "
                         "or below it."
                         + (not_yours if who else " It is yours, and the skill leaves it as it is. The one command "
                            f"that closes it: chmod go-w {shlex.quote(d)}"))
    return lines


UNSEEN = ("Cc", "Cf", "Cs", "Zl", "Zp")       # the family's rule 31 (vi): cannot be seen, or not text


def service_value_stop(p):
    """G1.24 (M148): a value the service files carry that no service manager can be handed as one whole value (a
    character that cannot be seen, a line or paragraph separator, or bytes that are not text): setup stops before
    its first write. None, or the sentence that stops it. The value itself is not printed: it holds such a character."""
    for what, value, step in (
            ("the path of the Python this runs with", sys.executable,
             "run setup with a Python whose path has none (for example /usr/bin/python3)"),
            ("the folder this skill keeps its things in", p["data"],
             f"set WSM_HOME to a folder of your own whose path has none, and run setup again{setup_with()}"),
            ("WSM_HOME", os.environ.get("WSM_HOME") or "",
             f"set WSM_HOME to a folder of your own whose path has none, and run setup again{setup_with()}")):
        if what.startswith("the path of the Python") and not value:
            return ("Stopped: this Python does not say where its own program is, so the service could not be told "
                    "what to run. Nothing was changed. The one next step: run setup with /usr/bin/python3.")
        if any(unicodedata.category(c) in UNSEEN for c in value):
            return (f"Stopped: {what} holds a character that cannot be seen, or bytes that are not text, so it "
                    "cannot be written into the service file as one whole value. Nothing was changed. The one next "
                    f"step: {step}.")
        if what.startswith("the path of the Python") and system()[0] != "darwin" and any(c in SD_PATH_REFUSED for c in value):
            found = [SD_PATH_NAMES[c] for c in SD_PATH_REFUSED if c in value]     # each by its name (rule 31 v.5)
            return (f"Stopped: the path of the Python this runs with holds {' and '.join(found)}, and systemd does "
                    f"not take a program's path holding {'it' if len(found) == 1 else 'them'} as one whole value. "
                    f"Nothing was changed. The one next step: {step}.")
    return forge_cut_stop(p)


# G1.3 (M138, seen 2026-12-06 with Gitea 28.4.0): the forge's settings reader cuts a value at ; or #, and takes a
# backslash as a folder break; a home holding one sends the forge's files into another folder, beside the home, where
# a file of the person's can be changed. Each by the words setup names it with.
FORGE_CUTS = {";": "a semicolon (;)", "#": "a number sign (#)", "\\": "a backslash (\\)"}


def forge_reads_as(path):
    """The folder the forge takes `path` for, as its settings reader reads a value: cut at the first ; or #, blank
    space taken off its end, and each backslash a folder break."""
    cut = min([i for i in (path.find(";"), path.find("#")) if i >= 0] or [len(path)])
    return path[:cut].rstrip().replace("\\", "/")


def forge_cut_stop(p):
    """M138 (G1.3): setup's stop before its first write on a home the forge would read as another folder: the
    character named, what the forge would do, and the one next step. A home where setup has already run, finished or
    not (a 0.1.0 setup stopped at the account step leaves its record and settings file), is said so, with the folder
    the forge may have written into, and no line that takes anything away there (it is the person's); a home whose
    record could not be read is said as that, never as one where setup has not run."""
    found = [words for c, words in FORGE_CUTS.items() if c in p["forge"]]
    if not found:
        return None
    goes = forge_reads_as(p["forge"])
    there = [path_there(p["state"]), path_there(p["app_ini"])]     # M144's three answers
    look = "look there for files of yours it changed; nothing there is the skill's to take away. "
    return ("Stopped: the folder this skill keeps its things in holds " + " and ".join(found) + ", and the forge "
            f"reads a path holding {'it' if len(found) == 1 else 'them'} as another folder, {goes}, where it would "
            "write its own files and could change files of yours. "
            + (f"Setup has already run in this folder (finished or not), so the forge may already have written into "
               f"{goes}: " + look if True in there else
               "Setup could not read whether setup has already run in this folder (finished or not); if it has, the "
               f"forge may already have written into {goes}: " + look if None in there else "")
            + "Nothing was changed. The one next step: set WSM_HOME to a folder of your own whose path holds no "
            f"semicolon, number sign or backslash, and run setup again{setup_with()}.")


USE_FOLDER_STEP = "If this folder is your mirror and you want to go on with it, the one next step is yours to take: "


def lost_record_stop(p, lost):
    """M158 (G6.25): setup's stop on a folder that holds a mirror whose record is lost: the record named with why,
    then the need-you block, printed last, with the one step that is the person's own. M277 (G7.11): that step never
    holds --from, which would write the backup over this mirror; where --from was given, the block says it is left
    out, why, and how to have the backup instead."""
    instead = backup_instead(p) if "--from" in _SETUP_HELD else []
    n = 2 + len(instead)
    return (f"Stopped: {lost}, and {p['data']} holds a mirror (the forge's own files, and the copies in them). So "
            "setup cannot tell which files there are the skill's own, and changes nothing: nothing was copied, written "
            "or taken away, and the copies, the forge's settings and your keys are still there as they were.\n"
            "Needs you: going on with this folder is the person's own word.\n"
            f"tell the person 1 of {n}: {USE_FOLDER_STEP}{setup_again(p, '--use-this-folder', drop=('--from',))}\n"
            f"tell the person 2 of {n}: It keeps that record, set aside under a name of its own, and makes a new one of "
            "what setup can show by its place and its form to be the skill's own; anything else in these folders "
            "stays where it is, off that record, and is named. Nothing is deleted or written over."
            + (" That step leaves --from out, which would write the backup over this mirror." if instead else "")
            + "".join(f"\ntell the person {i} of {n}: {x}" for i, x in enumerate(instead, 3)))


def backup_instead(p):
    """M277 (G7.11): the way to a backup's copies on a computer whose folder holds a mirror already, walked to a restored
    forge: uninstall first (another home's service stops a setup), with what it takes said before it; then the restore,
    into a folder of its own. Uninstall may take the skill's own copy away, so the second line names the copy that
    runs now, and where that is the skill's own one, words say from where to run it."""
    here = os.path.abspath(__file__)
    again = (f"run: {setup_again(dict(p, script=here), drop=('--use-this-folder',))}"
             if os.path.realpath(here) != os.path.realpath(p["script"]) else
             "run this same command from the skill's plugin or downloaded folder.")
    return ["To have the backup instead, uninstall comes first. It takes this mirror's service off this computer, and the "
            "GitHub keys, the forge's password and the copy of the skill kept here may go with it; the copies stay in this "
            f"folder. Run: {in_this_home(own_command(p, 'uninstall'))}",
            "Then set WSM_HOME to a folder of your own that does not exist yet (it stays set for every later command), and "
            + again]


def restore_over_stop(p, st):
    """M277 (G7.11): setup --from never writes a backup over a mirror that is there: None, or the sentence that stops it,
    before its first write. Three answers: where it could not be read whether one is there, it stops too. Only a folder
    that a restore of this tool began on, and did not finish, goes on: its mark ("restoring") stands in the state."""
    there = [entry_there(f) for f in (p["app_ini"], os.path.join(p["forge"], "data"))]
    if None in there:
        return (f"Stopped: whether {p['forge']} holds a mirror could not be read, and setup --from would write the backup "
                "over one. Nothing was changed. The one next step: make that folder one this account can read, then run "
                f"{setup_again(p)}")
    if True not in there or isinstance(st.get("restoring"), dict):
        return None
    use = ("--use-this-folder",) if read_made(p)[1] else ()
    return (f"Stopped: {p['data']} holds a mirror already (the forge's own files, and the copies in them), and setup "
            "--from would write the backup over it. Nothing was changed: nothing was copied, written or taken away.\n"
            "Needs you: which of the two to have is the person's own choice.\n"
            "tell the person 1 of 3: To go on with the mirror that is there: its address and both Gitea accounts are found "
            "again, and nothing is deleted. Its record of the copies is gone, so on your go each copy is found again and "
            "goes on as its project's copy where nothing in it can be lost (it names that same GitHub project, it is "
            "private, and every branch and tag in it is in GitHub's list at the same commit); any other is copied "
            "again from GitHub beside it, and stays under a new name, so the disk that project's copies take "
            "doubles. Run: "
            f"{setup_again(p, *use, drop=('--from', '--use-this-folder'))}\n"
            + "\n".join(f"tell the person {i} of 3: {x}" for i, x in enumerate(backup_instead(p), 2)))


def cut_restore_words(p, st):
    """M280 (G7.14): while the mark of a restore that was cut off stands, the words that name it and its next step,
    setup --from with the same file; "" where no mark stands. The file is shown as a step only where it is read there
    and can be shown as it is; a mark made by 0.1.2 holds the file's name alone."""
    mark = st.get("restoring")
    if not isinstance(mark, dict):
        return ""
    path = mark.get("path") if isinstance(mark.get("path"), str) else ""
    shown, note = shown_one(path or str(mark.get("file") or "a file whose name was not kept"))
    head = (f"A restore was cut off here: setup --from began at {mark.get('at') or 'a time not recorded'} to put back the "
            f"backup {shown}{note}, and did not end. ")
    there = entry_there(path) if path else None
    if there and shows_as_is(path):
        return head + ("Run it again before anything else; it goes on with that file: "
                       + setup_again(p, "--from", path, drop=("--use-this-folder",)))
    if there:
        return head + "Run setup --from again before anything else, with that file."
    if there is False:
        return head + ("That file is not there any more. Find it, or another backup of the same mirror, and run setup "
                       "--from with it before anything else.")
    return head + (("Whether that file is still there could not be read. " if path else "Where that file lay was not kept. ")
                   + "Run setup --from again before anything else, with it.")


def set_up_first(p, st):
    """What a command says where setup has not ended: M280's words where a restore was cut off, else the one step."""
    return cut_restore_words(p, st) or "Run setup first."


def cut_restore_stop(p, st):
    """M280 (G7.14): plain setup never takes the half of a restore for a whole mirror on its own: None, or the sentence
    that stops it before its first write. Going on is the person's choice, said with --use-this-folder."""
    words = cut_restore_words(p, st)
    if not words:
        return None
    return (f"Stopped: nothing was changed. {words}\n"
            "Needs you: to go on without the backup is the person's own choice.\n"
            "tell the person: Without it, setup keeps what lies in this folder as it is, and that is the half a cut-off "
            "restore left: what the backup holds and this half lacks then stays in the backup file alone, and setup --from "
            f"does not run here again. Run: {setup_again(p, '--use-this-folder')}")


def home_is_not_ours(p, use=False, dry=False):
    """Setup's word on the skill's own folders before it writes anything: None, or the sentence that stops it.
    `use`: the person's --use-this-folder (M158)."""
    _take_on_pending.clear()
    stop = service_value_stop(p)
    if stop:
        return stop
    h = os.environ.get("WSM_HOME")
    if h and os.path.realpath(h) == os.path.realpath(os.path.expanduser("~")):
        return (f"Stopped: WSM_HOME is your home folder ({h}). The skill makes its folders only in a folder of its "
                "own, so nothing of yours is ever written over or taken away. Nothing was changed. The one next "
                f"step: set WSM_HOME to a folder that does not exist yet, or is empty, and run setup again{setup_with()}.")
    for d in own_roots(p) + [os.path.dirname(p["bin"])]:
        try:
            s_ = os.stat(d)
        except FileNotFoundError:
            continue
        # Others may not write there; a group may only when it is the person's own (a user's private group).
        loose = s_.st_mode & 0o002 or (s_.st_mode & 0o020 and s_.st_gid != os.getgid())
        if s_.st_uid != os.getuid() or loose:
            return (f"Stopped: {d} is not yours alone ("
                    + ("another account owns it" if s_.st_uid != os.getuid() else "other accounts can write in it")
                    + "), and the forge's program, your keys and the copies would live there, where someone else "
                    "could change them. Nothing was changed. The one next step: "
                    + ("set WSM_HOME to a folder of your own that does not exist yet" if h else
                       f"make {d} yours alone (run chmod go-w {shlex.quote(d)} as its owner)") + f", and run setup again{setup_with()}.")
    lost = read_made(p)[1]
    rec, taken_on = None, False
    if lost and holds_mirror(p):
        if not use:
            return lost_record_stop(p, lost)
        rec = made_by_place(p)        # written only once every check below has passed
        if dry and "--from" not in _SETUP_HELD:         # with --from, setup stops next (M277)
            say(f"With --use-this-folder, setup would set {os.path.join(p['data'], MADE_RECORD)} aside (kept, as it "
                f"is) and make a new record of {len(rec)} entries, of what it can show by its place and its form to "
                "be the skill's own; nothing would be deleted or written over.")
        taken_on = True
    elif use:
        here = os.path.lexists(os.path.join(p["data"], MADE_RECORD))
        say("--use-this-folder changes nothing here: " + (
            f"the record of what the skill made, {os.path.join(p['data'], MADE_RECORD)}, was read whole, so setup goes "
            "on from it as it always does." if not lost and here else
            "the skill's folders held nothing yet, so there is nothing of a mirror's to go on with; setup goes on as "
            "it would without it." if not lost else
            f"{p['data']} holds no mirror (no forge settings file at {p['app_ini']}, and no forge data folder), so "
            "there is nothing of a mirror's to go on with; setup goes on as it would without it."))
    record_unread = []
    if rec is None:
        rec, why = read_made(p)
        if rec is None:
            # No mirror here (holds_mirror is False), so nothing of the skill's is lost with the record: each entry
            # in its folders is named by its path, as one the skill did not make, and a record that is there but
            # could not be read is named with them (it is moved out with them; nothing is deleted or written over)
            rec = {}
            if getattr(why, "answer", None) != "not there":
                record_unread = [why.replace(" could not be read: ", " (could not be read: ", 1) + ")"]
    states = {f: service_file_state(p, rec, f) for f in service_files(p) if os.path.lexists(f)}
    unread = [(f, w) for f, (a, w) in states.items() if a == "could not be read"]
    if unread:
        return ("Stopped: this computer already has " + "; and ".join(f"{f}, and it could not be read: {w}"
                                                                      for f, w in unread)
                + ". So setup cannot tell whether " + ("it is" if len(unread) == 1 else "they are") + " as the "
                "skill wrote " + ("it" if len(unread) == 1 else "them") + ", and does not write over "
                + ("it" if len(unread) == 1 else "them") + ". Nothing was changed. The one next step: move "
                + ("that file" if len(unread) == 1 else "those files") + f" out of {os.path.dirname(unread[0][0])} "
                f"(into a folder of your own, to keep it), then run {setup_again(p)}")
    changed = [f for f, (a, _) in states.items() if a == "no"]
    if changed:
        return ("Stopped: this computer already has " + ", ".join(changed) + (
                    ", and not what setup writes there now, so setup cannot show it is the skill's own (the record "
                    "of what the skill wrote was not read)" if taken_on else
                    ", and not as the skill wrote it (it was changed since, or something else wrote it)")
                + ", so setup does not write over it. Nothing was changed. The one next step: move it out of that "
                f"folder, and run setup again{setup_with()}.")
    others = record_unread + not_ours(p, rec)
    if taken_on:
        # M158 (the owner's ruling, 11-26): on the way back, what setup does not take on stays where it is and is
        # named as the person's; only an entry at a place setup itself writes stops it (never written over)
        others = [x for x in others if writes_there(p, x)]
    if others:
        # A guest's finding (the maintainer's ruling, 11-26; seen on a stock Ubuntu 24.04 guest: an entry in
        # the settings folder was said to be in the folder of copies): the stop names the folder that holds them
        roots = [r for r in own_roots(p) if any(x == r or x.startswith(r.rstrip("/") + "/") for x in others)]
        where = h or (" and ".join(roots) if roots else p["data"])
        two = not h and len(roots) > 1
        # M158: a folder that holds a mirror is never left for a second home: what is in it is moved out of it
        second = h and not holds_mirror(p)
        return (f"Stopped: {where} already " + ("hold" if two else "holds") + " things the skill did not make: "
                + ", ".join(others[:8])
                + (f" and {len(others) - 8} more" if len(others) > 8 else "") + ". The skill writes only into "
                "folders that are its own, so nothing of yours is written over or taken away. Nothing was changed. "
                "The one next step: " + ("set WSM_HOME to a folder that does not exist yet, or is empty"
                                         if second else "move those out of " + ("the folder each is in" if two else
                                                                                "it")
                                         + " (into a folder of your own, to keep them)") + f", and run setup again{setup_with()}.")
    if taken_on and not dry:
        _take_on_pending[:] = [(p, lost, rec)]     # taken on at setup's first write, after its last stop (a stock Ubuntu 24.04 guest, 2026-11-26)
    return None


_take_on_pending = []


def take_on_now():
    """setup --use-this-folder's take-on, made only once no stop of setup's is left before its first write: a stop
    after it (lingering not chosen, a sync holding the lock) would else say "Nothing was changed" over a record
    already set aside and written anew (seen 2026-11-26 on a stock Ubuntu 24.04 guest)."""
    while _take_on_pending:
        take_folder_on(*_take_on_pending.pop())


def run(cmd, **kw):
    """Every outside command goes through here, so tests can stand in for the ones a CI machine lacks. A program
    that is not installed answers 127 with a plain sentence, never a traceback (seen: a computer with no git).
    M120: its words are read as bytes and decoded by text_of with the codec Python itself encodes every argument and
    environment value with, so a name read from git and handed back to git is the same bytes under any language."""
    # M448: what an ended backup still does (the forge's start) is out of a terminal's reach: a second Ctrl+C ends no part of it
    alone = {"start_new_session": True} if _ended else {}
    try:
        out = subprocess.run(cmd, capture_output=True, **alone, **kw)
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", f"{cmd[0]} is not installed on this computer")
    return subprocess.CompletedProcess(out.args, out.returncode, text_of(out.stdout), text_of(out.stderr))


def lines_of(text):
    """A program's lines, split at the line feed only (M120): a ref's name may hold U+0085, U+2028 or U+2029, where
    Python's splitlines also breaks."""
    return [x for x in (text or "").split("\n") if x.strip()]


def text_of(data):
    """A program's bytes as text, never raising (M120), and with every byte kept: a carriage return stays one, so
    a line ends only where the program wrote a line feed (family rule 31 (vi)). Decoded as os.fsdecode does, which is
    the codec subprocess encodes each argument with (UTF-8 with stand-in characters on a UTF-8 language and on a Mac;
    the language's own on another, seen: ISO-8859-1), so what is read goes back as the same bytes by construction."""
    if data is None:
        return None
    return os.fsdecode(data)


def program_lines(text):
    """A program's words cut into lines at a carriage return too (M120), as they came: read, never shown."""
    return [x for x in re.split(r"\r\n|\r|\n", text or "") if x.strip()]


def shown_lines(text):
    """A program's words as lines for a PERSON (M120, the owner's ruling 11-24): cut at a carriage return too, so
    words after one never reach the screen over the words before it. Records are read with lines_of. M134 (family
    rule 31(B), the owner's ruling 11-25): git and the forge quote a name somebody else chose in their own words, so
    each line goes through shown_line; nothing decides by these lines."""
    return [shown_line(x) for x in program_lines(text)]


def shown_line(line):
    """One line of a program's words for a person: a backtick and each of the two characters of a dollar-parenthesis
    are put as a ?, every other character stays as it came (so the words can be searched for), and a line where one
    was put says so. No line is dropped for it."""
    out = line.replace(BACKTICK, "?").replace(DOLLAR_PAREN, "??")
    return line if out == line else out.rstrip() + "; " + SHOWN_CHANGED


# ---------------------------------------------------------------- G1.1 the pinned binary

def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pin_for_this_system():
    pin = PINS.get(system())
    if not pin:
        raise SystemExit(f"This system ({'/'.join(system())}) is not one 0.1 supports: Linux on x86-64, macOS on "
                         "Intel or Apple Silicon. Nothing was changed. To ask for this system, open an issue at "
                         f"https://github.com/{SKILL_REPO}.")
    return pin


class DownloadLate(Exception):
    pass


def fetch_forge(p, base=None, minutes=None, again=None):
    """Download the pinned Gitea and check its SHA-256 before it is ever run. A mismatch deletes the file.
    G1.29 (M242): once the site answers, and before the file itself comes, one line names the version, its size and
    the site: the size from the answer's Content-Length, else from PIN_SIZES, else no size at all (never a guessed
    one). The whole download has a limit (DOWNLOAD_LIMIT_S, or `minutes` from the person's --download-minutes); at
    the limit it stops, says how long it waited and the one next step, and runs nothing. That the part downloaded
    was removed is said only when the removal is read back; else the line names the file left. Each read waits at
    most 120 s, or the limit if that is shorter, so the stop can come up to that long after the limit, and the
    words say the true wait."""
    suffix, want = pin_for_this_system()
    if os.path.exists(p["bin"]) and sha256_of(p["bin"]) == want:
        return False
    site = base or GITEA_BASE
    url = f"{site}/{GITEA_VERSION}/gitea-{GITEA_VERSION}-{suffix}"
    limit = minutes * 60 if minutes else DOWNLOAD_LIMIT_S
    os.makedirs(os.path.dirname(p["bin"]), exist_ok=True)
    claim(os.path.dirname(p["bin"]), "dir")      # M242: a stop below leaves it on the record, never someone else's
    part = p["bin"] + ".download"
    t0 = time.monotonic()
    try:
        # A named User-Agent: Gitea's download site answered 403 to Python's default one (2026-11-22).
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=min(120, limit)) as r:
                size = download_size(r.headers.get("Content-Length"))
                say(f"Downloading Gitea {GITEA_VERSION}" + (f" (about {round(size / 1e6)} MB)" if size else "")
                    + f" from {site}/; the whole download has {minutes_words(limit)}.")
                with open(part, "wb") as f:
                    while True:
                        if time.monotonic() - t0 >= limit:
                            raise DownloadLate()
                        block = r.read1(1 << 16)
                        if not block:
                            break
                        f.write(block)
        except (DownloadLate, urllib.error.URLError, OSError) as e:
            waited = time.monotonic() - t0
            if isinstance(e, DownloadLate) or waited >= limit:
                left = remove_part(part)
                raise SystemExit(
                    f"Gitea {GITEA_VERSION} was not downloaded within its limit of {minutes_words(limit, bare=True)}: "
                    f"{again[0] if again else 'setup'} waited {int(waited)} s for {url} and stopped. "
                    + ("Nothing was run, and the part downloaded was removed. " if not left else
                       f"Nothing was run. The part downloaded is left at {left[0]}: it could not be removed "
                       f"({left[1]}). ")
                    + "The one next step, on a slow line: give it longer, as in "
                    + (setup_again(p, "--download-minutes", str(max(DOWNLOAD_MINUTES, limit // 60) * 2)) if not again
                       else own_command(p, *[shlex.quote(a) for a in again], "--download-minutes",
                                        str(max(DOWNLOAD_MINUTES, limit // 60) * 2))))
            raise SystemExit(f"Gitea {GITEA_VERSION} could not be downloaded from {url}: {e}. Nothing was run.")
        got = sha256_of(part)
        if got != want:
            left = remove_part(part)                # M265 (G1.38): deleted is said once the removal is read back
            raise SystemExit(f"The downloaded Gitea {GITEA_VERSION} does not match its pinned checksum "
                             f"(expected {want[:16]}..., got {got[:16]}...). "
                             + ("It was deleted and not run." if not left else
                                f"It was not run, and it could not be deleted ({left[1]}): it is at {left[0]}. The one "
                                "next step: delete that file, then run the same command again."))
        os.chmod(part, 0o755)
        os.replace(part, p["bin"])
        claim(p["bin"])
    finally:
        remove_part(part)
    return True


def download_size(header):
    """G1.29: the download's length from the site's own Content-Length when it is a number; else the pinned length
    for this system; else None, and the line names no size."""
    if header and header.strip().isdigit() and int(header) > 0:
        return int(header)
    return PIN_SIZES.get(system())


def remove_part(part):
    """Remove a part download and read the removal back: None when it is not there after, else (path, reason)."""
    reason = "it is still there after the removal"
    try:
        os.remove(part)
    except OSError as e:
        reason = e.strerror or str(e)
    return None if entry_there(part) is False else (part, reason)


def download_minutes(v):
    if not v.isdigit() or not 1 <= int(v) <= 1440:
        raise argparse.ArgumentTypeError("a whole number of minutes from 1 to 1440")
    return int(v)


def minutes_words(seconds, bare=False):
    n = seconds / 60
    span = f"{int(n)} minute{'s' if int(n) != 1 else ''}" if n == int(n) else f"{int(seconds)} s"
    return span if bare else f"a limit of {span}"


# ---------------------------------------------------------------- G1.3 the forge's settings

def port_is_free(port):
    s = socket.socket()
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def app_ini(p, port):
    f = p["forge"]
    return f"""; Written by Windstorm Mirror for GitHub. Stock Gitea {GITEA_VERSION}, for this computer only.
APP_NAME = Windstorm Mirror
RUN_MODE = prod
WORK_PATH = {f}

[server]
PROTOCOL = http
HTTP_ADDR = 127.0.0.1
HTTP_PORT = {port}
DOMAIN = 127.0.0.1
ROOT_URL = http://127.0.0.1:{port}/
DISABLE_SSH = true
START_SSH_SERVER = false
; G8.4 (M64): stock Gitea writes the account's ~/.ssh/authorized_keys when it starts, even with SSH off (seen
; 2026-11-23: an empty file made where there was none, and the person's own file rewritten). Never: what may log in
; to this computer is not the forge's to touch, and any SSH file of its own stays in its own folder.
SSH_CREATE_AUTHORIZED_KEYS_FILE = false
SSH_CREATE_AUTHORIZED_PRINCIPALS_FILE = false
SSH_ROOT_PATH = {f}/ssh
LFS_START_SERVER = true
OFFLINE_MODE = true

[database]
DB_TYPE = sqlite3
PATH = {f}/data/gitea.db

[security]
INSTALL_LOCK = true

[service]
DISABLE_REGISTRATION = true
REQUIRE_SIGNIN_VIEW = true
DEFAULT_ALLOW_CREATE_ORGANIZATION = false
ENABLE_NOTIFY_MAIL = false

[repository]
DEFAULT_PRIVATE = private
DISABLE_MIGRATIONS = true

[mirror]
ENABLED = false

[actions]
ENABLED = false

[cron.update_checker]
ENABLED = false

[log]
MODE = file
LEVEL = Info
ROOT_PATH = {f}/log
"""


# M159 (G6.26): what the forge itself needs from its settings file to start as an installed forge, by section and
# name (Gitea 28.4.0 stopped at its start, in a stand-in trial, 2026-11-26, without [security] INSTALL_LOCK).
FORGE_INI_NEEDS = (("server", "HTTP_PORT"), ("database", "DB_TYPE"), ("database", "PATH"), ("security", "INSTALL_LOCK"))


def forge_ini_read(p):
    """M159 (G6.26): the forge's settings file's three answers: ('read', None), ('not there', None) or ('could not
    be read', why); the why names the error's class or the setting that is missing, never a value of the file."""
    f = p["app_ini"]
    answer, data = open_kept(f)
    if answer != "read":
        return answer, data
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "could not be read", "it is not text (UnicodeDecodeError)"
    if not data.strip():
        return "could not be read", "it is empty (0 bytes)" if not data else "it holds only blank space"
    for sec, key in FORGE_INI_NEEDS:
        if not ini_value(f, sec, key):
            return "could not be read", (f"it holds no {key} in its [{sec}] part, which the forge needs to start (cut "
                                         "short, or changed by hand)")
    if not ini_value(f, "server", "HTTP_PORT").isdigit():
        return "could not be read", "its HTTP_PORT in its [server] part is not a number"
    return "read", None


def ini_value(path, section, key):
    """Read one setting by its name; a config file is never printed whole (G6.4)."""
    cur = ""
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s.startswith("["):
                    cur = s.strip("[]")
                elif "=" in s and not s.startswith((";", "#")) and cur == section:
                    k, _, v = s.partition("=")
                    if k.strip() == key:
                        return v.strip()
    except (OSError, UnicodeDecodeError):
        pass
    return None


def running_bin(p):
    """The forge's binary is the one the state names, not this script's own pin: a self-update that brings a newer
    pin never changes the forge by itself (G9.1)."""
    st = load_json(p["state"], {})
    ver = st.get("gitea")
    return os.path.join(os.path.dirname(p["bin"]), f"gitea-{ver}") if ver else p["bin"]


def forge_env(p):
    """What the forge runs with: this environment without any of git's own settings (GIT_CONFIG_GLOBAL, GIT_DIR and
    the rest) and without XDG_CONFIG_HOME (git's other global file is $XDG_CONFIG_HOME/git/config), so the forge's
    git keeps its settings in the forge's own git home and never writes them into a git config of the person's, nor
    follows one (seen: an inherited GIT_CONFIG_GLOBAL took the forge's user.name)."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_") and k != "XDG_CONFIG_HOME"}
    env["GITEA_WORK_DIR"] = p["forge"]
    return env


def gitea(p, *args):
    return run([running_bin(p), "--config", p["app_ini"], "--work-path", p["forge"], *args], env=forge_env(p))


# ---------------------------------------------------------------- G1.4 the two accounts

def set_up_misses(p, st):
    """M84 (G1.4): what the commands need of setup, the one check they all make and setup's own last act makes: the
    forge's port in the state and the mirror account's key on disk. What is missing, or "" when it is set up."""
    miss = ([] if st.get("port") else ["the forge's port"]) + ([] if os.path.exists(p["mirror_key"])
                                                                 else ["the mirror account's key"])
    return " and ".join(miss)


def person_name():
    n = re.sub(r"[^a-z0-9-]", "-", getpass.getuser().lower()).strip("-")[:30]
    return n if n and n not in ("admin", MIRROR_USER, "api", "user", "explore") else "owner"


def forge_users(p):
    out = gitea(p, "admin", "user", "list")
    names = []
    for line in lines_of(out.stdout)[1:]:
        cols = line.split()
        if len(cols) >= 2:
            names.append(cols[1])
    return names


def new_forge_password(p, st, name):
    """M175 (G6.34), on the person's own word (setup --new-password): their Gitea account gets a new password. A token
    of the forge's own command, read from its standard output (Gitea 28.4.0's change-password takes the password on
    its command line only, where other accounts on the computer can read it); the password in a request's body to
    127.0.0.1; the token taken away with the new password before setup ends, and read gone. The password is kept
    first under a name of its own and takes the file's name only once the forge has it. Every request goes through
    Forge.call, the one road to the forge (G8.7: it reads the door first), with this change's own authorization in
    place of the mirror account's key. Gives (the line, done)."""
    try:
        forge = Forge(p, st)
    except KeptUnread:                         # before any token is made: nothing is left on the account
        return (f"Your Gitea account '{name}' was not given a new password: the '{MIRROR_USER}' account's key file "
                f"{p['mirror_key']} could not be read just now, and nothing of your account was changed. Run the same "
                f"command again: {setup_again(p, '--new-password')}", False)

    def ask(method, path, body=None, auth=None):
        try:
            return forge.call(method, path, body, auth=auth)
        except DoorShut:
            return 0, None
    tag = password_token_tag()
    out = gitea(p, "admin", "user", "generate-access-token", "--username", name, "--token-name", tag,
                "--scopes", "write:admin,write:user", "--raw")
    token = out.stdout.strip() if out.returncode == 0 else ""
    if out.returncode != 0 and "access token name has been used already" in (out.stderr or ""):
        # not made by this run (one an earlier run left when it broke off, or one made by hand): left as it is
        return (f"Your Gitea account '{name}' was not given a new password: a key named {tag} already stands on that "
                "account, one this run of setup did not make, so setup left it as it is and changed nothing of the "
                f"account. Run the same command again (it makes a key of another name): "
                f"{setup_again(p, '--new-password')}", False)
    if not token or any(c.isspace() for c in token):
        return (f"Your Gitea account '{name}' was not given a new password: the forge did not give the key it needs "
                "for that, and nothing of the account was changed. Run the same command again: "
                f"{setup_again(p, '--new-password')}", False)
    word = secrets.token_urlsafe(24)
    held = p["password"] + ".new"
    write_private(held, word + "\n")
    code, _ = ask("PATCH", f"/admin/users/{name}", {"login_name": name, "source_id": 0, "password": word,
                                                 "must_change_password": False}, auth=f"token {token}")
    if code != 200:
        os.remove(held)
        unclaim(p, [os.path.abspath(held)])
        left = ask("GET", "/user", auth=f"token {token}")[0] == 200
        return (f"Your Gitea account '{name}' was not given a new password: the forge answered {code or 'nothing'}, "
                "and its password is as it was."
                + (f" A key named {tag} is still on that account, which setup could not take away without the "
                   "password: take it away in Gitea's settings of that account (Applications)." if left else "")
                + f" Run the same command again: {setup_again(p, '--new-password')}", False)
    os.replace(held, p["password"])
    claim(p["password"])                       # in the record under its own name (seen: setup after it stopped on it)
    unclaim(p, [os.path.abspath(held)])
    said = (f"Your Gitea account '{name}' has a new password, in {p['password']} (readable only by your account and this computer's administrators). A password "
            "you set for it yourself no longer works.")
    step = "take it away in Gitea's settings of that account (Applications), signing in with the new password."
    # Only the key this run made is taken away: read from the account's own list, by its name and the last eight
    # characters of the key this run was given, and taken away by its number, never by its name alone
    basic = "Basic " + base64.b64encode(f"{name}:{word}".encode()).decode()
    code, listed = ask("GET", f"/users/{name}/tokens", auth=basic)
    if code != 200 or not isinstance(listed, list):
        return (said + f" Whether the key named {tag} that setup made for the change still stands could not be read "
                f"(the forge {'answered ' + str(code) if code else 'did not answer'}), so nothing was taken away: "
                + step, False)
    mine = [t for t in listed if isinstance(t, dict) and t.get("name") == tag
            and t.get("token_last_eight") == token[-8:] and isinstance(t.get("id"), int)]
    if len(mine) != 1:
        return (said + f" The key named {tag} that setup made for the change was not found as this run's own on that "
                "account's list, so nothing was taken away: " + step, False)
    number = mine[0]["id"]
    gone = ask("DELETE", f"/users/{name}/tokens/{number}", auth=basic)[0] == 204   # G3.6: one of two deletes
    gone = gone and ask("GET", "/user", auth=f"token {token}")[0] == 401
    if not gone:
        return (said + f" A key named {tag} that setup made for the change is still on that account: " + step, False)
    return said, True


def password_token_tag():
    """M175: the name of the key setup --new-password makes for the change, new for every run: the second it was made
    (UTC) and 24 random bits."""
    return "windstorm-mirror-password-" + time.strftime("%Y%m%d%H%M%S", time.gmtime()) + "-" + os.urandom(3).hex()


def create_user(p, name, admin):
    """The password is made by Gitea and read from its answer: never on a command line, never printed."""
    args = ["admin", "user", "create", "--username", name, "--email", f"{name}@localhost.invalid",
            "--random-password", "--must-change-password=false"]
    if admin:
        args.append("--admin")
    out = gitea(p, *args)
    if out.returncode != 0:
        raise SystemExit(f"Gitea refused to create the account {name}: {last_line(out.stderr)}. Run setup again{setup_with()}; if "
                         "it stops here again, Gitea's words above are the reason.")
    m = re.search(r"generated random password is '([^']+)'", out.stdout + out.stderr)
    if not m:
        raise SystemExit(f"Gitea created {name} but did not give its password; nothing was printed. The account has "
                         "no password this skill knows: open an issue with this line.")
    return m.group(1)


def last_line(text):
    lines = shown_lines(text)
    return redact(lines[-1].rstrip()) if lines else ""


def redact(text):
    return re.sub(r"(?i)(token|password|key)([=: '\"]+)\S+", r"\1\2<hidden>", text)


# ---------------------------------------------------------------- G1.2 and G1.6 the service

def unit_text(p):
    return f"""[Unit]
Description=Windstorm Mirror for GitHub: the forge (stock Gitea {GITEA_VERSION}, this computer only)

[Service]
Type=simple
{env_line()}ExecStart={sd_line(forge_argv(p))}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
"""


# G1.24 (M148): every value in a service file is written as that manager's grammar takes one whole value, and what
# the manager parsed is read back word for word before anything is started (service_read_back).

def forge_argv(p):
    return [sys.executable, "-I", p["script"], "run-forge"]


def sync_argv(p):
    return [sys.executable, "-I", p["script"], "sync", "--from-timer"]


def service_env():
    """What the services carry in their environment: WSM_HOME, when setup ran with one."""
    h = os.environ.get("WSM_HOME")
    return [f"WSM_HOME={h}"] if h else []


# G1.24: what setup wrote into each service file, the read-back's "meant" side
SERVICE_MEANT = "service-meant.json"
# set by launchd itself in a loaded job's environment block, never by the person (seen 2026-11-25 on a Mac, macOS
# 27.2.1, a test account: `launchctl print` showed these two beside the job file's own variables)
LAUNCHD_OWN_ENV = ("OSLogRateLimit", "XPC_SERVICE_NAME")


def record_meant(p, which, argv):
    """Before setup writes a service file: what it writes there, kept in the skill's own folder, so the read-back
    compares with what setup wrote and never with what a later terminal's environment says (the family's rule 31
    (v.5) (3))."""
    path = os.path.join(p["data"], SERVICE_MEANT)
    held = load_json(path, {})
    held = held if isinstance(held, dict) else {}
    held[which] = {"argv": list(argv), "env": dict(e.split("=", 1) for e in service_env())}
    write_file(path, json.dumps(held, indent=1, ensure_ascii=False) + "\n", 0o600)


def read_meant(p, which):
    """(argv, {name: value}) setup wrote for the forge's ('forge') or the sync's ('sync') service, or None."""
    got = load_json(os.path.join(p["data"], SERVICE_MEANT), {})
    m = got.get(which) if isinstance(got, dict) else None
    try:
        argv, env = list(m["argv"]), dict(m["env"])
    except (TypeError, KeyError, ValueError):
        return None
    if not all(isinstance(w, str) for w in argv) or not all(isinstance(k, str) and isinstance(v, str)
                                                            for k, v in env.items()):
        return None
    return argv, env


# Seen 2026-11-25 on two stock Ubuntu 24.04 guests (systemd 255): an argument written as sd_word reached the started
# program whole for a space, two spaces, a leading space, %, %h, $, ${X}, ", \, a trailing \, ', ;, & < > and a
# non-ASCII letter, each alone and all at once, and the bus held each $ as $$ (expanded at start, not at parse). The
# program's own path takes no ", ' or \ (the unit is refused), and no one spelling carried every such path holding a $
# whole; SD_PATH_REFUSED is refused by setup before its first write, so the path's word needs only the percent sign
# doubled.
SD_PATH_REFUSED = "$\"'\\"
SD_PATH_NAMES = {"$": "a dollar sign", '"': "a double quote", "'": "an apostrophe", "\\": "a backslash"}


def sd_word(s):
    """One argument of a systemd start line: in double quotes, with the backslash, the double quote, the percent
    sign and the dollar sign each in systemd's own form for them."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def sd_line(argv):
    """The start line: the program's path (it holds none of SD_PATH_REFUSED), then each argument as sd_word."""
    return " ".join(['"' + argv[0].replace("%", "%%") + '"'] + [sd_word(w) for w in argv[1:]])


def sd_parsed_form(argv):
    """What systemd's bus holds for argv written by sd_line: the program, then argv, each argument's $ as $$."""
    return [argv[0], argv[0]] + [w.replace("$", "$$") for w in argv[1:]]


def env_line():
    """The service runs with the same home setup used. One Environment= word, quoted: systemd takes the backslash,
    the double quote and the percent sign there in its own forms, and no dollar sign."""
    return "".join('Environment="' + e.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"\n'
                   for e in service_env())


def xml_text(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def plist_strings(words):
    return "".join(f"<string>{xml_text(w)}</string>" for w in words)


def env_plist():
    env = service_env()
    if not env:
        return ""
    return ("  <key>EnvironmentVariables</key><dict>"
            + "".join(f"<key>{xml_text(k)}</key><string>{xml_text(v)}</string>" for k, v in (e.split("=", 1) for e in env))
            + "</dict>\n")


def plist_text(p):
    log = xml_text(os.path.join(p["forge"], "log", "launchd.log"))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LAUNCHD_LABEL}</string>
  <key>ProgramArguments</key>
  <array>{plist_strings(forge_argv(p))}</array>
{env_plist()}  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>StandardOutPath</key><string>{log}</string>
  <key>StandardErrorPath</key><string>{log}</string>
</dict>
</plist>
"""


SYNC_UNIT = "windstorm-mirror-sync"
SYNC_LABEL = "com.thewindstorm.mirror.sync"


def sync_unit_text(p):
    return f"""[Unit]
Description=Windstorm Mirror for GitHub: one sync of the copies

[Service]
Type=oneshot
{env_line()}ExecStart={sd_line(sync_argv(p))}
Nice=10
"""


def sync_timer_text(minutes):
    return f"""[Unit]
Description=Windstorm Mirror for GitHub: a sync every {minutes} minutes

[Timer]
OnStartupSec=2min
OnUnitActiveSec={minutes}min

[Install]
WantedBy=timers.target
"""


def sync_plist_text(p, minutes):
    log = xml_text(os.path.join(p["forge"], "log", "sync.log"))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{SYNC_LABEL}</string>
  <key>ProgramArguments</key>
  <array>{plist_strings(sync_argv(p))}</array>
{env_plist()}  <key>StartInterval</key><integer>{minutes * 60}</integer>
  <key>StandardOutPath</key><string>{log}</string>
  <key>StandardErrorPath</key><string>{log}</string>
</dict>
</plist>
"""


SD_DEST = "org.freedesktop.systemd1"
# seconds each read of a service manager is given; past it, it "could not be read" (the owner's ruling, 11-25)
BUS_WAIT = 10
# M331 (the owner's word, 2026-12-16): set when a bus read ran past BUS_WAIT, so a read-back that could not be read
# says its wait; the reader sets it back to False before its own reads, so an earlier late read is never its own
_bus_late = [False]


def bus_json(*args):
    """One answer of the user manager over its bus (busctl's JSON form), its data, or None when it could not be read
    (an error is never an absence), within BUS_WAIT."""
    try:
        out = run(["busctl", "--user", "--json=short", *args], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        _bus_late[0] = True
        return None
    if out.returncode != 0:
        return None
    try:
        return json.loads(out.stdout)["data"]
    except (ValueError, KeyError, TypeError):
        return None


def systemd_version():
    """systemd's own version number as `systemctl --version` prints it on its first line (no bus needed), or ''."""
    try:
        out = run(["systemctl", "--version"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return ""
    m = re.match(r"systemd (\d+)\b", (out.stdout or "").split("\n")[0]) if out.returncode == 0 else None
    return m.group(1) if m else ""


BUS_ROAD = "and setup reads back over that bus what systemd takes from each service file it writes"


# The oldest systemd the skill was seen to run on: a stock Ubuntu 24.04 guest's, 2026-11-25 (setup, its read-back over
# the bus, a restart). An older one may hold everything setup needs; it was not seen.
OLDEST_SEEN_SYSTEMD = 255
# busctl's own refusal of the JSON form setup reads with, RECORDED on stock systemd 237 (Ubuntu 18.04) and 239
# (AlmaLinux 8.10), in every shell, with a bus too (the family's record of five systems, 2026-11-25): "busctl:
# unrecognized option '--json=short'". 245 and 249 answered the read in that form, as 255 does.
NO_JSON_FORM = re.compile(r"unrecognized option\W+--json")


def bus_floor(p):
    """G1.24 (the owner's ruling, 11-25: the read-back's road is a floor, and a floor is checked before the first
    write): on Linux, one harmless read over the user bus in busctl's JSON form, the manager's own version. None when
    it answers in that form; otherwise the line that stops setup and its dry run, with what was found and the one
    next step. What the tool can read itself decides first: a shell with neither XDG_RUNTIME_DIR nor
    DBUS_SESSION_BUS_ADDRESS has no road to the user bus (busctl said so in its own words there, seen on Ubuntu
    24.04, systemd 255.4, 2026-11-25). Then busctl's own answers as recorded: no bus (NO_USER_BUS), and its refusal
    of the JSON form (NO_JSON_FORM, an older systemd's). Any answer no one recorded says what was read, busctl's
    exit code, on every version, and nothing about a form unless JSON came back that could not be parsed: no line
    names a cause the tool did not read (the owner's ruling, 11-25)."""
    if system()[0] == "darwin":
        return None
    if not os.environ.get("XDG_RUNTIME_DIR") and not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return ("Stopped: this shell cannot reach your account's own systemd: it has neither XDG_RUNTIME_DIR nor "
                f"DBUS_SESSION_BUS_ADDRESS, the two that lead to its bus, {BUS_ROAD}. Setup made nothing. The one "
                "next step: run setup from a login of your own to this computer, such as ssh or a terminal at the "
                f"screen, which sets them: {setup_again(p)}")
    try:
        out = run(["busctl", "--user", "--json=short", "get-property", SD_DEST, "/org/freedesktop/systemd1",
                   SD_DEST + ".Manager", "Version"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return (f"Stopped: your account's own systemd did not answer over its bus within {BUS_WAIT} s, {BUS_ROAD}. "
                f"Setup made nothing. The one next step: run setup again{setup_with()} in a minute.")
    if out.returncode == 0:
        try:
            if isinstance(json.loads(out.stdout)["data"], str):
                return None
        except (ValueError, KeyError, TypeError):
            pass
        ver = systemd_version()
        return (f"Stopped: {'systemd ' + ver if ver else 'this computer' + chr(39) + 's systemd'} answered over your "
                f"account's bus in a form setup does not read (busctl's JSON form), {BUS_ROAD}. Setup made nothing. "
                "The one next step: open an issue with this line.")
    if NO_USER_BUS.search(out.stderr or "") or NO_USER_BUS.search(out.stdout or ""):
        return ("Stopped: this shell cannot reach your account's own systemd: busctl found no bus where XDG_RUNTIME_DIR "
                f"or DBUS_SESSION_BUS_ADDRESS leads, {BUS_ROAD}. Setup made nothing. The one next step: run setup "
                f"from a login of your own to this computer, such as ssh or a terminal at the screen: "
                f"{setup_again(p)}")
    if out.returncode == 127:
        return (f"Stopped: this computer has no busctl, systemd's own tool for its bus, {BUS_ROAD}. Setup made "
                "nothing. The one next step: open an issue with this line.")
    if NO_JSON_FORM.search(out.stderr or ""):
        ver = systemd_version()
        return (f"Stopped: {'this computer' + chr(39) + 's systemd is ' + ver if ver else 'this computer has a systemd'}"
                f" whose busctl does not know the JSON form setup reads with (busctl answered that the option is not "
                f"one it knows); the skill was seen to run on systemd {OLDEST_SEEN_SYSTEMD}, {BUS_ROAD}. Setup made "
                f"nothing. The one next step: set the skill up on a computer whose busctl answers in that form, such "
                f"as one with systemd {OLDEST_SEEN_SYSTEMD}, as the README says.")
    return (f"Stopped: busctl answered exit {out.returncode} when setup read your account's own systemd over its bus, "
            f"{BUS_ROAD}. Setup made nothing. The one next step: run setup from a login of your own to this computer, "
            "such as ssh or a terminal at the screen, and if this line comes back there, open an issue with this "
            f"line: {setup_again(p)}")


def dropin_count(which):
    """How many drop-in files stand on the job's unit, as the user manager lists them over its bus (DropInPaths):
    a number, or None when that could not be read. Only the count is kept: the files are the person's."""
    unit = (SERVICE if which == "forge" else SYNC_UNIT) + ".service"
    obj = bus_json("call", SD_DEST, "/org/freedesktop/systemd1", SD_DEST + ".Manager", "LoadUnit", "s", unit)
    if not (isinstance(obj, list) and len(obj) == 1 and isinstance(obj[0], str)):
        return None
    got = bus_json("get-property", SD_DEST, obj[0], SD_DEST + ".Unit", "DropInPaths")
    return len(got) if isinstance(got, list) else None


def unit_type(which):
    """The job's unit type as the user manager holds it (a drop-in may set it too): "oneshot", "simple", ..., or None
    when that could not be read."""
    unit = (SERVICE if which == "forge" else SYNC_UNIT) + ".service"
    obj = bus_json("call", SD_DEST, "/org/freedesktop/systemd1", SD_DEST + ".Manager", "LoadUnit", "s", unit)
    if not (isinstance(obj, list) and len(obj) == 1 and isinstance(obj[0], str)):
        return None
    got = bus_json("get-property", SD_DEST, obj[0], SD_DEST + ".Service", "Type")
    return got if isinstance(got, str) else None


def systemd_parsed(unit):
    """G1.24: ([each start line's words], [each Environment entry]) as the user manager holds them for unit, read
    over its bus one word at a time, never from the line `systemctl show` prints (it joins the words with spaces, so
    one word and two read the same); None when that could not be read."""
    obj = bus_json("call", SD_DEST, "/org/freedesktop/systemd1", SD_DEST + ".Manager", "LoadUnit", "s", unit)
    if not (isinstance(obj, list) and len(obj) == 1 and isinstance(obj[0], str)):
        return None
    ex = bus_json("get-property", SD_DEST, obj[0], SD_DEST + ".Service", "ExecStart")
    env = bus_json("get-property", SD_DEST, obj[0], SD_DEST + ".Service", "Environment")
    try:
        starts = [[e[0]] + list(e[1]) for e in ex]          # the program, then its argument list
        if not all(isinstance(w, str) for s in starts for w in s) or not all(isinstance(e, str) for e in env):
            return None
    except (TypeError, IndexError):
        return None
    return starts, list(env)


# The macOS versions launchctl print's form for a job was seen on (row M148): 27.2.1 on a Mac, a test account, and
# 15.7.9, 15.8.2, 26.6.1 and 26.7.2 on GitHub's standard runners with a made-up job, 2026-11-25 (tests/launchd-print).
MACOS_PRINT_SEEN = "15.7.9, 15.8.2, 26.6.1, 26.7.2 and 27.2.1"


def launchd_parsed(label):
    """G1.24: (the loaded job's arguments, one by one, {each environment name: its value}) as launchd holds them, read from
    `launchctl print` (seen 2026-11-25 on macOS MACOS_PRINT_SEEN, the same form: one argument to a line after two tabs inside
    "arguments = {", as written, spaces, &, <, a quote and a backslash alike; each variable as "NAME => value" inside
    "environment = {", beside the "inherited environment" and "default environment" blocks, which are not the
    job's); None when that could not be read, and "absent" when launchd has no such job. A print with no arguments
    block of that form (another macOS's) is None too: could not be read, never "differs" (the owner's ruling, 11-25).
    The environment is None when no block of that form stands (seen only for a job that sets variables: whether
    launchd prints one for a job that sets none is not seen), and service_read decides."""
    try:
        out = run(["launchctl", "print", f"gui/{os.getuid()}/{label}"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return None
    if out.returncode == 113:                      # the family's rule 24: no such job
        return "absent"
    if out.returncode != 0:
        return None
    lines, args, env, block = out.stdout.split("\n"), None, None, None
    for line in lines:
        if line in ("\targuments = {", "\tenvironment = {"):
            block = line[1:].split(" ")[0]
            if block == "arguments":
                args = []
            elif env is None:
                env = {}
            continue
        if block and line == "\t}":
            block = None
            continue
        if block == "arguments" and line.startswith("\t\t"):
            args.append(line[2:])
        elif block == "environment" and line.startswith("\t\t") and " => " in line:
            k, v = line[2:].split(" => ", 1)
            env[k] = v
    if args is None:
        return None
    return args, env


def service_read(p, which):
    """G1.24: (answer, the names of the person's own environment entries, the parts that differ by name: "its start
    line" or "its arguments", "its WSM_HOME entry") for the forge's ('forge') or the sync's
    ('sync') job. answer: 'equal' when what the service manager parsed is, word for word, what setup wrote (its
    record, never this terminal's environment): the start line, and for each variable setup set exactly one entry
    with its value; 'differs'; 'unread' when what the manager holds could not be read; 'unrecorded' when setup's own
    record of what it wrote is not there or not readable (the owner's ruling, 11-25: not a bus that did not answer);
    'absent' (a Mac) when launchd holds no such job. An entry for a variable setup did not set is the person's own
    (a drop-in of theirs):
    never a fault of ours, and only its name is kept (rule 31 (v.5) (3): it may hold a password). So is a start line
    of theirs on a one-shot unit beside ours, where ours is held once, as written, and first (the same rule, 4:22 PM
    ET 11-25): the list holds them in order, ours first, and that the manager runs them in that order is recorded
    on five systems, the user manager (4:52 PM ET); a line still says only what the tool read. It is kept by its
    count alone, a number at the end of the names (a start line can hold a secret as a value can). For 'unread' on
    Linux, the third part holds the read's wait when a bus read ran past its limit (M331), else nothing."""
    meant = read_meant(p, which)
    if system()[0] == "darwin":
        got = launchd_parsed(LAUNCHD_LABEL if which == "forge" else SYNC_LABEL)
        if got in (None, "absent"):
            return ("unread" if got is None else "absent"), [], []
        if meant is None:
            return "unrecorded", [], []
        args, env = got
        if env is None:                 # no environment block of the seen form: another form where setup set some
            if meant[1]:
                return "unread", [], []
            env = {}
        theirs = sorted(k for k in env if k not in meant[1] and k not in LAUNCHD_OWN_ENV)
        parts = (["its arguments"] if args != meant[0] else []) + [
            f"its {k} entry" for k, v in meant[1].items() if env.get(k) != v]
        return ("differs" if parts else "equal"), theirs, parts
    if meant is None:
        return "unrecorded", [], []
    _bus_late[0] = False
    got = systemd_parsed((SERVICE if which == "forge" else SYNC_UNIT) + ".service")
    if got is None:
        return "unread", [], bus_late_why()
    starts, entries = got
    pairs = [e.split("=", 1) if "=" in e else [e, None] for e in entries]
    theirs, parts, ours = sorted({k for k, _ in pairs if k not in meant[1]}), [], sd_parsed_form(meant[0])
    if starts != [ours]:
        # Ours not held, held changed, held more than once or not first is a stop; a start line of theirs on a unit of
        # another type is seen by no one, so it is a stop too (rule 31 (v.5) (3), its LIMIT): the forge's is written
        # simple, and only the sync's, written one-shot and held so by the manager, may carry theirs.
        typ = unit_type(which) if which == "sync" and starts[:1] == [ours] and starts.count(ours) == 1 else ""
        if typ is None:                             # the type could not be read: a read that failed, never a fault
            return "unread", [], bus_late_why()
        if typ == "oneshot":
            theirs.append(len(starts) - 1)
        else:
            parts.append("its start line")
    for name, want in meant[1].items():
        held = [v for k, v in pairs if k == name]
        # the count where setup wrote one entry, and no more (never which one wins). More than one was produced by
        # none of the five systemd versions the family tried (rule 31 (v.5) (3), 4:03 PM ET 11-25): a stop kept for
        # a form not seen, said by its count; no promise leans on it.
        if held != [want]:
            parts.append(f"its {name} entry" if len(held) == 1 else f"its {name} entry ({len(held)} found where "
                         "setup wrote one)")
    return ("differs" if parts else "equal"), theirs, parts


def bus_late_why():
    """M331: service_read's third part for an 'unread' answer: the read's wait when a bus read in it ran past its
    limit, else nothing (another cause keeps its own words)."""
    return [f"busctl did not answer in {BUS_WAIT} s"] if _bus_late[0] else []


def service_read_back(p, which):
    """G1.24: service_read's answer alone."""
    return service_read(p, which)[0]


def theirs_line(p, reads=None):
    """The family's rule 31 (v.5) (3): environment entries the person set in the skill's services themselves, named
    (never their values) as theirs, a warning: '' when there are none or nothing could be read. reads: service_read's
    answers already read, by job, so nothing is read twice (the owner's ruling, 11-25)."""
    names, starts = [], {}
    for which in ("forge", "sync"):
        for n in (reads[which] if reads else service_read(p, which))[1]:
            if isinstance(n, int):
                starts[which] = n
            elif n not in names:
                names.append(n)
    if not names and not starts:
        return ""
    said = []
    if names:
        said.append(f"Your own setting is in the skill's service too, set by you, not by this tool: "
                    f"{shown_names(names)}. It is left as it is; this tool reads only the values it set itself.")
    for which, n in starts.items():               # rule 31 (v.5) (3): by its count, never its words; the listing
        unit = (SERVICE if which == "forge" else SYNC_UNIT) + ".service"
        it, is_ = ("them", "they are") if n != 1 else ("it", "it is")
        said.append(f"{n} start line{'s' if n != 1 else ''} of your own {'are' if n != 1 else 'is'} in the {which}'s "
                    f"service, set by you, not by this tool; {'they stand' if n != 1 else 'it stands'} after the "
                    f"skill's own in systemd's list, and {is_} left as {is_}. To read {it}: systemctl --user cat {unit}")
    return " ".join(said)          # a command, where one is given, stands last (rule 31 (v.5) (3))


# (seen 2026-11-26 on a stock Ubuntu 24.04 guest: uninstall took the skill's own files and left a service file
# changed by hand, named; "which takes its files away" was not true there)
COMES_BACK = ("if this line comes back after that, run uninstall, which takes away the skill's own files and names "
              "any it leaves, and open an issue with this line")


def read_back_step(which, answer, where="setup"):
    """G1.24 (the owner's ruling, 11-25: nobody is sent to uninstall over their own setting, or over the moment's):
    the one next step after read_back_words. First what may be the person's own or the moment's; uninstall and an
    issue only if the line comes back after that."""
    if answer == "unrecorded":
        return f"Run setup again{setup_with()}, which writes that record again and reads the service back; " + COMES_BACK
    if answer == "unread":
        if system()[0] == "darwin":
            # Seen on the macOS versions in MACOS_PRINT_SEEN only (the owner's rulings, 11-25: the README names
            # them): another macOS may print the job in a form not read here, so this answer may come back; never a
            # road to uninstall.
            first = ("Run status from a terminal window of your own" if where == "status" else
                     f"Run setup again{setup_with()} in a minute")
            return (f"{first}; if this line comes back, launchd's answer on this Mac may be in a form this tool does "
                    f"not read yet (it was seen on macOS {MACOS_PRINT_SEEN}): open an issue with this line and this "
                    "Mac's version, "
                    "which this prints: sw_vers -productVersion")
        if where == "status":
            return ("Run status from a terminal window of your own; if this line comes back there, open an issue "
                    "with this line")
        return (f"Run setup again{setup_with()} (setup twice is one setup: what was done is read back, never done twice); "
                + COMES_BACK)
    if system()[0] == "darwin":
        return f"Run setup again{setup_with()}, which writes it again and reads it back; " + COMES_BACK
    unit = (SERVICE if which == "forge" else SYNC_UNIT) + ".service"
    n = dropin_count(which)
    if n:
        # The family's rule 31 (v.5) (3), 4:03 PM ET 11-25: a drop-in that sets a variable the tool set, or a start
        # line, is the person's own; what it holds is never said. Setup again would write the same file under the
        # same drop-in, so the step is the manager's own listing, never uninstall or setup again.
        return (f"{n} drop-in file{'s' if n != 1 else ''} stand{'s' if n == 1 else ''} on it beside the skill's own "
                "file: a setting there is not this tool's, so it is left as it is. The one next step: read the "
                "manager's own listing of it and its drop-ins, and take off by your own hand the setting that changes "
                f"it: systemctl --user cat {unit}")
    return (f"A setting of your own that changes it comes off first, then run setup again{setup_with()}; " + COMES_BACK
            + f". Every file systemd read for it, yours too: systemctl --user cat {unit}")


def not_set_up(answer):
    """What status and the restart line say was done about a read-back that is not equal: a parse that could not be
    read is never called not set up (the owner's ruling, 11-25), only not said to be."""
    return "it is not said to be set up" if answer == "unread" else "it is not set up"


def read_back_words(which, answer, then, step=None, parts=()):
    """What setup and status say when the read-back is not 'equal' (the family's rule 31 (v.5): THAT a value is not
    read as setup wrote it, never what it is read as instead, and no value the tool did not write: the parts are
    named, never their values). then: what was done about it ("it was not started"); step: the one next step, for
    where it is said (read_back_step's for setup when not given)."""
    step = step if step is not None else read_back_step(which, answer)
    job = "the forge's service" if which == "forge" else "the sync's service"
    mgr = "launchd" if system()[0] == "darwin" else "systemd"
    if answer == "differs":
        named = " and ".join(parts) if parts else "a value in it"
        verb = "are" if len(parts) > 1 or list(parts) == ["its arguments"] else "is"
        return (f"{mgr} does not hold {job} as setup wrote it: {named} {verb} not read as setup wrote it, so "
                f"{then}. {step}")
    if answer == "unrecorded":
        return f"what setup wrote for {job} could not be read from setup's own record, so {then}. {step}"
    why = f": {parts[0]}" if answer == "unread" and parts else ""         # M331: a read past its limit says its wait
    return f"whether {mgr} holds {job} as setup wrote it could not be read{why}, so {then}. {step}"


def launchd_checked(p, which, label, out):
    """G1.24 on a Mac: a job launchd loaded is read back; one that is not what setup wrote is taken off again at
    once. (True, '') or (False, the words)."""
    back, _, parts = service_read(p, which)
    if back == "equal":
        return True, ""
    back = back if back in ("differs", "unrecorded") else "unread"
    answer, waited, code = launchd_off(p, label)        # G1.17: off by the one function, and read gone
    if answer == "gone":
        return False, read_back_words(which, back, "it was taken off again, and launchd reads it gone", parts=parts)
    seen = (f"launchd still had it {waited:.0f} s later" if answer == "there" else
            f"whether launchd let go of it could not be read (launchctl print answered code {code})")
    again = f"Run setup again{setup_with()} in a minute, which takes it off first and reads it gone; " + COMES_BACK
    return False, read_back_words(which, back, f"it was told to come off again, and {seen}", again, parts)


def install_timer(p, minutes):
    if system()[0] == "darwin":
        path = os.path.join(os.path.dirname(p["plist"]), SYNC_LABEL + ".plist")
        record_meant(p, "sync", sync_argv(p))
        write_file(path, sync_plist_text(p, minutes))
        out, words = launchd_load(p, SYNC_LABEL, path)
        if out is None:
            return False, words
        if out.returncode != 0:
            return False, (f"this Mac did not load the sync's launch agent (code {out.returncode}); run setup again{setup_with()}, "
                           "and if it stops here again, run status")
        return launchd_checked(p, "sync", SYNC_LABEL, out)
    base = os.path.dirname(p["unit"])
    record_meant(p, "sync", sync_argv(p))
    write_file(os.path.join(base, SYNC_UNIT + ".service"), sync_unit_text(p))
    write_file(os.path.join(base, SYNC_UNIT + ".timer"), sync_timer_text(minutes))
    run(["systemctl", "--user", "daemon-reload"])
    back, _, parts = service_read(p, "sync")           # G1.24: read back before anything is switched on
    if back != "equal":
        return False, read_back_words("sync", back, "its timer was not switched on", parts=parts)
    if run(["systemctl", "--user", "enable", "--now", SYNC_UNIT + ".timer"]).returncode == 0:
        return True, ""
    return False, f"systemd did not switch the sync's timer on; run setup again{setup_with()}, and if it stops here again, run status"


def next_sync():
    """(when, problem): the timer's next run as the system reads it. M12: 'on' with no next run is a problem."""
    if system()[0] == "darwin":
        call = ["launchctl", "print", f"gui/{os.getuid()}/{SYNC_LABEL}"]
        try:
            out = run(call, timeout=LAUNCHCTL_WAIT)
        except subprocess.TimeoutExpired:       # G5.4 (M244): the third answer, never "not loaded"
            return "", f"the sync timer could not be read: {' '.join(call)} did not answer in {LAUNCHCTL_WAIT} s"
        if out.returncode != 0:
            return "", "the sync timer is not loaded"
        m = re.search(r"run interval = (\d+) seconds", out.stdout)
        return (f"every {int(m.group(1)) // 60} min (launchd keeps no next-run time)" if m else "loaded"), ""
    try:                                        # M331 (G1.24): the skill's own limit, past it "could not be read"
        out = run(["systemctl", "--user", "show", SYNC_UNIT + ".timer", "-p", "ActiveState", "-p",
                   "NextElapseUSecRealtime", "-p", "NextElapseUSecMonotonic"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return "", (f"the sync timer could not be read: systemctl --user show did not answer in {BUS_WAIT} s. "
                    + read_back_step("sync", "unread", "status"))
    vals = dict(line.split("=", 1) for line in lines_of(out.stdout) if "=" in line)
    if out.returncode != 0 or "ActiveState" not in vals:     # M94 (G6.41): no answer is not "not running"
        said = last_line(out.stderr)
        return "", (f"the sync timer could not be read: systemctl --user show answered code {out.returncode}"
                    + (f" ({said})" if said else "") + ". " + read_back_step("sync", "unread", "status"))
    if vals.get("ActiveState") != "active":
        return "", "the sync timer is not running"
    nxt = vals.get("NextElapseUSecRealtime", "").strip()
    if nxt and nxt not in ("n/a", "0"):
        return nxt, ""
    # Seen on a stock Ubuntu 24.04: a next run kept on the boot clock has an empty wall-clock field.
    boot = vals.get("NextElapseUSecMonotonic", "").strip()
    mono = span_seconds(boot)
    if mono is not None:
        return time.strftime("%a %Y-%m-%d %H:%M:%S %Z", time.localtime(time.time() + mono - time.monotonic())), ""
    if boot and boot not in SPAN_NONE:                  # M390: a next run in words this release does not know is one
        return f"{shown_as_is(boot)} after this computer's start (as systemd gives it)", ""
    return "", "the sync timer is on but has no next run (after a restart, check it with: systemctl --user list-timers)"


# M390 (G6.78): systemd counts a month as 30.4375 days and a year as 365.25 (systemd's own time-util.h); a computer that
# has been up for longer than a month gives its next run as "1month 10h 44min 35.32s"
SPAN_UNITS = {"us": 1e-6, "ms": 1e-3, "s": 1, "min": 60, "h": 3600, "d": 86400, "w": 604800, "month": 2629800, "y": 31557600}
SPAN_NONE = ("infinity", "0", "n/a")


def span_seconds(text):
    """systemd's time span ('7min 35.596695s', '2h', '0') in seconds; None for empty, 'infinity' or unreadable."""
    text = (text or "").strip()
    if not text or text in SPAN_NONE:
        return None
    parts = re.findall(r"([0-9.]+)\s*(us|ms|month|min|s|h|d|w|y)\b", text)
    if not parts or "".join(a + b for a, b in parts) != text.replace(" ", ""):
        return None
    return sum(float(a) * SPAN_UNITS[b] for a, b in parts)


def linger_state():
    """'yes', 'no' or 'unknown' for this account's systemd lingering."""
    return linger_read()[0]


def linger_read():
    """This account's systemd lingering, three answers: ('yes', ''), ('no', ''), or ('unknown', what loginctl
    answered)."""
    try:                                        # M331 (G1.24): the skill's own limit
        out = run(["loginctl", "show-user", getpass.getuser(), "-p", "Linger"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return "unknown", f"loginctl did not answer in {BUS_WAIT} s"
    if out.returncode != 0:
        said = [x.strip() for x in shown_lines(out.stderr or "")]
        return "unknown", f"code {out.returncode}" + (f": {said[0]}" if said else "")
    return ("yes" if out.stdout.strip().endswith("=yes") else "no"), ""


def uninstall_linger(st, record, left_running):
    """A guest's finding (the maintainer's ruling, 11-26; seen on a stock Ubuntu 24.04 guest: setup said
    "Lingering is now on ... uninstall switches it off again", and an uninstall with the state file at mode 000 ended
    0 with no line on lingering): the one sentence every Linux uninstall road says of lingering. Uninstall switches
    it off only where its record says setup switched it on and nothing is left running (as before); whenever
    lingering is on, or could not be read, and uninstall did not switch it off, it says so: the state as read, why
    it was left, and the person's own command for later. Lingering read off, and not switched off here, is not
    said."""
    user = getpass.getuser()
    later = f"To switch it off yourself, if you want: loginctl disable-linger {user}"
    by_setup = st.get("linger_by_setup") if record == "read" else None
    if by_setup and not left_running:
        if run(["loginctl", "disable-linger", user]).returncode == 0:
            return "Lingering was switched on by setup, and is switched off again."
        return f"Lingering was switched on by setup, and could not be switched off: run loginctl disable-linger {user}"
    state, said = linger_read()
    if state == "no":
        return ""
    if by_setup:            # M163: what is left running as another copy's keeps running past a logout
        why = ("setup switched it on, and " + " and ".join(left_running) + " "
               + ("is" if len(left_running) == 1 else "are") + " left running, and would stop at your logout without "
               "it")
        if state == "yes":
            return ("Lingering was switched on by setup, and is left on, because " + why[len("setup switched it on, "
                    "and "):] + f". To switch it off yourself later: loginctl disable-linger {user}")
    elif by_setup is False:
        why = "it was already on before setup"
        if state == "yes":
            return f"Lingering was already on before setup, so it is left on. {later}"
    elif record == "unreadable":
        why = ("the record of what setup did here could not be read, so uninstall cannot tell whether setup "
               "switched it on")
    elif record == "read":
        why = "the record of what setup did here does not say that setup switched it on"
    else:
        why = ("no record of what setup did here is on this computer, so uninstall cannot tell whether setup "
               "switched it on")
    if state == "yes":
        return f"Lingering is on for your account, and is left on: {why}. {later}"
    return (f"Whether lingering is on for your account could not be read (loginctl answered {said}), and uninstall did "
            f"not switch it off: {why}. {later}")


def comes_back_by_itself(dry=False):
    """G1.6: (True, '') when the forge starts after a restart with no one logged in, else (False, what to say)."""
    if system()[0] == "darwin":
        # Seen on a Mac (contract C9): when the system logs this account in by itself after a restart, the
        # launch agents come back with no one at the keyboard. FileVault on turns that automatic login off.
        # Two facts only are kept from the automatic-login setting: is it set, and is it this person's own
        # account. It may name another person's account on a shared Mac; that name is never printed or kept.
        auto = run(["defaults", "read", "/Library/Preferences/com.apple.loginwindow", "autoLoginUser"])
        auto_set = auto.returncode == 0 and bool(auto.stdout.strip())
        auto_mine = auto_set and auto.stdout.strip() == getpass.getuser()
        del auto
        vault = run(["fdesetup", "status"])
        if auto_mine and "FileVault is Off" in vault.stdout:
            return True, ""
        why = ("automatic login is set for another account, not yours" if auto_set and not auto_mine
               else "this Mac does not log you in by itself after a restart")
        return False, (f"On a Mac, {NO_LOGIN_NOTE}: a launch agent runs only in a login session, and {why}"
                       + (" (FileVault is on)" if "FileVault is On" in vault.stdout else "") + ".")
    return linger_step(None, dry=dry)


LINGER_MEANS = ("the mirror keeps running when you are logged out and after a restart, because your account's "
                "background services are allowed to start without you")
LINGER_COMMAND = "sudo loginctl enable-linger {user}"


def own_process_for_polkit():
    """pid,pid-start-time,uid: the form pkcheck's manual asks for (the bare pid, and pid,start-time, are racy)."""
    with open(f"/proc/{os.getpid()}/stat", encoding="ascii") as f:
        start = f.read().rsplit(")", 1)[1].split()[19]          # field 22, starttime, counted after the name
    return f"{os.getpid()},{start},{os.getuid()}"


def may_self_linger():
    """'yes', 'no' or 'unknown': asked of this computer, never guessed from its name, may this person switch on
    their own lingering? Seen on a stock Ubuntu 24.04: polkit allows it to any user. pkcheck is read-only, is
    never given --allow-user-interaction (so no password prompt can appear), and has 10 s to answer. Its manual:
    0 allowed; 1 not allowed; 2 only with an authentication, which is never asked for, so not allowed here;
    anything else, a missing pkcheck, or no answer in time: not known."""
    try:
        code = run(["pkcheck", "--action-id", "org.freedesktop.login1.set-self-linger",
                    "--process", own_process_for_polkit()], timeout=10).returncode
    except (subprocess.TimeoutExpired, OSError, IndexError, ValueError):
        return "unknown"
    return {0: "yes", 1: "no", 2: "no"}.get(code, "unknown")


def linger_step(st, dry=False, allow=True):
    """G1.6 on Linux: (True, what to say) when the forge will start after a restart with no one logged in, else
    (False, what to say). Lingering changes how the person's computer behaves after they log out, so it is said
    before setup, switched on only by setup's own run and only if the person did not say no, and recorded in
    the state (st["linger_by_setup"]) so that uninstall switches off only what setup switched on."""
    user = getpass.getuser()
    admin = (f"On this computer {NO_LOGIN_NOTE}. To have it start at boot, the computer's administrator runs one "
             f"command: {LINGER_COMMAND.format(user=shlex.quote(user))} ({LINGER_MEANS}).")
    state = linger_state()
    if state == "yes":
        if st is not None and "linger_by_setup" not in st:
            st["linger_by_setup"] = False
        return True, f"Lingering is already on for your account: {LINGER_MEANS}."
    if not allow:
        return False, (f"Lingering stays off, as you chose: the mirror syncs only while you are logged in, and "
                       f"after a restart it waits until you log in. To change that later, run setup --linger.")
    say_no = ("It is your choice: setup --linger is yes; setup --no-linger is no, and then the mirror syncs only "
              "while you are logged in.")
    if dry:
        may = may_self_linger()
        if may == "yes":
            return False, (f"Lingering means {LINGER_MEANS}. This computer lets you do that yourself, so setup "
                           f"can switch it on without asking for a password. {say_no}")
        if may == "unknown":
            return False, (f"Lingering means {LINGER_MEANS}. This computer did not say whether you may switch it on "
                           f"yourself, so setup --linger tries without asking for a password; if the computer "
                           f"refuses, its administrator runs one command: {LINGER_COMMAND.format(user=shlex.quote(user))}. "
                           f"{say_no}")
        return False, f"{admin} {say_no}"
    # Never a password prompt the person did not expect: refused means the administrator's one command.
    if run(["loginctl", "--no-ask-password", "enable-linger", user]).returncode == 0 and linger_state() == "yes":
        if st is not None:
            st["linger_by_setup"] = True
        return True, f"Lingering is now on for your account: {LINGER_MEANS}. uninstall switches it off again."
    return False, admin


LINGER_CHOICE = ("Needs you: lingering is the person's choice. Ask them, then run setup again with --linger (yes) or "
                 "--no-linger (no). Nothing was changed.")


_SETUP_HELD = []      # M246: this run of setup's own arguments, as given, held from its start (main clears it)


def setup_held_from(args):
    """M246 (G1.32): the arguments a person gave to this run of setup, in one order, each as setup reads it: --from
    with the backup's path, --use-this-folder, their linger answer, --new-password, --download-minutes N."""
    held = []
    if getattr(args, "from_file", None):
        held += ["--from", os.path.abspath(os.path.expanduser(args.from_file))]
    if getattr(args, "use_this_folder", False):
        held.append("--use-this-folder")
    held += linger_given(args)
    if getattr(args, "new_password", False):
        held.append("--new-password")
    if getattr(args, "download_minutes", None):
        held += ["--download-minutes", str(args.download_minutes)]
    return held


def setup_again(p, *extra, drop=()):
    """M246 (G1.32): setup again, as a step to run: this run's own arguments kept (none outside a run of setup), the
    options in `drop` left off, and `extra` added: a linger answer in it replaces the one held, --download-minutes in
    it replaces the held one, an option already held is not named twice. A held argument that cannot be shown as it
    is (a backup's path) is never printed: the words then name what `extra` adds, say the others are the ones given,
    and give no command."""
    held, i = [], 0
    while i < len(_SETUP_HELD):
        x = _SETUP_HELD[i]
        n = 2 if x in ("--from", "--download-minutes") else 1
        part = _SETUP_HELD[i:i + n]
        i += n
        if x in drop or (x in ("--linger", "--no-linger") and {"--linger", "--no-linger"} & set(extra)) or (
                x == "--download-minutes" and "--download-minutes" in extra) or x in extra:
            continue
        held += part
    args = held + list(extra)
    if not all(shows_as_is(a) for a in args):
        own = f"{' '.join(extra)} and the other options" if extra else "the options"     # what this stop adds itself is said
        return f"setup, with {own} you gave it ({SHOWN_CHANGED} in them, so no line is given)"
    return own_command(p, "setup", *[shlex.quote(a) for a in args])


def setup_with(drop=(), lead=" with"):
    """M246 (G1.32): for a step in words ("run setup again"), this run's own arguments as given, after `lead`
    (" with --no-linger --download-minutes 60"); nothing outside a run of setup, or when none were given."""
    held, i = [], 0
    while i < len(_SETUP_HELD):
        n = 2 if _SETUP_HELD[i] in ("--from", "--download-minutes") else 1
        if _SETUP_HELD[i] not in drop:
            held += _SETUP_HELD[i:i + n]
        i += n
    if not held:
        return ""
    if not all(shows_as_is(a) for a in held):
        return f"{lead} the options you gave it ({SHOWN_CHANGED} in them)"
    return f"{lead} " + " ".join(shlex.quote(a) for a in held)


def linger_choice(p):
    """M246: lingering not yet chosen: the question, then setup again with each answer, this run's own arguments
    kept, so a person who takes either line word for word goes on."""
    return LINGER_CHOICE.replace("run setup again with --linger (yes) or --no-linger (no).",
                                 f"run setup again, for yes: {setup_again(p, '--linger')}; for no: "
                                 f"{setup_again(p, '--no-linger')}.")


def linger_given(args):
    """M242: the person's own linger answer as they gave it to this run (--linger, --no-linger, or none), for a step
    that runs setup again."""
    return (["--linger"] if getattr(args, "linger", False) else
            ["--no-linger"] if getattr(args, "no_linger", False) else [])


def linger_unchosen(args, st):
    """G1.9: on Linux, with lingering off, setup changes nothing until the person has said yes or no to it."""
    if system()[0] == "darwin" or getattr(args, "linger", False) or getattr(args, "no_linger", False):
        return False
    return st.get("linger_said") != "no" and linger_state() != "yes"


SERVICE_PATHS = {"linux": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                 "darwin": "/usr/bin:/bin:/usr/sbin:/sbin"}


# M533 (G3.36): where git lfs's own installer and Homebrew put it on a Mac; launchd's folders hold neither
MAC_LAST_FOLDERS = ("/usr/local/bin", "/opt/homebrew/bin")


def look_in_the_macs_folders_too():
    """M533 (G3.36): a job launchd starts, as the timer's sync is, looks in launchd's four folders only, so it copied projects
    without their large files on a Mac that has git lfs. On a Mac the two others come after all the folders already there, for
    this process and what it starts: git stays the one it was."""
    if system()[0] != "darwin":
        return
    here = (os.environ.get("PATH") or os.defpath).split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(here + [d for d in MAC_LAST_FOLDERS if d not in here])


def service_path():
    """G1.8: the PATH the forge's service and the sync timer run with: on Linux the person's own service
    manager's (read-only), on a Mac launchd's own for a launch agent."""
    kind = system()[0]
    if kind == "linux":
        try:
            out = run(["systemctl", "--user", "show-environment"], timeout=10)
            for line in lines_of(out.stdout) if out.returncode == 0 else []:
                if line.startswith("PATH="):
                    return line[5:]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return SERVICE_PATHS.get(kind, SERVICE_PATHS["linux"])



# G1.8 and G1.14 (M51, the family's rule 7): every install line here was run exactly as printed, in a terminal,
# its prompts answered by hand, on a fresh image of that system; the plan's "Install lines, as seen" table says
# where and when, and a test holds that no line is named that is not in it. Only this computer's own way is said:
# a person on Fedora has no use for the apt line. An apt line alone fails on a fresh Ubuntu or Debian image (stale
# or no package lists), so it starts with apt update. A system not named here (a kin of these too: its line was
# never run there) gets the program's own page, not a guess.
OS_RELEASE = "/etc/os-release"
INSTALL_SEEN = {
    ("ubuntu", "git"): "sudo apt update && sudo apt install git",
    ("debian", "git"): "sudo apt update && sudo apt install git",
    ("fedora", "git"): "sudo dnf install git",
    ("ubuntu", "git-lfs"): "sudo apt update && sudo apt install git-lfs",
    ("debian", "git-lfs"): "sudo apt update && sudo apt install git-lfs",
    ("fedora", "git-lfs"): "sudo dnf install git-lfs",
}
OWN_PAGE = {"git": "https://git-scm.com/downloads", "git-lfs": "https://git-lfs.com"}


def os_id():
    """'mac', or the ID line of /etc/os-release ('ubuntu', 'debian', 'fedora', ...), or '' when it cannot be read."""
    if system()[0] == "darwin":
        return "mac"
    try:
        with open(OS_RELEASE, encoding="utf-8") as f:
            m = re.search(r'^ID="?([A-Za-z0-9._-]+)"?\s*$', f.read(), re.M)
    except OSError:
        return ""
    return m.group(1).lower() if m else ""


def install_words(tool):
    """How to install git or git-lfs on this computer, said only as far as it was seen (G1.14)."""
    here = os_id()
    if here == "mac" and tool == "git":
        # G1.13: a Mac is written as what was seen; what this shows on a Mac without the tools, nobody has.
        return "git comes with Apple's developer tools, and xcode-select --install is Apple's command for them"
    line = INSTALL_SEEN.get((here, tool))
    name = "git lfs" if tool == "git-lfs" else "git"
    return f"on this computer: {line}" if line else f"{name}'s own page is {OWN_PAGE[tool]}"

def git_out_of_service_reach():
    """The sentence when git is here only in a folder the service does not look in, else ''."""
    here = shutil.which("git")
    where = service_path()
    if not here or shutil.which("git", path=where):
        return ""
    return (f"git is at {here}, in a folder the mirror's service does not look in ({where}), so the forge and the "
            f"sync would not find it. Install git for the whole computer ({install_words('git')}); that is the person's "
            f"step, or their administrator's. Nothing was changed.")


def git_missing_sentence():
    return (f"git is not installed on this computer. The skill and the forge both need it. Install it ({install_words('git')}), "
            f"then run setup again{setup_with()}.")


LFS_NOT_IN_COPY = ("its large files are NOT in the copy, because git lfs was not found when it was copied; "
                   "install git lfs, and the next sync copies them")
LFS_UNREAD = ("whether it keeps files with Git LFS could not be read from its .gitattributes, so its copy was not "
              "refreshed; the next sync tries again")
NOT_TEXT = ("{n} branch or tag name(s) on GitHub are not UTF-8 text, which the forge cannot hold, so they are not in "
            "the copy ({names}); every other branch and tag is copied")
NOT_AS_LISTED = ("{n} branch or tag name(s) in the copy would not be what GitHub lists ({names}), so the copy was not "
                 "moved; it stays as it was until a sync shows every name at GitHub's commit")
FORGE_NOT_AS_LISTED = ("after the push, {n} branch or tag name(s) in the copy in the forge are not what GitHub lists "
                       "({names}), so it is not called whole; the next sync tries again")
KEPT_IS_A_BRANCH = ("GitHub holds a branch named {name}, and the copy keeps its old commits under names that begin with kept/, which "
                    "git cannot hold beside it; nothing in the copy was changed. To have it refreshed again, give that branch another "
                    "name on GitHub; the copy as it was stays in your forge")
KEPT_IN_THE_WAY = ("the branch {name} was deleted on GitHub, and in the copy it still stands where the copy keeps its old commits ({why}); "
                   "nothing else in the copy was changed, and the next sync tries again")
OPENS_ELSEWHERE = ("the copy holds all that GitHub has, but does not open on GitHub's default branch yet: {why}; the next sync "
                   "tries again")
LARGE_LACKING = "the copy holds every branch and tag GitHub has, but {why}; the next sync tries again"
WHOLE_BUT = OPENS_ELSEWHERE.split("{")[0], LARGE_LACKING.split("{")[0]        # copied, with one thing still to say
DEFAULT_STAYS = ("{old}, the default branch of this copy, was renamed or deleted on GitHub, and {why}. So {old} stays the copy's default "
                 "branch and nothing is deleted in the copy{rest}")
KEPT_CLASH = ("GitHub holds {n} branch(es) named kept/... ({names}), the name this version gives the copy's own kept "
              "refs, so it copies such a project once and cannot refresh it; nothing in its copy was changed. To have "
              "it refreshed again, give that branch another name on GitHub; the copy as it was stays in your forge")
RESTORE_HIDDEN = ("{n} of those name(s) hold a character this tool does not print as it is (each such character is put "
                  "as a ?), so no line is given for them here; this line lists every kept/ name the copy holds, as git "
                  "holds it:")
RESTORE_LACKS = ("but {n} branch or tag name(s) GitHub held when the sync last read its list are not in the new home, "
                 "because the copy in your forge does not hold them ({names}){why}. Run restore --check, which names "
                 "each difference; a sync brings over what has changed on GitHub since, where the forge can hold it.")
RESTORE_LIST_UNREAD = ("but what GitHub held when the sync last read its list could not be read from this computer's record "
                       "of {full}, so whether the new home lacks a branch or tag GitHub held is not known. Run sync, then "
                       "restore --check, which compares the copy with that list.")
RESTORE_TO_HIDDEN = ("The new home's address holds a character this tool does not print as it is, so no line is given "
                     "to bring them over here; this line lists every kept/ name the copy holds, as git holds it:")
RESTORE_LEFT_OUT = ("but {n} GitHub branch(es) named kept/..., which the copy in your forge holds, are not in the new "
                    "home ({names}): such a branch shares its name with the copy's own kept refs, so restore --to does "
                    "not bring it back yet. To bring them over yourself:")
# M302 (G5.10): what the copy held was not in the last list read from GitHub, so GitHub is not said to have changed it
NOT_GITHUBS = ("{full}: {short} in the copy held a commit that the last list read from GitHub did not have: something added it "
               "to the copy in the forge, or a sync was cut short. That commit is kept in the copy as kept/{kept}{note}. A copy "
               "follows GitHub: keep work of your own in a project of your own")
TAG_NOT_KEPT = ("{full}: {short} was {what} on GitHub; it pointed at {at}, not a commit, so nothing of it could be "
                "kept (a kept ref is a branch, and a branch holds only a commit)")
LISTING_UNREAD = ("GitHub's list of its branches and tags could not be read ({why}), so its copy was not refreshed and is "
                  "not called whole; nothing in it is called wrong, and the next sync tries again")
UNFORESEEN = ("the tool met something in this project it was not built for, so its copy was not refreshed; every other "
              "project went on, and the next sync tries again")


def lfs_missing():
    return ("git lfs was not found here, so projects with large files are copied without them until it is "
            f"({install_words('git-lfs')}; setup and sync find it by themselves once it is installed).")


MAC_NO_SESSION = ("this account is not logged in at this Mac's screen, and on a Mac the forge starts only in a "
                  "login session at the screen; it starts once this account is. Log in to this account at this "
                  "Mac's screen, then run setup again")


LAUNCHD_WAIT = 30      # seconds launchd is given to let go of a job it was told to take off
# What `launchctl print gui/<uid>` answers in an account that is not logged in at the Mac's screen: seen 2026-11-24
# over ssh on macOS 13.7.8 (x86_64), a test account with no desktop process; the job's own print and bootout
# answered 125 there too. Only this code is read as "no domain, so nothing of this account is loaded".
LAUNCHD_NO_SCREEN = 125


# G5.4 (M244): the limit of each launchctl print that status makes, and of its look-up of this computer's own name
LAUNCHCTL_WAIT = 10
RESOLVER_WAIT = 5


def mac_screen_read():
    """M143 (G1.16), M244 (G5.4): True on a Mac whose account's own domain answers LAUNCHD_NO_SCREEN to `launchctl
    print gui/<uid>` (seen with no session at the screen: 2026-11-24 on macOS 13.7.8, 2026-11-25 on macOS 27.2.1);
    False for code 0, and off a Mac, where nothing is read. A print that runs past LAUNCHCTL_WAIT, or that answers
    any other code, is the third answer (M331: an error is never taken for a session): the words that say it could
    not be read, with the call named and its code."""
    if system()[0] != "darwin":
        return False
    call = ["launchctl", "print", f"gui/{os.getuid()}"]
    try:
        code = run(call, timeout=LAUNCHCTL_WAIT).returncode
    except subprocess.TimeoutExpired:
        return (f"whether this account has a session at this Mac's screen could not be read: {' '.join(call)} did "
                f"not answer in {LAUNCHCTL_WAIT} s")
    if code in (0, LAUNCHD_NO_SCREEN):
        return code == LAUNCHD_NO_SCREEN
    return (f"whether this account has a session at this Mac's screen could not be read: {' '.join(call)} answered "
            f"code {code}")


def mac_no_screen():
    """True only when the screen read answers no session; a read that could not be made is not taken for one, so
    every line built on it stays as it was."""
    return mac_screen_read() is True


def forge_no_screen(p):
    """M143 (G1.16): the cause and the one step for a forge that does not answer while this account has no session
    at the Mac's screen, a step that works there. Setup not finished (the sync's job file not written): log in at
    the screen, then setup again. Both jobs' files in place (a restart, or a logout, since setup): the login is the
    step, and status read after it says what is still owed; that the jobs load by themselves at the login is not
    said, because it has not been seen."""
    sync = os.path.join(os.path.dirname(p["plist"]), SYNC_LABEL + ".plist")
    if os.path.exists(p["plist"]) and os.path.exists(sync):
        return ("this account is not logged in at this Mac's screen, and on a Mac the forge runs only in a login "
                "session at the screen. Log in to this account at this Mac's screen, then run status again; if the "
                f"forge still does not answer there, run setup again: {setup_again(p)}")
    return f"{MAC_NO_SESSION}: {setup_again(p)}"


def launchd_off(p, label):
    """G1.17 (seen 2026-11-24 on a Mac, macOS 27.2.1: setup run while the forge ran answered "code 5" and left it
    unloaded): take the job off and read it gone. 'gone' when `launchctl print` answers 113 (the family's rule 24),
    'there' when it still names the job at LAUNCHD_WAIT, 'unread' when it answered neither; with the seconds waited
    and the last code. The wait is written in the forge's own log folder, launchd.log, when that folder is there.
    The account's domain is read first: answered LAUNCHD_NO_SCREEN, the job is gone with no wait (0 reads). Any other
    answer of the domain, an error or no answer among them, takes the road code 0 takes (the bootout asked for, then
    "gone" only from the job's own 113), so an unread domain is never taken for a yes here (read 2026-12-16, M331)."""
    job = f"gui/{os.getuid()}/{label}"
    start, reads = time.monotonic(), 0
    try:                                        # M331 (G1.24): the skill's own limit; unread, it is not "no screen"
        domain = run(["launchctl", "print", f"gui/{os.getuid()}"], timeout=BUS_WAIT).returncode
    except subprocess.TimeoutExpired:
        domain = None
    if domain == LAUNCHD_NO_SCREEN:
        answer, code = "gone", LAUNCHD_NO_SCREEN        # no domain at the screen: nothing of this account is loaded
    else:
        run(["launchctl", "bootout", job])
        answer = None
    while answer is None:
        # M331 (G1.24): each read is given BUS_WAIT at most and never past the loop's own end (LAUNCHD_WAIT); a read
        # that does not answer is "unread" (code None), never "gone"
        try:
            out = run(["launchctl", "print", job],
                      timeout=max(1, min(BUS_WAIT, LAUNCHD_WAIT - (time.monotonic() - start))))
            code = out.returncode
            answer = "gone" if code == 113 else ("there" if code == 0 and out.stdout.strip() else "unread")
        except subprocess.TimeoutExpired:
            code, answer = None, "unread"
        reads += 1
        if answer != "gone" and time.monotonic() - start < LAUNCHD_WAIT:
            answer = None
            time.sleep(0.2)
    waited = time.monotonic() - start
    log = os.path.join(p["forge"], "log")
    if os.path.isdir(log):
        try:
            with open(os.path.join(log, "launchd.log"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {label}: {answer} after "
                        f"{waited:.1f} s, {reads} read(s), last code {'none (no answer)' if code is None else code}"
                        f"{' (no domain at the screen)' if reads == 0 else ''}\n")
        except OSError:
            pass
    return answer, waited, code


def launchd_not_off(label_words, answer, waited, code, again):
    """The words for a job launchd did not let go of: the true state and the one next step."""
    if answer == "there":
        return (f"launchd still had {label_words} {waited:.0f} s after it was told to take it off, so it was not "
                f"loaded again. Run {again} again in a minute, and if it stops here again, run status")
    how = f"answered code {code}" if code is not None else f"did not answer in {BUS_WAIT} s"     # M331
    return (f"whether launchd let go of {label_words} could not be read (launchctl print {how}), so "
            f"it was not loaded again. Run {again} again, and if it stops here again, run status")


def launchd_load(p, label, plist):
    """Off and read gone first (above), then loaded; (CompletedProcess of the load, or None, and the words when it
    was not loaded because launchd did not let go of the old job)."""
    answer, waited, code = launchd_off(p, label)
    if answer != "gone":
        words = "the forge's job" if label == LAUNCHD_LABEL else "the sync's job"
        return None, launchd_not_off(words, answer, waited, code, "setup")
    return run(["launchctl", "bootstrap", f"gui/{os.getuid()}", plist]), ""


SYSTEMD_WAIT = 30      # seconds systemd is given to stop a unit uninstall told it to stop
# systemctl --user's words in a shell with no user bus: "Failed to connect to bus: No medium found" (systemd 255, a
# stock Ubuntu 24.04, 2026-11-24) and "Failed to connect to user scope bus via local transport: ..." (systemd 262,
# another skill's log the same day). busctl's, recorded 2026-11-25 on Ubuntu 24.04, systemd 255.4, with
# XDG_RUNTIME_DIR or DBUS_SESSION_BUS_ADDRESS set and no bus where it leads: "Failed to connect to bus: No such file
# or directory", and "...: Connection refused" for an address that is not one. "Failed to connect to", then "bus" in
# the same line. (With neither set, busctl says "Failed to set bus address: ...", read by bus_floor from the two
# variables themselves, not from words.)
NO_USER_BUS = re.compile(r"Failed to connect to\b[^:\n]*\bbus\b")
SYSTEMD_UNITS = ((None, "the forge's service"), (".service", "the sync's service"), (".timer", "the sync's timer"))
SYSTEMD_LINK_LEFT = []  # (unit, systemctl's own line) for each unit whose link systemctl did not take off at uninstall
# unit: systemctl's own line of why it did not stop the unit, from the last stop call uninstall made for it
SYSTEMD_STOP_SAID = {}
# M253: (main process before uninstall's stop, main process after it, seconds after it) where the forge runs after the
# stop under another main process than before it, from the last stop uninstall made; empty where it does not
SYSTEMD_STARTED_AGAIN = []


def wants_link(p, unit):
    """The link systemctl makes at setup (enable) so that a unit starts by itself."""
    timer = unit.endswith(".timer")
    return os.path.join(os.path.dirname(p["unit"]), "timers.target.wants" if timer else "default.target.wants",
                        unit if timer else unit + ".service")


def unit_state(unit):
    """One unit's ActiveState as systemd reads it now: (state, '') or (None, what systemctl answered)."""
    try:                                        # M331 (G1.24): the skill's own limit
        out = run(["systemctl", "--user", "show", unit, "-p", "ActiveState"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return None, f"no answer in {BUS_WAIT} s"
    state = dict(x.split("=", 1) for x in lines_of(out.stdout) if "=" in x).get("ActiveState", "").strip()
    if out.returncode != 0 or not state:
        said = [x.strip() for x in shown_lines(out.stderr or out.stdout)]
        return None, f"code {out.returncode}" + (f": {said[0]}" if said else "")
    return state, ""


def unit_main(unit):
    """One unit's main process as systemd reads it now (its MainPID), or 0: none, or it could not be read."""
    try:                                        # M331 (G1.24): the skill's own limit; past it, 0 (not read)
        out = run(["systemctl", "--user", "show", unit, "-p", "MainPID"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return 0
    pid = dict(x.split("=", 1) for x in lines_of(out.stdout) if "=" in x).get("MainPID", "").strip()
    return int(pid) if out.returncode == 0 and pid.isdecimal() else 0


def kept_up_by(unit):
    """M253: the units systemd names as keeping this one up (UpheldBy: another unit's Upholds= line, which starts it
    again after every stop) and that run now; a systemd that has no such property (before 249) names none, and so
    does a read that fails. Nothing is said of what is not named."""
    try:                                        # M331 (G1.24): the skill's own limit; past it, none named
        out = run(["systemctl", "--user", "show", unit, "-p", "UpheldBy"], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return []
    names = dict(x.split("=", 1) for x in lines_of(out.stdout) if "=" in x).get("UpheldBy", "").split()
    return [x for x in names if out.returncode == 0 and re.fullmatch(r"[A-Za-z0-9:_.][A-Za-z0-9:_.\\@-]*", x)
            and unit_state(x)[0] not in (None, "inactive", "failed")]


def keepers_step(keepers):
    """What takes off the units that keep the forge up (M253, M254): the person's own step, its command last."""
    it = "it" if len(keepers) == 1 else "them"
    return (f"first stop {' and '.join(keepers)}, or take the Upholds= line for the forge out of {it}, or the forge is "
            f"started again after every stop. What systemd holds for {it} shows with: systemctl --user cat "
            + " ".join(shlex.quote(x) for x in keepers))


def stop_said(unit, out):
    """M107: systemctl's own line where it says it did not stop a unit it was told to, kept for the words.
    RECORDED on systemd 255 (a stock Ubuntu 24.04 guest, 2026-11-26, a person's RefuseManualStop=yes on the forge's
    unit): `disable --now` of the forge and the timer ENDED WITH CODE 0, took both links, stopped the timer, and said
    on standard error "Failed to stop windstorm-mirror-forge.service: Operation refused, unit
    windstorm-mirror-forge.service may be requested by dependency only (it is configured to refuse manual
    start/stop)."; `stop` alone said the same and ended 4. No code tells the refusal from a stop done, so systemctl's
    own words for that unit are kept (its "Failed to stop <unit>" line, as the masked line is read), or, for a call
    that ended not 0, its first line that names the unit. The last call for a unit decides: one that says neither
    takes the word away."""
    name = unit if unit.endswith((".service", ".timer")) else unit + ".service"
    said = [x.strip() for x in shown_lines((out.stderr or "") + "\n" + (out.stdout or ""))]
    mine = [x for x in said if x.startswith(f"Failed to stop {name}")] or (
        [x for x in said if name in x] if out.returncode != 0 else [])
    if mine:
        SYSTEMD_STOP_SAID[unit] = mine[0]
    else:
        SYSTEMD_STOP_SAID.pop(unit, None)


def systemd_off(p, only=None):
    """G1.18 (M107, seen 2026-11-24 on a stock Ubuntu 24.04: uninstall run from a shell with no user bus, after
    `su -` from root and with XDG_RUNTIME_DIR unset, said "Gone now" and ended 0 while systemd still ran the forge
    from its removed program): tell systemd to stop the skill's units, then read each stopped. Per unit (its words,
    'stopped' | 'running' | 'unread', seconds waited, what systemctl answered): 'stopped' when its ActiveState reads
    inactive or failed; 'running' when it still reads active (or on its way) at SYSTEMD_WAIT; 'unread' at once when
    systemctl --user does not answer (no user bus in this shell) or answers no state. M163: `only`, when given, is
    the units (SYSTEMD_UNITS' suffixes) uninstall showed to be this home's; no other is told off or read."""
    pick = [(x, w) for x, w in SYSTEMD_UNITS if only is None or x in only]
    told = [SERVICE if x is None else SYNC_UNIT + x for x, _ in pick if x != ".service"]
    del SYSTEMD_LINK_LEFT[:]
    del SYSTEMD_STARTED_AGAIN[:]
    SYSTEMD_STOP_SAID.clear()
    before = unit_main(SERVICE) if SERVICE in told else 0
    if told:
        off = run(["systemctl", "--user", "disable", "--now", *told])
        answered = {u: off for u in told}
        for u in told:
            stop_said(u, off)
        if off.returncode != 0:
            # Seen 2026-11-26 on systemd 255 (a stock Ubuntu 24.04 guest, the forge's unit file at mode 000 while
            # systemd held it loaded): disable refuses the whole call ("Failed to disable unit: Unit file ... does
            # not exist.", code 1) and stops nothing, the timer in the same call too; stop needs no file. So each
            # unit is told off alone, and one whose disable is refused is stopped, its refusal kept in its own words.
            for u in told:
                one = run(["systemctl", "--user", "disable", "--now", u]) if len(told) > 1 else off
                answered[u] = one
                stop_said(u, one)
                if one.returncode != 0:
                    stop_said(u, run(["systemctl", "--user", "stop", u]))
        # A link setup's enable made that is still there is named, in systemctl's own line for that unit, whichever
        # call told it off. RECORDED on systemd 255 (a stock Ubuntu 24.04 guest, 2026-11-26): with the forge's unit
        # masked (a link to /dev/null in its place), disable --now ends with code 0, says "Unit <its file> is
        # masked, ignoring.", stops it, and leaves its link; the timer's link it takes.
        for u in told:
            one = answered[u]
            if one.returncode != 0 or os.path.lexists(wants_link(p, u)):
                said = [x.strip() for x in shown_lines((one.stderr or "") + "\n" + (one.stdout or ""))]
                mine = [x for x in said if (u if u.endswith(".timer") else u + ".service") in x]
                SYSTEMD_LINK_LEFT.append((u, (mine or said or [f"code {one.returncode}, and no word of it"])[0]))
    seen = []
    for suffix, words in pick:
        unit = SERVICE if suffix is None else SYNC_UNIT + suffix
        start = time.monotonic()
        while True:
            try:                                # M331 (G1.24): the skill's own limit, past it "could not be read"
                out = run(["systemctl", "--user", "show", unit, "-p", "ActiveState"], timeout=BUS_WAIT)
            except subprocess.TimeoutExpired:
                seen.append((words, "unread", time.monotonic() - start, f"no answer in {BUS_WAIT} s"))
                break
            state = dict(x.split("=", 1) for x in lines_of(out.stdout) if "=" in x).get("ActiveState", "").strip()
            if out.returncode != 0 or not state:
                said = [x.strip() for x in shown_lines(out.stderr or out.stdout)]
                seen.append((words, "unread", time.monotonic() - start,
                             f"code {out.returncode}" + (f": {said[0]}" if said else "")))
                break
            if state in ("inactive", "failed"):
                seen.append((words, "stopped", time.monotonic() - start, state))
                break
            if time.monotonic() - start >= SYSTEMD_WAIT:
                seen.append((words, "running", time.monotonic() - start, state))
                # M253: a unit on its way down still has its first main process; one systemd refused to stop too
                if unit == SERVICE and before and state != "deactivating" and unit not in SYSTEMD_STOP_SAID:
                    now = unit_main(unit)
                    if now and now != before:
                        SYSTEMD_STARTED_AGAIN.append((before, now, time.monotonic() - start))
                break
            time.sleep(0.2)
    return seen


def forge_off_again():
    """M256 (G1.37, read in the code 2026-12-12, not seen): uninstall has taken the unit files and systemd has read its
    units again; the forge's service is read once more. Something systemd does not name (a script or a timer of the
    person's own) may have started it between the read that said stopped and the removal of its unit file. Where it
    runs it is told to stop again: with its file gone, a start by its name finds no unit any more ("Unit
    windstorm-mirror-forge.service not found.", seen 2026-12-13 on systemd 255, a stock Ubuntu 24.04 guest, about 2 ms
    after the file went and before systemd read its units again). Gives (whether it had been started again, "" once it
    reads stopped, or what stands in the way in words)."""
    state, said = unit_state(SERVICE)
    if state in ("inactive", "failed"):
        return False, ""
    unread = "whether the forge's service runs now could not be read (systemctl --user answered {})"
    if state is None:
        return False, unread.format(said)
    SYSTEMD_STOP_SAID.pop(SERVICE, None)
    stop_said(SERVICE, run(["systemctl", "--user", "stop", SERVICE]))
    start = time.monotonic()
    while True:
        state, said = unit_state(SERVICE)
        if state in ("inactive", "failed"):
            return True, ""
        if state is None:
            return True, unread.format(said)
        if time.monotonic() - start >= SYSTEMD_WAIT:
            own = SYSTEMD_STOP_SAID.get(SERVICE)
            return True, (f"systemd still had the forge's service {state} {time.monotonic() - start:.0f} s after it was "
                          "told to stop it once more" + (f" (systemctl's own words: {own})" if own else ""))
        time.sleep(0.2)


def unit_enabled(unit):
    """Whether systemd starts a unit by itself at a restart, read now (`systemctl --user is-enabled`), three
    answers: 'on' for "enabled", 'off' for "disabled", and None for any other answer, with systemd's own word, said
    as that word (it is systemd's answer, not a failed read), or, where systemd gave no word, its code and line
    (the maintainer's ruling of 11-26: RECORDED on systemd 255, a stock Ubuntu 24.04 guest, log sha256
    85971716290afec1, "not-found" with code 4 for a running unit whose file is at mode 000, loaded or not, while
    its link stands; "static" for the sync's service, which has no install section)."""
    try:                                        # M331 (G1.24): the skill's own limit
        out = run(["systemctl", "--user", "is-enabled", unit], timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return None, f"systemctl --user did not answer in {BUS_WAIT} s"
    word = (lines_of(out.stdout) or [""])[0].strip()
    if word == "enabled":
        return "on", word
    if word == "disabled":
        return "off", word
    if word:
        return None, f"systemd: {word}"
    said = [x.strip() for x in shown_lines(out.stderr or "")]
    return None, f"systemctl --user answered code {out.returncode}" + (f": {said[0]}" if said else "")


def systemd_not_now(p, units, again):
    """M107 (G1.18), the maintainer's ruling of 11-26 on a guest's finding (a person's own RefuseManualStop=yes on the
    forge's unit: the tool's own disable took the forge's and the timer's links, the timer was stopped, the forge
    kept running, and the words said "Nothing was removed"): after uninstall told systemd anything and a unit is
    not read stopped, what stands now is said unit by unit, read from systemd after the calls, never from what was
    meant: running or stopped, and switched on for restarts or not, or systemd's own word where it is neither, or
    that either could not be read; that no file of the mirror was removed; systemctl's own line where it said why a
    stop was not done; the one step that brings the mirror back to running as before; and the step on, never "in a
    minute" where systemd refused. Each command stands last on a line of its own.
    M253 (SEEN 2026-12-12 on a guest, a unit of the person's own with Upholds= on the forge's): where the forge runs
    after the stop under another main process than before it, something on this computer started it again, and that is
    what is said, with the unit that did where systemd names one; the step on is to take that off first."""
    why, now, own, refused, keepers = [], [], [], None, []
    for words, answer, waited, what in units:
        unit = SERVICE if words == "the forge's service" else SYNC_UNIT + (".timer" if "timer" in words else
                                                                           ".service")
        if unit in SYSTEMD_STOP_SAID and answer != "stopped":
            why.append(f"systemd did not stop {words}")
            line = SYSTEMD_STOP_SAID[unit]
            own.append(f"systemctl's own words for {words}: {line}" + ("" if line.endswith(".") else "."))
            refused = refused or (words, unit)
        elif answer == "running" and unit == SERVICE and SYSTEMD_STARTED_AGAIN:
            was, runs, after = SYSTEMD_STARTED_AGAIN[0]
            keepers = kept_up_by(unit)
            why.append(f"systemd stopped {words}, and something on this computer started it again: {after:.0f} s after "
                       f"the stop it runs under another main process ({runs}; before the stop it was {was})"
                       + (f", and systemd names what keeps it up: {', '.join(keepers)}" if keepers else ""))
        elif answer == "running":
            why.append(f"systemd still had {words} {what} {waited:.0f} s after it was told to stop it")
        elif answer == "unread":
            why.append(f"whether systemd stopped {words} could not be read (systemctl --user answered {what})")
        state, said = unit_state(unit)
        running = ("stopped" if state in ("inactive", "failed") else f"running ({state})" if state else
                   f"whether it runs could not be read (systemctl --user answered {said})")
        on, word = unit_enabled(unit)
        boot = ("switched on for restarts" if on == "on" else "not switched on for restarts" if on == "off" else
                f"for restarts systemd answers: {word[len('systemd: '):]}" if word.startswith("systemd: ") else
                f"whether it is switched on for restarts could not be read ({word})")
        now.append(f"{words}: {running}, {boot}")
    first = []                      # what stands in the way of every further try, each with its own line
    if refused:
        first.append("To go on leaving: systemd answers so while that stands, so uninstall run again ends the same way. "
                     f"What systemd holds for {refused[0]} shows with: systemctl --user cat "
                     + (refused[1] if refused[1].endswith(".timer") else refused[1] + ".service"))
    if SYSTEMD_STARTED_AGAIN and keepers:
        first.append("To go on leaving: " + keepers_step(keepers))
    elif SYSTEMD_STARTED_AGAIN:
        first.append("To go on leaving: first find what starts the forge again (a service, a timer or a script on this "
                     "computer that is not the skill's) and take that off, or uninstall run again ends the same way.")
    once = [x for x, there in (("it can be stopped", refused), ("nothing starts the forge again", SYSTEMD_STARTED_AGAIN))
            if there]
    on_word = ("\n".join(first) + f"\nOnce {' and '.join(once)}, run uninstall again: {again}" if first else
               f"To go on leaving: run uninstall again in a minute: {again}")
    return ("Not now: " + "; ".join(why) + ". As systemd reads them now: " + "; ".join(now) + ". No file of the "
            "mirror was removed." + "".join(" " + x for x in own) + "\n" + on_word + "\nTo have the mirror running "
            f"as before instead, run setup again, which keeps every copy: {in_this_home(setup_again(p))}")


_setup_held = [False]           # M159: setup holds the sync's lock (main lets it go when setup ends)


def install_service(p, restart=False):
    record_meant(p, "forge", forge_argv(p))
    if system()[0] == "darwin":
        if restart:             # M159 limit (2): the loaded job is read as this home's own before it is replaced
            got = launchd_held(LAUNCHD_LABEL)
            if got is None or (got != "absent" and not job_is_ours(p, LAUNCHD_LABEL, got[0])):
                return False, (f"its settings file {p['app_ini']} is written new, and the forge was not started "
                               f"again with it: what launchd holds for the forge's job ({LAUNCHD_LABEL}) "
                               + ("could not be read" if got is None else "is not this home's own copy")
                               + f", so setup takes nothing off. Run setup again{setup_with()}; if it stops here again, run status")
        write_file(p["plist"], plist_text(p))
        uid = str(os.getuid())
        # G1.16 (M58): a launch agent loads only into a login session at the screen. Over ssh into an account that
        # is not logged in there, nothing can start: said in the person's words, never launchctl's.
        try:                                    # M331 (G1.24): the skill's own limit; unread is not "no session"
            session = run(["launchctl", "print", f"gui/{uid}"], timeout=BUS_WAIT).returncode
        except subprocess.TimeoutExpired:
            return False, (f"whether this account is logged in at this Mac's screen could not be read (launchctl print "
                           f"did not answer in {BUS_WAIT} s), so the forge was not started. Run setup again; if it "
                           "stops here again, run status")
        if session == LAUNCHD_NO_SCREEN:        # M331: only the code seen for no session (13.7.8, 27.2.1) says so
            return False, MAC_NO_SESSION
        if session != 0:                        # M331: any other code is "could not be read", with the code
            return False, (f"whether this account is logged in at this Mac's screen could not be read (launchctl print "
                           f"answered code {session}), so the forge was not started. Run setup again; if it stops "
                           "here again, run status")
        out, words = launchd_load(p, LAUNCHD_LABEL, p["plist"])         # G1.17: setup again, while the forge runs
        if out is None:
            return False, words
        if out.returncode != 0:
            return False, (f"this Mac did not load the forge's launch agent (code {out.returncode}); run setup "
                           "again, and if it stops here again, run status")
        return launchd_checked(p, "forge", LAUNCHD_LABEL, out)
    write_file(p["unit"], unit_text(p))
    run(["systemctl", "--user", "daemon-reload"])
    back, _, parts = service_read(p, "forge")          # G1.24: read back before anything is started
    if back != "equal":
        return False, read_back_words("forge", back, "it was not started", parts=parts)
    if restart:                 # M159: a forge still running from the settings file as it was reads the new one
        # the owner's limit (2), 11-26: only the skill's own forge service, read as this home's (M163's read) just
        # before; any other is never stopped, and that is said
        held = systemd_parsed(SERVICE + ".service")
        if held is None or not unit_is_ours(p, "forge", held[0]):
            return False, (f"its settings file {p['app_ini']} is written new, and the forge was not started again "
                           "with it: what systemd runs for the forge's service ("
                           + (f"{SERVICE}.service) could not be read" if held is None else
                              f"{SERVICE}.service) is not this home's own copy") + ", so setup stops nothing. Run "
                           "setup again; if it stops here again, run status")
        run(["systemctl", "--user", "stop", SERVICE])
    out = run(["systemctl", "--user", "enable", "--now", SERVICE])
    return out.returncode == 0, last_line(out.stderr)


# ---------------------------------------------------------------- G2 the GitHub keys

GITHUB_API = "https://api.github.com"
OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")


# G9.12 (the family's rule 27): four settings exist only for the suite. Each needs TWO keys: the setting, and the marker
# the suite writes in the temporary home it made (WSM_HOME). The setting alone is found and ignored: nothing is
# replaced and the command goes on against GitHub itself. Even with both keys, the two GitHub addresses are taken
# only on this computer's loopback, so no setting ever sends a key to another host.
# The family's rule 27 keeps three lists of what the tool reads from its environment; a test fails on any other name.
PERSON_SETTINGS = ("WSM_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME")     # named in the README; said when they move a folder
HOST_FACTS = ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",           # bus_floor: whether each is set, never its value
              "SUDO_UID",                                              # root_door (M177): the number sudo came from
              "PATH",                                                  # M533: the folders programs are looked for in
              "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ATTENDED")  # nobody_there (M272): whether a person reads it
OWN_MARKERS = ()                                                       # none
TEST_SETTINGS = ("WSM_GITHUB_API", "WSM_GITHUB_GIT", "WSM_PAGE_SIZE", "WSM_GITEA_BASE")
TEST_SETTING_DEFAULT = {"WSM_GITHUB_API": "GitHub itself", "WSM_GITHUB_GIT": "GitHub itself",
                        "WSM_PAGE_SIZE": "GitHub's largest page", "WSM_GITEA_BASE": "Gitea's own download site"}
SUITE_MARKER = "windstorm-mirror-suite-home"
LOOPBACK = ("127.0.0.1", "localhost", "::1")


def suite_home():
    h = os.environ.get("WSM_HOME")
    return bool(h) and os.path.isfile(os.path.join(h, SUITE_MARKER))


# T14 (row M243): where status's time goes, by a phase's own name, for the test suite's timing lines. The suite sets
# the clock in its own process; a person's run has none, and outside the suite's own home nothing is handed to it
# even where one is set. A phase's name is a fixed word of this file, never a value the tool read.
PHASE_CLOCK = None


def phase(name):
    """Hand the suite's clock the end of one phase of status, by its name only (T14)."""
    if PHASE_CLOCK is not None and suite_home():
        PHASE_CLOCK(name)


def on_loopback(url):
    try:
        u = urllib.parse.urlsplit(url)
        return u.scheme in ("http", "https") and (u.hostname or "").lower() in LOOPBACK
    except ValueError:
        return False


def test_setting(name):
    """The value of a test-only setting when both keys are there (and, for an address, it is loopback); else None."""
    v = os.environ.get(name)
    if not v or not suite_home():
        return None
    if name in ("WSM_GITHUB_API", "WSM_GITHUB_GIT") and not on_loopback(v):
        return None
    return v


def settings_lines():
    """What each command says first about the settings it reads: (lines, stop). WSM_HOME is a person's setting and
    is named; a test-only setting without the suite's marker is found and ignored; a GitHub address that is not
    this computer's loopback, with the marker there, stops the command before it does anything."""
    lines, stop = [], False
    h = os.environ.get("WSM_HOME")
    if h:
        shown, note = shown_one(h)
        lines.append(f"WSM_HOME is set: this skill's folders are under {shown}{note}.")
    elif system()[0] == "linux":
        home = os.path.expanduser("~")
        for name, usual, what in (("XDG_DATA_HOME", os.path.join(home, ".local", "share"), "data"),
                                  ("XDG_CONFIG_HOME", os.path.join(home, ".config"), "settings and service")):
            v = os.environ.get(name)
            if v and os.path.abspath(v) != usual:
                shown, note = shown_one(v)
                lines.append(f"{name} is set: this skill's {what} folders are under {shown}{note}, not {usual}.")
    for name in TEST_SETTINGS:
        v = os.environ.get(name)
        if not v:
            continue
        if not suite_home():
            lines.append(f"{name} was found and ignored: it is read only inside the test suite's own home; this "
                         f"command goes on with {TEST_SETTING_DEFAULT[name]}, and it is not handed on.")
            os.environ.pop(name)        # nothing it starts (git, the forge) is handed it either
        elif name in ("WSM_GITHUB_API", "WSM_GITHUB_GIT") and not on_loopback(v):
            lines.append(f"Stopped: {name} names an address that is not this computer's own (127.0.0.1, localhost "
                         "or ::1), and no key is ever sent there. Nothing was done. Unset it and run the command "
                         "again.")
            stop = True
    return lines, stop


def github_api():
    return test_setting("WSM_GITHUB_API") or GITHUB_API


def gh_get(key, path):
    """One read from GitHub's REST API with one owner's key, or with none (M534). Returns (status, headers, body). Never writes."""
    api = github_api()
    url = path if path.startswith("http") else api + path
    if urllib.parse.urlsplit(url)[:2] != urllib.parse.urlsplit(api)[:2]:
        return 0, {}, {"message": f"not asked: {urllib.parse.urlsplit(url).netloc} is not GitHub's API, and a key "
                                  "goes only there"}
    req = urllib.request.Request(url, headers={**({"Authorization": f"Bearer {key}"} if key else {}), "User-Agent": USER_AGENT,
                                               "Accept": "application/vnd.github+json",
                                               "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read() or b"null")
        except ValueError:
            body = None
        return e.code, dict(e.headers), body
    except (urllib.error.URLError, OSError) as e:
        return 0, {}, {"message": str(e)}


def spent_until(code, headers, floor=0, note=None):
    """G4.8: the time (epoch) until which GitHub's allowance for this key is spent, else None. GitHub says it two ways:
    a 403 or 429 with no calls remaining (back at X-RateLimit-Reset), or with Retry-After (back that many seconds
    on). Below the skill's own floor the sync waits too, until the same reset; that is not "spent", so `note` gets
    below_floor = [left, floor] for the line to say what it is (M9: a real machine was told "spent" with 4755 left)."""
    h = {k.lower(): str(v) for k, v in (headers or {}).items()}
    reset = int(h["x-ratelimit-reset"]) if h.get("x-ratelimit-reset", "").isdigit() else int(time.time()) + 3600
    if code in (403, 429):
        if h.get("retry-after", "").isdigit():
            return int(time.time()) + int(h["retry-after"])
        if h.get("x-ratelimit-remaining") == "0":
            return reset
    left = h.get("x-ratelimit-remaining", "")
    if floor and left.isdigit() and int(left) < floor:
        if note is not None:
            note["below_floor"] = [int(left), floor]
        return reset
    return None


def stamp_of(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


# M156 (G6.23): the form of the key the pinned Gitea gives the mirror account (seen 2026-11-26 on Gitea 28.4.0 in a
# made home: 40 lowercase hexadecimal characters, one line); a kept key of another form was cut short or changed.
FORGE_KEY_FORM = re.compile(r"^[0-9a-f]{40}$")


def key_file_read(path, form=None):
    """M155, M156 (G6.22, G6.23): a kept key file's three answers: ('read', the key), ('not there', None), or ('could
    not be read', why). The why names the error's class or what is wrong with its form, never a byte of it."""
    answer, data = open_kept(path)
    if answer != "read":
        return answer, data
    try:
        key = data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return "could not be read", "it is not text (UnicodeDecodeError)"
    if not key:
        return "could not be read", "it is empty"
    if any(c.isspace() for c in key):
        return "could not be read", "it is not one line"
    if form is not None and not form.match(key):
        return "could not be read", "it is not a key of the form the forge gives (cut short, or changed by hand)"
    return "read", secret(key)


def key_unread_line(p, owner, kp, why):
    return (f"{owner}: its key file {kp} could not be read: {why}, so nothing of {owner}'s was asked of GitHub. The "
            f"one next step: run key set {owner} again, pasting the key when it asks: "
            f"{own_command(p, 'key', 'set', owner)}")


def key_path(p, owner):
    return os.path.join(p["keys"], owner.lower() + ".key")


# M534 (G3.40): an owner copied with no key: only what GitHub shows to everyone. settings.json holds this kind for it.
PUBLIC = "public"


def public_owners(s):
    """M534: the owners copied with no key, in small letters."""
    return {o.lower() for o, v in (s.get("owners") or {}).items() if v.get("kind") == PUBLIC}


def owner_key_read(p, owner, meta):
    """M534: key_file_read's three answers for one owner; ('read', None) for one copied with no key: none is looked for."""
    return ("read", None) if meta.get("kind") == PUBLIC else key_file_read(key_path(p, owner))


def public_only_line(p, owner):
    """M534: what the person hears before the go and in status, of an owner copied with no key."""
    return (f"{owner}: public projects only. No key is kept for {owner}, so a private project of it is not seen and not copied. To copy "
            f"those too, make a read-only key ({KEY_PAGE}) and, in a terminal window of your own: {own_command(p, 'key', 'set', owner)}")


UNTAKEN = "\ufffd"              # what stands where a byte of what came in is not UTF-8 text (M222)


def take_what_comes_in():
    """G6.38 (M222): standard input is read with its errors replaced on every system, so a byte that is not UTF-8
    never ends a command with a traceback; the read that meets one says so (untaken)."""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(errors="replace")


def untaken(typed):
    """One sentence where what came in holds a byte that is not UTF-8 text, else nothing. What came in is never
    shown: it may be a key."""
    return "What came in holds a byte that is not text (UTF-8), so it could not be taken. " if UNTAKEN in typed else ""


def read_key_from_stdin():
    """A key comes in on standard input, never on a command line. At a terminal it is typed without echo: getpass
    reads the terminal itself, not standard input, and strictly, so a byte that is not UTF-8 is caught here (M222);
    so is the end of input (Ctrl+D), which getpass raises (M255): no key."""
    if not sys.stdin.isatty():
        return sys.stdin.readline().strip()
    try:
        return getpass.getpass("Paste the key (it is not shown): ").strip()
    except UnicodeDecodeError:
        typed = UNTAKEN
    except EOFError:
        typed = ""
    put(sys.stdout, "\n")           # the cursor still stands behind the question
    return typed


def gh_unread(code):
    """G5.5 (M52): a read of GitHub that got no answer is said as that, never as an answer of 0 (a real machine with
    its road cut was told "GitHub answered 0")."""
    return "GitHub could not be reached" if not code else f"GitHub did not answer as expected ({code})"


def check_key(key, owner):
    """(kind, message): kind is 'user' or 'org' when the key reaches that owner's repositories, else None. No
    answer, or GitHub's own failure (5xx), is "could not be read", never "this key cannot see" (G5.4, G5.5)."""
    code, _, body = gh_get(key, "/user")
    if code == 401:
        return None, "GitHub refused this key (401). Make a new one; nothing was kept."
    if code != 200:
        return None, gh_unread(code) + "; nothing was kept. Run key set again in a few minutes."
    if (body or {}).get("login", "").lower() == owner.lower():
        kind, listing = "user", "/user/repos?affiliation=owner&per_page=1"
    else:
        code, _, _ = gh_get(key, f"/orgs/{urllib.parse.quote(owner)}")
        if not code or code >= 500:
            return None, (f"{gh_unread(code)} when asked about '{owner}'; nothing was kept. Run key set again in "
                          "a few minutes.")
        if code != 200:
            return None, (f"This key cannot see '{owner}' (GitHub answered {code}). A key belongs to one owner: "
                          "make one for this owner. Nothing was kept.")
        kind, listing = "org", f"/orgs/{urllib.parse.quote(owner)}/repos?per_page=1"
    code, _, _ = gh_get(key, listing)
    if not code or code >= 500:
        return None, (f"{gh_unread(code)} when asked for the repositories of '{owner}'; nothing was kept. Run key "
                      "set again in a few minutes.")
    if code != 200:
        return None, (f"This key cannot list the repositories of '{owner}' (GitHub answered {code}). Nothing was "
                      "kept. Check the key's resource owner and repository access on GitHub's key page, then run key "
                      "set again.")
    return kind, ""


def cmd_key_none(args):
    """M534 (G3.40): a public project needs no key. The owner's name is kept once GitHub's own public list for it was read and
    shows a project; no other answer is taken for one, and an owner that has a key is left as it is."""
    p, owner = paths(), args.owner
    again = own_command(p, "key", "none", owner)
    if not OWNER_RE.match(owner):
        say(f"'{owner}' is not a GitHub account or organisation name.")
        return 2
    st = load_state(p)
    if not st.get("port"):
        say(f"Setup comes first, and it has not run on this computer: setup is your agent's step (or run setup yourself), then: {again}. "
            "Nothing was kept.")
        return 2
    s = load_settings(p)
    mine = {o: v for o, v in (s.get("owners") or {}).items() if o.lower() == owner.lower()}
    kept = key_file_read(key_path(p, owner))[0] != "not there"
    if kept or any(v.get("kind") != PUBLIC for v in mine.values()):
        say(f"Nothing was changed: {owner} is copied with a key, which shows its public projects too"
            + (", so there is nothing more to run for it." if kept
               else f"; that key is not here now. To keep one, run, in a terminal window of your own: {own_command(p, 'key', 'set', owner)}"))
        return 2
    info = {}
    listed, why, _ = list_owner(owner, PUBLIC, None, 0, info)
    if info.get("spent_until"):
        say(f"{public_spent(info['spent_until'])} Nothing was changed. After that time, run: {again}")
        return 1
    if listed is None:
        say(f"{owner}: {why}. Nothing was changed. Once that is mended, run: {again}")
        return 1
    asked = ((st.get("keys") or {}).get(owner.lower()) or {}).get("none_shown")      # M503: the person's word on that line
    if not listed and not (mine and asked):
        say(f"GitHub shows no public project of {owner} now, so nothing was changed. A private one needs a key: in a terminal window of "
            f"your own, run: {own_command(p, 'key', 'set', owner)}")
        return 1
    ids, was = {str(r["id"]) for r in listed}, set()
    for o in public_owners(s) - {owner.lower()}:        # the account's old name goes, once GitHub itself says that there is none
        if any(g in ids and (x.get("owner") or "").lower() == o for g, x in (st.get("repos") or {}).items()):
            if gh_get(None, f"/users/{o}")[0] == 404:
                was.add(o)
    s["owners"] = {**{o: v for o, v in (s.get("owners") or {}).items() if o.lower() not in was | {owner.lower()}},
                   owner: {"kind": PUBLIC, **({"none_ok": asked} if asked else {})}}
    write_file(p["settings"], json.dumps(s, indent=1) + "\n", 0o600)
    say(f"Kept: {owner} is copied with no key. GitHub shows {len(listed)} public project(s) of it now.")
    say(public_only_line(p, owner))
    if not st.get("go"):
        say("The go for the first copy is the person's own, in a terminal window of their own: "
            f"{own_command(p, 'go')}. It shows what will be copied and waits for their Enter.")
    return 0


def public_spent(until):
    """M534: GitHub gives an internet address that asks with no key a small allowance (60 calls an hour, 2026-12)."""
    return (f"GitHub's allowance for this computer's internet address, without a key, is spent until {local_time(stamp_of(until))}.")


def cmd_key_set(args):
    p = paths()
    owner = args.owner
    if not OWNER_RE.match(owner):
        say(f"'{owner}' is not a GitHub account or organisation name.")
        return 2
    if not load_state(p).get("port"):
        # G2.6: setup comes first, so every key lands where uninstall and the key scan already look. Nothing is read.
        # G10.7: it names the one next step and whose it is.
        say(f"Setup comes first, and it has not run on this computer: setup is your agent's step (or run setup "
            f"yourself), then run key set {owner} again. No key was read, and nothing was kept.")
        return 2
    key = secret(read_key_from_stdin())
    if any(not (c.isspace() or "!" <= c <= "~") for c in key):
        # M222, M255: a key goes out in a request's header, which cannot carry such a character (it was a traceback)
        said = untaken(key) or "What came in holds a character no GitHub key has. "
        say(f"No key was read. {said}Nothing was kept. Run key set {owner} again in a terminal window of your own, and "
            "paste the key when it asks.")
        return 2
    if not key or any(c.isspace() for c in key) or len(key) > 255:
        say(f"No key was read (or it was not one line). Nothing was kept. Run key set {owner} again in a terminal "
            "window of your own, and paste the key when it asks.")
        return 2
    kind, why = check_key(key, owner)
    if not kind:
        say(why.replace(key, "<the key>"))
        return 1
    kp = key_path(p, owner)
    if os.path.isdir(kp) and not os.path.islink(kp):
        # M155 (seen 2026-11-26 in a stand-in trial: a traceback, and a file of its own left beside it): a folder
        # where the key file belongs is never written into or removed; it is said, with its step
        say(f"Stopped: {kp} is a folder, where the key file for {owner} belongs, so the key cannot be kept there. "
            f"Nothing was changed. The one next step: move that folder out of {os.path.dirname(kp)} (into a folder "
            f"of your own, to keep it), then run key set {owner} again: {own_command(p, 'key', 'set', owner)}")
        return 2
    old_answer, old_why = key_file_read(kp)
    write_private(kp, key + "\n")
    if old_answer == "could not be read":       # M155: the person's own typed key replaces it, and that is said
        say(f"The key file it replaced could not be read ({old_why}); it holds the key you typed now.")
    s = load_settings(p)
    asked = ((load_state(p).get("keys") or {}).get(owner.lower()) or {}).get("none_shown")      # M503: the person's word on that line
    s["owners"] = {o: v for o, v in (s.get("owners") or {}).items() if o.lower() != owner.lower() or v.get("kind") != PUBLIC}      # M534
    s["owners"][owner] = {"kind": kind, **({"none_ok": asked} if asked else {})}
    write_file(p["settings"], json.dumps(s, indent=1) + "\n", 0o600)
    say(f"The key for {owner} ({'your account' if kind == 'user' else 'organisation'}) is kept in "
        f"{key_path(p, owner)}, readable only by your account and this computer's administrators. It is used for {owner}'s repositories and nothing else.")
    if not load_state(p).get("go"):
        say("Once a key is kept for every owner to copy, the go for the first copy is yours, here in this window: run "
            f"{own_command(p, 'go')}. It shows what will be copied and waits for your Enter.")
    return 0


# ---------------------------------------------------------------- G3 find every project, and copy it

GITHUB_GIT = "https://github.com"
KEPT_DAYS = 90
DEFAULTS = {"interval_min": 15, "full_pass_hours": 24, "git_timeout_s": 600, "api_floor": 500, "disk_floor_mb": 2048}


def setting(s, name):
    v = s.get(name, DEFAULTS[name])
    low = 1 if name in ("interval_min", "git_timeout_s", "full_pass_hours") else 0
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= low else DEFAULTS[name]
PRIVATE_AS_THIS_COMPUTER = ("The copy is as private as this computer. Anyone who can read this account's files can "
                            "read every project in it. Disk encryption, and who uses this computer, are yours.")
NOT_COPIED = "Not copied in 0.1: GitHub's pull-request refs, releases, issues and wikis."
FETCH_SPEC = ["+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*"]
# What the copy holds now, read back from the forge before each push: its branches (the kept refs among them) and tags.
FORGE_SPEC = ["+refs/heads/*:refs/forge/heads/*", "+refs/tags/*:refs/forge/tags/*"]
# M132: what the line to put a copy back on GitHub pushes from the copy's folder: its branches (the kept refs among them,
# as kept/... branches) and its tags, by name, with no plus, so nothing at the far side is taken away or forced.
PUT_BACK_SPEC = ["refs/heads/*:refs/heads/*", "refs/tags/*:refs/tags/*"]
NO_PUSH = "no-push://the-skill-never-writes-to-github"
FORGE_SPEC_UNWRITTEN = ("git could not write its settings in {file}, so what the copy holds was not read and the copy was not "
                        "moved; it stays as it was. See that the disk has room and that no file named config.lock stands "
                        "beside it while no sync runs; the next sync tries again")
GIT_TIMEOUT = 600


ADDRESS_UNREAD = ("the address git would use for GitHub could not be read ({why}), so nothing was fetched and this copy "
                  "was not refreshed. This command shows the git setting it stops at; with that line mended, the "
                  "next sync refreshes it:\n    git config --global --list")
REWRITTEN = ("your git settings send GitHub's address for this repository to {where} (a url.<...>.insteadOf line in "
             "your git config, for this repository's whole address); the mirror reads GitHub only over HTTPS with its "
             "read-only key, so this copy was not refreshed. This command lists those lines; with that one taken out, "
             "the next sync refreshes it:\n    git config --global --get-regexp insteadof")


def github_git():
    return test_setting("WSM_GITHUB_GIT") or GITHUB_GIT


def now_utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def next_link(headers):
    for part in (headers.get("Link") or headers.get("link") or "").split(","):
        if 'rel="next"' in part:
            return part.split(";")[0].strip().strip("<>")
    return None


def page_size():
    """G3.10: GitHub's largest page, 100. WSM_PAGE_SIZE (1 to 100) is read for tests and labs only: it makes the
    pages small, so that paging can be seen on a real owner with few repositories. Anything else is 100."""
    v = test_setting("WSM_PAGE_SIZE") or ""
    return int(v) if v.isdigit() and 1 <= int(v) <= 100 else 100


def list_owner(owner, kind, key, floor=0, info=None):
    """Every repository of one owner, page by page to the last page. (repos, None), or (None, why) when any page
    failed: half a list is never acted on as if it were whole."""
    n = page_size()
    url = (f"/user/repos?affiliation=owner&per_page={n}" if kind == "user"
           else f"/users/{urllib.parse.quote(owner)}/repos?per_page={n}" if kind == PUBLIC
           else f"/orgs/{urllib.parse.quote(owner)}/repos?type=all&per_page={n}")
    repos, page, calls = [], 0, 0
    while url:
        page += 1
        code, headers, body = gh_get(key, url)
        calls += 1
        if info is not None and page == 1:
            info["expires"] = headers.get("github-authentication-token-expiration") or headers.get(
                "Github-Authentication-Token-Expiration") or ""
        until = spent_until(code, headers, floor if next_link(headers) else 0, info)
        if until and info is not None:
            info["spent_until"] = until
            return None, "GitHub's allowance is spent", calls
        if code == 404 and kind == PUBLIC:
            return None, (f"GitHub shows no account of this name now (404). If it has another name: "
                          f"{own_command(paths(), 'key', 'none', 'NEWNAME')}, with that name in the place of NEWNAME"), calls
        if code == 401 and key:
            return None, (f"GitHub refused the key for {owner} (401): the key stopped working (it may have expired, "
                          f"been narrowed or lost an organisation's approval). Make a new one and run key set {owner}"), calls
        if code != 200 or not isinstance(body, list):
            return None, (f"the listing of {owner} failed at page {page} ("
                          + (f"GitHub answered {code})" if code else "GitHub could not be reached)")), calls
        repos.extend(r for r in body if r.get("owner", {}).get("login", "").lower() == owner.lower())
        if info is not None:                        # M503: whose the others are, as after the account got another name
            info.setdefault("others", set()).update(r["owner"]["login"] for r in body if r.get("owner", {}).get("login", owner).lower() != owner.lower())
        url = next_link(headers)
    return repos, None, calls


def all_gone_line(p, owner, n, others, public=False):
    """M503 (G4.37): GitHub's list for this owner was read and shows none of the projects copied from it: said, with its step."""
    if public:                                      # M534: without a key, a project made private is not in the list either
        return (f"{shown_as_is(owner)}: GitHub's public list shows none of the {n} project(s) copied from it, so none is refreshed, and the "
                f"copies stay as they are. If they are private now, a key copies them again: {own_command(p, 'key', 'set', owner)}. If the "
                f"account has another name now: {own_command(p, 'key', 'none', 'NEWNAME')}, with that name in the place of NEWNAME. If they "
                f"are gone on purpose: {own_command(p, 'key', 'none', owner)}, once more; the next sync then calls them gone and keeps their copies")
    if others:
        return (f"{shown_as_is(owner)}: GitHub lists these projects under another name now: {shown_names(sorted(others))}. The account was renamed, "
                f"so nothing of it is refreshed, and the copies stay as they are. The one next step: {own_command(p, 'key', 'set', sorted(others)[0])}"
                " (the key you have will do)")
    return (f"{shown_as_is(owner)}: GitHub's list for this key shows none of the {n} projects copied from it, so none is refreshed, and the copies stay "
            f"as they are. If the account has another name now: {own_command(p, 'key', 'set', 'NEWNAME')}, with that name in the place of NEWNAME. If they "
            "are gone on purpose (deleted on GitHub, or the key was given other projects): "
            f"{own_command(p, 'key', 'set', owner)}, once more; the next sync then calls them gone and keeps their copies")


def chosen(full, settings):
    inc, exc = settings.get("include") or [], settings.get("exclude") or []
    if inc and not any(fnmatch.fnmatchcase(full.lower(), x.lower()) for x in inc):
        return False, "not in include"
    for x in exc:
        if fnmatch.fnmatchcase(full.lower(), x.lower()):
            return False, f"left out by '{x}'"
    return True, ""


def copy_name(full):
    """The copy's name in the forge. GitHub names cannot hold '--' in an owner, so owner--name is one-to-one."""
    owner, name = full.split("/", 1)
    return f"{owner}--{name}"


class HardStop(Exception):
    """Something that must stop the whole sync at once, said in one line."""


class CouldNotRead(RuntimeError):
    """G5.4: a read that failed. It is a third answer, never taken for "not there"."""


class NamesUnread(CouldNotRead):
    """M307 (G5.11): git could not read the branches and tags in a project's folder on this computer. Said of a sync it
    is said of a copy that was not moved: every list is read before the push."""


# ---------------------------------------------------------------- G8.7 the forge's door (M102)
# Nothing that carries the forge's key or a copy goes to 127.0.0.1:<port> until this computer has said who holds
# that port. Three answers, and a fourth for no listener at all: "mine" (every listener on the port is of this
# account AND is this mirror's own forge: our binary, started on our settings file), "other" (certainly not: another
# account's, or a program of this account that is not our forge), "unread" (the computer did not say: a table not
# there or with columns this release does not know, a process gone between two reads). Only "mine" is sent to; an
# "other" is never said on a guess, since setup acts on it. Every road reaches the port through Forge.call,
# forge_call or wait_forge, and each reads the door first (the suite lists every caller).
# On "none" nothing is sent either (the owner's ruling F1): no listener is exactly when another program can take the
# number, so a request then could only fail or reach a stranger; it is answered as no answer, from the read itself.
# THE EDGE, written down and not solved (the owner's ruling, 11-24): one case only. Our own forge, read as "mine",
# dies while a call is under way (a push makes more than one connection, and a read is reused for up to
# DOOR_FRESH_S seconds), and another program takes its number in that moment. The port is picked below the system's
# short-lived range, so the system never hands it out by itself; only a program that asks for it by name can.

DOOR_FRESH_S = 2.0
DOOR_SEEN = {}
PROC_TCP = ("/proc/net/tcp", "/proc/net/tcp6")
LINUX_TCP_HEADS = ("sl local_address rem_address st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode",
                   "sl local_address remote_address st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode")
# netstat -anv -p tcp on macOS, by its header: only the headers read on a real Mac are known; any other = unread.
# Read 2026-11-24 on macOS 27.2.1 arm64 (process:pid) and on macOS 13.7.8 Intel (pid, then epid).
MAC_NETSTAT_HEADS = (
    "Proto Recv-Q Send-Q Local Address Foreign Address (state) rxbytes txbytes rhiwat shiwat process:pid state "
    "options gencnt flags flags1 usecnt rtncnt fltrs",
    "Proto Recv-Q Send-Q Local Address Foreign Address (state) rhiwat shiwat pid epid state options gencnt flags "
    "flags1 usscnt rtncnt fltrs",
)
NETSTAT = ["netstat", "-anv", "-p", "tcp"]


class DoorUnread(Exception):
    """Who holds the port could not be read. never=True: not on this computer at all (the read itself is not
    there); never=False: not this time."""

    def __init__(self, never, why):
        super().__init__(why)
        self.never = never


class DoorShut(HardStop):
    """The forge's port is held by another program, or who holds it could not be read: nothing was sent."""

    def __init__(self, kind, line, never=False):
        super().__init__(line)
        self.kind, self.never = kind, never


LINUX_REACH = {"0100007F", "00000000", "0" * 32, "0000000000000000FFFF00000100007F", "0000000000000000FFFF000000000000"}
MAC_REACH = {"127.0.0.1", "*", "::ffff:127.0.0.1"}          # netstat writes either family's wildcard as "*"
LINUX_WIDE, MAC_WIDE = {"00000000", "0" * 32, "0000000000000000FFFF000000000000"}, {"*"}      # of those, the ones on every address


def linux_listeners(port, files=None, at_=LINUX_REACH):
    """[(uid, inode)] of every TCP listener on this port that may take the skill's connections to 127.0.0.1, from the
    kernel's own tables (M360): one at 127.0.0.1 or at the IPv4 wildcard, or an IPv6 one at the wildcard, at
    ::ffff:127.0.0.1 or at the IPv4 wildcard so written, counted whatever its V6ONLY, which the tables do not show. One at another address (::1, a
    network address) on the same port number takes none of them and is not counted."""
    rows = []
    for f in files or PROC_TCP:
        try:
            with open(f, encoding="ascii") as fh:
                text = fh.read()
        except FileNotFoundError:
            if f.endswith("6"):
                continue                        # a computer without IPv6 has no tcp6 table
            raise DoorUnread(True, f"{f} is not there")
        except (OSError, UnicodeError):
            raise DoorUnread(False, f"{f} could not be read")
        lines = lines_of(text)
        if not lines or " ".join(lines[0].split()) not in LINUX_TCP_HEADS:
            raise DoorUnread(True, f"{f} has columns this release does not know")
        for line in lines[1:]:
            c = line.split()
            try:
                at, lport, uid, inode = c[1].rsplit(":", 1)[0].upper(), int(c[1].rsplit(":", 1)[1], 16), int(c[7]), int(c[9])
            except (IndexError, ValueError):
                raise DoorUnread(True, f"{f} has a row this release does not know")
            if c[3] == "0A" and lport == port and at in at_:
                rows.append((uid, inode))
    return rows


def linux_proc(pid):
    """(uid, exe, args) of one process; DoorUnread when it could not be read (gone, or not ours to read)."""
    try:
        uid = os.stat(f"/proc/{pid}").st_uid
        exe = os.readlink(f"/proc/{pid}/exe")
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            args = fh.read().decode("utf-8", "replace").split("\0")
    except OSError:
        raise DoorUnread(False, "a process holding it could not be read")
    return uid, exe[:-len(" (deleted)")] if exe.endswith(" (deleted)") else exe, [a for a in args if a]


def linux_holders(inodes, first=()):
    """{inode: [pid]} for the listening sockets held by this account's processes. The pids in `first` (our own
    forge's, by its binary) are looked at before the rest."""
    want, found, me = {f"socket:[{i}]": i for i in inodes}, {}, os.getuid()
    try:
        pids = [x for x in os.listdir("/proc") if x.isdigit()]
    except OSError:
        raise DoorUnread(False, "the list of processes could not be read")
    for pid in [*first, *[x for x in pids if x not in first]]:
        try:
            if os.stat(f"/proc/{pid}").st_uid != me:
                continue
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                link = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if link in want:
                found.setdefault(want[link], []).append(int(pid))
        if found and set(found) == set(inodes):
            break
    return found


def mac_listeners(port, text, at_=MAC_REACH):
    """[(pid)] of every TCP listener on this port that may take the skill's connections to 127.0.0.1 (M360: at
    127.0.0.1, at a wildcard of either family, or at ::ffff:127.0.0.1), from netstat -anv's own columns, read by their
    header."""
    lines = lines_of(text)
    head = next((i for i, x in enumerate(lines) if x.split()[:1] == ["Proto"]), None)
    if head is None or " ".join(lines[head].split()) not in MAC_NETSTAT_HEADS:
        raise DoorUnread(True, "netstat names columns this release does not know")
    cols = lines[head].split()
    col = "process:pid" if "process:pid" in cols else "pid"
    after = len(cols) - cols.index(col) - 1
    pids = []
    for line in lines[head + 1:]:
        c = line.split()
        if len(c) < after + 7 or not c[0].startswith("tcp"):
            continue
        if c[5] != "LISTEN" or c[3].rsplit(".", 1)[-1] != str(port) or c[3].rsplit(".", 1)[0] not in at_:
            continue
        try:
            pids.append(int(c[-(after + 1)].rsplit(":", 1)[-1]))
        except (IndexError, ValueError):
            raise DoorUnread(True, "netstat named a process this release cannot read")
    return pids


def mac_proc(pid):
    try:
        a = subprocess.run(["ps", "-ww", "-o", "uid=", "-o", "comm=", "-p", str(pid)], capture_output=True,
                           text=True, errors="replace", timeout=10)
        b = subprocess.run(["ps", "-ww", "-o", "args=", "-p", str(pid)], capture_output=True, text=True, errors="replace",
                           timeout=10)
    except (OSError, subprocess.SubprocessError):
        raise DoorUnread(False, "ps could not be asked")
    uid, _, exe = a.stdout.strip().partition(" ")
    # macOS prints the account `nobody` as uid -2 (seen 2026-11-24 on a Mac and in GitHub's Mac runner, M102's
    # stranger): a uid with its sign is a uid, another account's.
    if a.returncode != 0 or not re.fullmatch(r"-?\d+", uid) or not exe.strip():
        raise DoorUnread(False, "a process holding it could not be read")
    return int(uid), exe.strip(), b.stdout.strip()


def our_forge(p, exe, args):
    """Is this process this mirror's own forge: our pinned binary (any version beside it: upgrade-forge keeps both),
    started on our own settings file. args: a list (Linux, exact) or the one line ps prints (macOS)."""
    d, name = os.path.split(exe)
    if not re.fullmatch(r"gitea-\d+(?:\.\d+)*(?:[-+][0-9A-Za-z]+)?", name):
        return False
    try:
        if os.path.realpath(d) != os.path.realpath(os.path.dirname(p["bin"])):
            return False
    except OSError:
        return False
    if isinstance(args, list):
        return any(args[i:i + 2] == ["--config", p["app_ini"]] for i in range(len(args)))
    return f"--config {p['app_ini']}" in args


def read_door(p, port):
    """('mine' | 'other' | 'none', why); DoorUnread when the computer did not say. Never cached."""
    me = os.getuid()
    if system()[0] == "darwin":
        try:
            out = subprocess.run(NETSTAT, capture_output=True, text=True, errors="replace", timeout=20)
        except FileNotFoundError:
            raise DoorUnread(True, "netstat is not there")
        except (OSError, subprocess.SubprocessError):
            raise DoorUnread(False, "netstat did not answer")
        if out.returncode != 0:
            raise DoorUnread(False, "netstat did not answer")
        pids = mac_listeners(port, out.stdout)
        if not pids:
            return "none", "no program listens on it"
        procs = [mac_proc(x) for x in sorted(set(pids))]
    else:
        rows = linux_listeners(port)
        if not rows:
            return "none", "no program listens on it"
        if any(uid != me for uid, _ in rows):
            return "other", "a program of another account holds it"
        first = []
        try:
            for x in os.listdir("/proc"):
                if x.isdigit():
                    try:
                        if os.path.dirname(os.readlink(f"/proc/{x}/exe")) == os.path.dirname(p["bin"]):
                            first.append(x)
                    except OSError:
                        pass
        except OSError:
            pass
        held = linux_holders([i for _, i in rows], first)
        if set(held) != {i for _, i in rows}:
            raise DoorUnread(False, "a listener of this account was not found among its processes")
        procs = [linux_proc(x) for x in sorted({x for v in held.values() for x in v})]
    if any(uid != me for uid, _, _ in procs):
        return "other", "a program of another account holds it"
    if not all(our_forge(p, exe, args) for _, exe, args in procs):
        return "other", "a program of this account that is not this mirror's forge holds it"
    return "mine", "this mirror's own forge holds it"


def door_wide(port):
    """M360 (G8.12), asked by status once the door reads 'mine' and another address of this computer answers on the same
    port number: does a listener on this port take every address? True: it is the forge, open to other computers. False:
    the forge listens on 127.0.0.1 alone, and what answers there is another program. None: it could not be read."""
    try:
        if system()[0] == "darwin":
            out = subprocess.run(NETSTAT, capture_output=True, text=True, errors="replace", timeout=20)
            return bool(mac_listeners(port, out.stdout, MAC_WIDE)) if out.returncode == 0 else None
        return bool(linux_listeners(port, at_=LINUX_WIDE))
    except (OSError, subprocess.SubprocessError, DoorUnread):
        return None


def door_line(kind, port, why, never=False, again="status"):
    if kind == "other":
        return (f"problem: another program answers on the forge's port 127.0.0.1:{port}, not this mirror's own forge "
                f"({why}), so nothing was sent to it: no key, no copy. Run setup: it moves the forge to a free port "
                "and starts it again; every copy stays.")
    if never:
        return (f"problem: who holds the forge's port 127.0.0.1:{port} cannot be read on this computer ({why}), so "
                "nothing was sent to it: no key, no copy. The mirror needs that read to run; the README's section "
                "\"What it runs\" says where it can.")
    return (f"problem: who holds the forge's port 127.0.0.1:{port} could not be read this time ({why}), so nothing "
            f"was sent to it: no key, no copy. Run {again} again{setup_with() if again == 'setup' else ''}.")


def door(p, port, fresh=False, again="status"):
    """The one place every road to the forge passes: 'mine' or 'none' (no listener: nothing is sent, and the old
    "does not answer" lines stay; the owner's ruling F1); DoorShut on 'other' or unread, with its one line. A read is reused for DOOR_FRESH_S seconds."""
    key = (int(port), p["app_ini"])
    seen = DOOR_SEEN.get(key)
    if fresh or not seen or time.monotonic() - seen[0] > DOOR_FRESH_S:
        try:
            kind, why = read_door(p, int(port))
            never = False
        except DoorUnread as e:
            kind, why, never = "unread", str(e), e.never
        seen = DOOR_SEEN[key] = (time.monotonic(), kind, why, never)
    _, kind, why, never = seen
    if kind in ("mine", "none"):
        return kind
    raise DoorShut(kind, door_line(kind, port, why, never, again), never)


def door_floor():
    """Setup's first act (the owner's ruling: a floor is checked, not only named): a listener of its own for a
    moment, and the door read on it. None when this computer says who holds a port; otherwise the line, by kind
    (the owner's ruling F3, 11-24): a read that is not there or names columns this release does not know "cannot be
    read on this computer"; a read that did not answer this time "could not be read this time", run setup again."""
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        me = os.getuid()
        try:
            if system()[0] == "darwin":
                out = subprocess.run(NETSTAT, capture_output=True, text=True, errors="replace", timeout=20)
                if out.returncode != 0:
                    raise DoorUnread(False, "netstat did not answer")
                pids = mac_listeners(port, out.stdout)
                ok = pids == [os.getpid()] and mac_proc(os.getpid())[0] == me
            else:
                rows = linux_listeners(port)
                held = linux_holders([i for _, i in rows], [str(os.getpid())])
                ok = (len(rows) == 1 and rows[0][0] == me and held.get(rows[0][1]) == [os.getpid()]
                      and linux_proc(os.getpid())[0] == me)
            if not ok:
                raise DoorUnread(True, "a listener of setup's own was not named as its own")
        except FileNotFoundError:
            return door_line("unread", port, "netstat is not there", True)
        except DoorUnread as e:
            return door_line("unread", port, str(e), e.never, again="setup")
        except subprocess.TimeoutExpired:
            return door_line("unread", port, "netstat did not answer", False, again="setup")
        except (OSError, subprocess.SubprocessError):
            return door_line("unread", port, "the read could not be made", False, again="setup")
        return None
    finally:
        s.close()


def short_lived_start():
    """Where this system's short-lived ports begin: the ones it hands out by itself, for a bind to port 0 and for
    outgoing connections (Linux: ip_local_port_range, 32768 by default; macOS: net.inet.ip.portrange.first, 49152)."""
    try:
        if system()[0] == "darwin":
            out = subprocess.run(["sysctl", "-n", "net.inet.ip.portrange.first"], capture_output=True, text=True, errors="replace",
                                 timeout=10)
            return int(out.stdout.strip())
        with open("/proc/sys/net/ipv4/ip_local_port_range", encoding="ascii") as fh:
            return int(fh.read().split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 49152


PORT_FLOOR = 20000


def free_port():
    """A free port on 127.0.0.1 below the system's short-lived range, at random from 20000 (G8.7): the system never
    hands such a number to a program by itself, so only one that asks for it by name can take it. Seen on a GitHub
    runner (11-24): a number from that range was handed to another program between the check and Gitea's bind."""
    hi = short_lived_start()
    if hi - PORT_FLOOR < 200:
        raise SystemExit(f"This computer hands out every port from {hi} up to any program that asks, which leaves "
                         f"too little room between {PORT_FLOOR} and {hi} for the forge's own, so the forge was given "
                         "none. Open an issue with this line.")
    for _ in range(200):
        port = random.randrange(PORT_FLOOR, hi)
        if port_is_free(port):
            return port
    raise SystemExit(f"No free port was found between {PORT_FLOOR} and {hi} in 200 tries, so the forge was "
                     "given none. Run setup again.")


class Forge:
    """The person's own forge, through its API, as the mirror account."""

    def __init__(self, p, st):
        self.p, self.port = p, int(st["port"])
        self.base = f"http://127.0.0.1:{st['port']}"
        answer, got = key_file_read(p["mirror_key"], FORGE_KEY_FORM)
        if answer != "read":                    # M155, M156: said as that, with its one step; never "does not answer"
            raise KeptUnread(p["mirror_key"], got if answer == "could not be read" else None)
        self.key = got
        self.user = st.get("mirror_user", MIRROR_USER)

    def call(self, method, path, body=None, auth=None, api="/api/v1", kind="application/json"):
        if door(self.p, self.port) != "mine":    # G8.7: the key goes only to our own forge; on "none" nothing is
            return 0, {"message": f"nothing listens on 127.0.0.1:{self.port}"}   # sent (F1), as no answer
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + api + path, data=data, method=method,
                                     headers={"Authorization": auth or f"token {self.key}",
                                              "Content-Type": kind, "Accept": kind,
                                              "User-Agent": USER_AGENT})
        try:
            with forge_opener().open(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"null")
            except ValueError:
                return e.code, None
        except (urllib.error.URLError, OSError) as e:
            return 0, {"message": str(e)}

    def by_id(self, rid):
        """The copy with this forge id; None only when the forge says it is not there (404); CouldNotRead when
        the read failed (G5.4)."""
        code, body = self.call("GET", f"/repositories/{rid}")
        if code == 404:
            return None
        if code != 200 or not isinstance(body, dict):
            raise CouldNotRead(f"the forge could not be read ({self.why(code, body)})")
        return body

    def by_name(self, name):
        """The copy under this name; None only when the forge says there is none: a 404, or a redirect left by a
        rename (the name now points elsewhere; redirects are never followed, contract C7)."""
        code, body = self.call("GET", f"/repos/{self.user}/{urllib.parse.quote(name)}")
        if code == 404 or code in (301, 302, 307, 308):
            return None
        if code != 200 or not isinstance(body, dict):
            raise CouldNotRead(f"the forge could not be read ({self.why(code, body)})")
        return body if body.get("name", "").lower() == name.lower() else None

    def lacks_large(self, cache, name):
        """M502 (G4.36): the large files of the project in `cache` that this copy does not hold: [their numbers], asked of the forge
        itself, by Git LFS's own question for a download; CouldNotRead where either could not be read."""
        out = git(cache, "lfs", "ls-files", "--all", "--debug")
        if out.returncode != 0:
            raise CouldNotRead("which large files the project has could not be read")
        got = re.findall(r"^filepath: .*\n(?:(?!filepath: ).*\n)*? +size: (\d+)\n(?:(?!filepath: ).*\n)*? +oid: sha256 ([0-9a-f]{64})$", out.stdout, re.M)
        if len(got) != len(re.findall(r"^filepath: ", out.stdout, re.M)) or bool(got) != bool(out.stdout.strip()):      # another git lfs
            raise CouldNotRead("git lfs did not list this project's large files in a form this tool knows")
        want = [{"oid": oid, "size": int(size)} for size, oid in sorted(set(got)) if int(size)]
        lacks = []
        for i in range(0, len(want), 100):
            code, body = self.call("POST", f"/{self.user}/{urllib.parse.quote(name)}.git/info/lfs/objects/batch", {"operation": "download",
                                   "transfers": ["basic"], "objects": want[i:i + 100]}, "Basic " + base64.b64encode(
                                       f"{self.user}:{self.key}".encode()).decode(), api="", kind="application/vnd.git-lfs+json")
            if code != 200 or not isinstance(body, dict):
                raise CouldNotRead(f"the forge could not be asked for the large files ({self.why(code, body)})")
            has = {x.get("oid") for x in body.get("objects") or [] if (x.get("actions") or {}).get("download")}
            lacks += [x["oid"] for x in want[i:i + 100] if x["oid"] not in has]
        return sorted(lacks)

    @staticmethod
    def why(code, body):
        # M53: no raw text from the library in a line for a person; no answer is said as that
        return f"it answered {code}" if code else "it did not answer"

    def rename(self, rid, cur, new):
        code, body = self.call("PATCH", f"/repos/{self.user}/{urllib.parse.quote(cur)}", {"name": new})
        return code == 200 and body.get("id") == rid

    def set_default(self, name, branch):
        """M392: the copy's default branch, moved before the old one is deleted, and read back from the answer."""
        code, body = self.call("PATCH", f"/repos/{self.user}/{urllib.parse.quote(name)}", {"default_branch": branch})
        return code == 200 and isinstance(body, dict) and body.get("default_branch") == branch

    def create(self, name, about):
        """M17: a repository made through the API is public unless 'private' is sent. The answer is checked, and
        a copy that comes back not private is deleted at once and the whole sync stops."""
        code, body = self.call("POST", "/user/repos", {"name": name, "private": True, "description": about})
        if code != 201:
            raise RuntimeError(f"the forge refused to create {name} ({code})" if code else
                               f"the forge did not answer when it was asked to make {name}; the next sync looks first "
                               "whether it is there")
        if body.get("private") is not True:
            dcode, _ = self.call("DELETE", f"/repos/{self.user}/{urllib.parse.quote(name)}")
            raise HardStop(f"the forge made the copy {name} without 'private'"      # M266 (G3.20): as the forge answered
                           + ("; it was deleted at once, and the sync stopped. " if dcode == 204 else
                              f", and did not say that it deleted it (it answered {dcode or 'nothing'}), so the copy may "
                              "still be in your forge, open to who can reach it; the sync stopped. First delete that "
                              "copy yourself, on its own page in Gitea. ")
                           + "Nothing else was copied. Open an issue with this line; the "
                           "timer tries again at its next run, and stops the same way if the forge does the same.")
        self.no_actions(name)
        return body

    def no_actions(self, name):
        self.call("PATCH", f"/repos/{self.user}/{urllib.parse.quote(name)}", {"has_actions": False})

    def git_env(self):
        hdr = "Authorization: Basic " + base64.b64encode(f"{self.user}:{self.key}".encode()).decode()
        return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"http.{self.base}/.extraheader", "GIT_CONFIG_VALUE_0": hdr}


def github_env(key):
    """G3.4: the key travels only in the environment of the one git process that fetches from GitHub."""
    hdr = "Authorization: Basic " + base64.b64encode(f"x-access-token:{key}".encode()).decode()
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"http.{github_git()}/.extraheader", "GIT_CONFIG_VALUE_0": hdr}


def road(url):
    """The skill's own road to GitHub, held against a person's git settings (row M74): git takes the longest
    url.<...>.insteadOf that matches, so one that names this repository's whole address and maps it to itself
    keeps a line like url."git@github.com:".insteadOf "https://github.com/" from sending the fetch over ssh with
    the person's own ssh key; and no transport but GitHub's own scheme is allowed at all."""
    scheme = urllib.parse.urlsplit(url).scheme
    return ["-c", f"url.{url}.insteadOf={url}", "-c", "protocol.allow=never", "-c", f"protocol.{scheme}.allow=always"]


THIS_COMPUTER = "127.0.0.1,localhost"


# M550: the most git is given to hold of one push on a Mac (see push_opts): 2 GB.
MAC_PUSH_BUFFER = 2 ** 31


def push_opts():
    """M550 (G4.44): what git takes before the word push. Apple's git 2.39.3 with macOS's own curl 8.7.1 sends only
    the first 4 bytes of a push larger than http.postBuffer, 1 MiB where nothing is set (seen on macOS 13.7.8), so no
    project above that was copied. A push that fits goes whole. Set for the one command, never in the person's git
    settings, and on a Mac alone. The memory follows what is sent, not this number (measured on that Mac: the program
    that sends held 6 MiB for a 3 MiB push with it)."""
    return ["-c", f"http.postBuffer={MAC_PUSH_BUFFER}"] if system()[0] == "darwin" else []


def typed_git():
    """M550: "git", as a printed line that pushes begins it: on a Mac with the room push_opts gives, or the line the
    person types fails there as the mirror's own push did."""
    return " ".join(["git", *push_opts()])


def broke_off(why):
    """M550: where git broke a push off in the sending, its own words give no reason and no step. On a Mac, where one
    cause is known, both are said."""
    if "hung up unexpectedly" not in why or system()[0] != "darwin":
        return why
    return (why + ". On a Mac, Apple's git can break off a push like this where it is larger than 2 GB: run sync again, "
            "and type status: it says whether the forge answers. If it comes back for this project, copy that one "
            "yourself with git clone --mirror and report it (README, Report a problem)")


def forge_call(forge, cache, *args, env=None, timeout=GIT_TIMEOUT):
    """Every git call that names the skill's own forge's address goes through here, and only here (row M76): the
    forge is on this computer, so no proxy of the person's is asked to reach it: no_proxy names this computer, and
    git and git-lfs both keep to it, for a proxy in git's settings and one in the environment alike; the forge's
    key only in this one process's environment."""
    if door(forge.p, forge.port) != "mine":      # G8.7: the key and a copy go only to our own forge; on "none"
        return subprocess.CompletedProcess(       # nothing is sent (F1): git's own no-answer shape, nothing run
            ["git"] + list(args), 128, "",
            f"fatal: unable to access 'http://127.0.0.1:{forge.port}/': nothing listens on 127.0.0.1:{forge.port}")
    e = dict(forge.git_env(), **(env or {}))
    e.update(no_proxy=THIS_COMPUTER, NO_PROXY=THIS_COMPUTER)     # the call reaches only this computer
    if args[:1] == ("push",):                                    # M550: every push of ours into the forge
        args = (*push_opts(), *args)
    return git(cache, *args, env=e, timeout=timeout)


def forge_lfs(forge, cache, name, *args, **kw):
    """M502 (G4.36): every git lfs that reads this copy's large files from the forge or puts them there. A project can name another
    server for them, in its own .lfsconfig, and git lfs then goes there for every remote: the files went past the forge, and the copy was
    called whole without them. What a command line says goes before that file."""
    at = f"{forge.base}/{forge.user}/{name}.git/info/lfs"
    return forge_call(forge, cache, "-c", f"lfs.url={at}", "-c", f"lfs.pushurl={at}", "lfs", *args, **kw)


def forge_opener():
    """The one opener for the skill's own forge: no proxy of the person's (row M76), and no redirect followed (C7)."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


def as_anyone(url, *args):
    """M534: with no key, GitHub is asked as anyone asks it. git() asks no credential helper; but a login that the person wrote into
    their git settings as a header (http.<...>.extraHeader), or into ~/.netrc, git would send along by itself, and so fetch a private
    project with it. For this very address, the longest there is, the person's header lines are emptied and no Authorization is sent.
    Git LFS reads ~/.netrc itself, and only after GitHub refused it once without: its fetch follows one of git's own that needed none."""
    none = ["-c", f"http.{url}.extraHeader="]
    return [*none, *(["-c", none[1] + "Authorization:"] if args[0] != "lfs" else [])] if args[0] in ("ls-remote", "fetch", "lfs") else []


def github_call(cache, url, *args, key=None, timeout=GIT_TIMEOUT):
    """Every git call that names GitHub's address goes through here, and only here (row M74): the road held to the
    project's own full address, no transport but its scheme, and the key, when there is one, only in this one
    process's environment and only for that address (G3.4)."""
    return git(cache, *([] if key else as_anyone(url, *args)), *args, env=github_env(key) if key else None, timeout=timeout, via=url)


def address_read(cache, url):
    """What git will really use for the remote `github`, read before any fetch: (True, None) when it is the address
    the skill set; (False, where) when the person's git settings send it elsewhere; (None, why) when it could not be
    read. Nothing is fetched on the second or the third."""
    r = github_call(cache, url, "remote", "get-url", "github")
    got = r.stdout.strip()
    if r.returncode != 0 or not got:
        return None, git_reason(r.stderr) or f"git answered {r.returncode}"
    return (True, None) if got == url else (False, where_to(got))


def where_to(url):
    """Only the scheme and the host of an address git was sent to, never a name, a path or a credential in it."""
    s = urllib.parse.urlsplit(url)
    if s.scheme and s.hostname:
        return f"{s.scheme}://{s.hostname}"
    m = re.match(r"^(?:[^@/:]+@)?([^:/]+):", url)
    return f"an ssh address on {m.group(1)}" if m else "another address"


def forge_refusal(text):
    """M120: why the forge refused a push, in its own words: its error lines and the first refused ref's reason
    (seen from Gitea 28.4.0: "Internal Server Error (no message for end users)", "pre-receive hook declined")."""
    ls = [x.strip() for x in shown_lines(text)]
    said = [re.sub(r"^remote:\s*(error:|fatal:)\s*", "", x) for x in ls if re.match(r"^remote:\s*(error:|fatal:)", x)]
    said = [x.strip() for x in said if x.strip()]
    # The refused ref's reason is read from the line as it came (the shown line can end in the sentence about a ?),
    # then shown on its own.
    refused = next((x.strip() for x in program_lines(text) if x.strip().startswith("! [remote rejected]")), "")
    why = re.search(r"\(([^()]*)\)\s*$", refused)
    words = said[:2] + ([shown_line(why.group(1))] if why else [])
    return redact("; ".join(words)) if words else git_reason(text)


def git_reason(text):
    """Why git failed, in its own words: its first fatal or error line (its last line can be the tail of a
    sentence), with anything that looks like a credential hidden."""
    lines = [x.strip() for x in shown_lines(text)]
    first = next((x for x in lines if x.startswith(("fatal:", "error:"))), lines[-1] if lines else "")
    return redact(first)


def git(cache, *args, env=None, timeout=GIT_TIMEOUT, via=None):
    """Every git the skill runs: no prompt, no redirect, no credential helper, and no hook of the person's (row M76:
    a core.hooksPath in the person's git config ran their hooks inside the skill's own caches); `via` holds the road
    to GitHub (github_call); the road to the skill's own forge is forge_call's."""
    e = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1")
    for k in [k for k in e if k.startswith("GIT_CONFIG_")]:
        e.pop(k)
    e.update(env or {})
    cmd = ["git", "-c", "http.followRedirects=false", "-c", "credential.helper=", "-c", f"core.hooksPath={os.devnull}"]
    cmd += road(via) if via else []
    if cache:
        cmd += ["--git-dir", cache]
    return run(cmd + list(args), env=e, timeout=timeout)


def has_git_lfs():
    try:
        return run(["git", "lfs", "version"], timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def lfs_in_history(repo):
    """M499 (G7.40): does any .gitattributes, in any folder of any commit, say that files are kept with Git LFS? `git lfs track` typed in a
    folder writes the line there, and a project that has no large files any more still has them in its older commits. git goes
    through the changes of these files alone, so it is quick (0.4 s of work for 32,000 commits). None where a read failed."""
    out = git(repo, "-c", "log.showRoot=true", "log", "--all", "--full-history", "-m", "--format=", "--raw", "--no-abbrev", "--no-renames", "-z", "--",
              ":(glob)**/.gitattributes")
    if out.returncode != 0:
        return None
    for oid in sorted(set(re.findall(r":\d+ 1[02]0\d+ [0-9a-f]+ ([0-9a-f]+) [A-Z]\0", out.stdout))):
        got = git(repo, "cat-file", "blob", oid)
        if got.returncode != 0:
            return None
        if "filter=lfs" in got.stdout:
            return True
    return False


def uses_lfs(cache):
    """Does any branch or tag say, in a .gitattributes, that files are kept with Git LFS? The top one of each tip is read first, then
    every other one of its history. Decided on the file's bytes; a read that fails answers None, never no (M120: an error is
    never an absence)."""
    refs = git(cache, "for-each-ref", "--format=%(objecttype) %(*objecttype) %(refname)", "refs/heads", "refs/tags")
    if refs.returncode != 0:
        return None
    for line in lines_of(refs.stdout):
        kind, peeled, ref = line.split(" ", 2)
        kind = peeled or kind
        if kind == "tag":                              # a tag of a tag: what it comes to at the end
            out = git(cache, "cat-file", "-t", ref + "^{}")
            if out.returncode != 0:
                return None
            kind = out.stdout.strip()
        if kind not in ("commit", "tree"):
            continue                                   # a tag at a file (a blob): by its kind, no top .gitattributes
        there = git(cache, "ls-tree", "--name-only", ref, ".gitattributes")
        if there.returncode != 0:
            return None
        if not there.stdout.strip():
            continue                                   # this tip has no top .gitattributes
        out = git(cache, "cat-file", "blob", f"{ref}:.gitattributes")
        if out.returncode != 0:
            return None
        if "filter=lfs" in out.stdout:
            return True
    return lfs_in_history(cache)


def refs_of(cache):
    """The branches and tags as written down in the state (written(): one form under any language)."""
    return {written(r): s for r, s in refs_under(cache, "refs/heads", "refs/tags").items()}


def place_copy(forge, rec, full, gid, report, keep=None, listed=None, others=()):
    """Find this GitHub repository's copy by the forge id kept for it, follow a rename, and move aside any other
    copy that sits under the name it should have. Returns the copy's current forge record. M358 (G3.23): a copy of this
    same project that the state has no id for (a sync stopped before it wrote that down) is taken up as its copy, where
    that can lose nothing (ours_again). `keep` writes the state down the moment the id is known, before any push;
    `listed` is what GitHub holds now, `others` the forge ids of every other project in the state."""
    want = copy_name(full)
    cur = forge.by_id(rec["forge_id"]) if rec.get("forge_id") else None
    if cur and cur.get("name") != want:
        other = forge.by_name(want)
        if other and other["id"] != cur["id"]:
            report.append(f"{want}: another copy held this name; it was moved aside to {move_aside(forge, other, want)}")
        if forge.rename(cur["id"], cur["name"], want):
            report.append(f"{full}: renamed on GitHub; its copy {cur['name']} is now {want}")
            cur = forge.by_id(cur["id"])
    if not cur:
        other = forge.by_name(want)
        if other and ours_again(forge, other, gid, listed, others):
            extra = forge.by_name(f"{want}--was-{gid}")       # what 0.1.3 and earlier left after such a stop
            cur = other
            forge.no_actions(want)
            report.append(f"{full}: its copy {want} was in your forge already, and not in this skill's record (as after a "
                          "sync that was stopped part-way); it was taken up, and goes on as this project's copy")
            if extra:
                report.append(f"{full}: {extra['name']} in your forge is another copy of this project, left by an earlier "
                              f"sync; this skill does not use it and never deletes it. {look_first(forge, extra)}")
        else:
            if other:
                aside = move_aside(forge, other, want)
                report.append(f"{want}: another copy held this name; it was moved aside to {aside}")
            cur = forge.create(want, f"Copy of github.com/{full} (GitHub id {gid}), kept by Windstorm Mirror for GitHub")
        rec["forge_id"] = cur["id"]
        if keep:
            keep()
    return cur


def ours_again(forge, other, gid, listed, others):
    """M358: whether the copy under this project's name, which its record does not know, may be taken up. Only where
    nothing can be lost by it: its own words name this same GitHub id, it is private, no other project's record has it,
    and it is empty or every branch and tag in it is in GitHub's list at the same commit. Any other is moved aside whole,
    with what only it holds (a branch GitHub no longer has, an old commit, a kept/ name)."""
    if gid_of(other) != str(gid) or other.get("private") is not True or other["id"] in others or listed is None:
        return False
    held = forge_refs_of(forge, other["name"])
    if held is None:
        raise CouldNotRead(f"what the copy {other['name']} holds could not be read from the forge")
    return all(listed.get(written(r)) == s for r, s in held.items())


def look_first(forge, copy, holds_a_name=False):
    """The step for a copy no project's record uses (M358): what it holds is said before anyone deletes it, from a read of its
    branches and tags and never from the forge's own note `empty`. `holds_a_name`: another name is a way out too."""
    held = forge_refs_of(forge, copy["name"])
    if held is None:
        return ("What it holds could not be read: look at it on its own page in Gitea before you delete anything"
                + (", or give it another name" if holds_a_name else ""))
    if not held:
        return "It is empty: you can delete it on its own page in Gitea"
    return ("It is not empty, and may hold a branch or a commit that is nowhere else: look at it on its own page in Gitea, "
            "and delete it there only if you need nothing in it" + (", else give it another name" if holds_a_name else ""))


def move_aside(forge, other, want):
    """The name a copy that held `want` has now. M358: believed only when the forge is read back; where it did not move,
    the project's problem line says what stands in the way and the one next step."""
    aside = f"{want}--was-{gid_of(other)}"
    forge.rename(other["id"], other["name"], aside)
    now = forge.by_id(other["id"])
    if now and now.get("name") == aside:
        return aside
    there = forge.by_name(aside)
    raise RuntimeError(f"another copy holds its name {want} in your forge and was not moved aside" + (
        "; the next sync tries again" if not there else
        f", because {aside} is there already. {look_first(forge, there, True)}; the next sync then goes on"))


def gid_of(forge_repo):
    m = re.search(r"GitHub id (\d+)", forge_repo.get("description") or "")
    return m.group(1) if m else f"forge{forge_repo['id']}"


def twice(step):
    """Run one git step with its time limit; on a failure or a timeout, once more. None when the last try timed out."""
    out = None
    for _ in (1, 2):
        try:
            out = step()
        except subprocess.TimeoutExpired:
            out = None
        if out is not None and out.returncode == 0:
            return out
    return out


def refs_under(cache, *prefixes):
    """{name: its commit} as git lists them, or NamesUnread where git did not end well, also after it gave a part of the
    list. M307: an empty or a shorter list would be read as names that are gone, and the push takes those away."""
    out = git(cache, "for-each-ref", "--format=%(objectname) %(refname)", *prefixes)
    if out.returncode != 0:
        raise NamesUnread("its branches and tags could not be read on this computer (git's words: "
                          f"{last_line(out.stderr) or f'none; it ended with {out.returncode}'})")
    return {r: s for s, r in (line.split(" ", 1) for line in lines_of(out.stdout))}


def in_the_way(name, others, fold=True):
    """M387: which of `others` git cannot hold beside this name: one of them is a folder in the other's path (`feature` and
    `feature/x`), or, where the disk folds letter case (`fold`), the two are one file (`Dev` and `dev`)."""
    def form(x):
        return x.casefold() if fold else x
    me = form(name)
    return sorted(x for x in others if x != name and (
        form(x) == me or me.startswith(form(x) + "/") or form(x).startswith(me + "/")))


def keep_before_moving(cache, report, full, listed=None, deletes=True, shown=None):
    """G5.1: before a branch or tag of the copy moves backwards, is rewritten or is deleted, keep its old commit
    under kept/<date>/<name> (a tag under kept/<date>/tags/<name>). For a tag, its old commit is the commit it
    pointed at, through any tag objects (M126): an annotated tag's own message is not kept. A tag that pointed at no
    commit (a file or a tree) cannot be kept as a branch, and its line says so. M302: `listed` is the last list read from
    GitHub that the copy was made whole by (the state's); GitHub is said to have changed a name only where that list held
    it at the commit that goes, or the list the last sync read (`shown`), whole or not. Returns the new kept refs, or None on
    a failure."""
    now = refs_under(cache, "refs/heads", "refs/tags")
    held = refs_under(cache, "refs/forge/heads", "refs/forge/tags")
    kept = set(refs_under(cache, "refs/kept"))
    day = time.strftime("%Y-%m-%d", time.gmtime())
    made = []
    for ref, old in sorted(held.items()):
        name = ref[len("refs/forge/"):]                       # heads/<b> or tags/<t>
        if name.startswith("heads/kept/"):
            continue
        new = now.get("refs/" + name)
        if new == old or not new and not deletes:              # M392: what is not deleted now needs no kept name yet
            continue
        if new and name.startswith("heads/") and git(cache, "merge-base", "--is-ancestor", old, new).returncode == 0:
            continue                                           # moved forward: nothing is lost
        short = name[len("heads/"):] if name.startswith("heads/") else name
        aside = ASIDE.fullmatch(short) if not new else None
        if aside and old.startswith(aside.group(1)):           # the copy's own name for GitHub's `kept`, moved out of the way
            name, short = "heads/kept", "kept"
        what = "deleted" if not new else ("moved" if name.startswith("tags/") else "rewritten or moved back")
        keep = old
        if name.startswith("tags/"):                           # M126: the commit under any tag objects
            peeled = git(cache, "rev-parse", "--verify", "-q", old + "^{}")
            kind = git(cache, "cat-file", "-t", peeled.stdout.strip()) if peeled.returncode == 0 else peeled
            if kind.returncode != 0:
                return None                                    # a read that failed is never taken for a no (G5.4)
            if kind.stdout.strip() != "commit":
                at = {"blob": "a file", "tree": "a folder (a tree)"}.get(kind.stdout.strip(), kind.stdout.strip())
                said, note = shown_one(short)
                report.append(TAG_NOT_KEPT.format(full=full, short=said, what=what, at=at) + note)
                continue
            keep = peeled.stdout.strip()
        dest, n, folder = f"refs/kept/{day}/{short}", 1, ""
        if any(f"refs/kept/{day}/".startswith(r.casefold() + "/") for r in kept):
            return None                                        # M387: it stands in the place of the day's folder, so no name fits today
        while True:
            at = git(cache, "rev-parse", "--verify", "-q", dest)
            if at.returncode not in (0, 1):                    # 1: not there; else unread, and a kept ref may stand there
                return None
            have = at.stdout.strip()
            beside = in_the_way(dest, kept - {dest})            # M387: feature/x kept today beside feature, or dev beside Dev
            if not beside and (not have or have == keep):
                break
            n += 1
            folder = f"{n}/" if beside else folder
            dest = f"refs/kept/{day}/{folder}{short}" + ("" if beside else f"-{n}")
        kept.add(dest)
        if git(cache, "update-ref", dest, keep, have).returncode != 0:     # git itself refuses where another stands there
            return None
        said, note = shown_one(short)
        at, more = shown_one(dest[len("refs/kept/"):])
        if old in ((listed or {}).get(written("refs/" + name)), (shown or {}).get(written("refs/" + name))):
            report.append(f"{full}: {said} was {what} on GitHub; its old commit is kept as kept/{at}" + (note or more))
        else:
            report.append(NOT_GITHUBS.format(full=full, short=said, kept=at, note=note or more))
        made.append(dest)
    return made


def kept_since(ref):
    """The first moment of the day in the name of a kept ref; None where it is not formed as one, and False where no calendar
    has that day (M444): such a name is someone else's."""
    m = re.match(r"refs/kept/(\d{4}-\d{2}-\d{2})/", ref)
    try:
        return calendar.timegm(time.strptime(m.group(1), "%Y-%m-%d")) if m else None
    except ValueError:
        return False


def drop_old_kept(cache, days):
    """G5.2: kept refs older than the kept period are dropped. With the period left at its default, a kept ref
    that is the only ref reaching its commit stays.
    M442: a branch or tag of GitHub's reaches it only where the copy has that name already, at a commit that reaches it too: one
    that is still to come can have to wait for another to go (push_into), and the forge can refuse it then, or a sync can end."""
    chosen = isinstance(days, (int, float)) and not isinstance(days, bool) and days >= 0
    limit = time.time() - (days if chosen else KEPT_DAYS) * 86400
    dropped = []
    for ref, sha in sorted(refs_under(cache, "refs/kept").items()):
        since = kept_since(ref)
        if since is None or since is False or since + 86400 > limit:
            continue
        if not chosen:
            others = git(cache, "for-each-ref", "--contains", sha, "--format=%(refname)", "refs/heads", "refs/tags",
                         "refs/forge/heads", "refs/forge/tags", "refs/kept").stdout
            others = set(lines_of(others)) - {ref}
            if not any(r.startswith("refs/kept") or "refs/forge/" + r[len("refs/"):] in others for r in others):
                continue                                       # the only way to its commit: it stays
        if git(cache, "update-ref", "-d", ref, sha).returncode == 0:
            dropped.append(ref)
    return dropped


def written(name):
    """M120: a name as run() read it, in the one form the state holds under any language: its bytes decoded as UTF-8
    with each byte that is not UTF-8 kept as a stand-in character. The same as the name on a UTF-8 language; so a
    status in the person's language reads what a sync in the service's language wrote down as the same names."""
    return os.fsencode(name).decode("utf-8", "surrogateescape")


def as_read(name):
    """The other way round: a name from an answer in JSON, in the form run() reads the same name from git (M392)."""
    return os.fsdecode(name.encode("utf-8", "surrogateescape"))


def not_text(name):
    """M120: a name (as run() read it) whose bytes are not UTF-8. The forge cannot hold one (seen: Gitea 28.4.0's
    pre-receive hook declined the whole atomic push), so it is left out."""
    return written_not_text(written(name))


def written_not_text(name):
    """The same for a name in the state's form."""
    return any("\udc80" <= c <= "\udcff" for c in name)


BACKTICK, DOLLAR_PAREN = chr(96), "$" + chr(40)               # spelled so, as no string the tool prints holds them


def shows_as_is(name):
    """A name (the state's form) this tool prints as it is: every character printable, no stand-in for a byte, and
    no backtick or dollar-parenthesis (family rule 31(B): a line relayed through a shell runs nothing, and names on
    GitHub are chosen by whoever can push there)."""
    return shown_as_is(name) == name


def shown_as_is(name):
    """The name as this tool prints it: each character that cannot be shown as it is, each backtick, and both
    characters of each dollar-parenthesis put as a ?. Only the printed form; the name itself is stored, copied and
    pushed as it is."""
    out = "".join(c if c.isprintable() and not "\udc80" <= c <= "\udcff" and c != BACKTICK else "?" for c in name)
    return out.replace(DOLLAR_PAREN, "??")


SHOWN_CHANGED = "a ? stands for each character this tool does not print as it is"


def shown_names(names, first=5):
    """Names for a line a person reads (family rule 31(B)): the first few through shown_as_is, the rest counted, and
    the line says when a shown name is not the name itself. Only for the eyes: nothing that decides reads it, and two
    names that show the same stay two."""
    shown = [shown_as_is(n) for n in names]
    out = ", ".join(shown[:first]) + (f" and {len(shown) - first} more" if len(shown) > first else "")
    return out + ("; " + SHOWN_CHANGED if shown[:first] != list(names[:first]) else "")


def shown_one(name):
    """One name for a line a person reads, with the same words when what is shown is not the name itself."""
    return shown_as_is(name), ("" if shows_as_is(name) else f" ({SHOWN_CHANGED})")


def forge_folder(p, forge, name):
    """The folder in which the forge keeps one copy (stock Gitea: data/gitea-repositories/<owner>/<name>.git, each
    in lower case), read from the disk; "" when it is not there."""
    root = os.path.join(p["forge"], "data", "gitea-repositories", forge.user.lower())
    path = os.path.join(root, name.lower() + ".git")
    return path if os.path.isfile(os.path.join(path, "HEAD")) else ""


def not_text_line(refs):
    """The words for a copy without the names the forge cannot hold (refs as git gave them)."""
    shown = [r[len("refs/heads/"):] if r.startswith("refs/heads/") else "tag " + r[len("refs/tags/"):]
             for r in sorted(refs)]
    return NOT_TEXT.format(n=len(shown), names=shown_names(shown))


def github_listing(cache, url, key, limit):
    """M123: GitHub's own list of the branches and tags the fetch asks for (FETCH_SPEC takes these two and nothing
    else), by its bytes in the state's one form; {} for a project with none (read, and none); None when it could
    not be read, which is never taken as none; and the words for why, when it could not be."""
    out = twice(lambda: github_call(cache, url, "ls-remote", "--heads", "--tags", "github", key=key, timeout=limit))
    if out is None:
        return None, f"it took longer than {limit} s, and so did the retry"
    if out.returncode != 0:
        return None, git_reason(out.stderr).replace(key, "<the key>") if key else git_reason(out.stderr)
    got = {}
    for line in lines_of(out.stdout):
        sha, tab, ref = line.partition("\t")
        if not tab or not sha or ref.endswith("^{}") or not ref.startswith(("refs/heads/", "refs/tags/")):
            continue
        got[written(ref)] = sha
    return got, ""


def not_as_listed(held, first, second):
    """M123: (wrong, seen). wrong: each name whose value in held (the cache, or the forge) is neither the first
    listing's nor the second's (None: not read), with why; a name that moved or went on GitHub between the two
    listings matches one of them. seen: what GitHub showed, per name the listing held agrees with."""
    last = second if second is not None else first
    wrong, seen = [], {}
    for ref in sorted(set(held) | set(first) | set(last)):
        if held.get(ref) in (first.get(ref), last.get(ref)):
            if ref in held:
                seen[ref] = held[ref]
        else:
            wrong.append((ref, "missing" if ref not in held else "not on GitHub" if ref not in last
                          else "at another commit"))
    return wrong, seen


def not_as_listed_line(wrong, words=NOT_AS_LISTED):
    """The words for names the copy would not hold (or, after the push, does not hold) as GitHub lists them, at
    most five shown."""
    shown = [(r[len("refs/heads/"):] if r.startswith("refs/heads/") else "tag " + r[len("refs/tags/"):]) + ": " + why
             for r, why in wrong]
    return words.format(n=len(shown), names=shown_names(shown))


def kept_of_both(cache):
    """M500 (G5.16): the old commits the copy in the forge keeps come into the tool's own git copy, and none that is only here goes: a
    copy that was deleted in the forge, or lost them, is no word that they may go. Only drop_old_kept takes one away. The names
    the forge did not show, or None where git did not take one. Two commits under one name are both kept. A name without a day's folder is
    a person's own, made in the forge: it goes as they have it there."""
    mine = refs_under(cache, "refs/kept")
    there = {"refs/" + r[len("refs/forge/heads/"):]: s for r, s in refs_under(cache, "refs/forge/heads/kept/").items()}
    for r in [r for r in mine if not kept_since(r) and there.get(r) != mine[r]] if refs_under(cache, "refs/forge/heads") else []:
        if git(cache, "update-ref", "-d", r, mine.pop(r)).returncode != 0:
            return None
    for r, sha in sorted(there.items()):
        old, n, aside = mine.get(r), 2, r
        while old not in (None, sha) and (aside == r or {**there, **mine}.get(aside, old) != old):
            aside, n = f"{r}-{n}", n + 1
        for name, at in ((aside, old),) * (aside != r) + ((r, sha),) * (old != sha):
            if git(cache, "update-ref", name, at).returncode != 0:
                return None
    return sorted(set(mine) - set(there))


def kept_lacking(p, gid, held):
    """M500: the old commits the tool's own git copy of a project keeps, by name, that the forge does not show (`held`: its branches as
    just read). None of them where either could not be read: that is said elsewhere."""
    cache = os.path.join(p["cache"], gid + ".git")
    try:
        mine = refs_under(cache, "refs/kept") if held is not None and os.path.isdir(cache) else {}
    except NamesUnread:
        return []
    return [r[len("refs/"):] for r, s in sorted(mine.items()) if kept_since(r) and held.get("refs/heads/" + r[len("refs/"):]) != s]


def copy_lost(p, forge, gid, rec):
    """M500: whether the forge has no copy of this project any more, or one without an old commit the tool keeps, so that a project with
    nothing new on GitHub is copied all the same. A read that failed is no yes."""
    with contextlib.suppress(CouldNotRead):
        cur = forge.by_id(rec["forge_id"])
        return not cur or bool(kept_lacking(p, gid, {}) and kept_lacking(p, gid, forge_refs_of(forge, cur["name"])))
    return False


KEPT_NOT_THERE = ("{n} old commit(s) this tool keeps are not in the copy in your forge ({names}); the next sync puts them there from the "
                  "tool's own git history")
COPY_NOT_THERE = ("its copy is not in your forge any more; the next sync makes it again from GitHub and from the tool's own git history. To "
                  "have it now: ")


def send_large(forge, cache, name, limit, why):
    """M502 (G4.36): the project's large files go into the copy, and the forge is asked which of them it lacks. An old commit that is kept can
    need one that no branch or tag leads to, and `push --all` leaves those out: they go by their numbers. "" when the forge has them all;
    else what is said at every sync until it has them. `why`: what the fetch from GitHub said."""
    out = twice(lambda: forge_lfs(forge, cache, name, "push", "--all", "forge", timeout=limit))
    if out is None or out.returncode != 0:
        why = why or (f"the push of them took longer than {limit} s, and so did the retry" if out is None else "the forge did not take them: " + last_line(out.stderr))
    try:
        lacks = forge.lacks_large(cache, name)
        here = [x for x in lacks if os.path.isfile(os.path.join(cache, "lfs", "objects", x[:2], x[2:4], x))]
        for i in range(0, len(here), 100):
            twice(lambda: forge_lfs(forge, cache, name, "push", "--object-id", "forge", *here[i:i + 100], timeout=limit))
        lacks = forge.lacks_large(cache, name) if here else lacks
    except CouldNotRead as e:
        return f"whether it holds the large files could not be read: {e}"
    return f"{len(lacks)} large file(s) of this project are not in it" + (f" ({why})" if why else "") if lacks else ""


def push_specs(cache):
    """What one atomic push sends: every branch and tag as GitHub has it, every kept ref, and a delete for each
    branch, tag or kept ref the copy holds that is gone here (each one already kept, or dropped by G5.2)."""
    now = {r: s for r, s in refs_under(cache, "refs/heads", "refs/tags").items() if not not_text(r)}   # M120
    kept = refs_under(cache, "refs/kept")
    held = refs_under(cache, "refs/forge/heads", "refs/forge/tags")
    specs = [f"+{r}:{r}" for r in sorted(now)] + [f"+{r}:refs/heads/kept/{r[len('refs/kept/'):]}" for r in sorted(kept)]
    for ref in sorted(held):
        there = "refs/" + ref[len("refs/forge/"):]
        if there.startswith("refs/heads/kept/"):
            if "refs/kept/" + there[len("refs/heads/kept/"):] not in kept:
                specs.append(":" + there)
        elif there not in now:
            specs.append(":" + there)
    return specs


def disk_folds_case(p, forge, name):
    """M387: whether the disk under this copy takes `Dev` and `dev` for one name (a Mac's usual disk, Windows): its HEAD file,
    asked for by another case. A copy whose folder is not seen: what this system usually does."""
    folder = forge_folder(p, forge, name)
    return os.path.exists(os.path.join(folder, "head")) if folder else sys.platform in ("darwin", "win32")


ASIDE = re.compile(r"old-kept-([0-9a-f]{8})(?:-[0-9]+)?")


def room_for_kept(forge, cache, rec, name, held_by, fold, limit):
    """M392: a branch named `kept` that GitHub has no more. Git cannot hold the copy's kept/... names beside it, and it must not go
    before its commit is kept: so that commit takes a name of its own first and is read back, the copy's default moves there
    where it was that branch, and then `kept` goes. From there on it is a deleted branch as any other. Returns (why not, or "",
    the copy's default branch now)."""
    now, held = refs_under(cache, "refs/heads"), refs_under(cache, "refs/forge/heads")
    stands = [r[len("refs/forge/heads/"):] for r in held if (r.casefold() if fold else r) == "refs/forge/heads/kept"
              and "refs/heads/" + r[len("refs/forge/heads/"):] not in now]
    if not stands:
        return "", held_by
    was, sha = stands[0], held["refs/forge/heads/" + stands[0]]
    to, n = f"old-kept-{sha[:8]}", 1
    while "refs/heads/" + to in now or held.get("refs/forge/heads/" + to, sha) != sha or in_the_way(
            "refs/heads/" + to, set(now) | {"refs/heads/" + r[len("refs/forge/heads/"):] for r in held}, fold):
        n += 1
        to = f"old-kept-{sha[:8]}-{n}"

    def push(spec):
        out = twice(lambda: forge_call(forge, cache, "push", "--quiet", "forge", spec, timeout=limit))
        return "" if out is not None and out.returncode == 0 else (
            "the forge did not take a change" + (": " + (broke_off(forge_refusal(out.stderr)) or "it gave no reason") if out else " in time"))
    why = push(f"+{sha}:refs/heads/{to}")
    back = {} if why else forge_refs_of(forge, name)
    if not why and (back is None or back.get("refs/heads/" + to) != sha):
        why = "what the copy holds could not be read back"
    if not why and held_by == was:
        at = forge.by_id(rec["forge_id"])                       # contract C7: a call by name comes only after the read by id
        if not at or at.get("name") != name:
            why = "the copy's name could not be confirmed"
        elif not forge.set_default(name, to) or (forge.by_id(rec["forge_id"]) or {}).get("default_branch") != to:
            why = "the forge did not make another branch the copy's default branch"
        else:
            held_by = to
    why = why or push(":refs/heads/" + was)
    if not why:
        out = twice(lambda: forge_call(forge, cache, "fetch", "--quiet", "--prune", "--no-tags", "forge", timeout=limit))
        if out is None or out.returncode != 0:
            why = "what the copy holds could not be read back"
    return KEPT_IN_THE_WAY.format(name=was, why=why) if why else "", held_by


def default_stays(cache, held_by, wanted, fold):
    """M392: why the copy's default branch, which GitHub holds no more, must stay as it is for now; "" where it can go, or
    where it need not. Only GitHub's own answer in this sync names the next one, and it must be able to stand beside this one."""
    now = {r for r in refs_under(cache, "refs/heads") if not not_text(r)}
    old, new = f"refs/heads/{as_read(held_by)}", f"refs/heads/{as_read(wanted or '')}"
    if old in now or "refs/forge/heads/" + as_read(held_by) not in refs_under(cache, "refs/forge/heads"):
        return ""
    name, note = shown_one(wanted or "")
    if not wanted:
        return "GitHub's answer named no default branch"
    if new not in now:
        return f"GitHub's default branch, {name}{note}, is not among the branches it gave"
    if in_the_way(new, {old}, fold):
        return (f"GitHub's default branch is now {name}{note}, which git cannot hold beside it (one is a folder in the other's name, or "
                "they differ in letter case alone). To settle it, give that branch another name on GitHub")
    return ""


def push_into(p, forge, cache, rec, gh, held_by, name, moved, report, stays, fold, limit):
    """M392 and M387 (G5.12, G5.13): the push into the forge, in the order the forge can take it. One push held it all, all or
    nothing; Gitea deletes no default branch, and git holds no `feature` beside `feature/x`: one such delete held back every new
    commit, at every sync. Now what GitHub has and the kept commits go first, all or nothing; they are read back; the copy's
    default moves to GitHub's; and only then what GitHub deleted goes, and last the names that had to wait for that. A stop in
    between leaves more in the copy, never less, and the next sync goes on from it. Returns (what is not settled, or "", and why the copy does not open on GitHub's default, or "")."""
    specs = push_specs(cache)
    gone = [] if stays else [x[1:] for x in specs if x.startswith(":")]
    put = {x.split(":", 1)[1]: x for x in specs if not x.startswith(":")}
    there = {x[1:] for x in specs if x.startswith(":")}         # with `stays`, these stand in the way and stay
    waits = {x: w for x in put for w in [in_the_way(x, there, fold)] if w}
    here = refs_under(cache, "refs/heads", "refs/kept")         # M307: every read of names comes before the first push
    before = sorted({y[len("refs/heads/"):] for x, w in waits.items() if x.startswith("refs/heads/kept/") for y in w})
    if before:                                                  # nothing moves in a push that lacks an old commit to be kept
        return KEPT_IN_THE_WAY.format(name=shown_names(before), why="git cannot hold both"), ""

    def push(some):
        """"" when the forge took it, else why not."""
        out = twice(lambda: forge_call(forge, cache, "push", "--quiet", "--atomic", "forge", *some, timeout=limit))
        if out is None:
            return (f"the push into the forge took longer than {limit} s, and so did the retry; for a very large project, "
                    "raise git_timeout_s in settings.json")
        return "" if out.returncode == 0 else broke_off(forge_refusal(out.stderr)) or "it gave no reason"

    def names_of(refs):
        return shown_names([written(x)[len("refs/heads/"):] if x.startswith("refs/heads/") else "tag " + written(x)[len("refs/tags/"):]
                            for x in sorted(refs)])
    first = [put[x] for x in put if x not in waits]
    why = push(first) if first else ""
    if why:
        return (why if why.startswith("the push into") else
            "the push into the forge failed, so nothing in its copy was moved (the push is all or nothing): " + why), ""
    report.extend(moved)
    if stays:
        old, note = shown_one(held_by)
        return DEFAULT_STAYS.format(old=old + note, why=stays, rest=(
            f"; not copied, as the old names stand in their way: {names_of(waits)}" if waits else "") + (
            "; every other branch and tag is as GitHub has it" if any(not x.startswith("refs/heads/kept/") for x in put) else "")), ""
    wanted = gh.get("default_branch") or ""
    head, to = (f"refs/heads/{as_read(x)}" for x in (held_by, wanted))
    move = held_by != wanted and to in here
    if held_by != wanted and not move and any(r.startswith("refs/heads/") for r in here):
        report.append(f"{gh['full_name']}: " + (f"GitHub names {shown_one(wanted)[0]} as the default branch, and that is not among the branches "
                      "it gave" if wanted else "GitHub's answer named no default branch") + "; the branch its copy opens on stays as it is")
    if not gone and not move:                                   # the ordinary sync: nothing more is asked of the forge
        return "", ""
    # the default moves, and what GitHub deleted goes, only once the forge itself has shown that it holds what is needed for it
    back = forge_refs_of(forge, name)
    need = {"refs/heads/kept/" + r[len("refs/kept/"):]: s for r, s in here.items() if r.startswith("refs/kept/")}
    if head in gone:
        need[to] = here.get(to)
    lacks = None if back is None else [x for x, s in need.items() if not s or back.get(x) != s]
    not_yet = "the copy holds GitHub's new commits, and still holds what GitHub deleted; the next sync tries again: "
    if gone and (lacks is None or lacks):
        return not_yet + ("what the copy holds could not be read back" if lacks is None else f"the copy did not show {names_of(lacks)}"), ""

    def follow(back):
        """The copy opens on GitHub's default from here on: "" once the forge's own answer shows it, else why not."""
        if back is None or back.get(to) != here[to]:
            return "what the copy holds could not be read back" if back is None else f"the copy did not show {names_of([to])}"
        at = forge.by_id(rec["forge_id"])                       # contract C7: a call by name comes only after the read by id
        if not at or at.get("name") != name:
            return "the copy's name could not be confirmed before its default branch was moved"
        if not at.get("default_branch"):
            return "the branch the copy opens on now could not be read"
        if at["default_branch"] == wanted:                      # the forge took it itself, at the first push
            return ""
        done = forge.set_default(name, wanted) and (forge.by_id(rec["forge_id"]) or {}).get("default_branch") == wanted
        return "" if done else f"the forge did not make {names_of([to])} the copy's default branch"
    opens = follow(back) if move and to not in waits else ""
    if opens and head in gone:
        return not_yet + opens, ""

    def delete(some):
        """(what is still there, why): all in one push, and where the forge refuses that, each in its own."""
        why = push([":" + x for x in some]) if some else ""
        if not why or len(some) == 1:
            return (set(some) if why else set()), why
        left = {x: w for x in some for w in [push([":" + x])] if w}
        return set(left), next(iter(left.values()), "")
    way = sorted({w for x in waits.values() for w in x})
    left, why = delete(way)
    late = [put[x] for x, w in waits.items() if not left & set(w)]
    why_late = push(late) if late else ""
    more, why_more = delete([x for x in gone if x not in way])
    if why_late:
        return f"the forge did not take {names_of([x for x, w in waits.items() if not left & set(w)])}: {why_late}; the next sync tries again", opens
    if left or more:
        waiting = [x for x, w in waits.items() if left & set(w)]
        return (f"the forge did not delete {names_of(left | more)}, which GitHub deleted: {why or why_more}; "
                + (f"not copied, as that stands in the way: {names_of(waiting)}; " if waiting else "")
                + "every other branch and tag is as GitHub has it, and the next sync tries again"), opens
    if move and to in waits:                                    # GitHub's default had to wait for a deleted name's place
        opens = follow(forge_refs_of(forge, name))
    return "", opens


def copy_one(p, forge, key, rec, gh, report, limit=GIT_TIMEOUT, kept_days=None, keep=None, others=()):
    """Fetch one repository from GitHub (key in memory only) into its cache, then push it into the forge. `keep` writes
    the state down as soon as the copy's id in the forge is known (M358)."""
    gid = str(gh["id"])
    full = gh["full_name"]
    cache = os.path.join(p["cache"], gid + ".git")
    if not os.path.exists(cache):
        os.makedirs(p["cache"], mode=0o700, exist_ok=True)
        if git(None, "init", "-q", "--bare", cache).returncode != 0:
            return "the local cache could not be made"
        claim(cache, "tree:git")
    url = f"{github_git()}/{full}.git"
    github_call(cache, url, "config", "remote.github.url", url)
    git(cache, "config", "remote.github.pushurl", NO_PUSH)       # G5.3: a push to GitHub cannot even start
    for i, spec in enumerate(FETCH_SPEC):
        git(cache, "config", "--replace-all" if i == 0 else "--add", "remote.github.fetch", spec)
    fetched_from = now_utc()
    same, said = address_read(cache, url)
    if same is None:
        return ADDRESS_UNREAD.format(why=said)
    if not same:
        return REWRITTEN.format(where=said)
    first, why = github_listing(cache, url, key, limit)         # M123: GitHub's own list, read before the fetch
    if first is None:
        return LISTING_UNREAD.format(why=why)
    out = twice(lambda: github_call(cache, url, "fetch", "--prune", "--quiet", "github", key=key, timeout=limit))
    if out is None:
        return f"the fetch from GitHub took longer than {limit} s, and so did the retry"
    if out.returncode != 0:
        return "the fetch from GitHub failed: " + git_reason(out.stderr).replace(key or "\0", "<the key>")
    held = refs_of(cache)
    second, why = (None, "") if held == first else github_listing(cache, url, key, limit)   # a name may have moved
    if held != first and second is None:
        return LISTING_UNREAD.format(why=why)
    wrong, seen = not_as_listed(held, first, second)
    # G7.1: what GitHub showed, written down from GitHub's own list, never from the cache (M123)
    shown = rec.get("seen_refs")                # M302: the list the last sync read, whole or not
    rec.update(seen_refs=seen if not wrong else (second if second is not None else first), seen_at=now_utc())
    if wrong:                                  # M123: the forge is not given a set GitHub does not list
        return not_as_listed_line(wrong)
    lfs, large = None, ""                      # M502: why the copy lacks a large file, which never stops the rest of the project
    if not refs_of(cache):
        pass                                   # an empty repository has no large files to fetch or push
    elif has_git_lfs():
        out = twice(lambda: github_call(cache, url, "lfs", "fetch", "--all", "github", key=key, timeout=limit))
        if out is None:
            large = f"the fetch of them took longer than {limit} s, and so did the retry"
        elif out.returncode != 0:
            large = "GitHub did not give them: " + git_reason(out.stderr).replace(key or "\0", "<the key>")
        lfs = True
    else:
        said = uses_lfs(cache)
        if said is None:
            return LFS_UNREAD
        if said:
            lfs = False
    cur = place_copy(forge, rec, full, gid, report, keep, seen, others)
    # Read the copy's name by its id again just before the push, and never follow a redirect (contract C7).
    check = forge.by_id(rec["forge_id"])
    if not check or check.get("name") != copy_name(full):
        return "the copy's name could not be confirmed before the push"
    url = f"{forge.base}/{forge.user}/{check['name']}.git"
    # M307: with one of these not written, the fetch below brings a part of what the copy holds, and the rest is taken for gone
    if any(git(cache, *x).returncode != 0 for x in [("config", "remote.forge.url", url)] + [
            ("config", "--replace-all" if i == 0 else "--add", "remote.forge.fetch", spec) for i, spec in enumerate(FORGE_SPEC)]):
        return FORGE_SPEC_UNWRITTEN.format(file=shown_as_is(os.path.join(cache, "config")))
    # M125: --no-tags, so git does not follow tags and write the forge's tags back into the cache's refs/tags, where
    # the fetch from GitHub has just taken away every tag GitHub deleted. This fetch writes refs/forge/ and refs/kept/ only.
    out = twice(lambda: forge_call(forge, cache, "fetch", "--quiet", "--prune", "--no-tags", "forge", timeout=limit))
    if out is None or out.returncode != 0:
        return "what the copy holds now could not be read from the forge" + (
            "" if out is None else ": " + last_line(out.stderr))
    # M127 (due 0.1.1): a GitHub branch named kept/... shares its name with a kept ref of the copy once the copy holds
    # it, and git refuses a push with two sources for one name. Said in plain words, before anything is pushed.
    there = refs_under(cache, "refs/forge/heads")                 # the copy's names, as just read from the forge
    clash = sorted(r for r in refs_under(cache, "refs/heads")
                   if r.startswith("refs/heads/kept/") and "refs/forge/heads/" + r[len("refs/heads/"):] in there)
    if clash:
        return KEPT_CLASH.format(n=len(clash), names=shown_names([written(r)[len("refs/heads/"):] for r in clash]))
    lost = kept_of_both(cache)
    if lost is None:
        return "an old commit could not be kept, so the copy was not moved"
    held_by, fold = check.get("default_branch") or "", disk_folds_case(p, forge, check["name"])
    why, held_by = room_for_kept(forge, cache, rec, check["name"], held_by, fold, limit)
    if why:
        return why
    stays = default_stays(cache, held_by, gh.get("default_branch"), fold)
    moved = []                                  # M307: what is kept and why is said once the push has put it there
    if lost:                                    # M500: said by the one sync that puts them there
        moved.append(f"{full}: the copy in your forge did not hold {len(lost)} old commit(s) this tool keeps; put there from the "
                     f"tool's own git history: {shown_names([written(r)[len('refs/'):] for r in lost])}")
    kept = keep_before_moving(cache, moved, full, rec.get("refs"), deletes=not stays, shown=shown)
    if kept is None:
        return "an old commit could not be kept, so the copy was not moved"
    dropped = drop_old_kept(cache, kept_days)
    dayless = sorted(written(r) for r in refs_under(cache, "refs/kept") if kept_since(r) is False)      # M444: said once
    for r in dayless:
        if r not in (rec.get("kept_dayless") or []):
            at, more = shown_one(as_read(r)[len("refs/"):])
            report.append(f"{full}: {at}{more} in the copy has a day in its name that no calendar has, so it is no old commit the "
                          "skill kept; it stays as it is")
    if dayless or "kept_dayless" in rec:
        rec["kept_dayless"] = dayless
    named_kept = [r for r in refs_under(cache, "refs/heads") if (r.casefold() if fold else r) == "refs/heads/kept"]
    mine = set(refs_under(cache, "refs/kept"))
    if named_kept and mine:
        return KEPT_IS_A_BRANCH.format(name=shown_one(named_kept[0][len("refs/heads/"):])[0])
    clash = []                                  # the names kept just now count too: one name for two commits is never pushed
    for r in sorted(refs_under(cache, "refs/heads")):
        x = "refs/" + r[len("refs/heads/"):]
        if x.startswith("refs/kept/") and (x in mine or in_the_way(x, mine, fold)) or (
                fold and mine and not x.startswith("refs/kept/") and x.casefold().startswith("refs/kept/")):
            clash.append(r)
    if clash:
        return KEPT_CLASH.format(n=len(clash), names=shown_names([written(r)[len("refs/heads/"):] for r in clash]))
    if lfs:
        large = send_large(forge, cache, check["name"], limit, large)
    said, opens = push_into(p, forge, cache, rec, gh, held_by, check["name"], moved, report, stays, fold, limit)
    if said:
        return said + "".join(f"; also: {x}" for x in (opens, large) if x)
    if dropped:
        report.append(f"{full}: {len(dropped)} kept ref(s) older than the kept period were dropped")
    back = forge_refs_of(forge, check["name"])                    # M123: the copy is the forge; read it back
    if back is None:
        return "what the copy holds after the push could not be read from the forge, so it is not called whole"
    # Both sides leave out refs/heads/kept/: in the forge that is where the tool's own kept refs live, so a GitHub
    # branch named kept/... is checked in the cache (against GitHub's list, above), not here.
    back = {written(r): s for r, s in back.items() if not r.startswith("refs/heads/kept/")}
    want = {r: s for r, s in seen.items() if not written_not_text(r) and not r.startswith("refs/heads/kept/")}
    if back != want:
        return not_as_listed_line(not_as_listed(back, want, want)[0], FORGE_NOT_AS_LISTED)
    # M120: a name the forge cannot hold is a known limit of this copy, not a failed refresh (the owner's ruling,
    # 11-24): it goes the road lfs_missing goes, a flag said at every sync and in status.
    rec.update(full_name=full, forge_name=cur["name"] if cur else copy_name(full), refs=seen,
               last_good=now_utc(), fetched_from=fetched_from, pushed_at=gh.get("pushed_at"), problem="",
               lfs_missing=(lfs is False), left_out=sorted(r for r in seen if written_not_text(r)))
    # M392 and M502: said, and never in place of what was copied
    return "; also: ".join(([LARGE_LACKING.format(why=large)] if large else []) + ([OPENS_ELSEWHERE.format(why=opens)] if opens else []))


def cmd_config(args):
    p = paths()
    s = load_settings(p)
    had = ", ".join(s.get(args.what) or []) or "(none)"
    if args.clear and args.patterns:
        say(f"{args.what}: {had}")
        say(f"Nothing was changed: --clear empties the whole list, so it takes no pattern. To empty it, run config {args.what} --clear "
            f"alone; to set it, run config {args.what} with every pattern and without --clear.")
        return 2
    if not args.clear and not args.patterns:        # M451 (G3.30): a look at the list never empties it
        say(f"{args.what}: {had}")
        say(f"Nothing was changed. To set this list, name every pattern of it in one command, config {args.what} PATTERN ...: it "
            f"takes the place of the list above. To empty it: config {args.what} --clear")
        return 0
    if args.clear:
        s.pop(args.what, None)
    else:
        s[args.what] = list(args.patterns)
    write_file(p["settings"], json.dumps(s, indent=1) + "\n", 0o600)
    now = ", ".join(s.get(args.what) or []) or "(none)"
    say(f"{args.what}: {now}")
    if had not in ("(none)", now):
        say(f"It takes the place of the list before: {had}")
    return 0


UNINSTALL_WAIT = 600     # seconds uninstall waits for a running sync to end (rule 8: a lock is a wait)


def lock_holder(p):
    """The process that holds the sync lock, as its number, or 'unknown'."""
    try:
        with open(os.path.join(p["data"], "sync.lock"), encoding="utf-8") as f:
            return int(f.read().strip() or 0) or "unknown"
    except (OSError, ValueError):
        return "unknown"


_locks_taken = set()     # the lock files this very run made: its own number in one it did not make is an older lock's


class LockLeft(str):
    """M321 (G4.19): take_lock's why when it left alone what stands at the lock's place, which is no lock in the skill's
    form or is a file that could not be read: the command stops in these words and ends with `code`."""
    code = 2


class LockUnread(LockLeft):
    """M321: that file could not be read. It may be the lock of a sync that runs now, so nothing says that it is not."""
    code = 3


def lock_in_form(path):
    """M321 (G4.19): the sync's lock in the form take_lock writes it: a plain file that holds a process number, or
    nothing yet (a run cut between making it and writing it; after a power cut some file systems give zero bytes in
    place of the words). A file of other words is not it. One that cannot be read raises OSError."""
    with open(path, "rb") as f:
        data = f.read(65)
    return len(data) < 65 and re.fullmatch(rb"\s*\d*\s*|\0+", data) is not None


def not_a_lock(p):
    """M321 (G4.19): what stands at the sync lock's place that is not a lock in the form take_lock writes (a folder, a
    link, a file of other words), in words; the error when it is a file that could not be read, which is never said to
    be no lock; or None. The skill never removes any of them."""
    path = os.path.join(p["data"], "sync.lock")
    if not os.path.lexists(path):
        return None
    if os.path.islink(path):
        return "a link"
    if os.path.isdir(path):
        return "a folder"
    if not os.path.isfile(path):
        return None if not os.path.lexists(path) else "a thing that is no plain file"
    try:
        return None if lock_in_form(path) else "a file that is no lock the skill writes"
    except FileNotFoundError:                       # its own run let it go since the first look
        return None
    except OSError as e:
        return e


def lock_unread_step(p):
    """M321: the first step for a lock's file that could not be read: what shows the person what it is."""
    path = os.path.join(p["data"], "sync.lock")
    return (f"The one next step: ls -ld {shlex.quote(path)} shows" if shows_as_is(path) else
            "The one next step: a long listing of it (ls -ld) shows") + (" whose it is and who may read it; let your "
                                                                         "account read it, and")


def not_a_lock_stop(p, what):
    """M321: the words a command stops with when not_a_lock names something."""
    path = shown_as_is(os.path.join(p["data"], "sync.lock"))
    if isinstance(what, OSError):
        return LockUnread(f"{path} could not be read ({what.strerror or type(what).__name__}), so what it is is not known: "
                          "it was left alone and no sync started. It may be the lock of a sync that runs now. "
                          f"{lock_unread_step(p)} the skill tells what it is")
    return LockLeft(f"{path} is {what}, not the sync's lock, so it was not "
                    f"removed or written over. The one next step: move it out of {shown_as_is(p['data'])}, into a folder "
                    "of your own to keep it")


def take_lock(p):
    """(True, note) when this sync may run; (False, why) when another one is running; (None, why) when whether the
    process the lock names still runs could not be read (M209): then the lock stays, and why ends with the step."""
    path = os.path.join(p["data"], "sync.lock")
    os.makedirs(p["data"], mode=0o700, exist_ok=True)
    note = ""
    for _ in (1, 2):
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(fd, "w") as f:
                    f.write(str(os.getpid()))
                _locks_taken.add(path)
                claim(path)
            except OSError:                         # M282: a full disk: no half lock stays
                _locks_taken.discard(path)
                with contextlib.suppress(OSError):
                    os.remove(path)
                raise
            return True, note
        except FileExistsError:
            what = not_a_lock(p)
            if what:                                # M321 (G4.19): never removed, never written over
                return None, not_a_lock_stop(p, what)
            try:
                with open(path, encoding="utf-8") as f:
                    pid = int(f.read().strip() or 0)
            except (FileNotFoundError, ValueError):
                pid = 0
            except OSError as e:                    # M321: unread is not "gone"
                return None, not_a_lock_stop(p, e)
            if pid == os.getpid():                  # no other process has this number while this run lives
                whose, said = ("ours" if path in _locks_taken else "this run's number"), ""
            else:
                whose, said = process_state(pid) if pid > 0 else ("gone", "")
                if whose == "could not be read":
                    return None, (f"a lock names process {pid} as a running sync, and whether that process still runs "
                                  f"could not be read ({said}), so the lock stays and this one did not start. If no "
                                  f"process {pid} runs on this computer, remove {path}")
                if whose == "runs":
                    whose, said = lock_process(pid)
            if whose == "ours":
                if lock_run(p) not in ("", "sync"):         # M423: setup holds it for as long as it runs, a backup too
                    return False, f"{lock_run_said(p)}; this one did not start"
                return False, f"another sync is running (process {pid}); this one did not start"
            if whose == "could not be read":
                return None, (f"a lock names process {pid} as a running sync, and what that process is could not be read "
                              f"({said}), so the lock stays and this one did not start (ps -p {pid} -o args= shows what it "
                              f"is: if it is not a Python running mirror.py, remove {path})")
            note = (f"a lock left by a sync that is gone (process {pid or 'unknown'}"
                    + {"another": ", a number another program has now",
                       "this run's number": ", the number this run itself has now"}.get(whose, "") + ") was taken over")
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
    return False, "the lock could not be taken"


OTHERS = "another account's"     # process_state's word beside "runs", on Linux and macOS


def skill_run(args, exe=""):
    """M275 (G4.14): the words after mirror.py when this command line is a Python interpreter that runs mirror.py, else
    None: an editor or a pager that was given the file names it too, and runs nothing of it. args: a list (Linux, exact)
    or the one line ps prints (macOS), with the interpreter's path as ps named it; a path in that line can hold spaces,
    so the script is read up to the first word that ends in .py."""
    python = r"(?is)(?:.*/)?[^/]*(?:python|pypy)[^/]*"
    line = isinstance(args, str)
    if line:
        head = exe if args.startswith(exe + " ") else (re.match(r"(?i)(?:.*?/)?[^/ ]*(?:python|pypy)[^/ ]*(?= )", args)
                                                       or re.match(r"\S*", args)).group()
        args = [exe, *args[len(head):].split()]
    if not args or not re.fullmatch(python, args[0]):
        return None
    i = 1
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        i += 1
        if a == "-":                                # a program read from standard input
            return None
        if a.startswith("--"):
            i += a == "--check-hash-based-pycs"
            continue
        end = re.search(r"[cmWX]", a)
        if end and end.group() in "cm":             # a command or a module: no script
            return None
        i += bool(end) and end.end() == len(a)      # -W and -X: their value is in the word, or is the next one
    rest = args[i:]
    if line and rest:
        script = (re.match(r".*?\.py(?= |$)", " ".join(rest)) or re.match(r"\S*", rest[0])).group()
        rest = [script, *" ".join(rest)[len(script):].split()]
    return rest[1:] if rest and os.path.basename(rest[0]) == "mirror.py" else None


def lock_process(pid):
    """M275 (G4.14): what the live process a sync lock names is, by its own command line: ("ours", ""), ("another", "")
    or ("could not be read", why). A number goes to another program once its process has ended, so the number alone
    never says that a sync runs. Another account's process is no run of this mirror's."""
    if sys.platform == "win32":                     # every command stops there before a lock is read (M208)
        return "ours", ""
    if process_state(pid) in (("gone", ""), ("runs", OTHERS)):     # it has just ended, or is another account's
        return "another", ""
    try:
        if system()[0] == "darwin":
            _uid, exe, args = mac_proc(pid)
            if not args:                            # an empty answer is no answer, never "another program"
                raise DoorUnread(False, "ps gave no command line")
        else:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                exe, args = "", f.read().decode("utf-8", "replace").split("\0")
    except (OSError, DoorUnread) as e:
        if process_state(pid)[0] == "gone":
            return "another", ""
        return "could not be read", opened_why(f"/proc/{pid}/cmdline", e) if isinstance(e, OSError) else "ps gave no answer"
    return ("another" if skill_run(args, exe) is None else "ours"), ""


def process_state(pid):
    """G4.3 (M209): whether a process runs, as the system answers it: ("runs" | "gone" | "could not be read", why).
    The process is sent no signal on any system. On Linux and macOS kill(2) with 0 in a signal's place sends none
    and only checks; on Windows Python's os.kill takes that 0 for Ctrl+C to the whole console (seen 2026-12-03 on
    GitHub's Windows runner), so there the system is asked for the process itself (windows_process)."""
    if sys.platform == "win32":
        return windows_process(pid)
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):         # a number larger than any process's is no process
        return "gone", ""
    except PermissionError:                             # it is there
        return "runs", OTHERS
    except OSError as e:
        return "could not be read", e.strerror or str(e)
    return "runs", ""


def windows_process(pid, kernel=None):
    """process_state's answer on Windows, from OpenProcess and a wait of no time on the process: a process that ended
    is signalled, one that runs is not (its exit code alone cannot tell: 259 is also "still active"). Refused for
    want of a right (5) is a process that is there; "the parameter is incorrect" (87) is Windows' word for a number
    no process has. Any other answer is could not be read. `kernel` stands in for kernel32 in a test."""
    import ctypes
    if pid > 0xFFFFFFFF:                                # Windows' process numbers are 32 bits: no process
        return "gone", ""
    if kernel is None:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        kernel.WaitForSingleObject.restype = ctypes.c_uint32
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel.last_error = ctypes.get_last_error
    handle = kernel.OpenProcess(0x00100000, 0, pid)     # SYNCHRONIZE: the right to wait on it, and no other
    if not handle:
        code = kernel.last_error()
        return {5: ("runs", ""), 87: ("gone", "")}.get(code, ("could not be read",
                                                              f"Windows' OpenProcess answered error {code}"))
    try:
        got = kernel.WaitForSingleObject(handle, 0)
    finally:
        kernel.CloseHandle(handle)
    return {0: ("gone", ""), 0x102: ("runs", "")}.get(got, ("could not be read",
                                                            f"Windows' WaitForSingleObject answered {got}"))


def drop_lock(p):
    path = os.path.join(p["data"], "sync.lock")
    _locks_taken.discard(path)
    try:
        with open(path, encoding="utf-8") as f:
            mine = f.read().strip() == str(os.getpid())
        if mine:
            os.remove(path)
    except OSError:
        pass


def command_of(pid):
    """The command of the skill's run with this number, read from its own command line; "" when it is gone, is no run of
    the skill or is this one, and None when it is there and could not be read."""
    if pid == "unknown" or pid == os.getpid():
        return ""
    try:
        _uid, exe, args = mac_proc(pid) if system()[0] == "darwin" else linux_proc(pid)
    except (OSError, DoorUnread):
        return "" if process_state(pid)[0] == "gone" else None
    return (skill_run(args, exe) or [""])[0] if args else ""


def lock_run(p):
    """M423 (G6.84): the command of the run of the skill that holds the sync's lock, read from its own command line
    ("setup", "sync", ...), or "" when it could not be read."""
    return command_of(lock_holder(p)) or ""


def lock_run_said(p):
    """M423: what holds the lock, in words: "a backup is running since 2:31 AM (process 77)"."""
    what, since = lock_run(p), ""
    with contextlib.suppress(OSError):
        since = " since " + local_time(stamp_of(os.stat(os.path.join(p["data"], "sync.lock")).st_mtime))
    if what == "go":                                # M449 (G6.86): it copies nothing; it ends with the person's answer
        return (f"the command go is open{since} in a terminal window of the person's, and ends with their answer there or when "
                f"that window is closed (process {lock_holder(p)})")
    what = {"": "another command of the mirror", "sync": "a sync"}.get(what, what)
    return f"{what} is running{since} (process {lock_holder(p)})"


def cmd_sync(args):
    p = paths()
    ok, note = take_lock(p)
    if getattr(args, "from_timer", False):          # M423: setup switches the timer on before its own end
        end = time.monotonic() + SETUP_WAIT + SETUP_LOCK_WAIT
        while ok is False and lock_run(p) == "setup" and time.monotonic() < end:
            time.sleep(0.5)
            ok, note = take_lock(p)
        if ok is False:                             # setup ended between the two looks
            ok, note = take_lock(p)
    if isinstance(note, LockLeft):                  # M321: a timed sync too: every turn stops until it is moved
        say(f"{note}; then run sync again.")
        return note.code
    if ok is None:
        say(f"Not now: {note}; then run sync again.")
        return 3
    if not ok:
        say(f"{note}. " + ("Run sync again when that has ended." if lock_run(p) == "go" else
                           "It ends by itself; wait for it, or run sync again when it has ended."))
        return 3
    try:
        if note:
            say(note)
        try:
            return sync(p, args)
        except DoorShut as e:
            unsaved = door_stopped(p, e)
            say(str(e))
            say_unsaved(unsaved)
            return 1
        finally:
            # M271: also after a sync that stopped, since what stopped it may be cured in the newer release
            if getattr(args, "from_timer", False) and not isinstance(sys.exc_info()[1], KeyboardInterrupt):
                after_timed_sync(p)
    finally:
        drop_lock(p)


def kept_step(p, e):
    """The one step for a kept file that could not be read (KeptUnread): the file is moved out of its
    folder, by the person, and what it held is chosen again or found again; never written over by the tool."""
    blocked = blocked_folder(e.path)
    if blocked:
        ours, why, step = folder_words(p, blocked)
        return (f"{blocked}" + ("" if ours else ", a folder above the skill's own,") + f" cannot be entered ({why}); "
                f"{step}; then run the same command again")
    d = os.path.dirname(e.path)
    move = f"move that file out of {d} (into a folder of your own, to keep it)"
    if e.path == p["settings"]:
        try:
            names = os.listdir(p["keys"])
        except OSError:             # not there, or could not be read: no owner is named, and the step still stands
            names = []
        owners = sorted(f[:-4] for f in names if f.endswith(".key") and OWNER_RE.match(f[:-4]))
        keys = "; ".join(own_command(p, "key", "set", o) for o in owners)
        return (f"{move}; then, if you had chosen what is copied, choose it again ({own_command(p, 'config', 'include')} "
                f"or {own_command(p, 'config', 'exclude')}), and run key set again for each owner whose key is kept "
                "here, pasting the key when it asks" + (f": {keys}" if keys else "") + ". Until then nothing is copied")
    if e.path == p["app_ini"]:
        st = load_json(p["state"], {})
        port = st.get("port") if isinstance(st, dict) else None
        where = (f"the forge keeps its address, http://127.0.0.1:{port}/, while that port is free or the forge's "
                 "own, and is given a new one otherwise, which setup then says" if port else
                 "setup gives the forge its address and says it")
        return (f"{move}: it is the forge's own settings as they were, yours to keep. Then run setup again: "
                f"{setup_again(p)}. Setup writes the forge a new settings file and starts the forge with it; "
                f"{where}; every copy and both Gitea accounts are kept")
    if e.path == p["mirror_key"]:
        return (f"run setup again: {setup_again(p)}. It gives the '{MIRROR_USER}' account a new key, kept in "
                "that file, and keeps every copy")
    if e.path == p["state"]:
        # M157 (G6.24), 0.1.0's road as seen in a stand-in trial (2026-11-26): what follows is said, never a rebuild;
        # since M358 (G3.23) a copy that can lose nothing is taken up, and only another is made again beside it
        return (f"{move}, then run setup again: {setup_again(p)}. What follows: setup finds the forge and "
                "your Gitea accounts from before; the go for the first copy is asked again; each copy is then found "
                "again and goes on as its project's copy where nothing in it can be lost (it names that same GitHub "
                "project, it is private, and every branch and tag in it is in GitHub's list at the same commit); any "
                "other is copied again from GitHub beside it, and the old one, with its kept history, stays on the "
                "forge under a new name, so the disk that project's copies take doubles. Nothing is deleted")
    return f"{move}, then run the same command again"


def chown_name():
    """The name a line that changes owners as an administrator gives for this account: taken from the account's
    number (never from USER or LOGNAME, which the environment can set to anyone), else the number itself."""
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
    except (ImportError, KeyError):
        return str(os.getuid())


def owner_words(uid):
    """Whose a folder is, by its number, with the name where the system has one."""
    name = account_name(uid)
    return f"account {uid}" + ("" if name == f"number {uid}" else f" ({name})")


def folder_words(p, d):
    """M167 (G6.29): (ours, why, the one step) for a folder on the road to the skill's own that this account cannot
    read, write and enter. A line that changes a folder's mode or owner is printed only for a folder of the skill's
    own (WSM_HOME's, the data and settings folders, and what is in them), and only for a path the tool prints as it
    is; a folder above them is named with whose it is, and no line. The mode is named as the cause only where its own
    bits lack what is asked. Never a move of a file inside it (the person cannot reach one), never a write by the
    tool. Each caller ends the step with "then run the same command again" in its own words (G6.8 reads them there)."""
    d = os.path.abspath(d)
    ours = any(d == r or inside(d, r) for r in own_roots(p))
    try:
        st_ = os.stat(d)
    except OSError:
        st_ = None
    if not ours:
        if st_ is None:
            return False, "its owner could not be read, and it is not the skill's", (
                "it is not the skill's, so the tool gives no line that changes it: this computer's administrator "
                "lets this account into it")
        if st_.st_uid == os.getuid():
            return False, "it is yours, and not the skill's", (
                "it is not the skill's, so the tool gives no line that changes it: let this account into it again, "
                "as you choose")
        return False, f"it belongs to {owner_words(st_.st_uid)}, and not to the skill", (
            "it is not the skill's, so the tool gives no line that changes it: only its owner or this computer's "
            "administrator can let this account into it")
    if st_ is None:
        return True, "its owner and its mode could not be read", (
            "this computer's administrator finds why it cannot be read; the tool gives no line for it")
    if st_.st_uid != os.getuid():
        cmd = f"sudo chown -R {shlex.quote(chown_name())} {shlex.quote(d)}"
        return True, f"another account owns it, {owner_words(st_.st_uid)}", (
            "give it back to your account, as an administrator of this computer"
            + (f": {cmd}" if shows_as_is(d) else f" ({SHOWN_CHANGED}, so no line is given)"))
    if st_.st_mode & 0o700 != 0o700:
        cmd = f"chmod u+rwx {shlex.quote(d)}"
        return True, "it is yours, and its mode does not let you", (
            "give it back its mode" + (f": {cmd}" if shows_as_is(d) else f" ({SHOWN_CHANGED}, so no line is given)"))
    return True, ("it is yours, and its mode lets you, and this computer still refuses it, as a disk mounted "
                  "read-only refuses writing"), (
        "the cause is not the folder's mode, so the tool gives no line that changes it: this computer's "
        "administrator finds why")


def still_running(p):
    """M167, at uninstall's stop on a folder it cannot enter: what of the skill's the service manager shows still
    running, read without the skill's folders; or that it could not be read."""
    if system()[0] == "darwin":
        held = [(w, launchd_held(lab)) for w, lab in (("the forge's job", LAUNCHD_LABEL), ("the sync's job", SYNC_LABEL))]
        if any(h is None for _, h in held):
            return "What launchd holds of the skill's could not be read, so it may still run."
        on = [w for w, h in held if h != "absent"]
        return ("launchd still holds " + " and ".join(on) + " of the skill's loaded, and they go on running until "
                "uninstall can go on." if on else "launchd holds no job of the skill's.")
    on = []
    for u, w in ((SERVICE, "the forge's service"), (SYNC_UNIT + ".timer", "the sync's timer")):
        try:                                    # M331 (G1.24): the skill's own limit
            out = run(["systemctl", "--user", "show", u, "-p", "ActiveState"], timeout=BUS_WAIT)
        except subprocess.TimeoutExpired:
            return "What systemd runs of the skill's could not be read, so it may still run."
        state = dict(x.split("=", 1) for x in lines_of(out.stdout) if "=" in x).get("ActiveState", "").strip()
        if out.returncode != 0 or not state:
            return "What systemd runs of the skill's could not be read, so it may still run."
        if state not in ("inactive", "failed"):
            on.append(f"{w} ({state})")
    return ("systemd still shows " + " and ".join(on) + " of the skill's, and they go on running until uninstall "
            "can go on." if on else "systemd shows nothing of the skill's running.")


def link_left_line(link, unit, said):
    """M163 and M153 (seen on a stock Ubuntu 24.04 guest, systemd 255, 2026-11-26): the link systemctl made at setup and did not take off (its disable
    refused, or the unit masked), named with its step. The rm line is printed only for a path the tool prints as it
    is (no backtick, no dollar-parenthesis, no character that cannot be seen), each part through shlex.quote, so the
    line runs nothing else when pasted."""
    return (f"Not taken: {shown_as_is(link)}, the link systemctl made at setup so that {unit} starts by itself. "
            f"systemctl did not take it off (it answered: {said}); the service was told to stop, and read stopped; "
            "the link stays where systemctl made it. With the service's program gone it starts nothing; "
            "delete it as you delete any file, when you want" + (
                f": rm {shlex.quote(link)}" if shows_as_is(link) else
                f" ({SHOWN_CHANGED} in its path, so no line is given)"))


ROOT_UID = 0                        # the administrator's account number (the suite moves it to its own)


def root_door(p, cmd, typed=()):
    """M177 (G6.35): a command started as root (account 0) whose folders, or whose sudo, are another account's
    stops at the door, before it reads or writes anything (root started by sudo with no mirror of its own is
    stopped too: the mirror it means is that account's). Seen on a stock Ubuntu 24.04 guest, 2026-11-26: with
    sudo -E (the person's home kept) status and sync wrote the state file and the record of what the skill made as
    root's, at mode 600, so the person's own commands could no longer read them. Root's own mirror, in root's own
    home (a computer where root is the only account), runs as before. None, or the stop."""
    if not hasattr(os, "geteuid") or os.geteuid() != ROOT_UID:
        return None
    theirs, roots = None, False
    for d in [os.environ.get("WSM_HOME"), p["data"], p["conf"], p["keys"]]:
        try:
            uid = os.stat(d).st_uid if d else None
        except OSError:
            continue
        if uid not in (ROOT_UID, None):
            theirs = uid
            break
        roots = roots or uid == ROOT_UID
    by = os.environ.get("SUDO_UID", "")
    by = int(by) if by.isdigit() and int(by) != ROOT_UID else None
    if theirs is None and (roots or by is None):
        return None                 # root's own mirror (its folders root's), or root with no sudo and no mirror
    who = owner_words(theirs if theirs is not None else by)
    return (f"Stopped: {cmd} runs here as root (account 0)" + (f", started by sudo from {owner_words(by)}"
            if by is not None else "") + ", and the skill runs as the account whose mirror it is, "
            f"{who}: " + ("a run as root would leave files in that account's folders that it cannot read" if theirs
                          is not None else "a run as root looks for a mirror in the home this run was given, where "
                          "there is none, and would make one there as root's") + f". So {cmd} reads "
            "nothing and changes nothing: nothing was copied, written or taken away. The one next step: run the "
            f"same command again as {who}, without sudo" + (
                f": {own_command(p, *map(shlex.quote, typed))}" if typed and all(shows_as_is(x) for x in typed) else
                f", with the options you gave it ({SHOWN_CHANGED} in them, so no line is given)" if typed else
                f": {own_command(p, cmd)}"))


def folders_floor(p, cmd):
    """M167 (G6.29): before any command reads or writes a kept file, each folder of the
    skill's own that is there (WSM_HOME's, the data and settings folders, the keys folder) is one this account can
    read, write and enter. Else the command stops before it reads or changes anything, naming the folder and why, so
    a failed read is never said as an absence ("Run setup first") and never ends in a traceback. None, or the
    stop."""
    seen = []
    # M268 (G9.34): the copies' folder too, for uninstall, which reads what is in it; it writes nothing there before it asks
    for d in [os.environ.get("WSM_HOME"), p["data"], p["conf"], p["keys"]] + [p["forge"]] * (cmd == "uninstall"):
        if not d or os.path.abspath(d) in seen:
            continue
        d = os.path.abspath(d)
        seen.append(d)
        try:
            st_ = os.stat(d)
        except FileNotFoundError:
            continue
        except NotADirectoryError:
            continue                  # a file where a folder goes: said by the step that reads that place
        except OSError:
            above = blocked_folder(os.path.join(d, "x"))
            if above and above != d:
                ours, why, step = folder_words(p, above)
                if not ours:          # M167: a folder above is never "the skill's"
                    return (f"Stopped: {above} is a folder above the skill's folder {d}, and this account cannot enter "
                            f"it ({why}), so {cmd} cannot read what is kept there, and changes nothing: nothing was "
                            f"copied, written or taken away. The one next step: {step}; then run the same command "
                            "again." + (f" {still_running(p)}" if cmd == "uninstall" else ""))
                d = above
        else:
            if not stat.S_ISDIR(st_.st_mode) or os.access(d, os.R_OK | os.X_OK | (os.W_OK if d != p["forge"] else 0)):
                continue
        ours, why, step = folder_words(p, d)
        return (f"Stopped: {d} is a folder of the skill's that this account cannot read, write and enter ({why}), "
                f"so {cmd} cannot read what is kept there, and changes nothing: nothing was copied, written or taken "
                f"away. The one next step: {step}; then run the same command again."
                # M167: uninstall stops here too (with a folder it cannot enter it cannot read what it made), and
                # says what of the skill's still runs; row M176 (G9.20, due 0.1.1) has it switch that off
                + (f" {still_running(p)}" if cmd == "uninstall" else ""))
    return None


def kept_stop_words(p, e, cmd):
    what = {p["settings"]: "what you chose to copy", p["state"]: "what this computer's mirror holds"}.get(
        e.path, "what that file holds")
    return (f"Stopped: {e.path} {e.said}. So {cmd} cannot tell {what}, and changes nothing: "
            f"nothing was copied, written or taken away. The one next step: {kept_step(p, e)}.")


def ended_now():
    """When a sync ended: the time, and the seconds this computer had been awake since its start (M272: a session's line
    counts only time it was awake; the count stands still while it sleeps)."""
    return {"at": now_utc(), "awake": int(time.monotonic())}


UNCHANGED_NOT_KEPT = "the ones unchanged not counted by that sync"


def door_stopped(p, e):
    """G8.7: the sync's own record says why it stopped, as its line does."""
    st = load_state(p)
    st["last_sync"] = {**ended_now(), "calls": 0, "copied": 0, "problems": 1,
                       "stopped": "another program holds the forge's port" if e.kind == "other" else
                       "who holds the forge's port could not be read"}
    return state_kept(p, st)


def save_state(p, st):
    """The record, whole and in one rename. M377 (G6.74): a run that read it (load_state) writes the entries it changed
    itself and leaves every other as the file has it now: before M423 setup and setup --from held no lock while they waited
    for the forge, and a sync that ended in that time had its whole record written over by theirs. The read, the join and the
    rename are one step under the record's own short lock (made_lock). A state that is gone by now, or one a run made
    itself, is written as it is; one that can no longer be read is left alone (Unsaved). What the run holds in memory
    stays the same objects."""
    mine = {k: json.dumps(v, sort_keys=True) for k, v in st.items()} if isinstance(st, State) else None
    with made_lock(p):
        whole = st
        if os.path.lexists(p["state"]):
            try:
                there = load_kept(p["state"], state_wrong)
            except KeptUnread as e:
                raise Unsaved(e.path, e.said) from None
            if mine is not None:
                whole = there
                for k in set(mine) | set(st.was):
                    if k not in mine:
                        whole.pop(k, None)
                    elif mine[k] != st.was.get(k):
                        whole[k] = st[k]
        write_file(p["state"], json.dumps(whole, indent=1) + "\n", 0o600)
    if mine is not None:
        st.was = mine


def state_kept(p, st):
    """M283 (G6.52): for a command that has something to say after it saves. '' when the state was saved; else the one
    line that says why not, so what the command read or did is said all the same."""
    try:
        save_state(p, st)
        return ""
    except OSError as e:
        return unsaved_words(p, e)


def unsaved_words(p, e):
    """M283: the one line for a write in the skill's data folder that the system refused."""
    if isinstance(e, Unsaved):
        return f"what this command read or did was not written: {e.path} {e.said}. The one next step: {unsaved_step(p, e)}"
    shown, note = shown_one(p["data"])
    if e.errno in (errno.ENOSPC, errno.EDQUOT):
        return (f"{disk_full_why(e)}, so nothing could be written in {shown}{note}: until there is room, no sync and "
                "no backup can run there, and the forge may not answer. The one next step: make room on that disk, "
                "then run status again")
    return (f"what this command read could not be written in {shown}{note}: the system said: {e.strerror or e}. The "
            "one next step: make that folder one this account can write to, then run status again")


def unsaved_step(p, e):
    return ("wait a minute, then run the same command again; if it says so again, status names a sync that runs"
            if e.held else kept_step(p, e))


def status_kept(p, st, was):
    """M377 (G6.74; seen 2026-12-22: a status that ran while a sync ended wrote back the state it had read at its start,
    and the sync's own record was gone). status keeps one thing of its own, what it asked about a newer release, and
    only when it asked (`was`: what stood there before), in the state as it stands then; where that is gone, nothing is
    kept. Else only whether the folder takes a file is tried (M283), with one that is taken away at once. Both under
    the record's own short lock, which an uninstall holds while it takes the folder away: it is not made again.
    '' or the one line that says why nothing could be written."""
    probe = f"{p['state']}.{os.getpid()}.tmp"
    try:
        with made_lock(p, make=False):
            if not os.path.lexists(p["state"]):
                return ""
            got = st.get("release_check")
            if got != was:
                now = load_state(p)
                now["release_check"] = got
                save_state(p, now)
                return ""
            try:
                put_whole(probe, "\n", 0o600)
            finally:
                with contextlib.suppress(FileNotFoundError):
                    os.remove(probe)
        return ""
    except KeptUnread:                  # changed since this command read it: said by the next one
        return ""
    except OSError as e:
        return unsaved_words(p, e)


def say_unsaved(line):
    if line:
        say(f"problem: {line}.")


def local_time(stamp):
    """A recorded UTC time, said in this computer's own time zone, the way the person reads a clock."""
    t = epoch_of(stamp)
    return time.strftime("%a %Y-%m-%d %H:%M %Z", time.localtime(t)) if t else str(stamp)


def epoch_of(stamp):
    try:
        return calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return 0



ANNOUNCE_NAMES = 20


def first_copy_names(picked):
    return sorted((r["full_name"] for _, _, r in picked.values()), key=str.lower)


KEY_PAGE = "https://github.com/settings/personal-access-tokens"


def key_end_epoch(exp):
    """G6.9: the key's end date as GitHub sent it, or None when there is none or it could not be read. The header
    has not been seen on a real key yet (contract C3): only a date that reads cleanly counts; nothing is worked out,
    and nothing absent is called "no end date" until GitHub's way of saying that has been seen."""
    try:
        return calendar.timegm(time.strptime(exp.replace(" UTC", ""), "%Y-%m-%d %H:%M:%S")) if exp else None
    except ValueError:
        return None


def key_end_line(owner, exp):
    """G6.9: what the person hears about a key's end before the go: a date and the warning, or that no warning
    can be promised and where the date can be read."""
    when = key_end_epoch(exp)
    if when is not None:
        # M101 (G6.42): the warning is promised only where it can come; status's own limit is 14 days
        left = (when - time.time()) / 86400
        if left < 0:
            return (f"The key for {owner} ended {exp}. The one step: make a new key on GitHub's key page, then run "
                    f"key set {owner}.")
        if left < 14:
            return (f"The key for {owner} ends {exp}, sooner than two weeks from now, so no warning two weeks before "
                    f"can come; status names it as a problem from today. The one step: make a key for longer on "
                    f"GitHub's key page, then run key set {owner}.")
        return f"The key for {owner} ends {exp}; the mirror warns you two weeks before."
    return (f"The end date of the key for {owner} could not be read, so no warning before it ends can be promised; "
            f"its end date is on GitHub's key page, {KEY_PAGE}.")


def restart_line(p, st):
    """G10.6: what happens after a restart, read now and changing nothing, for the block the person says go to.
    G1.24: "starts by itself" only when the service manager holds the forge's service word for word as written."""
    held, _, parts = service_read(p, "forge")
    if held in ("differs", "unread", "unrecorded"):
        return "After a restart: " + read_back_words("forge", held, not_set_up(held),
                                                     read_back_step("forge", held, "status"), parts)
    if system()[0] == "darwin":
        back, note = comes_back_by_itself()
        return "After a restart it starts by itself." if back else f"After a restart: {note}"
    if linger_state() == "yes":
        return f"After a restart it starts by itself: lingering is on for your account, so {LINGER_MEANS}."
    if st.get("linger_said") == "no":
        return ("After a restart it waits until you log in: lingering is off, as you chose, so the mirror syncs only "
                "while you are logged in. To change that, run setup --linger.")
    return (f"After a restart: lingering is off, so {NO_LOGIN_NOTE}. The computer's administrator can switch it on "
            f"with one command: {LINGER_COMMAND.format(user=shlex.quote(getpass.getuser()))} ({LINGER_MEANS}).")


def announce_first_copy(p, st, picked, complete, to_the_person=False):
    """G3.7, G3.9: what the person says yes to, named: how many, which (the first ANNOUNCE_NAMES by name, the whole
    list in a file of the person's own), how big, where they go, what is not copied, how private. It is kept, and the
    go copies exactly this list. G3.13: `go` prints the same block in the person's own terminal."""
    names = first_copy_names(picked)
    size = sum(int(r.get("size") or 0) for _, _, r in picked.values())
    write_file(p["first_copy_list"], "".join(n + "\n" for n in names), 0o600)
    more = len(names) - ANNOUNCE_NAMES
    tell([f"The first copy: {len(names)} repositories from {len(complete)} owner(s), "
          f"{size / 1024:.1f} MB as GitHub reports it (GitHub can show 0 for a new repository).",
          ("They are: " + ", ".join(names[:ANNOUNCE_NAMES])
           + (f", and {more} more; the whole list is in {p['first_copy_list']}." if more > 0 else ".")) if names
          else "There are none to copy yet.",
          f"The copies go into the forge on this computer only, http://127.0.0.1:{st['port']}/, as private "
          f"repositories of its '{MIRROR_USER}' account. Nothing is ever written to GitHub.",
          restart_line(p, st), lfs_missing() if not has_git_lfs() else "",
          *[public_only_line(p, o) if o in public_owners(load_settings(p)) else
            key_end_line(o, (st.get("keys") or {}).get(o.lower(), {}).get("expires") or "") for o in sorted(complete, key=str.lower)],
          *open_folders(p), NOT_COPIED, PRIVATE_AS_THIS_COMPUTER], to_the_person)
    st["announced"] = st.get("announced") or now_utc()
    st["announced_list"] = names
    save_state(p, st)


def ask_go(p, st, names):
    """G3.13 (M61): the person's own go, after the block was printed in their own terminal: Enter alone gives it,
    for exactly this list; anything else, or nothing (the end of input), gives nothing."""
    say(f"Press Enter to give your go for the first copy of exactly these {len(names)} repositories. Type anything "
        "else first, and no go is given.")
    answer = sys.stdin.readline()
    if answer != "\n" and answer != "\r\n":
        say(f"No go was given. {untaken(answer)}Nothing was copied or changed. To give it later, run this again: "
            f"{own_command(p, 'go')}")
        return 1
    st["person_go"] = {"at": now_utc(), "list": names}
    save_state(p, st)
    # M335 (G3.22): the timer carries the kept go out by itself, so nothing here names go again as a step
    say(f"Your go is kept, for these {len(names)} repositories only. The timer's next sync makes the first copy; to "
        f"start it now, tell your agent, or run it here yourself: {own_command(p, 'sync')}")
    return 0


def cmd_go(args):
    """G3.13 (M61, the family's rule 7): what the person must hear before the first copy is printed by a command they
    run themselves, in their own terminal, and the copy goes on only after they press a key. Nothing piped in counts."""
    p = paths()
    if not sys.stdin.isatty():
        say("Needs you: the go for the first copy is the person's own: in a terminal window of their own, they run "
            f"{own_command(p, 'go')}, read what it shows and press Enter. No go was given, and nothing was changed.")
        return 2
    return cmd_sync(argparse.Namespace(announce=False, go=True, from_timer=False))


def left_out_line(skipped):
    """G3.11: what the person left out is a count; its names come only when they ask (left-out). A plain sync put
    the names of every project left out into every agent's transcript."""
    inc = sum(1 for _, why in skipped if why == "not in include")
    parts = ([f"{inc} by your include list"] if inc else []) + (
        [f"{len(skipped) - inc} by your exclude patterns"] if len(skipped) > inc else [])
    return f"left out: {' and '.join(parts)}; their names are not shown here (to see them, run: left-out)."


def cmd_left_out(args):
    """G3.11: the names of what the include list and the exclude patterns leave out, asked for by the person. It
    reads GitHub's lists with the kept keys, and copies and changes nothing."""
    p = paths()
    st, s = load_state(p), load_settings(p)
    owners = s.get("owners") or {}
    if not owners:
        say("No GitHub key is kept yet. Run: key set <your GitHub account> (and one per organisation). For public projects alone "
            "no key is needed: key none <your GitHub account>.")
        return 2
    if epoch_of(st.get("github_wait_until")) > time.time():
        say(spent_line(st))
        return 0
    names, problems = [], []
    for owner, meta in owners.items():
        kp = key_path(p, owner)
        answer, key = owner_key_read(p, owner, meta)
        if answer == "not there":
            problems.append(f"{owner}: no key is kept for it; run key set {owner}")
            continue
        if answer != "read":                    # M155: this owner is said, and the others go on
            problems.append(key_unread_line(p, owner, kp, key))
            continue
        repos, why, _ = list_owner(owner, meta.get("kind", "user"), key, setting(s, "api_floor") if key else 0, {})
        if repos is None:
            problems.append(f"{owner}: {why}")
            continue
        for r in repos:
            ok, why = chosen(r["full_name"], s)
            if not ok:
                names.append((r["full_name"], why))
    for full, why in sorted(names, key=lambda x: x[0].lower()):
        say(f"left out: {full} ({why})")
    for x in problems:
        say(f"problem: {x}")
    say(f"left-out: {len(names)} left out{' (the list is not whole: see the problem above)' if problems else ''}. "
        "Nothing was copied or changed.")
    return 1 if problems else 0


def spent_line(st):
    """G4.8: "spent" only when GitHub said so; under the skill's own floor, how much is left and the floor."""
    when, low = local_time(st["github_wait_until"]), st.get("github_wait_floor")
    head = (public_spent(epoch_of(st["github_wait_until"])) + " The sync waits until then" if st.get("github_wait_public") else
            f"GitHub's allowance for your keys is down to {low[0]}, under the floor of {low[1]} this skill keeps, so "
            f"the sync waits until {when}" if low else
            f"GitHub's allowance for your keys is spent until {when}. The sync waits until then")
    return head + (" and asks GitHub nothing before it; every copy is as it was. Nothing to do: the timer starts the "
                   "next sync by itself.")


def sync(p, args):
    st = load_state(p)
    s = load_settings(p)
    owners = s.get("owners") or {}
    # M335 (G3.22): a go the person kept is carried out by the timer as by a sync run by hand; the checks below still
    # copy nothing unless the list today is exactly the one they gave it for
    if getattr(args, "from_timer", False) and not st.get("go") and not st.get("person_go"):
        say("waiting for the person's go: nothing is copied until they give it in a terminal of their own (go) and "
            "a sync is run")
        return 0
    if set_up_misses(p, st):
        say(set_up_first(p, st))
        return 2
    door(p, st["port"], fresh=True, again="sync")    # G8.7: before GitHub is asked anything
    wait = epoch_of(st.get("github_wait_until"))
    if wait > time.time():
        say(spent_line(st))
        return 0
    if not owners:
        say("No GitHub key is kept yet. Run: key set <your GitHub account> (and one per organisation). For public projects alone "
            "no key is needed: key none <your GitHub account>.")
        return 2
    # G3.12 (M59): nothing is announced that cannot then be done. The announcement asks the forge first, as the sync
    # does, and asks GitHub nothing when the forge does not answer.
    person_go = getattr(args, "go", False)
    if (args.announce or person_go) and not st.get("go") and Forge(p, st).call("GET", "/version")[0] != 200:
        say(f"problem: the forge does not answer on 127.0.0.1:{st['port']}, so the first copy is not announced: it "
            "could not be made now. Nothing was changed, and GitHub was not asked. It is your own service on this "
            "computer: run status; if it still does not answer, run setup, which starts it again, then run sync "
            "--announce again.")
        return 1
    floor_mb = setting(s, "disk_floor_mb")
    free_mb = shutil.disk_usage(p["data"]).free // (1024 * 1024)
    if free_mb < floor_mb:
        why = f"only {free_mb} MB free on this disk, below the floor of {floor_mb} MB"
        st["last_sync"] = {**ended_now(), "calls": 0, "copied": 0, "problems": 1, "stopped": why}
        unsaved = state_kept(p, st)
        say(f"The sync did not start: {why}. Every copy is as it was. Free some space on this disk; the next sync "
            "starts by itself once there is enough.")
        say_unsaved(unsaved)
        return 1
    state = st.setdefault("repos", {})
    began = now_utc()
    found, problems, report, calls = {}, [], [], 0
    complete, others, public = set(), {}, public_owners(s)
    for owner, meta in owners.items():
        kp = key_path(p, owner)
        answer, key = owner_key_read(p, owner, meta)
        if answer == "not there":
            problems.append(f"{owner}: no key is kept for it")
            continue
        if answer != "read":                    # M155: this owner is said, and the others go on
            problems.append(key_unread_line(p, owner, kp, key))
            continue
        info = {}
        repos, why, n = list_owner(owner, meta.get("kind", "user"), key, setting(s, "api_floor") if key else 0, info)
        if info.get("spent_until") and not key and len(public) < len(owners):      # M534: the owners with a key go on as ever
            calls += n
            problems.append(f"{owner}: {public_spent(info['spent_until'])} Nothing was changed for {owner}; a later sync asks again by itself")
            continue
        if info.get("spent_until"):
            # G4.8: one line for the whole sync, never a failed project; nothing more is asked of GitHub until the
            # reset, by this process or any later one (the time is kept in the state, so it survives a restart).
            st["github_wait_until"] = stamp_of(max(info["spent_until"], epoch_of(st.get("github_wait_until"))))
            st["github_wait_floor"] = info.get("below_floor")
            st["github_wait_public"] = not key
            st["last_sync"] = {**ended_now(), "calls": calls + n, "copied": 0, "problems": 0,
                               "stopped": "under the floor of GitHub's allowance this skill keeps"
                               if info.get("below_floor") else "GitHub's allowance is spent"}
            unsaved = state_kept(p, st)
            say(spent_line(st))
            say_unsaved(unsaved)
            return 1 if unsaved else 0
        if repos is not None:
            asked = ((st.get("keys") or {}).get(owner.lower()) or {}).get("none_shown")
            st.setdefault("keys", {})[owner.lower()] = {"expires": info.get("expires", ""), "seen": now_utc(), **({"none_shown": asked} if asked else {})}
        calls += n
        if repos is None:
            problems.append(f"{owner}: {why}; nothing was changed for {owner}")
            for rec in state.values():
                if rec.get("owner", "").lower() == owner.lower():
                    rec["problem"] = "cannot refresh: " + why
            continue
        complete.add(owner.lower())
        others[owner.lower()] = info.get("others") or set()
        for r in repos:
            found[str(r["id"])] = (owner, key, r)
    picked, skipped = {}, []
    for gid, (owner, key, r) in found.items():
        ok, why = chosen(r["full_name"], s)
        (picked.__setitem__(gid, (owner, key, r)) if ok else skipped.append((r["full_name"], why)))
    # M257 (G6.44): the one count sync and status both give, kept as it was read here; saved with the state below
    names = (st.get("github_list") or {}).get("names") or {}
    st["github_list"] = {"at": now_utc(), "shown": len(found), "left_out": len(skipped), "owners": sorted(complete)}
    read = set(complete)
    for owner in sorted(owners):                    # M503: all of one owner's at once is no word that they are gone
        low = owner.lower()
        mine = [g for g, x in state.items() if (x.get("owner") or "").lower() == low and x.get("forge_id") and not x.get("gone_since")]
        if low not in complete:
            continue
        asked = st["keys"][low].pop("none_shown", None)
        new = {x.lower() for x in others[low]}      # the account's new name: once its key answers, what is not in that list either is gone
        if not mine or any(g in found for g in mine) or new and new <= read or not new and (len(mine) == 1 and low not in public or asked and owners[owner].get("none_ok") == asked):
            continue
        complete.discard(low)
        if new and new <= {x.lower() for x in owners}:       # its key is here and its list was not read: that is said above, with its step
            continue
        st["keys"][low]["none_shown"] = asked or now_utc()
        problems.append(all_gone_line(p, owner, len(mine), others[low], low in public))
        for g in mine:
            state[g]["problem"] = "cannot refresh: " + problems[-1]
    # M501: whose each name is, by this list; for an owner whose list was not read now, or showed none at all, as the last one had it
    st["github_list"]["names"] = {**{n: g for n, g in names.items() if n.split("/")[0] not in complete},
                                  **{r["full_name"].lower(): gid for gid, (_, _, r) in found.items()}}
    if s.get("include") and not picked and found:
        say("The include list matches no repository GitHub shows; the sync stops rather than copy everything. Check "
            "the names (owner/name, as GitHub shows them) with config include, or clear the list with config "
            "include --clear.")
        # M489 (G3.32): kept, so status says why nothing moves: left out by such a list, no copy is called behind (M391)
        if len(complete) == len(owners) and (st.get("none_chosen") or {}).get("include") != s["include"]:
            st["none_chosen"] = {"include": s["include"], "since": now_utc()}
            save_state(p, st)
        return 2
    st.pop("none_chosen", None)
    if args.announce or person_go:
        # G3.7: the announcement never copies, the first time or any time after. G3.13: neither does `go`; it keeps
        # the person's go for exactly this list, and the copy is made by a sync.
        if st.get("go"):
            say(f"The first copy was made on {local_time(st['go'])}, on the person's go; there is nothing to "
                "announce, and nothing was copied now. The timer keeps the copies current.")
            return 0
        if len(complete) < len(owners):
            say("The first copy is not announced: the list of projects could not be read for "
                + "; ".join(problems) + ". Nothing was changed. Run "
                + ("go" if person_go else "sync --announce") + " again when GitHub answers.")
            return 1
        announce_first_copy(p, st, picked, complete, person_go)
        if person_go:
            return ask_go(p, st, first_copy_names(picked))
        say("Nothing was copied. The go for the first copy is the person's own, given in a terminal window of their "
            f"own: they run {own_command(p, 'go')}, which shows them this same block and waits for their Enter. When "
            "it says their go is kept, run: sync")
        return 0
    if not st.get("announced"):
        say("Before the first copy, run: sync --announce (it says what will be copied, and how big it is).")
        return 2
    if not st.get("go"):
        # G3.9: the go covers exactly what the person was last told. If the list changed since (the include list,
        # a key for another owner, a project that appeared or went), nothing is copied: it is said again, and the
        # person's go is asked again. Only for the first copy; afterwards new projects join by themselves.
        names = first_copy_names(picked)
        if names != st.get("announced_list"):
            if len(complete) < len(owners):
                say("The first copy did not start: the list of projects could not be read for " + "; ".join(problems)
                    + ". Nothing was changed. Run sync again when GitHub answers.")
                return 1
            told = set(st.get("announced_list") or [])
            more, fewer = len([n for n in names if n not in told]), len([n for n in told if n not in names])
            say(f"Needs you: the first copy would not be what the person was told ({more} more and {fewer} fewer "
                "than the last announcement). Nothing was copied. It is said again here:")
            announce_first_copy(p, st, picked, complete)
            say("Give the person the block above. Their go, if they gave one, was for the old list: in a terminal "
                f"window of their own, they run {own_command(p, 'go')}, which shows the new list and waits for their "
                "Enter. When it says their go is kept, run: sync")
            return 2
        # G3.13 (M61, rule 7): the go is the person's own Enter, in their own terminal, after the same block was
        # printed there; an agent's relay is never the only road for what they must hear, and a yes in a
        # conversation is not the go.
        if (st.get("person_go") or {}).get("list") != names:
            say("Needs you: the go for the first copy is the person's own, given in a terminal window of their own, "
                f"and it has not been given for this list. They run {own_command(p, 'go')}: it shows what will be "
                "copied and waits for their Enter. Nothing was copied.")
            return 2
    forge = Forge(p, st)
    # G6.10 (M48): a forge that does not answer is said by the sync itself, even when nothing changed on GitHub, so
    # a sync never reads as clean while no copy could be read or moved. Nothing is copied, changed or used up: the
    # go is recorded only by a sync that reached the forge.
    if forge.call("GET", "/version")[0] != 200:
        st["last_sync"] = {**ended_now(), "calls": calls, "copied": 0, "problems": 1,
                           "stopped": "the forge does not answer"}
        unsaved = state_kept(p, st)
        say(f"problem: the forge does not answer on 127.0.0.1:{st['port']}, so no copy was read, copied or changed. It "
            "is your own service on this computer: run status; if it still does not answer, run setup, which starts "
            "it again and keeps every copy.")
        say_unsaved(unsaved)
        return 1
    st["go"] = st.get("go") or now_utc()
    done, unchanged, started = 0, 0, time.time()
    full_due = time.time() - epoch_of(st.get("last_full_pass")) >= setting(s, "full_pass_hours") * 3600
    limit = setting(s, "git_timeout_s")
    order = sorted(picked.items(), key=lambda x: x[1][2]["full_name"].lower())
    lfs_here = has_git_lfs()
    for i, (gid, (owner, key, r)) in enumerate(order):
        if i == 3 and len(order) > 3 and not st.get("first_copy_done"):
            per = (time.time() - started) / 3
            say(f"first copy: 3 of {len(order)} done; about {max(1, round(per * (len(order) - 3) / 60))} min left at this pace")
        rec = state.setdefault(gid, {"found_at": now_utc()})        # M272: since when it has no copy, if it gets none
        if (not full_due and rec.get("forge_id") and not rec.get("problem") and rec.get("last_good")
                and not rec.get("copying_since") and not (rec.get("lfs_missing") and lfs_here)
                and rec.get("full_name") == r["full_name"] and r.get("pushed_at")
                and rec.get("pushed_at") == r["pushed_at"] and r["pushed_at"] < rec.get("fetched_from", "")
                and not copy_lost(p, forge, gid, rec)):
            unchanged += 1
            rec["unchanged_at"] = now_utc()         # M273: as good a time as a refresh, for the copy's age
            continue
        rec.update(owner=owner, full_name=r["full_name"], gone_since="", copying_since=now_utc())
        save_state(p, st)
        try:
            why = copy_one(p, forge, key, rec, r, report, limit, s.get("kept_days"), lambda: save_state(p, st),
                           {x["forge_id"] for g, x in state.items() if g != gid and x.get("forge_id")})
        except DoorShut:
            rec.pop("copying_since", None)
            save_state(p, st)
            raise
        except HardStop as e:
            rec["problem"] = "cannot refresh: the sync stopped"
            rec.pop("copying_since", None)
            st["last_sync"] = {**ended_now(), "began": began, "calls": calls, "copied": done, "unchanged": unchanged,
                               "problems": 1, "stopped": str(e)}       # M346 (G6.5): the count it made, kept
            save_state(p, st)
            say(f"STOPPED: {e}")
            return 1
        except NamesUnread as e:
            why = f"{e}, so its copy was not moved; it stays as it was until a sync can read them"
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            why = str(e)
        except Exception:                    # M120: nothing one project holds ends the sync for every other project
            why = UNFORESEEN
        rec.pop("copying_since", None)
        if why:
            whole = why.startswith(WHOLE_BUT)              # M392: copied, with one thing still to say
            done += whole
            rec["problem"] = ("" if whole else "cannot refresh: ") + why
            problems.append(f"{r['full_name']}: {why}")
        else:
            done += 1
        save_state(p, st)
    gone = now_utc()                         # M501: one time for all that this sync finds gone, so that none of them reads as the later one
    for gid, rec in state.items():
        if gid not in found and rec.get("owner", "").lower() in complete and not rec.get("gone_since"):
            rec["gone_since"] = gone
            report.append(f"{rec.get('full_name')}: {gone_words(p, rec, public)}; its copy is kept")
    st["last_sync"] = {**ended_now(), "began": began, "calls": calls, "copied": done, "unchanged": unchanged,
                       "problems": len(problems), "full_pass": full_due}
    if full_due and not problems:
        st["last_full_pass"] = now_utc()
    if not problems:
        st["first_copy_done"] = st.get("first_copy_done") or now_utc()
        st["last_good_sync"] = now_utc()
    unsaved = state_kept(p, st)
    for line in report + [f"problem: {x}" for x in problems]:
        say(line)
    if skipped:
        say(left_out_line(skipped))
    lfs_missing = sorted(rec["full_name"] for rec in state.values() if rec.get("lfs_missing") and not rec.get("gone_since"))
    for name in lfs_missing:
        say(f"problem: {name}: {LFS_NOT_IN_COPY}")
    left_out = sorted(((rec["full_name"], rec["left_out"]) for rec in state.values()
                       if rec.get("left_out") and not rec.get("gone_since")), key=lambda x: x[0].lower())
    for name, refs in left_out:
        say(f"problem: {name}: {not_text_line(refs)}")
    say(f"sync: {github_count_words(len(found), len(complete), len(owners), len(public))}, {done} copied now, {unchanged} unchanged, {len(problems)} problem(s), "
        f"{calls} GitHub API call(s)" + (", a full pass" if full_due else "")
        + (f", {len(lfs_missing)} cop{'y' if len(lfs_missing) == 1 else 'ies'} without its large files"
           if lfs_missing else "")
        + (f", {len(left_out)} cop{'y' if len(left_out) == 1 else 'ies'} without branch or tag names the forge "
           "cannot hold" if left_out else ""))
    say(NOT_COPIED)
    if plugin_removed(st):
        gone = PLUGIN_GONE.format(command=in_this_home(own_command(p, "uninstall")))
        say(gone)
    say_unsaved(unsaved)
    return 0 if not problems and not unsaved else 1


# ---------------------------------------------------------------- Claude Code's own uninstall (rule 8)

PLUGIN = "windstorm-mirror-for-github"
PLUGIN_GONE = ("Claude Code's plugin for this skill was removed; the mirror goes on as your own service on this "
               "computer and keeps every copy current. To take it off: {command}")


def plist_read(f):
    """M150 (G9.15), the family's rule 6: THE one reader of a property list in the tool; every place that parses one
    goes through it. ('read', the dict at its top), ('not there', None) or ('could not be read', where the read
    stopped): cannot be opened, 0 bytes, cut short, not well-formed, not a property list, or a top that is not a
    dict. Where the read stopped is the parser's line and column where it gives them, else the error's class; never
    a byte of the file (a parser's own message can quote one, so only expat's message for its code is said)."""
    try:
        with open(f, "rb") as fh:
            data = fh.read()
    except (FileNotFoundError, NotADirectoryError):
        return "not there", None
    except OSError as e:
        return "could not be read", f"it could not be opened ({type(e).__name__})"
    if not data:
        return "could not be read", "it is empty (0 bytes)"
    try:
        top = plistlib.loads(data)
    except xml.parsers.expat.ExpatError as e:
        return "could not be read", (f"it is not a well-formed property list (the read stopped at line {e.lineno}, "
                                     f"column {e.offset}: {xml.parsers.expat.ErrorString(e.code)})")
    except Exception as e:          # every other way the parser stops (a binary list cut short, a value too large)
        return "could not be read", f"it is not a property list this tool can read ({type(e).__name__})"
    if not isinstance(top, dict):
        return "could not be read", f"it holds no job: its top is {type(top).__name__}, not a dict"
    return "read", top


def plist_job_args(f):
    """M150: the job's arguments in a launch agent file, through plist_read: ('read', a list of strings), ('not
    there', None) or ('could not be read', where the read stopped). Arguments that are not a list of words are
    "could not be read", never a job of anyone's."""
    answer, got = plist_read(f)
    if answer != "read":
        return answer, got
    args = got.get("ProgramArguments")
    if not isinstance(args, list) or not args or not all(isinstance(w, str) for w in args):
        return "could not be read", "its ProgramArguments is not a list of words"
    return "read", args


def copied_record(p, rec):
    """M531: the record in this folder also speaks for another folder's mirror that is still there, or could not be read: it names that one's
    forge, as in a copy of a mirror's folder. So what it says of the service's files may be that mirror's word, and what they start decides."""
    own = os.path.abspath(p["forge"])
    return any(k != own and v == "tree:forge" and entry_there(k) is not False for k, v in (rec or {}).items())


def other_install(p):
    """G9.12: the service file this computer has for the skill, when it runs another home's copy than p's.
    None: there is none, or it runs p's own. Else (the copy it runs, or "" when that could not be read; the file;
    M150: where the read of the file stopped, when launchd has not loaded the job and the file itself could not be
    read, else "").
    G1.24: what it runs is read as the service manager parsed it (systemd over its bus; launchd's loaded job, or,
    when launchd has not loaded it, the file's own strings as the property-list format gives them), never by a
    pattern over the file's text."""
    f = p["plist"] if system()[0] == "darwin" else p["unit"]
    if not os.path.exists(f):
        return None
    rec = read_made(p)[0]
    state, unread = service_file_state(p, rec, f)
    copied = copied_record(p, rec)                   # M531: then what the file starts decides, never the record
    if state == "yes" and not copied:                # this home wrote these very bytes: its own, whatever is parsed
        return None
    argv = None
    if system()[0] == "darwin":
        got = launchd_held(LAUNCHD_LABEL)
        if got == "absent":
            answer, got = plist_job_args(f)
            if answer != "read":
                return "", f, got if answer == "could not be read" else "it went while it was read"
            got = (got, None)
        if isinstance(got, tuple) and isinstance(got[0], list) and all(isinstance(w, str) for w in got[0]):
            argv = got[0]
    else:
        got = systemd_parsed(SERVICE + ".service")
        if got is not None and not got[0] and state != "could not be read" and not copied:
            # M153 (G9.17; seen in a stand-in trial in a made home): systemd was read, and the unit shows no start
            # line (masked, emptied, or cut down by hand): it runs nothing, so it is no other install, and the file's
            # own bytes decide (named and left by uninstall, setup's stop to move it). Only that answer: one that
            # could not be read stays below.
            return None
        if got and len(got[0]) == 1:
            argv = got[0][0][1:]
    if argv is None:
        # M152: where the service manager's answer could not be read and the tool's own reader could not read the
        # file either, the stop's step is the one that can be taken (move it out), never "read that file"
        if state != "could not be read" and system()[0] == "darwin":
            answer, why = plist_job_args(f)
            unread = why if answer == "could not be read" else None
        return "", f, unread or ""
    if argv[1:] == ["-I", p["script"], "run-forge"]:
        return None
    return (argv[2] if len(argv) == 4 and argv[1] == "-I" and argv[3] == "run-forge" else ""), f, ""


def launchd_held(label):
    """M152 (G9.16, seen in a stand-in trial in a made home, not on a Mac): launchd_parsed, but where this account's
    domain answers LAUNCHD_NO_SCREEN (no login at the Mac's screen), read as launchd_off reads it: nothing of this
    account is loaded, so the job counts as not held ("absent") and the file's own words decide. Only that answer:
    every other answer launchd_parsed could not read stays None (G9.12's stop)."""
    got = launchd_parsed(label)
    if got is None and mac_no_screen():
        return "absent"
    return got


def unit_is_ours(p, which, starts):
    """M163 (G9.18), the Linux twin of job_is_ours: a unit systemd shows running this home's own copy of the skill,
    one of its start lines word for word after the interpreter (forge_argv, sync_argv, in the form the bus holds)."""
    want = sd_parsed_form(forge_argv(p) if which == "forge" else sync_argv(p))
    return any(isinstance(x, list) and x[2:] == want[2:] for x in starts or [])


def job_is_ours(p, label, args):
    """M150: a loaded job launchd shows running this home's own copy of the skill, argument by argument after the
    interpreter (forge_argv, sync_argv)."""
    want = forge_argv(p) if label == LAUNCHD_LABEL else sync_argv(p)
    return isinstance(args, list) and args[1:] == want[1:]


def cmd_line(p, cmd):
    """The command `cmd` as a line to run with the copy at p; setup keeps this run's own arguments (M246)."""
    return setup_again(p) if cmd == "setup" else own_command(p, cmd)


def other_install_stop(p, cmd, found="read it"):
    """Setup and uninstall do nothing against another home's install: said with the home it uses and one step.
    M150: a launch agent file at the skill's path that could not be read stops setup with the one step that can be
    taken (it is moved out of that folder); uninstall is not stopped by it (rule 8), and goes on within its limit."""
    found = other_install(p) if found == "read it" else found
    if not found:
        return None
    script, f, unread = found
    if unread:
        if cmd == "uninstall":
            return None
        kind = "a launch agent file" if system()[0] == "darwin" else "a service file"
        return (f"Stopped: this computer already has {kind} at the skill's path ({f}), and it could not "
                f"be read: {unread}. So {cmd} cannot tell whose it is: this home's, another home's, or something "
                f"else's. Nothing was changed. The one next step: move that file out of {os.path.dirname(f)} (into a "
                f"folder of your own, to keep it), then run {cmd_line(p, cmd)}")
    if not script:
        return (f"Stopped: this computer already has the skill's service ({f}), and which copy of the skill it runs "
                f"could not be read, so {cmd} cannot tell whether it is this one ({p['script']}). Nothing was "
                f"changed. The one next step: read that file, and run {cmd} with the copy it names.")
    if script == paths(None)["script"]:
        step = f"unset WSM_HOME, then run {cmd_line(paths(None), cmd)}"
    elif os.path.basename(os.path.dirname(script)) == "data":
        root = os.path.dirname(os.path.dirname(script))
        step = f"run it with that home: WSM_HOME={shlex.quote(root)} {cmd_line(paths(root), cmd)}"
    else:
        step = f"run it with the copy that service runs: python3 -I {shlex.quote(script)} {cmd}{setup_with() if cmd == 'setup' else ''}"
    return (f"Stopped: the skill set up on this computer uses another home. Its service ({f}) runs {script}, and "
            f"this {cmd} would use {p['data']}. Nothing was changed. The one next step, to run as printed: {step}")


def entry_there(path):
    """path_there for the name itself, so a link whose far end is gone is there: True, False (read) or None."""
    try:
        os.lstat(path)
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return None


def path_there(path):
    """True, False (read, and not there) or None (the read failed): M144's three answers. A read that failed is never
    taken for "not there"."""
    try:
        os.stat(path)
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return None


def tool_copy(p):
    """M144 (G6.12): the copy of the tool a printed command names. The skill's own copy while it is there, or while
    whether it is there could not be read (every line as before); once it is read gone (uninstall takes it), the
    copy that is running, when that is read there (the clone, or the plugin's folder); None when neither is."""
    if path_there(p["script"]) is not False:
        return p["script"]
    here = os.path.abspath(__file__)
    return here if here != p["script"] and path_there(here) is True else None


def own_command(p, *args):
    """G6.12 (M60, M144): a command for the person to run, with a copy of this skill that is there (tool_copy), as it
    runs when pasted whole into a shell: the path is quoted (on a Mac it holds a space, 'Application Support')."""
    return " ".join(["python3", "-I", shlex.quote(tool_copy(p) or p["script"]), *args])


def in_this_home(line):
    """A command printed for later, or for the person's own window: where WSM_HOME is set the line sets it too (M513). In another terminal the same
    words would work on the mirror in the account's usual folder."""
    home = os.environ.get("WSM_HOME")
    return line if not home or not line.startswith("python3 ") else f"WSM_HOME={shlex.quote(os.path.abspath(home))} {line}"


def plugin_place(here):
    """Claude Code keeps an installed plugin in <its folder>/plugins/cache/<catalog>/<plugin>/<version>/, and its
    list of installed plugins in <its folder>/plugins/installed_plugins.json. (that list's path, the catalog's name)
    when `here` is inside such a folder of this plugin; (None, None) otherwise (a clone, or the copy setup made)."""
    parts = os.path.abspath(here).split(os.sep)
    for i in range(len(parts) - 3, 0, -1):
        if parts[i] == "cache" and parts[i - 1] == "plugins" and parts[i + 2] == PLUGIN:
            return os.sep.join(parts[:i] + ["installed_plugins.json"]), parts[i + 1]
    return None, None


def plugin_registry_for(here):
    return plugin_place(here)[0]


def plugin_record(st):
    """G9.14 (M104, the family's rule 29 (e)): (the list's path, the catalog's name) as the record keeps them. A
    record an earlier build wrote kept the plugin's version folder as setup_from; both are read from that path then,
    and the path itself is never said."""
    old = plugin_place(os.path.join(st["setup_from"], "scripts", "mirror.py")) if st.get("setup_from") else (None, None)
    return st.get("plugin_registry") or old[0], st.get("plugin_catalog") or old[1]


def plugin_read(st):
    """G9.6 and G9.14: what Claude Code's list of installed plugins, the one setup was run from, says of this plugin:
    (True, the list's own name for it, <plugin>@<catalog>) read, and it names it; (False, None) read, and it names it
    nowhere; (None, None) there is no such list in the record, or it could not be read, or it is not on this
    computer at all (a record brought from another computer): a failed read is not a no."""
    reg = plugin_record(st)[0]
    if not reg:
        return None, None
    try:
        with open(reg, encoding="utf-8") as f:
            rows = json.load(f)["plugins"]
    except (OSError, ValueError, KeyError, TypeError):
        return None, None
    if not isinstance(rows, dict):
        return None, None
    ours = sorted((k, v) for k, v in rows.items() if isinstance(k, str) and k.split("@")[0] == PLUGIN)
    if not ours:
        return False, None
    # The family's rule 29 (e), as seen 2026-11-24 (Claude Code 2.1.331): an install or an update leaves one row
    # with its installPath; an uninstall takes the key away. A key whose list is empty, or a row with no
    # installPath, was never seen: it is "could not be read", never "removed" and never "installed".
    for k, v in ours:
        if isinstance(v, list) and v and all(isinstance(r, dict) and isinstance(r.get("installPath"), str)
                                             and r["installPath"] for r in v):
            return True, k
    return None, None


def plugin_listed(st):
    """True, False or None, as plugin_read says."""
    return plugin_read(st)[0]


def plugin_removed(st):
    """G9.6: True only when Claude Code's list of installed plugins was READ and names this plugin nowhere. A list
    that could not be read is never taken for 'removed'."""
    return plugin_listed(st) is False


def set_aside_folder(here):
    """G9.6: the folder Claude Code marked `.orphaned_at` (the plugin was removed, or updated to a newer version)
    when `here` is inside one; None otherwise. Nothing runs from such a folder."""
    d = os.path.dirname(os.path.abspath(here))
    for _ in range(2):
        if os.path.exists(os.path.join(d, ".orphaned_at")):
            return d
        d = os.path.dirname(d)
    return None


# ---------------------------------------------------------------- commands

def folders_setup_makes(p):
    """G9.9 (M65, the family's rule 23): the folders around the skill's own places that this computer does not have
    yet (on a stock home: ~/.config, ~/.config/systemd/user, ~/.local/share). Setup names them first, makes them,
    records them, and uninstall takes each away again once it is empty; one that is not empty is named as left."""
    own = {os.path.abspath(p["data"]), os.path.abspath(p["conf"])}
    tops = [p["data"], p["conf"], os.path.dirname(p["plist"] if system()[0] == "darwin" else p["unit"])]
    made = []
    for d in tops:
        d = os.path.abspath(d)
        while not os.path.lexists(d) and os.path.dirname(d) != d:
            if d not in own and d not in made:
                made.append(d)
            d = os.path.dirname(d)
    return sorted(made)


def record_made_folders(p, st, made):
    """Kept in the record at once, before anything else is made, so a setup that stops halfway still leaves it."""
    st["made_folders"] = sorted(set(st.get("made_folders") or []) | set(made))
    save_state(p, st)


def take_made_folders(p, st, removed, refused):
    """Uninstall: each folder setup made goes again only when it is empty and a real folder (never a link). M194
    (G9.24): one that went leaves the record in the same run, where the record stays, so "setup made" is never said
    later of a folder another program made again; a setup that makes it again records it again. When the skill's
    record of what it made could not be read (read now), nothing of the skill's is written (M158), so the entries
    stay."""
    gone = []
    for d in sorted(st.get("made_folders") or [], key=len, reverse=True):
        try:
            if os.path.isdir(d) and not os.path.islink(d) and not os.listdir(d):
                os.rmdir(d)
                removed.append(f"{d}: an empty folder setup made")
                gone.append(d)
        except OSError as e:
            refused.append(e)                   # M263: named with why, never as one that holds other files
    if not gone or read_made(p)[0] is None:
        return
    st["made_folders"] = [d for d in st.get("made_folders") or [] if d not in gone]
    if os.path.exists(p["state"]):
        kept = load_state(p)
        kept["made_folders"] = [d for d in kept.get("made_folders") or [] if d not in gone]
        save_state(p, kept)


def no_password_line(p, name):
    """M175 (G6.34): the person's Gitea account is there from before and the skill holds no password for it."""
    return (f"Your Gitea account '{name}' is there from before: setup did not change it or its password, and the "
            "skill holds no password for it. If you do not know its password, the one step: "
            f"{setup_again(p, '--new-password')} (a password you set for it yourself then stops working).")


def setup_plan(p, st, new_password=False, backup=None):
    """What setup would do, step by step; with `backup` (the file's name as shown), what setup --from would (M278)."""
    plan = []
    made = folders_setup_makes(p)
    if made:
        plan.append("make the folders " + ", ".join(made) + " (not on this computer yet); uninstall takes each "
                    "away again once it is empty")
    if not (os.path.exists(p["bin"]) and sha256_of(p["bin"]) == pin_for_this_system()[1]):
        plan.append(f"download Gitea {GITEA_VERSION} for {'/'.join(system())} from {GITEA_BASE} and check its "
                    "pinned SHA-256 before running it")
    if backup:
        return plan + [f"bring back the forge, its copies and its settings from {backup} into {p['forge']}, reachable at "
                       "127.0.0.1 only, on a free port",
                       f"give the account that owns the copies a new key of its own in {p['mirror_key']}, readable only "
                       "by your account and this computer's administrators (your GitHub keys are not in a backup)"
                       ] + service_plan(p)
    if not os.path.exists(p["app_ini"]):
        plan.append("write the forge's settings: 127.0.0.1 only, a free port, SSH off, sign-up closed, sign-in "
                    "needed to see anything, Actions off, Gitea's own mirrors and migrations off, no update check")
    plan.append("prepare the forge's database (gitea migrate)")
    if not st.get("person"):
        plan.append(f"make your Gitea account '{person_name()}' (administrator) and save its first password in "
                    f"{p['password']}, readable only by your account and this computer's administrators")
    elif new_password:
        plan.append(f"give your Gitea account '{st['person']}' a new password, kept in {p['password']}, readable only by "
                    "your account and this computer's administrators; a password you set for it yourself stops working")
    elif not os.path.exists(p["password"]):
        plan.append(f"leave your Gitea account '{st['person']}' as it is, from before: setup does not change it or "
                    "its password, and the skill holds no password for it; if you do not know its password, the one "
                    f"step: {setup_again(p, '--new-password')}")
    if not st.get("mirror_user"):
        plan.append(f"make the '{MIRROR_USER}' account that owns the copies, with a key of its own in "
                    f"{p['mirror_key']}, readable only by your account and this computer's administrators")
    elif not os.path.exists(p["mirror_key"]):
        plan.append(f"give the '{st['mirror_user']}' account that owns the copies a new key of its own in "
                    f"{p['mirror_key']}, readable only by your account and this computer's administrators (its key went with uninstall)")
    else:
        # M156 (G6.23), its second case: the dry run names the write-over setup makes of a
        # kept key that could not be read (seen 2026-11-26 in a made home: at mode 000, the dry run said nothing)
        answer, why = key_file_read(p["mirror_key"], FORGE_KEY_FORM)
        if answer == "could not be read":
            plan.append(f"give the '{st['mirror_user']}' account that owns the copies a new key of its own in "
                        f"{p['mirror_key']}, readable only by your account and this computer's administrators, in place of the key file there now, which could not "
                        f"be read: {why}; that file is written over")
    return plan + service_plan(p)


def service_plan(p):
    """The plan's last steps, setup's and setup --from's alike."""
    plan = [f"copy this script to {p['script']}"]
    if plugin_place(__file__)[0]:
        plan.append("let the syncs follow the plugin: once Claude Code holds a newer release of it, the next timed sync "
                    "puts that release in the copy's place by itself, and status says so")
    screen = mac_screen_read()
    if system()[0] == "darwin" and screen is True:                     # M143: a step that works there
        plan.append("install the forge as your own service (a launch agent), which cannot start now: this account is "
                    "not logged in at this Mac's screen, and on a Mac the forge starts only in a login session at the "
                    "screen. Setup would stop there; log in to this account at this Mac's screen, then run setup")
    elif system()[0] == "darwin" and isinstance(screen, str):         # M331: unread is not a session
        plan.append(f"install the forge as your own service (a launch agent) and start it; {screen}, so setup may "
                    "stop there: run status")
    elif system()[0] == "darwin":
        plan.append("install the forge as your own service (a launch agent) and start it")
    else:
        base = os.path.dirname(p["unit"])
        plan.append(f"install the forge as your own service (a systemd user unit in {base}, the sync timer beside "
                    f"it) and start them; systemctl links them in {base}/default.target.wants and "
                    f"{base}/timers.target.wants, and uninstall takes the units and those links away")
    return plan


def own_forge_running(p):
    """True when a process of this account runs this mirror's forge binary on this folder; None when that could not
    be read (taken as yes: setup then moves nothing)."""
    me = os.getuid()
    if system()[0] == "darwin":
        try:
            out = subprocess.run(["ps", "-ww", "-x", "-U", str(me), "-o", "args="], capture_output=True, text=True,
                                 errors="replace", timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode != 0:
            return None
        return any(f"--config {p['app_ini']}" in x and os.path.dirname(p["bin"]) + "/gitea-" in x
                   for x in lines_of(out.stdout))
    try:
        pids = [x for x in os.listdir("/proc") if x.isdigit()]
    except OSError:
        return None
    for pid in pids:
        try:
            uid, exe, args = linux_proc(pid)
        except DoorUnread:
            continue
        if uid == me and our_forge(p, exe, args):
            return True
    return False


def move_forge_port(p, st):
    """G8.7 (the owner's condition 5): the forge's port moves only on a certain "other", after its service is
    stopped and no process of this account runs this forge's binary on this folder. Two forges on one data folder
    are worse than a mirror that stands, so otherwise nothing moves and it is said. 0 when moved."""
    old = st["port"]
    service(p, "stop")
    if own_forge_running(p) is not False:
        say(f"problem: another program holds the forge's port 127.0.0.1:{old}, and this mirror's own forge may "
            "still run on its folder, so setup did not move it: two forges on one folder would harm the copies. "
            f"Nothing else was changed. Run setup again{setup_with()} in a minute.")
        return 1
    port = free_port()
    with open(p["app_ini"], encoding="utf-8") as fh:
        ini = fh.read()
    ini = re.sub(r"^HTTP_PORT\s*=.*$", f"HTTP_PORT = {port}", ini, flags=re.M)
    ini = re.sub(r"^ROOT_URL\s*=.*$", f"ROOT_URL = http://127.0.0.1:{port}/", ini, flags=re.M)
    write_file(p["app_ini"], ini, 0o600)
    st["port"] = port
    save_state(p, st)
    say(f"The forge's address changed: another program holds 127.0.0.1:{old}, so the forge moves to "
        f"http://127.0.0.1:{port}/. Every copy stays.")
    return 0


def record_origin(st, here):
    """G9.8 (M63): where the skill was downloaded to, so that uninstall can name it as still here. Setup run again from
    its own copy keeps the record. G9.14 (the family's rule 29 (e)): Claude Code's plugin is kept by Claude Code's own
    list and the plugin's name alone, never by its version folder, which Claude Code replaces at each update and
    removes later. M271: a copy put there by hand ends what the follow had said of the one before."""
    for k in ("setup_from", "setup_from_file", "plugin_registry", "plugin_catalog", "followed", "follow_failed", "plugin_ahead"):
        st.pop(k, None)
    if plugin_registry_for(here):
        st["plugin_registry"], st["plugin_catalog"] = plugin_place(here)
    else:
        kind, where = downloaded_from(here)
        st["setup_from" if kind == "folder" else "setup_from_file"] = where


SETUP_LOCK_WAIT = 60        # seconds setup waits for a sync, which is mostly short, or another command to end; a timed sync, for setup


def setup_lock(p, fresh, began=False):
    """Setup holds the sync's own lock to its end (main lets it go). 0, or the code setup ends with, with why said.
    `fresh`, M159 (the owner's limit (3), 11-26): the forge's settings file is written new and the forge started again only
    while no sync uses the forge. Else M423 (G6.84): setup starts the forge, and a backup that runs has it off while it copies:
    a forge that starts under the dump leaves a backup that is cut and says it is whole. `began`: setup has made its folders
    already."""
    if _setup_held[0]:                              # held already
        return 0
    ok, why = take_lock(p)
    if ok is False and not fresh:
        said, leaves = lock_run_said(p), lock_holder(p) if lock_run(p) == "uninstall" else None
        say(f"{said[0].upper()}{said[1:]}. Setup waits up to {SETUP_LOCK_WAIT} seconds for it to end.")
        end = time.monotonic() + SETUP_LOCK_WAIT
        while ok is False and time.monotonic() < end:
            time.sleep(0.5)
            # uninstall --delete-copies lets the lock go before it asks for the number: it is waited for to its own end, one that
            # had the lock after another command too
            if lock_run(p) == "uninstall":
                said, leaves = lock_run_said(p), lock_holder(p)
            elif leaves is not None and command_of(leaves) in ("uninstall", None):
                continue
            else:
                leaves = None
                ok, why = take_lock(p)
    if isinstance(why, LockLeft):                   # M321
        say(f"{why}; then run setup again: {setup_again(p)}")
        return why.code
    if ok is None:
        say(f"Not now: {why}; then run setup again: {setup_again(p)}")
        return 3
    if not ok and fresh:
        sync_runs = lock_run(p) == "sync"
        say(f"Not now: {f'a sync is running (process {lock_holder(p)})' if sync_runs else lock_run_said(p)}, and setup writes the "
            f"forge's settings file new and starts the forge again with it only while no {'sync' if sync_runs else 'other command'} is "
            f"using the forge. Nothing was changed. The one next step: run setup again when {'the sync' if sync_runs else 'that'} has "
            f"ended: {setup_again(p)}")
        return 3
    if not ok:
        now = said if leaves is not None and lock_run(p) != "uninstall" else lock_run_said(p)
        say(f"Not now: {now}, and setup starts the forge only while no other "
            f"command of the mirror uses it or has it off. {'Setup has made only the folder ' + p['data'] + ' by now, if it was not there. ' if began else 'Nothing was changed. '}"
            f"The one next step: run setup again when that has ended: {setup_again(p)}"
            + (" (a first copy of many projects can take hours, and goes on by itself)" if lock_run(p) == "sync" else ""))
        return 3
    _setup_held[0] = True
    return 0


def setup_anew(p, args):
    """M423: setup has the lock now, and what it waited for has changed what setup had read: each stop and each choice is
    read again, main's own for a way back that is owed too (with --from those of setup_from)."""
    # What stands here now is what counts, both ways: an uninstall took all of it away, or another setup made a mirror here
    was = _made_start["fresh"]
    _made_start["fresh"] = home_fresh(p, but=("sync.lock",) + ((MADE_RECORD,) if was else ()))      # this run's own lock and its record
    if _made_start["fresh"] and not was:
        keep_lock_claimed(p)
    owed = way_back_owed(p, load_state(p))
    if owed:
        say(f"Stopped: {owed}. setup changed nothing; run it again after that.")
        return 2
    return setup_from(p, args) if getattr(args, "from_file", None) else cmd_setup(args)


def keep_lock_claimed(p):
    """M423: the record a take-on has just written anew (--use-this-folder) names the lock this setup holds, so a setup
    that is cut off after it leaves nothing the next one calls not the skill's."""
    if _setup_held[0]:
        claim(os.path.join(p["data"], "sync.lock"))


def cmd_setup(args):
    p = paths()
    # G8.7 (the owner's ruling: a floor is checked, not only named): before setup makes anything, it makes a
    # listener of its own for a moment and reads who holds it. A computer that does not say makes nothing here, so
    # no one finishes setup and then finds every sync stopped.
    floor = door_floor()
    if floor:
        say(floor + " Setup made nothing.")
        return 2
    if os.path.isdir(p["mirror_key"]) and not os.path.islink(p["mirror_key"]):
        # M156 (G6.23): a folder where the forge's key belongs is never written into or removed by setup
        say(f"Stopped: {p['mirror_key']} is a folder, where the '{MIRROR_USER}' account's key file belongs, so setup "
            f"cannot keep its key there. Nothing was changed. The one next step: move that folder out of "
            f"{os.path.dirname(p['mirror_key'])} (into a folder of your own, to keep it), then run setup again: "
            f"{setup_again(p)}")
        return 2
    pw_answer, pw_why = key_file_read(p["password"])
    if pw_answer == "could not be read":
        # M175 (G6.34): the kept password of the person's Gitea account is never written over on a read that failed,
        # with or without --new-password
        # (a folder of the skill's that cannot be entered stopped every command before this, at its floor)
        say(f"Stopped: the password file of your Gitea account, {p['password']}, could not be read: {pw_why}. Setup "
            "changed nothing, and never writes over that file. The one next step: move that file out of "
            f"{os.path.dirname(p['password'])} (into a folder of your own, to keep it), then run the same command "
            "again")
        return 2
    bus = bus_floor(p)                              # G1.24: the read-back's road, before the first write
    if bus:
        say(bus)
        return 2
    other = other_install_stop(p, "setup") or home_is_not_ours(p, getattr(args, "use_this_folder", False),
                                                                args.dry_run)
    if other:
        say(other)
        return 2
    what = not_a_lock(p)
    if what:                                        # M321 (G4.19): no setup ends 0 while every sync would stop on it
        why = not_a_lock_stop(p, what)
        say(f"Stopped: {why}; then run setup again: {setup_again(p)}")
        if args.dry_run:
            say("setup --dry-run: nothing is changed.")
        return why.code
    if getattr(args, "from_file", None):
        return setup_from(p, args)
    held = _setup_held[0]                           # M423: this is the second reading, under the lock
    cut = None if getattr(args, "use_this_folder", False) else cut_restore_stop(p, load_state(p))
    if cut and not held and not args.dry_run and os.path.isdir(p["data"]):      # M423: that restore may still be running
        code = setup_lock(p, False)
        return code if code else setup_anew(p, args)
    if cut:
        say(cut)
        return 2
    have = load_state(p).get("gitea")
    if have and have != GITEA_VERSION:
        say(f"This forge runs Gitea {have}, and this release of the skill pins {GITEA_VERSION}. Setup does not move "
            "the forge: run upgrade-forge, which makes a backup first. Nothing was changed.")
        return 2
    st = load_state(p)
    allow = not getattr(args, "no_linger", False)
    if not shutil.which("git"):
        say(git_missing_sentence() + " Nothing was changed.")
        return 2
    far = git_out_of_service_reach()
    if far:
        say(far)
        return 2
    new_password = getattr(args, "new_password", False)
    plan = setup_plan(p, st, new_password)
    if args.dry_run:
        back, note = (comes_back_by_itself(dry=True) if system()[0] == "darwin"
                      else linger_step(None, dry=True, allow=allow))
        say("setup --dry-run: nothing is changed.")
        tell([f"Setup would {step}." for step in plan]
             + [f"After a restart: {note}" if note else "After a restart it starts by itself.",
                lfs_missing() if not has_git_lfs() else ""] + open_folders(p))
        return 0
    if linger_unchosen(args, st):
        tell([f"After a restart: {linger_step(None, dry=True)[1]}"])
        say(linger_choice(p))
        return 2
    fresh = not os.path.exists(p["app_ini"]) and st.get("port")
    if fresh or os.path.isdir(p["data"]):           # M423: nothing is written, and no forge started, under another command
        code = setup_lock(p, fresh)
        if code:
            return code
        if not held and load_state(p) != st:        # another command ended meanwhile: uninstall, setup --from, a sync
            return setup_anew(p, args)
    take_on_now()
    keep_lock_claimed(p)
    made = folders_setup_makes(p)
    os.makedirs(p["data"], mode=0o700, exist_ok=True)
    code = setup_lock(p, False, began=True)         # M423: a new home had no place for it before
    if code:
        return code
    if not held and load_state(p) != st:
        return setup_anew(p, args)
    os.makedirs(p["conf"], mode=0o700, exist_ok=True)
    claim(p["conf"], "dir")
    st.pop("restoring", None)                  # M277: what stands here from now on is this setup's, not a restore's half
    record_made_folders(p, st, made)
    if fetch_forge(p, test_setting("WSM_GITEA_BASE"), getattr(args, "download_minutes", None)):
        say(f"Gitea {GITEA_VERSION} downloaded; checksum matches the pin.")
    else:
        say(f"Gitea {GITEA_VERSION} already here; checksum matches the pin.")
    claim(p["forge"], "tree:forge")
    fresh_ini = not os.path.exists(p["app_ini"])
    if fresh_ini:
        # M159 (G6.26): a settings file written anew keeps the forge's address where its port is free or the forge's
        # own (a forge still running from the file as it was), and the line says which
        old = st.get("port") if isinstance(st.get("port"), int) and PORT_FLOOR <= st.get("port") < 65536 else None
        keep = old and (port_is_free(old) or door(p, old) == "mine")
        port = old if keep else free_port()
        write_file(p["app_ini"], app_ini(p, port), 0o600)
        if old:
            say(f"The forge's settings file {p['app_ini']} is written new; the forge "
                + (f"keeps its address, http://127.0.0.1:{port}/." if keep else
                   f"has a new address, http://127.0.0.1:{port}/, since {old} is taken now."))
        st["port"] = port
    st.setdefault("port", int(ini_value(p["app_ini"], "server", "HTTP_PORT") or 0))
    try:
        door(p, st["port"], fresh=True, again="setup")
    except DoorShut as e:
        if e.kind != "other":
            say(str(e))
            return 1
        if move_forge_port(p, st):
            return 1
    for d in ("data", "log", "custom/conf"):
        os.makedirs(os.path.join(p["forge"], d), exist_ok=True)
    out = gitea(p, "migrate")
    if out.returncode != 0:
        raise SystemExit(f"Gitea could not prepare its database: {last_line(out.stderr)}. Run setup again{setup_with()}; if it "
                         "stops here again, Gitea's words above are the reason.")
    users = forge_users(p)
    give_password = pw_said = None
    if not st.get("person"):
        name = person_name()
        if name not in users:
            write_private(p["password"], create_user(p, name, admin=True) + "\n")
            say(f"Your Gitea account '{name}' is made. Its first password is in {p['password']} (readable only by "
                "your account and this computer's administrators).")
        elif not os.path.exists(p["password"]) and not new_password:
            pw_said = no_password_line(p, name)           # M175: among setup's last lines, below
        elif not new_password:
            say(f"Your Gitea account '{name}' is there from before: setup did not change it or its password.")
        else:
            give_password = name
        st["person"] = name
    elif new_password:
        give_password = st["person"]
    elif not os.path.exists(p["password"]):
        pw_said = no_password_line(p, st["person"])       # M175: among setup's last lines, below
    # M84: the key is made whenever its file is missing (after an uninstall that kept the copies, or a cut one), under
    # a name of its own, since Gitea refuses a key name the account already holds.
    key_answer, key_why = key_file_read(p["mirror_key"], FORGE_KEY_FORM)
    if not st.get("mirror_user") or key_answer != "read":
        # M156 (G6.23): a kept key that could not be read is made whole again from the forge, and said
        if key_answer == "could not be read":
            say(f"The '{MIRROR_USER}' account's key file {p['mirror_key']} could not be read: {key_why}. Setup gives "
                "the account a new key in its place.")
        had = MIRROR_USER in users
        if not had:
            create_user(p, MIRROR_USER, admin=False)
        out = gitea(p, "admin", "user", "generate-access-token", "--username", MIRROR_USER,
                    "--token-name", "windstorm-mirror" + ("-" + time.strftime("%Y%m%d%H%M%S", time.gmtime())
                                                          + "-" + os.urandom(3).hex() if had else ""),
                    "--scopes", MIRROR_SCOPES, "--raw")
        if out.returncode != 0 or not out.stdout.strip():
            raise SystemExit(f"Gitea did not give the mirror account its key; nothing was printed. Run setup again{setup_with()}.")
        write_private(p["mirror_key"], out.stdout.strip() + "\n")
        st["mirror_user"] = MIRROR_USER
        say(f"The '{MIRROR_USER}' account that owns the copies is {'there from before; it has a new key' if had else 'made; its key is'}"
            f" in {p['mirror_key']}.")
    here = os.path.abspath(__file__)
    if os.path.abspath(p["script"]) != here:
        with made_lock(p):                          # M271: never between the follow's last read and its rename
            copy_whole(here, p["script"])
        record_origin(st, here)
    st.update(version=VERSION, gitea=GITEA_VERSION)
    save_state(p, st)
    missing = set_up_misses(p, st)
    if missing:
        say(f"Setup did not finish: {missing} is not in place, so the other commands would say \"Run setup first.\" "
            f"Nothing was started. Run setup again{setup_with()}; if it stops here again, open an issue with this line.")
        return 1
    ok, why = install_service(p, restart=fresh_ini)
    timer_why = install_timer(p, int(setting(load_settings(p), "interval_min")))[1] if ok else ""
    shut, seen = None, []
    if ok:
        try:
            up = wait_forge(p, st["port"], seconds=SETUP_WAIT, again="setup", seen=seen)
        except DoorShut as e:
            up, shut = False, str(e)
    if not ok:
        say(f"The forge's service did not start: {why}")
        say(stopped_left_line(p))
    elif shut:
        ok = False
        say(shut)
    elif up:
        say(f"The forge runs as your own service on http://127.0.0.1:{st['port']}/ (this computer only).")
    else:                                           # M329 (G6.60): from the service manager's own read, never 0
        ok = False
        say(forge_not_up(p, st["port"], SETUP_WAIT, seen[0] if seen else forge_service_read(p)))
        if seen and seen[0][0] in STOPS_THE_WAIT:
            say(stopped_left_line(p))
    if give_password:
        said, given = new_forge_password(p, st, give_password) if ok and up else (
            f"Your Gitea account '{give_password}' was not given a new password: the forge did not answer. Run the "
            f"same command again once it does: {setup_again(p, '--new-password')}", False)
        say(said)
        ok = ok and given
    if timer_why:                                   # G1.17: the forge's own line stands; the sync's is its own
        ok = False
        say(f"The sync's timer is not on, so nothing is copied until it is: {timer_why}")
    elif ok:                                        # G1.24: a person's own entry is theirs, a warning
        warn = theirs_line(p)                       # read once, and what is said is what was read
        if warn:
            say(warn)
    if system()[0] == "darwin":
        back, note = comes_back_by_itself()
    else:
        back, note = linger_step(st, allow=allow)
        if not allow:
            st["linger_said"] = "no"
        elif getattr(args, "linger", False):
            st.pop("linger_said", None)
        save_state(p, st)
    # G10.6: no block here. An agent goes straight on after setup and its block was lost in a cold start; what the
    # person must hear before the go is in the announcement's block, the one they say go to.
    for line in (pw_said, "After a restart it starts by itself." if back and ok else "", note,
                 lfs_missing() if not has_git_lfs() else "",
                 *open_folders(p, close=True), PRIVATE_AS_THIS_COMPUTER):
        if line:
            say(line)
    return 0 if ok else 1


SKILL_REPO = "TheWindstorm/windstorm-mirror-for-github"
KEY_SHAPE = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")


SYNC_STILL = 2 * 3600       # seconds a running sync may finish no project before status names it


def sync_running(p):
    """(its process number, since when) of a sync of this skill that runs now, or None: the lock names a process whose
    own command line, read now, is a sync (one that is gone, or a number another program has now, is not)."""
    pid = lock_holder(p)
    if pid == "unknown":
        return None
    try:
        since = os.stat(os.path.join(p["data"], "sync.lock")).st_mtime
        _uid, exe, args = mac_proc(pid) if system()[0] == "darwin" else linux_proc(pid)
    except (OSError, DoorUnread):
        return None
    return (pid, since) if (skill_run(args, exe) or [""])[0] == "sync" else None


def sync_still_line(st, running, now):
    """M273: a problem when the sync that runs has finished no project for SYNC_STILL, or None. Each project's start is
    in the state before its copy begins, so the newest of those times is its last step."""
    pid, since = running
    steps = [epoch_of(rec.get(k)) for rec in (st.get("repos") or {}).values() for k in ("copying_since", "last_good")]
    last = max([since, *[x for x in steps if x <= now]])
    if now - last < SYNC_STILL:
        return None
    return (f"a sync runs since {local_time(stamp_of(since))} (process {pid}) and has finished no project since "
            f"{local_time(stamp_of(last))}, longer than the {SYNC_STILL // 3600} hours this tool gives it; no other sync "
            f"starts while it runs. The one next step: {end_sync_line(pid)} ; it ends that process only while it is still "
            "this sync, and the next timed sync starts by itself and does that project again")


def end_sync_line(pid):
    """M276: the step that ends a sync, with the copy of the tool that prints it: it is there, and it has the command
    (the copy setup made can be an older one: M269)."""
    return " ".join(["python3", "-I", shlex.quote(os.path.abspath(__file__)), "end-sync", str(pid)])


END_WAIT = 10       # seconds end-sync waits for the sync it told to end


def what_end_sync_finds(p, pid):
    """M276 (G6.51): what process `pid` is at this moment: "sync" (its command line is a sync of this skill's and it
    holds this mirror's lock), "gone", "another", or ("could not be read", why)."""
    state, said = process_state(pid) if pid > 0 else ("gone", "")
    if state != "runs":
        return state, said
    if said == OTHERS:
        return "another", ""
    try:
        _uid, exe, args = mac_proc(pid) if system()[0] == "darwin" else linux_proc(pid)
        if isinstance(args, str) and not args:      # an empty answer is no answer, never "another program"
            raise DoorUnread(False, "ps gave no command line")
    except DoorUnread as e:
        return ("gone", "") if process_state(pid)[0] == "gone" else ("could not be read", str(e))
    return ("sync" if (skill_run(args, exe) or [""])[0] == "sync" and lock_holder(p) == pid else "another"), ""


def cmd_end_sync(args):
    """M276 (G6.51): the step status prints for a sync that stands still. It may be typed long after it was printed, so
    what the number names is read again here, and only this mirror's own sync is told to end."""
    p, pid = paths(), args.process
    found, why = what_end_sync_finds(p, pid)
    if found == "gone":
        say(f"process {pid} is not running any more; nothing was ended. The next timed sync starts by itself.")
        return 0
    if found == "another":
        say(f"process {pid} is not a sync of this skill; nothing was ended. Run status again: it names a sync that "
            "stands still, if one does.")
        return 1
    if found != "sync":
        say(f"what process {pid} is could not be read ({why}); nothing was ended. Run the same line again.")
        return 1
    for s in (signal.SIGTERM, signal.SIGCONT):      # a stopped process takes the first only once it goes on
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, s)
    end = time.time() + END_WAIT
    while what_end_sync_finds(p, pid)[0] not in ("gone", "another"):
        if time.time() >= end:
            say(f"process {pid}, a sync of this skill, was told to end and is still there {END_WAIT} seconds later. Run "
                "the same line again in a minute; if it says this again, restart the computer: the next timed sync "
                "starts by itself after it.")
            return 1
        time.sleep(0.1)
    say(f"ended process {pid}, a sync of this skill. The next timed sync starts by itself and does again the project it "
        "was at.")
    return 0


def copy_seen(rec, last_sync):
    """M273: when a sync last saw this copy current, refreshed or read as unchanged on GitHub; for the last sync's own
    work that is when it ended, so the time a sync takes is never counted against the projects it did first."""
    seen = max(epoch_of(rec.get("last_good")), epoch_of(rec.get("unchanged_at")))
    began = epoch_of((last_sync or {}).get("began"))
    return max(seen, epoch_of(last_sync.get("at"))) if began and seen >= began else seen


def copy_state(rec, forge_refs, max_age, last_sync=None, as_of=None, began=None):
    """(current, why): G6.1 and G6.2. A copy is current only when a sync saw it current not long ago (M273), nothing
    stopped it, and the forge holds exactly the branches and tags GitHub last showed. There is no pardon. `as_of`:
    the time its age is counted to: now, or the start of a sync that runs. `began`: the start of a sync that runs, one
    that stands still too: the project it is at is not a stopped one (M274)."""
    if rec.get("copying_since") and not (began and epoch_of(rec["copying_since"]) >= int(began)):     # not the one at work
        return False, f"a copy was stopped part-way at {rec['copying_since']}; the next sync does it again"
    opens = (rec.get("problem") or "").startswith(WHOLE_BUT)      # copied all the same: said once that is read
    if rec.get("problem") and not opens:              # the reason, and since when the copy stands still (never "current")
        return False, (f"not refreshed since {rec['last_good']}; " if rec.get("last_good") else "") + rec["problem"]
    if not rec.get("last_good"):
        return False, "never copied yet"
    seen = copy_seen(rec, last_sync)
    if (as_of or time.time()) - seen > max_age:
        what = "last good refresh" if seen == epoch_of(rec["last_good"]) else "last read as current"
        return False, f"{what} {stamp_of(seen)}, older than twice the sync interval"
    held = {written(r): s for r, s in (forge_refs or {}).items() if not r.startswith("refs/heads/kept/")}
    but = rec.get("left_out") and held == {r: s for r, s in (rec.get("refs") or {}).items() if not written_not_text(r)}
    if opens and (but or held == (rec.get("refs") or {})):
        return False, rec["problem"]
    if but:
        return False, not_text_line(rec["left_out"])        # M120: true, and said once; behind, never "not refreshed"
    if held != (rec.get("refs") or {}):
        return False, "the copy's branches and tags differ from what GitHub last showed"
    return True, ""


def forge_refs_of(forge, name):
    out = forge_call(forge, None, "ls-remote", f"{forge.base}/{forge.user}/{name}.git", timeout=60)
    if out.returncode != 0:
        return None
    return {r: s for s, r in (line.split("\t", 1) for line in lines_of(out.stdout) if "\t" in line)
            if r.startswith(("refs/heads/", "refs/tags/")) and not r.endswith("^{}")}


def key_scan(p, st):
    """G6.3: every repository config in the forge and the skill's own files, for anything shaped like a key or
    equal to one the skill holds. Returns (files read, [paths where one was found]). The key files are skipped."""
    known = set(SECRETS)
    for path in [p["mirror_key"]] + [os.path.join(p["keys"], f) for f in (os.listdir(p["keys"]) if os.path.isdir(p["keys"]) else [])]:
        answer, key = key_file_read(path)       # M155: a key file that could not be read is said by status itself
        if answer == "read":
            known.add(key)
    known.discard("")
    skip = {os.path.realpath(p["mirror_key"]), os.path.realpath(p["password"])}
    if os.path.isdir(p["keys"]):
        skip |= {os.path.realpath(os.path.join(p["keys"], f)) for f in os.listdir(p["keys"])}
    files = []
    for root in (p["conf"], p["data"]):
        for d, dirs, names in os.walk(root):
            rel = os.path.relpath(d, p["data"])
            dirs[:] = [x for x in dirs if x not in ("objects", "lfs", "refs", "hooks", "logs", "info", "queues",
                                                    "indexers", "sessions", "avatars", "repo-avatars", "attachments",
                                                    "packages", "tmp", "bin")]
            for n in names:
                f = os.path.join(d, n)
                if os.path.realpath(f) in skip or n.endswith((".pack", ".idx", ".rev", ".db", ".db-journal")):
                    continue
                if d.endswith(".git") and n not in ("config", "description", "FETCH_HEAD", "packed-refs"):
                    continue
                files.append(f)
    found = []
    for f in files:
        try:
            with open(f, "rb") as fh:
                text = fh.read(2_000_000).decode("utf-8", "replace")
        except OSError:
            continue
        if KEY_SHAPE.search(text) or any(k in text for k in known):
            found.append(f)
    return len(files), found


def vt(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def gh_public(path, accept="application/vnd.github+json"):
    """One read of GitHub's API with no key at all (the skill's own releases). Returns (status, bytes)."""
    req = urllib.request.Request(github_api() + path, headers={"User-Agent": USER_AGENT, "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except (urllib.error.URLError, OSError):
        return 0, b""


def release_check(st, force=False):
    """G6.6: once a day, one call with no key for this skill's latest release. Returns lines to show."""
    rc = st.get("release_check") or {}
    due = force or time.time() - epoch_of(rc.get("at")) >= 86400
    if due and not force and epoch_of(st.get("github_wait_until")) > time.time():
        # G4.8 (M25): while GitHub's allowance waits for its reset, nothing at all is asked of GitHub, not even this
        # read with no key (a real machine saw status make it during the wait).
        return ["newer release: not asked while the sync waits for GitHub's reset; it is asked after it"]
    if due:
        try:
            code, raw = gh_public(f"/repos/{SKILL_REPO}/releases/latest")
            if code != 200:
                raise urllib.error.HTTPError("", code or 0, "no answer", None, None)
            body = json.loads(raw or b"null") or {}
            m = re.search(r"Pins Gitea (\d+\.\d+\.\d+)([^\n]*)", body.get("body") or "")
            rc = {"at": now_utc(), "tag": body.get("tag_name", ""), "gitea": m.group(1) if m else "",
                  "security": bool(m and "security fix" in m.group(2).lower())}
        except (urllib.error.URLError, OSError, ValueError) as e:
            rc = {"at": now_utc(), "error": getattr(e, "code", None) or "no answer"}
        st["release_check"] = rc
    if rc.get("error"):
        return [f"newer release: not known (GitHub gave {rc['error']}; it is asked again tomorrow)"]
    lines = []
    if rc.get("tag") and vt(rc["tag"]) > vt(VERSION):
        lines.append(f"newer release of this skill: {rc['tag']} (this is {VERSION}); self-update is your choice")
    if rc.get("gitea") and vt(rc["gitea"]) > vt(GITEA_VERSION):
        lines.append(f"that release pins Gitea {rc['gitea']} (this forge runs {GITEA_VERSION})"
                     + (", and names it a SECURITY FIX" if rc.get("security") else "")
                     + "; self-update then upgrade-forge is your choice. Nothing was changed.")
    return lines or [f"newer release: none (latest {rc.get('tag') or 'none'})"]


def own_addresses():
    """Every address of this computer's own network interfaces, as the system lists them (no other host is asked)."""
    found = set()
    for cmd in (["ip", "-o", "addr", "show"], ["ifconfig", "-a"]):
        try:
            out = run(cmd, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if out.returncode == 0:
            found |= set(re.findall(r"\binet6?\s+(?:addr:)?([0-9a-fA-F:.]+[0-9a-fA-F])", out.stdout))
            break
    phase("addresses listed")
    # G5.4 (M244): the system's resolver, asked for this computer's own name, has no limit of its own; it is asked
    # aside and waited for RESOLVER_WAIT at most. Past that its answer is "could not be read", said in status's notes.
    box = []

    def ask():
        try:
            box.append(socket.getaddrinfo(socket.gethostname(), None))
        except OSError as e:
            box.append(e)
    asker = threading.Thread(target=ask, daemon=True)
    asker.start()
    asker.join(RESOLVER_WAIT)
    phase("own name looked up")
    unread = None
    if asker.is_alive():
        unread = (f"this computer's own name could not be read from the system's resolver: it did not answer in "
                  f"{RESOLVER_WAIT} s, so only the addresses ip or ifconfig listed were tried")
    elif box and not isinstance(box[0], OSError):
        for info in box[0]:
            found.add(info[4][0])
    return sorted(a.split("%")[0] for a in found if a), unread


def answers_on(addresses, port, slow=None):
    """The addresses, other than this computer's loopback, on which something answers at this port. One that gave no
    answer within the limit goes into `slow`: that is not read, and never closed (M139; a refused one is closed)."""
    open_on = []
    for a in addresses:
        if a == "::1" or a.startswith("127."):
            continue
        fam = socket.AF_INET6 if ":" in a else socket.AF_INET
        if fam == socket.AF_INET6 and a.lower().startswith("fe80"):
            continue                               # link-local needs a scope to be tried
        try:
            with socket.socket(fam, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                got = s.connect_ex((a, int(port)))
                if got == 0:
                    open_on.append(a)
                elif slow is not None and got in (errno.EAGAIN, errno.EWOULDBLOCK, errno.ETIMEDOUT):
                    slow.append(a)
        except OSError:
            pass
    return open_on


EXPOSE_TEXT = """The forge listens on 127.0.0.1 only: no other computer can reach it, and this skill will not change that.

Opening it to other computers is your own choice and your own step. What it would mean:
- Anyone who can reach it can try to sign in. Its accounts and every copy are then guarded by passwords and keys
  alone, and a forge open to the internet is found and tried within hours.
- Gitea's updates become urgent: a security fix matters the day it is out (status says when one is pinned).
- The usual roads are a private network of your own devices (a VPN), or a reverse proxy with TLS in front of
  it. Both are outside this skill, and status reports the forge as reachable from outside each time it runs.
Nothing was changed."""


def cmd_expose(args):
    """G8.2: the skill does not open the forge; it says what opening it would mean."""
    say(EXPOSE_TEXT)
    return 0


def installed_version(path):
    """M269 (G6.46): the version of the tool's file at `path`, read in its text and never run: ('read', the version),
    ('not there', None), or ('could not be read', why)."""
    answer, got = tool_numbers(path)
    return (answer, got["version"]) if answer == "read" else (answer, got)


def numbers_in(data):
    """The numbers the bytes of this tool's file carry, each None where it is not there."""
    out = {}
    for k, form in (("version", rb'^VERSION = "(\d+\.\d+\.\d+)"'), ("gitea", rb'^GITEA_VERSION = "(\d+\.\d+\.\d+)"'),
                    ("form", rb"^SERVICE_FORM = (\d+)$")):
        m = re.search(form, data, re.M)
        out[k] = m.group(1).decode("ascii") if m else None
    return out


def tool_numbers(path):
    """numbers_in for the file at `path`, read in its text and never run, in open_kept's three answers."""
    answer, data = open_kept(path)
    if answer != "read":
        return answer, data
    got = numbers_in(data)
    return ("read", got) if got["version"] else ("could not be read", "no version is in it")


# ---------------------------------------------------------------- M271 (G9.35): the copy the syncs run follows the plugin

def plugin_rows(st):
    """Claude Code's list of installed plugins, the one setup was run from, as ('read', [(the plugin's name there, its
    row)]); ('none', None) where setup was not run from a plugin; ('could not be read', why)."""
    reg = plugin_record(st)[0]
    if not reg:
        return "none", None
    answer, got = kept_read(reg)
    if answer != "read":
        return "could not be read", f"{reg} " + ("is not there" if answer == "not there" else f"could not be read: {got}")
    rows = got.get("plugins") if isinstance(got, dict) else None
    if not isinstance(rows, dict):
        return "could not be read", f"{reg} is not in the form this tool reads"
    out = []
    for k, v in sorted(rows.items()):
        if k.split("@")[0] != PLUGIN:
            continue
        if not (isinstance(v, list) and v and all(isinstance(r, dict) and isinstance(r.get("installPath"), str)
                                                  and r["installPath"] for r in v)):
            return "could not be read", f"{reg} is not in the form this tool reads"
        out += [(k, r) for r in v]
    return "read", out


def plugin_enabled(reg, key, row):
    """Whether Claude Code has this plugin turned on in the scope that installed it: ('yes', None), ('no', the settings
    file that says so or does not name it), or ('could not be read', why). Only a plain true is a yes: an
    installed plugin that no settings file names was shown as disabled, seen once, on Claude Code 2.1.346. For a project's
    install the person's own settings of that project come first, as Claude Code reads them."""
    scope, where = row.get("scope"), row.get("projectPath")
    if scope == "user":
        files = [os.path.join(os.path.dirname(os.path.dirname(reg)), "settings.json")]
    elif scope in ("project", "local") and isinstance(where, str) and os.path.isabs(where):
        files = [os.path.join(where, ".claude", "settings.local.json")]
        if scope == "project":
            files.append(os.path.join(where, ".claude", "settings.json"))
    else:
        return "could not be read", "the scope it was installed in is not one this tool reads"
    for f in files:
        answer, got = kept_read(f)
        if answer == "not there":
            continue
        if answer != "read":
            return "could not be read", f"{f} could not be read: {got}"
        on = got.get("enabledPlugins") if isinstance(got, dict) else None
        if isinstance(on, dict) and key in on:
            return ("yes", None) if on[key] is True else ("no", f)
    return "no", files[-1]


def open_to_others(path, top):
    """Why another account on this computer could change `path`, the file itself or a folder from it up to `top`; None
    when none can."""
    accts, d = accounts(), path
    while True:
        why = loose(d, accts)
        if why:
            return d, why
        if d == top or os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)


def follow_read(p, st):
    """What the copy the syncs run is to do about the plugin, read and nothing changed: (word, what), where word is
    'none' (setup was not run from a plugin, the copy is from before this, or nothing newer is there), 'unread' (what:
    why), 'ready' or 'held' (what: the version, the file, and for held why, and the kind of step)."""
    answer, mine = tool_numbers(p["script"])
    if answer != "read" or mine["form"] is None:
        return "none", None
    answer, rows = plugin_rows(st)
    if answer == "none":
        return "none", None
    if answer != "read":
        return "unread", rows
    reg = plugin_record(st)[0]
    held = {}                                       # each folder named once, with the rows that name it
    for key, row in rows:
        held.setdefault(os.path.abspath(row["installPath"]), []).append((key, row))
    newest, unread = None, None
    for d in held:
        path = os.path.join(d, "scripts", "mirror.py")
        answer, got = tool_numbers(path)
        if answer != "read":
            unread = f"{path} " + ("is not there" if answer == "not there" else f"could not be read: {got}")
        elif vt(got["version"]) > vt((newest or ({"version": mine["version"]},))[0]["version"]):
            newest = got, path, held[d]
    if not newest:
        return ("unread", unread) if unread else ("none", None)
    got, path, named = newest
    what = {"version": got["version"], "gitea": got["gitea"], "form": got["form"], "file": path, "step": "setup"}

    def no(why, step="setup"):
        return "held", dict(what, why=why, step=step)
    if len(held) > 1:
        return no(f"Claude Code's list names {len(held)} folders for this plugin, and which one the syncs are to follow is "
                  "yours to say")
    top = os.path.dirname(reg)
    if not inside(path, top):
        return no(f"the plugin's folder is not inside Claude Code's own plugin folder, {top}")
    for key, row in named:
        on, why = plugin_enabled(reg, key, row)
        if on == "no":
            return no(f"this plugin is not marked enabled in that scope's settings ({why})", "off")
        if on != "yes":
            return no(f"whether this plugin is marked enabled in that scope's settings is not known: {why}")
    try:
        s_ = os.lstat(path)
        plain = stat.S_ISREG(s_.st_mode) and os.path.realpath(path) == os.path.join(os.path.realpath(top),
                                                                                   os.path.relpath(path, top))
    except OSError as e:
        return "unread", f"{path} could not be read: {opened_why(path, e)}"
    if not plain:
        return no("the plugin's file is reached over a link")
    if s_.st_uid != os.getuid():
        return no(f"the plugin's file belongs to {owner_words(s_.st_uid)}, not to you")
    wide = open_to_others(path, os.path.dirname(top))
    if wide:
        return no(f"{wide[0]}: {wide[1]}", "close")
    if got["gitea"] != (st.get("gitea") or GITEA_VERSION):
        return no(f"it pins Gitea {got['gitea']}, and the forge runs {st.get('gitea')}", "forge")
    if got["form"] != mine["form"]:
        return no("it writes the service files otherwise than they stand, which only setup does")
    return "ready", what


def after_timed_sync(p):
    """The last acts of a timed sync, under its lock: the copy follows the plugin (M271), and what has gone wrong in the
    background is dated (M272), so a session's one line can say since when. Neither changes the sync's own result."""
    follow_after_sync(p)
    try:
        st = load_state(p)
        before = json.dumps(st, sort_keys=True)
        word, what = follow_read(p, st)
        failed = st.get("follow_failed") or {}
        if (word == "held" and what["step"] != "off") or (word == "ready" and failed.get("to") == what["version"]):
            if (st.get("plugin_ahead") or {}).get("to") != what["version"]:
                st["plugin_ahead"] = {"to": what["version"], "since": now_utc()}
        elif word != "unread":
            st.pop("plugin_ahead", None)
        off, unread = linger_since_setup(p, st)
        if off:
            st.setdefault("linger_off_since", now_utc())
        elif not unread:
            st.pop("linger_off_since", None)
        if json.dumps(st, sort_keys=True) != before:
            save_state(p, st)
    except Exception as e:
        say(f"What stands in the background could not be dated ({type(e).__name__}); status reads it itself.")


def follow_after_sync(p):
    """At the end of a timed sync, under that sync's lock: where follow_read says ready, the plugin's file is read once
    into a temporary file beside the copy, checked there, and renamed over it. Whatever goes wrong, the old copy stays
    whole, the sync's result is its own, and the state keeps why for status."""
    if os.path.abspath(__file__) != os.path.abspath(p["script"]):
        return
    try:
        st = load_state(p)
        word, what = follow_read(p, st)
        if word != "ready":
            return
        old = VERSION
        try:
            why = follow_put(p, what)
        except (OSError, subprocess.SubprocessError) as e:
            why = f"{type(e).__name__}" + (f": {e.strerror}" if getattr(e, "strerror", None) else "")
        st = load_state(p)
        if why:
            st["follow_failed"] = {"to": what["version"], "at": now_utc(), "why": why}
            say(f"The copy the syncs run stays at {old}: version {what['version']}, which the plugin holds, could not be "
                f"put in its place ({why}). Nothing was changed.")
        else:
            st.pop("follow_failed", None)
            st["followed"] = {"from": old, "to": what["version"], "at": now_utc()}
            say(f"The copy the syncs run went from {old} to {what['version']}, after an update of the plugin. The next "
                "sync runs it.")
        save_state(p, st)
    except Exception as e:                          # never the sync's own result
        say(f"Whether the plugin holds a newer release could not be worked out ({type(e).__name__}); the copy the syncs "
            "run was left as it is.")


FOLLOW_PART = ".follow.tmp"


def follow_put(p, what):
    """"" when the plugin's file is in place, else why it is not. Every check is made on the bytes that are renamed. The
    part file has one name, in the skill's record before it is made, so setup run meanwhile, or after a run that was cut
    short here, knows it for the skill's; the next follow takes away what one left."""
    fd = os.open(what["file"], os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        data = f.read()
    got = numbers_in(data)
    if any(got[k] != what[k] for k in got):
        return "the plugin's file changed while it was read"
    tmp = p["script"] + FOLLOW_PART
    if os.path.lexists(tmp):
        rec, why = read_made(p)
        if not (rec or {}).get(tmp) == "file":
            return f"{tmp} is there, and the skill's record does not hold it"
        os.remove(tmp)
    claim(tmp)
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as f:
            os.fchmod(f.fileno(), 0o644)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        out = run([sys.executable, "-I", tmp, "--version"], timeout=60)
        if out.returncode != 0 or vt(out.stdout) != vt(what["version"]):
            return f"it did not run as {what['version']} on this computer"
        with made_lock(p):                          # setup puts its copy there under the same lock
            answer, now = installed_version(p["script"])
            if answer != "read" or vt(now) >= vt(what["version"]):
                return "the copy was changed meanwhile"
            os.replace(tmp, p["script"])
            claim(p["script"])
        return ""
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(tmp)
        unclaim(p, [tmp])


def follow_lines(p, st, late):
    """(problems, notes) on the plugin's newer release, for status. `late` is M269's line, or None: it gives way where
    this one says the same and more."""
    notes, done = [], st.get("followed") or {}
    if done.get("to"):
        notes.append(f"note: the copy the syncs run went from {done.get('from')} to {done['to']} at "
                     f"{local_time(done.get('at'))}, after an update of the plugin")
    word, what = follow_read(p, st)
    if word == "none":
        return [late] if late else [], notes
    if word == "unread":
        notes.append(f"note: whether the plugin holds a newer release for the syncs is not known: {what}")
        return [late] if late else [], notes
    mine = installed_version(p["script"])[1]
    ahead = vt(what["version"]) < vt(VERSION)       # status runs from a copy newer still: its own line stands too
    failed = st.get("follow_failed") or {}
    if word == "ready" and failed.get("to") != what["version"]:
        notes.append(f"note: the plugin holds version {what['version']}, and the syncs run {mine}: the next timed sync "
                     "puts it in their copy's place by itself")
        return [late] if late and ahead else [], notes
    plain = shows_as_is(what["file"])
    this = f"python3 -I {shlex.quote(what['file'])}"
    say_line = f": {this} setup" if plain else " (its path is not printed as it is, so no line is given)"
    if word == "ready":
        why = f"it could not be put in place at {local_time(failed.get('at'))} ({failed.get('why')})"
        step = f"run setup with that version, which says what stops it{say_line}"
    else:
        why = what["why"]
        step = {"close": "close it to other accounts (chmod go-w on that path); the next timed sync then takes it",
                "forge": "move the forge with that version, which makes a backup first"
                         + (f": {this} upgrade-forge ; then run setup with it: {this} setup" if plain else
                            ", then run setup with it (its path is not printed as it is, so no line is given)"),
                }.get(what["step"], f"run setup with that version, which puts it there and keeps every copy{say_line}")
    if what["step"] == "off":
        notes.append(f"note: the plugin holds version {what['version']}, and the syncs stay at {mine}, because {why}. The one "
                     f"next step, to have them run it: run setup with that version{say_line}")
        return [late] if late else [], notes
    line = (f"the plugin holds version {what['version']}, and the syncs run {mine}, because {why}. The one next step: "
            f"{step}")
    return [line] + ([late] if late and ahead else []), notes


def syncs_copy_line(p):
    """M269 (G6.46): (a problem, a note), each None or one line, on the copy of the tool the syncs run. Setup put it
    there, and an update of the plugin does not change it, so the copy status runs from may be another version. The
    step names the file that runs now: the installed copy's own setup would leave it as it is."""
    here = os.path.abspath(__file__)
    if os.path.abspath(p["script"]) == here:
        return None, None
    answer, got = installed_version(p["script"])
    if answer == "read" and vt(got) == vt(VERSION):
        return None, None
    if answer == "read" and vt(got) > vt(VERSION):
        return None, (f"the syncs run version {got} of this skill (the copy setup made, {p['script']}), newer than this "
                      f"one, {VERSION}. Setup run with this one would put the older version back: update the plugin first")
    plain = shows_as_is(here)
    this = f"python3 -I {shlex.quote(here)}"
    step = "run setup with this version, which puts it there and keeps every copy"
    forge_at = load_state(p).get("gitea")
    if plain and forge_at and forge_at != GITEA_VERSION:        # setup stops there and names upgrade-forge
        step = (f"move the forge with this version, which makes a backup first: {this} upgrade-forge ; then run setup "
                f"with it: {this} setup")
    else:
        step += (f": {this} setup" if plain else
                 " (the path of this version's file is not printed as it is, so no line is given)")
    if answer == "read":
        return (f"the syncs run version {got} of this skill (the copy setup made, {p['script']}), and this is {VERSION}: "
                f"an update of the plugin does not change that copy. The one next step: {step}"), None
    return (f"the copy of this skill the syncs run, {p['script']}, "
            + ("is not there, so no sync can run" if answer == "not there" else
               f"could not be read ({got}), so which version the syncs run is not known")
            + f". The one next step: {step}"), None


def linger_since_setup(p, st):
    """M270 (G6.47): (a problem, a note), each None or one line, on Linux's lingering where setup's record says that it
    was on when setup ended ("linger_by_setup" is there: True where setup switched it on, False where it was on before)
    and the person has not said no since. Read, never switched."""
    if system()[0] == "darwin" or "linger_by_setup" not in st or st.get("linger_said") == "no":
        return None, None
    state, said = linger_read()
    if state == "yes":
        return None, None
    if state == "unknown":
        return None, (f"whether lingering is still on for your account could not be read (loginctl answered {said}); it was "
                      "on when setup ended")
    return ("lingering is off for your account, and it was on when setup ended: the mirror stops when you log out, and "
            "after a restart it waits until you log in. The one next step, if you want it on again: run setup with your "
            f"yes to it: {own_command(p, 'setup', '--linger')} (if off is what you want, the same line with --no-linger, "
            "and status no longer says this)"), None


# ---------------------------------------------------------------- M207, M219 (G6.6, G6.37): the catalog's own copy

CATALOG_OLD = 7 * 86400         # a catalog copy older than this says nothing of what is out now


def catalog_read(here):
    """What Claude Code's local copy of the catalog this plugin came from lists, read and never fetched: ('none', None)
    where `here` was not installed from one; ('read', (the version its pin names, the copy's time)); or ('could not be
    read', why)."""
    reg, name = plugin_place(here)
    if not reg:
        return "none", None
    known = os.path.join(os.path.dirname(reg), "known_marketplaces.json")
    answer, got = kept_read(known)
    row = got.get(name) if answer == "read" and isinstance(got, dict) else None
    if not isinstance(row, dict) or not isinstance(row.get("installLocation"), str):
        return "could not be read", (f"{known} " + ("is not there" if answer == "not there" else f"could not be read: {got}"
                                                    if answer != "read" else "does not say where that copy is"))
    at = str(row.get("lastUpdated") or "")[:19] + "Z"
    path = os.path.join(row["installLocation"], ".claude-plugin", "marketplace.json")
    answer, got = kept_read(path)
    if answer != "read":
        return "could not be read", f"{path} " + ("is not there" if answer == "not there" else f"could not be read: {got}")
    ours = [x for x in (got.get("plugins") if isinstance(got, dict) else None) or [] if isinstance(x, dict)
            and x.get("name") == PLUGIN]
    src = ours[0].get("source") if len(ours) == 1 else None
    pin = re.fullmatch(r"v(\d+\.\d+\.\d+)", str(src.get("ref") or "")) if isinstance(src, dict) else None
    if not pin:
        return "could not be read", f"{path} names no release of this plugin in the form this tool reads"
    if not epoch_of(at):
        return "could not be read", f"{known} does not say when that copy was read"
    return "read", (pin.group(1), at)


def own_manifest_version(here):
    """The installed version as the copy's own manifest says it, never as its folder's name does."""
    answer, got = kept_read(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(here))), ".claude-plugin",
                                         "plugin.json"))
    v = got.get("version") if answer == "read" and isinstance(got, dict) else None
    return v if isinstance(v, str) and vt(v) else VERSION


def release_words(here, now=None):
    """The one line after the version (M207, M219): what the local catalog copy shows, with that copy's time and age;
    never "newest" on a read that failed or is old."""
    now = time.time() if now is None else now
    answer, got = catalog_read(here)
    mine = own_manifest_version(here) if answer != "none" else VERSION
    if vt(mine) == (0, 0, 0):
        return f"version: {mine}: not released"
    if answer == "none":
        return f"version: {mine}: installed without a catalog: no release check"
    if answer != "read":
        return f"version: {mine}: the catalog could not be read at {local_time(stamp_of(now))}: not known ({got})"
    listed, at = got
    days = max(0, int((now - epoch_of(at)) // 86400))
    read = f"{local_time(at)} ({'less than a day' if not days else '1 day' if days == 1 else f'{days} days'} ago)"
    if vt(listed) > vt(mine):
        return f"version: newer released: {listed} (you have {mine}), read from its catalog at {read}"
    if vt(listed) < vt(mine):
        return f"version: {mine}: the catalog's copy, read at {read}, lists {listed}, older than this copy ({mine}): not known"
    if now - epoch_of(at) > CATALOG_OLD:
        return (f"version: {mine}: the catalog's copy, read at {read}, lists this version; whether a newer one is out since "
                "then is not known")
    return f"version: the newest released ({mine}), read from its catalog at {read}"


# ---------------------------------------------------------------- M272 (G6.48): one line when a session starts

A_DAY = 86400


def nobody_there():
    """Whether Claude Code's own facts say that no person reads this session: print mode or an SDK's entrypoint."""
    return (os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0"
            or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"))


def none_chosen_since(st, settings):
    """M489: since when each sync stops because the include list matches no project GitHub shows, or "". Another list than the
    one a sync met is not judged here: the next sync does that."""
    was = st.get("none_chosen") or {}
    return was.get("since", "") if settings.get("include") and was.get("include") == settings["include"] else ""


def wrong_for_a_day(p, st, now):
    """What of the mirror has been wrong for a day or more, each as a few words, from the files on this computer alone:
    no program is started, nothing is asked of GitHub or the forge, and nothing is written."""
    out, s = [], load_settings(p)
    every = setting(s, "interval_min") * 60
    last = st.get("last_sync") or {}
    long_ago = max(A_DAY, 3 * every)
    ran = epoch_of(last.get("at"))
    if st.get("go"):
        since = ran or epoch_of(st["go"])
        mono, then = time.monotonic(), last.get("awake")
        awake = mono - then if isinstance(then, (int, float)) and 0 <= then <= mono else mono
        # a computer that was off or asleep owes no sync: only time it was awake since the last one counts
        none = none_chosen_since(st, s)
        if none and now - epoch_of(none) >= long_ago:           # M489: the syncs run, and each one stops at the list
            out.append(f"your include list matches none of your projects since {local_time(none)}, so no copy is refreshed")
        elif since and now - since >= long_ago and awake >= max(3600, 3 * every):
            out.append(f"no sync has run since {local_time(stamp_of(since))}")
        elif since and now - since < long_ago:
            dates = [copy_seen(r, last) or epoch_of(r.get("found_at")) or epoch_of(st["go"])
                     for r in (st.get("repos") or {}).values() if isinstance(r, dict) and not r.get("gone_since")]
            old = [x for x in dates if now - x >= long_ago]
            if old:
                first = min(old)
                out.append(f"{len(old)} of your copies {'is' if len(old) == 1 else 'are'} not refreshed, the oldest since "
                           f"{local_time(stamp_of(first))}")
    for owner, k in sorted((st.get("keys") or {}).items()):
        when = key_end_epoch((k or {}).get("expires") or "")
        if when is not None and when - now < 14 * A_DAY:
            out.append(f"the GitHub key for {owner} " + ("has ended" if when <= now else "ends soon")
                       + f" ({local_time(stamp_of(when))})")
    behind = st.get("plugin_ahead") or {}
    answer, mine = tool_numbers(p["script"])
    if behind.get("to") and now - epoch_of(behind.get("since")) >= A_DAY:
        out.append(f"the syncs stay at an older version than the plugin's {behind['to']} since {local_time(behind['since'])}")
    elif (answer == "read" and mine["form"] is None and vt(mine["version"]) < vt(VERSION)
          and now - os.stat(os.path.abspath(__file__)).st_mtime >= A_DAY):
        out.append(f"the syncs run version {mine['version']}, which does not follow the plugin ({VERSION})")
    off = st.get("linger_off_since")
    if off and now - epoch_of(off) >= A_DAY:
        out.append(f"lingering is off since {local_time(off)}, so the mirror stops when you log out")
    return out


def session_line(now=None):
    """The one line for the person, or "": the first thing wrong, how many more, and status with this file's own path."""
    now = time.time() if now is None else now
    here, p = os.path.abspath(__file__), paths()
    answer, st = kept_read(p["state"])
    if answer == "not there":
        return ""                                   # never set up here: nothing runs, so nothing can be wrong
    if answer != "read" or not isinstance(st, dict):
        found = ["its record could not be read"]
    elif set_up_misses(p, st):
        return ""
    else:
        found = wrong_for_a_day(p, st, now)
        if not found:
            answer, got = catalog_read(here)
            mine = own_manifest_version(here)
            if answer == "read" and vt(got[0]) > vt(mine):
                return (f"Windstorm Mirror for GitHub: version {got[0]} is released (you have {mine}). To take it: Claude "
                        "Code's own plugin update.")
            return ""
    more = f", and {len(found) - 1} more" if len(found) > 1 else ""
    show = (f": python3 -I {shlex.quote(here)} status" if shows_as_is(here) else ", the skill's own status command")
    return f"Windstorm Mirror for GitHub: {found[0]}{more}. What it means and the one next step{show}"


SESSION_LINE_LIMIT = 5          # seconds: a session never waits longer for its line


def cmd_session_line():
    """The plugin's session-start hook: a line in Claude Code's own form for the person (systemMessage), never a word to
    the model; nothing at all where no person reads the session, where nothing is wrong, or where it cannot tell. A read
    that hangs (a home on a network that went away) ends it at SESSION_LINE_LIMIT with nothing said."""
    signal.signal(signal.SIGALRM, lambda *_: os._exit(0))
    signal.setitimer(signal.ITIMER_REAL, SESSION_LINE_LIMIT)
    try:
        line = "" if nobody_there() else session_line()
    except Exception:                               # a session's start is never the place for this tool's own faults
        line = ""
    if line:
        try:
            put(sys.stdout, json.dumps({"systemMessage": line}) + "\n")
        except OSError:                             # it cannot be written: the session starts as if nothing was said
            with contextlib.suppress(OSError, ValueError):
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    signal.setitimer(signal.ITIMER_REAL, 0)
    return 0


def cmd_status(args):
    """G6: one line per problem, then the count of copies, then the forge, the keys, the disk and the syncs."""
    p = paths()
    try:
        st = load_state(p)
        s = load_settings(p)
    except KeptUnread as e:          # M151, M154, M157: a problem line, with its one step; nothing else is read
        say(f"problem: {e.path} {e.said}. The one next step: {kept_step(p, e)}.")
        return 1
    if set_up_misses(p, st):
        say(set_up_first(p, st))
        return 2
    try:
        answer, why = forge_ini_read(p)
        if answer == "could not be read":
            raise KeptUnread(p["app_ini"], why)
        forge = Forge(p, st)
    except KeptUnread as e:          # M155, M156, M159: the forge's key or settings, said with its one step
        say(f"problem: {e.path} {e.said}. The one next step: {kept_step(p, e)}.")
        return 1
    phase("files read")
    problems, notes = [], []
    if way_back_owed(p, st):                        # M259: until it is made, no copy refreshes
        problems.append(way_back_owed(p, st))
    lost = read_made(p)[1]
    if lost:                    # M158 (G6.25): said as that, never as another's files
        problems.append(f"{lost}, so the tool cannot tell which files in its folders it made: setup and uninstall "
                        "take nothing from them while it is so. The one next step: run "
                        f"{setup_again(p)}, which says what this means and what is yours to choose")
    for owner in sorted((s.get("owners") or {})):
        kp = key_path(p, owner)
        answer, why = owner_key_read(p, owner, s["owners"][owner])
        if s["owners"][owner].get("kind") == PUBLIC:            # M534
            notes.append(public_only_line(p, owner))
        if answer == "could not be read":
            problems.append(key_unread_line(p, owner, kp, why))
        elif answer == "not there":                 # M92: as after a restore; said at once, never by age alone
            problems.append(f"{owner}: no key is kept for it; run key set {owner}")
    if not shutil.which("git"):
        problems.append("git is not installed on this computer, so no copy can refresh until it is")
    problems += open_folders(p)                     # rule 28: said again each time, until it is closed
    phase("keys and folders read")
    try:
        code, ver = forge.call("GET", "/version")
        shut = shut_kind = None
    except DoorShut as e:                           # G8.7: said in its one line, and nothing sent to that port
        code, ver, shut, shut_kind = 0, None, str(e)[len("problem: "):], e.kind
    up = code == 200                                # the door read mine AND the forge answered
    phase("forge asked")
    screen = False if up or shut else mac_screen_read()     # M143: the cause is read, never guessed
    phase("screen read")
    no_screen = screen is True
    if isinstance(screen, str):                     # G5.4 (M244): the screen read could not be made
        problems.append(screen)
    if shut:
        problems.append(shut)
    elif no_screen:
        problems.append(f"the forge does not answer on 127.0.0.1:{st['port']}: {forge_no_screen(p)}")
    elif not up:
        # M105 (the family's rule 7): the problem line ends with its one step. Setup starts the forge again and keeps
        # every copy, or stops with its own reason (seen 2026-11-24 with the service's python3 taken away).
        problems.append(f"the forge does not answer on 127.0.0.1:{st['port']}; run setup again, which starts it and "
                        f"keeps every copy: {setup_again(p)}")
    elif (ver or {}).get("version") != GITEA_VERSION:
        problems.append(f"the forge runs Gitea {(ver or {}).get('version')}, and this release pins {GITEA_VERSION}"
                        + ("; upgrade-forge moves it, with a backup first" if vt((ver or {}).get("version")) < vt(GITEA_VERSION) else ""))
    max_age = 2 * setting(s, "interval_min") * 60
    running, as_of = sync_running(p), None
    what = not_a_lock(p)
    if isinstance(what, OSError):                   # M321 (G4.19): every sync stops on either, so it is a problem
        problems.append(f"{shown_as_is(os.path.join(p['data'], 'sync.lock'))} could not be read "
                        f"({what.strerror or type(what).__name__}), so whether it is the lock of a sync that runs now is not "
                        "known, no sync starts while it is so, and the skill leaves it alone. "
                        f"{lock_unread_step(p)} run status again")
    elif what:
        problems.append(f"{shown_as_is(os.path.join(p['data'], 'sync.lock'))} is {what}, not the sync's lock, so no sync "
                        "starts while it is there, and the skill never removes it. The one next step: move it out of "
                        f"{shown_as_is(p['data'])}, into a folder of your own to keep it; the next timed sync then starts "
                        "by itself")
    if running:
        still = sync_still_line(st, running, time.time())
        if still:
            problems.append(still)
        else:
            as_of = running[1]
    copied = behind = unreadable = no_lfs = left = 0
    for gid, rec in sorted((st.get("repos") or {}).items(), key=lambda x: (x[1].get("full_name") or "").lower()):
        name = rec.get("full_name") or gid
        if rec.get("gone_since"):
            under = ""
            with contextlib.suppress(CouldNotRead):         # M501: another project has that name now, so its copy lies under another
                cur = forge.by_id(rec["forge_id"]) if up and rec.get("forge_id") else None
                if cur and cur["name"].lower() != copy_name(name).lower():
                    under = f" under the name {shown_as_is(cur['name'])}"
            notes.append(f"note: {name}: {gone_words(p, rec, public_owners(s))} since {rec['gone_since']}; its copy is kept{under}")
            continue
        if not chosen(name, s)[0]:                  # M391: left out after it was copied: by your own word, no problem
            left += 1
            continue
        if rec.get("last_good"):
            copied += 1
        gone = False                                # M500: said by the forge itself, never taken from a read that failed
        try:
            cur = forge.by_id(rec["forge_id"]) if up and rec.get("forge_id") else None
            gone = bool(up and rec.get("forge_id") and not cur)
        except CouldNotRead:
            cur = None
        refs = forge_refs_of(forge, cur["name"]) if cur else None
        if rec.get("last_good") and refs is None:
            unreadable += 1
            if not shut:                            # G8.7: one line says why no copy was read; not one per copy
                problems.append(f"{name}: " + (COPY_NOT_THERE + own_command(p, "sync") if gone else "its copy could not be read from the forge"))
            continue
        ok, why = copy_state(rec, refs, max_age, st.get("last_sync"), as_of, running and running[1])
        if not ok:
            behind += 1
            problems.append(f"{name}: {why}")
        lacks = kept_lacking(p, gid, refs) if ok else []
        if lacks:
            problems.append(f"{name}: {KEPT_NOT_THERE.format(n=len(lacks), names=shown_names([written(x) for x in lacks]))}")
        if rec.get("lfs_missing"):
            no_lfs += 1
            problems.append(f"{name}: {LFS_NOT_IN_COPY}")
    none = none_chosen_since(st, s)
    if none:                                        # M489
        problems.append(f"your include list matches none of the projects GitHub shows your keys, so every sync since "
                        f"{local_time(none)} stopped, and no copy is made or refreshed. A name may be typed wrong, or have "
                        f"changed on GitHub. To see the list, and how to set or empty it: {own_command(p, 'config', 'include')}")
    if left:                                        # a count: the names come only when they are asked for (M47)
        notes.append(f"note: {copies_word(left)} of what your include list or exclude patterns leave out now {'is' if left == 1 else 'are'} "
                     f"kept as {'it was' if left == 1 else 'they were'} at {'its' if left == 1 else 'their'} last sync, and not "
                     "refreshed (to see the names, run: left-out)")
    for owner, k in sorted((st.get("keys") or {}).items()):
        if owner in public_owners(s):               # M534: no key, so no end of one
            continue
        exp = k.get("expires") or ""
        when = key_end_epoch(exp)
        if when is None:
            notes.append(f"key for {owner}: expiry not known" + (f" (GitHub sent '{exp[:40]}', which could not be read)"
                                                                if exp else "") + "; no warning before it ends can be promised")
            continue
        left = (when - time.time()) / 86400
        if left < 14:
            problems.append(f"the key for {owner} expires {exp}" + (" (it has expired)" if left < 0 else
                            f", in {int(left)} day(s): make a new one, then run key set {owner}"))
        notes.append(f"key for {owner}: expires {exp}")
    phase("copies read")
    free_mb = shutil.disk_usage(p["data"]).free // (1024 * 1024)
    floor_mb = setting(s, "disk_floor_mb")
    if free_mb < floor_mb:
        problems.append(f"only {free_mb} MB free on this disk, below the floor of {floor_mb} MB: syncs do not start")
    addrs, name_unread = own_addresses()
    if name_unread:
        notes.append("note: " + name_unread)
    slow = []
    outside = answers_on(addrs, st["port"], slow)
    if slow:
        notes.append(f"note: whether something answers on port {st['port']} at {', '.join(slow)} could not be read: no "
                     "answer in half a second")
    wide = door_wide(st["port"]) if outside and up else None
    beside, outside = (outside, []) if wide is False else ([], outside)     # M360: a program beside the forge is no problem of it
    phase("addresses tried")
    for a in outside:
        # "the forge" is what answers only when the door read mine, the forge answered and a listener takes every
        # address (the owner's ruling, 11-24: the subject of the sentence is what was read)
        problems.append(f"the forge answers on {a}, not only on 127.0.0.1: other computers may reach it" if wide else
                        f"a program answers on port {st['port']} at {a}, and it is not this mirror's forge as far as "
                        "this computer says" if shut_kind == "other" else
                        f"a program answers on port {st['port']} at {a}; whether it is this mirror's forge could not "
                        "be read")
    rec_s = read_made(p)[0]
    for f in service_files(p):                      # M150: a service file whose bytes could not be read, any road
        if os.path.lexists(f) and service_file_state(p, rec_s, f)[0] == "could not be read":
            problems.append(f"the service file {f} could not be read: {service_file_state(p, rec_s, f)[1]}, so this "
                            "tool cannot tell whether it is as setup wrote it, and never writes over it or removes it. "
                            f"The one next step: move that file out of {os.path.dirname(f)} (into a folder of your "
                            f"own, to keep it), then run {setup_again(p)}")
    if not no_screen:                               # G1.24: what the manager parsed, read now
        reads = {which: service_read(p, which) for which in ("forge", "sync")}     # each read once
        for which, (held, _, parts) in reads.items():
            if held in ("differs", "unread", "unrecorded"):
                problems.append(read_back_words(which, held, not_set_up(held), read_back_step(which, held, "status"),
                                                parts))
            elif held == "absent" and system()[0] == "darwin":
                # M150: the job's file, read by the one reader when launchd holds no job; one line, never a traceback
                f = p["plist"] if which == "forge" else os.path.join(os.path.dirname(p["plist"]), SYNC_LABEL + ".plist")
                answer, why = plist_job_args(f)
                if answer == "could not be read" and not any(f in x for x in problems):
                    problems.append(f"the {which}'s launch agent file {f} could not be read: {why}, so this tool "
                                    "cannot tell whose it is, and launchd holds no job for it now. The one next step: "
                                    f"move that file out of {os.path.dirname(f)} (into a folder of your own, to keep "
                                    f"it), then run {setup_again(p)}")
        warn = theirs_line(p, reads)
        if warn:
            notes.append("note: " + warn)
    phase("services read")
    late, ahead = syncs_copy_line(p)                # M269 (G6.46): the version the syncs run, read now
    behind_plugin, said_of_it = follow_lines(p, st, late)       # M271 (G9.35): and whether it follows the plugin
    problems += behind_plugin
    notes += said_of_it
    if ahead:
        notes.append("note: " + ahead)
    off, unread = linger_since_setup(p, st)         # M270 (G6.47): does the mirror still run while they are logged out
    if off:
        problems.append(off)
    if unread:
        notes.append("note: " + unread)
    when, tproblem = next_sync()
    phase("next sync read")
    if tproblem:
        problems.append(tproblem + (": this account is not logged in at this Mac's screen" if no_screen else ""))
    n, found = key_scan(p, st)
    if n == 0:
        problems.append("the key scan read no files, so it proves nothing")
    for f in found:
        problems.append(f"something shaped like a key, or a key itself, is in {f}")
    phase("key scan")
    asked = st.get("release_check")
    rel = release_check(st, force=getattr(args, "check_release", False))
    phase("release asked")
    unsaved = status_kept(p, st, asked)                     # M283: what status read is said all the same
    if unsaved:
        problems.insert(0, unsaved)
    if epoch_of(st.get("github_wait_until")) > time.time():
        notes.append(f"github: {spent_line(st)}")
    if plugin_removed(st):
        notes.append("plugin: " + PLUGIN_GONE.format(command=in_this_home(own_command(p, "uninstall"))))
    for x in problems:
        say(f"problem: {x}")
    say(release_words(__file__))
    say(f"copies: {status_count_words(st, s)}, {copied} copied, {behind} behind, {unreadable} unreadable"
        + (f", {no_lfs} without its large files" if no_lfs else ""))
    kept = (st.get("person_go") or {}).get("list")
    told = st.get("announced_list")
    # M488 (G3.31): a list changed since the go is read here too, not only by the next sync, which may stop before it says so
    out = [n for n in kept if not chosen(n, s)[0]] if isinstance(kept, list) and kept == told else []
    say(f"first copy: made on {local_time(st['go'])}, on your go" if st.get("go") else
        # M335 (G3.22): a kept go waits only for a sync, which the timer starts by itself
        f"first copy: your go is kept, for {len(kept)} repositories; the timer's next sync makes it (to start it now: "
        + own_command(p, "sync") + ")" if isinstance(kept, list) and kept == told and not out else
        f"first copy: your go was for another list ({len(kept)} repositories; your include list or exclude patterns now "
        f"leave out {len(out)} of them), so nothing is copied: in a terminal window of your own, run "
        + own_command(p, "go") + " (it shows what will be copied and waits for your Enter)" if out else
        f"first copy: your go was for another list ({len(kept)} repositories; it is {len(told or [])} now), so nothing "
        "is copied: in a terminal window of your own, run " + own_command(p, "go")
        + " (it shows what will be copied and waits for your Enter)" if isinstance(kept, list) else
        "first copy: waiting for your go, which can be given once the forge answers (see the problem above)"
        if no_screen else
        "first copy: waiting for your go: in a terminal window of your own, run " + own_command(p, "go")
        + " (it shows what will be copied and waits for your Enter); a sync then starts it")
    for x in notes:
        say(x)
    said_ver = ((ver or {}).get("version") if up else "(not asked: another program answers on its port)"
                if shut_kind == "other" else "(not asked: who holds its port could not be read)" if shut_kind else
                "(not answering)")
    say(f"forge: Gitea {said_ver} on http://127.0.0.1:{st['port']}/ (pinned {GITEA_VERSION})")
    say(f"disk: {free_mb} MB free (floor {floor_mb} MB)")
    others = [a for a in addrs if not (a == "::1" or a.startswith("127."))]
    if up:
        say((f"network: the forge answers on 127.0.0.1 only (tried {len(others)} other address(es) of this computer)"
             if not slow else f"network: the forge answers on 127.0.0.1 (tried {len(others)} other address(es) of this "
             f"computer; {len(slow)} could not be read, see the note above)")
            + (f"; a program that is not the forge answers on the same port number at {', '.join(beside)}" if beside else "")
            if not outside else f"network: {'the forge' if wide else 'a program'} answers on {', '.join(outside)} too")
    else:
        say("network: the forge was not reached, so where it answers was not checked (nothing answers on this port "
            + (f"at the {len(others)} other address(es) of this computer)" if not slow else
               f"at {len(others) - len(slow)} of the {len(others)} other address(es) of this computer; {len(slow)} could "
               "not be read, see the note above)") if not outside else
            f"network: the forge was not reached; a program answers on this port at {', '.join(outside)}")
    last = st.get("last_sync") or {}
    say(f"last good sync: {st.get('last_good_sync') or 'none yet'}")
    if last:
        kept = f"{last['unchanged']} unchanged" if "unchanged" in last else UNCHANGED_NOT_KEPT    # M346: never a 0 not kept
        say(f"last sync: {last.get('at')}, {last.get('copied', 0)} copied, {kept}, "
            f"{last.get('problems', 0)} problem(s), {last.get('calls', 0)} GitHub API call(s)"
            + (f"; stopped: {last['stopped']}" if last.get("stopped") else ""))
    if tproblem:
        say("next sync: none (see the problem above)")
    elif not up:                                    # M105: a time is not a promise while the forge does not answer
        say(f"next sync: {when if system()[0] == 'darwin' else 'will be tried at ' + when}; it cannot work until "
            "the forge answers")
    else:
        say(f"next sync: {when}")
    say(f"key scan: {n} file(s) read, " + (f"{len(found)} with a key in them" if found else "no key found"))
    for x in rel:
        say(x)
    return 1 if problems else 0


# ---------------------------------------------------------------- G7 restore, and the backup

ONLY_THIS_COMPUTER = {"http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
                      "all_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9",
                      "HTTPS_PROXY": "http://127.0.0.1:9", "ALL_PROXY": "http://127.0.0.1:9",
                      "no_proxy": "127.0.0.1,localhost", "NO_PROXY": "127.0.0.1,localhost"}


def scratch(p, what):
    os.makedirs(p["data"], mode=0o700, exist_ok=True)
    d = tempfile.mkdtemp(prefix=f"{what}-", dir=p["data"])
    try:
        claim(d, "tree:other")
    except BaseException:                          # M281: not on the record (a full disk, say), so it goes again
        with contextlib.suppress(OSError):
            os.rmdir(d)
        raise
    return d


def drop_scratch(p, d):
    """M194 (G9.24): a work folder goes, and once it is gone its entry leaves the record, so no entry stays for a
    path that is not there, nor for anything that was in it. One that could not be removed stays on the record, as
    it stays on the disk. M300: one with something mounted inside stays whole, and is named."""
    try:
        no_mount_inside(d)
        shutil.rmtree(d, ignore_errors=True)
    except MountedInside as e:
        why, step = e.why_and_step()
        say(f"problem: the work folder {shown_as_is(d)} was not removed: {why}. The one next step: {step}. Then remove "
            "that folder by hand.")
    if os.path.lexists(d):
        return
    with made_lock(p, make=False):
        rec, why = read_made(p)
        if rec:
            unclaim(p, [k for k in rec if k == d or k.startswith(d + os.sep)])


def clone_copy(forge, name, into):
    """A bare clone of one copy from the forge, with every host but this computer shut off (G7.2)."""
    out = forge_call(forge, None, "clone", "--quiet", "--bare", f"{forge.base}/{forge.user}/{name}.git", into,
                     env=ONLY_THIS_COMPUTER)
    if out.returncode != 0:
        return "the copy could not be cloned from the forge: " + last_line(out.stderr)
    if uses_lfs(into):
        if not has_git_lfs():
            return "it holds large files, and git lfs was not found here to check them"
        out = forge_lfs(forge, into, name, "fetch", "--all", "origin", env=ONLY_THIS_COMPUTER)
        if out.returncode != 0:
            return "its large files could not be fetched from the forge: " + last_line(out.stderr)
        out = forge_call(forge, into, "lfs", "fsck", env=ONLY_THIS_COMPUTER)
        if out.returncode != 0:
            return "its large files are damaged: " + last_line(out.stdout + out.stderr)
    return ""


def cmd_restore(args):
    p = paths()
    st = load_state(p)
    if set_up_misses(p, st):
        say(set_up_first(p, st))
        return 2
    try:
        door(p, st["port"], fresh=True, again="restore --check" if args.check else "status")
    except DoorShut as e:
        say(str(e))
        return 1
    forge = Forge(p, st)
    if args.to:
        return restore_to(p, st, forge, args.to, args.repository)
    if not args.check:
        say("Say what to do: restore --check, or restore --to <url> <owner/name>.")
        return 2
    # G7.5 (M53): a forge that does not answer is said as that, with its next step; it is not a finding about any
    # copy (a real machine was told "1 difference(s)" and a raw connection error, with no step).
    if forge.call("GET", "/version")[0] != 200:
        say(f"problem: the forge does not answer on 127.0.0.1:{st['port']}, so no copy could be checked; this says "
            "nothing about the copies themselves. It is your own service on this computer: run status; if it still "
            "does not answer, run setup, which starts it again and keeps every copy, then run restore --check again.")
        return 1
    work = scratch(p, "restore-check")
    diffs, unread, whole, total = [], [], 0, 0
    try:
        for gid, rec in sorted((st.get("repos") or {}).items(), key=lambda x: (x[1].get("full_name") or "").lower()):
            if not rec.get("forge_id"):
                continue
            total += 1
            name = rec.get("full_name") or gid
            try:
                cur = forge.by_id(rec["forge_id"])
            except CouldNotRead as e:
                unread.append(f"{name}: its copy could not be read: {e}")   # rule 6: not a difference
                continue
            if not cur:
                diffs.append(f"{name}: its copy is not in the forge")
                continue
            if rec.get("lfs_missing"):
                diffs.append(f"{name}: {LFS_NOT_IN_COPY}")
                continue
            into = os.path.join(work, gid + ".git")
            why = clone_copy(forge, cur["name"], into)
            if why:
                diffs.append(f"{name}: {why}")
                continue
            mine = 0
            try:
                held = refs_under(into, "refs/heads", "refs/tags")
                have = {written(r): s for r, s in held.items() if not r.startswith("refs/heads/kept/")}
            except NamesUnread as e:                                       # M307: not a difference
                unread.append(f"{name}: {e}")
                continue
            lacks = kept_lacking(p, gid, held)                             # M500
            if lacks:
                mine += 1
                diffs.append(f"{name}: {KEPT_NOT_THERE.format(n=len(lacks), names=shown_names([written(x) for x in lacks]))}")
            seen = last_seen_list(rec) or {}                               # written(): the state's one form
            for ref in sorted(set(have) | set(seen)):
                if have.get(ref) != seen.get(ref):
                    mine += 1
                    said, note = shown_one(ref)
                    diffs.append(f"{name}: {said} is {(have.get(ref) or 'missing')[:12]} in the copy, "
                                 f"{(seen.get(ref) or 'missing')[:12]} when GitHub was last seen{note}")
            out = git(into, "fsck", "--no-progress", "--no-dangling")
            if out.returncode != 0:
                mine += 1
                diffs.append(f"{name}: git fsck found damage: {last_line(out.stdout + out.stderr)}")
            if not mine:
                whole += 1
    finally:
        drop_scratch(p, work)
    for d in diffs + unread:
        say(d)
    say(f"restore check: {total} copies, {whole} whole, {len(diffs)} difference(s), {len(unread)} could not be read; "
        "nothing outside this computer was asked" + ("; run restore --check again when the forge answers" if unread else ""))
    return 0 if not diffs and not unread and total else 1


def github_hosts():
    hosts = {"github.com"}
    host = urllib.parse.urlsplit(github_git()).hostname
    if host:
        hosts.add(host.lower())
    return hosts


def last_seen_list(rec):
    """M135: GitHub's list of branches and tags as the sync last read it, as restore --check reads it (written(): the
    state's one form); None when the record holds no list at all (rule 6: never taken as none)."""
    if not isinstance(rec.get("seen_refs"), dict) and not isinstance(rec.get("refs"), dict):
        return None
    return rec.get("seen_refs") or rec.get("refs") or {}


def copy_asked_for(st, forge, typed):
    """M501 (G7.41): the record of the project `typed` names and None; or, where nothing may be sent for that name, the names its projects'
    copies lie under in the forge, beside the record that has no copy yet, or beside None where nothing says which project is meant. A project
    deleted on GitHub and made anew leaves two records with one name: the name means the one GitHub's list gave it to at the last sync, also
    one that stopped part way; with none there, the one that went last."""
    repos = st.get("repos") or {}
    recs = list(repos.values())
    if "/" not in typed:
        with contextlib.suppress(CouldNotRead):     # a forge that does not answer is said by restore_to
            under = forge.by_name(typed)
            if under:
                return next((r for r in recs if r.get("forge_id") == under["id"]), None), None
        return next((r for r in recs if (r.get("forge_name") or "").lower() == typed.lower()), None), None
    named = sorted((r for r in recs if (r.get("full_name") or "").lower() == typed.lower()),
                   key=lambda r: r.get("gone_since") or "9999", reverse=True)
    has = ((st.get("github_list") or {}).get("names") or {}).get(typed.lower())
    if has:
        now = repos.get(has) or {}
        named = [now] + [r for r in named if r is not now]
    if not named:
        return None, None
    one = has or len(named) == 1 or (named[0].get("gone_since") or "") != (named[1].get("gone_since") or "")
    if one and (named[0].get("forge_id") or not any(r.get("forge_id") for r in named)):
        return named[0] or None, None
    copies = [forge.by_id(r["forge_id"]) for r in named if r.get("forge_id")]
    return named[0] if one else None, [c["name"] for c in copies if c]


def restore_to(p, st, forge, url, repository):
    """G7.3: one copy, every branch and tag, into a new home the person names; never GitHub (INV1)."""
    if not repository:
        say("Name the repository: restore --to <url> <owner/name>.")
        return 2
    # M132 (family rule 31(B), a reviewer's world 20, 11-25): the --to value and the project's name are typed by a
    # person or their agent and passed on; each line shows them through the shown form, and no command carries one
    # that this tool does not print as it is. The restore itself uses them as they are.
    to, who = shown_as_is(url), shown_as_is(repository)
    note = "" if shows_as_is(url) and shows_as_is(repository) else f" ({SHOWN_CHANGED})"
    try:
        rec, lie = copy_asked_for(st, forge, repository)
        cur = forge.by_id(rec["forge_id"]) if rec and rec.get("forge_id") else None
    except CouldNotRead as e:
        say(f"The copy of {who}{note} could not be read: {e}. Nothing was pushed; try again when the forge answers.")
        return 1
    if lie is not None:
        names = ", ".join(shown_as_is(x) for x in lie)
        say("Nothing was sent. "
            + (f"More than one project is on record here under the name {who}{note}, and which of them is meant is not known. "
               "If the last sync did not end, run sync, then ask again" if rec is None else
               f"The project that last had the name {who}{note} on GitHub was never copied" if rec.get("gone_since") else
               f"The project that has the name {who}{note} on GitHub now has no copy yet: run sync, which makes it if your lists do "
               "not leave it out") + "."
            + (f" In your forge, the copies of projects with that name: {names}. To have one of them, give restore --to its name there." if names else ""))
        return 2
    # the line for GitHub names the copy where it lies now: another project's can lie under this name since
    stem = cur["name"] if cur else copy_name(repository) if "/" in repository and not rec else ""
    low = url.lower()
    host = (urllib.parse.urlsplit(url).hostname or re.sub(r"^[^@]*@([^:/]+).*$", r"\1", url)).lower()
    if any(h == host or host.endswith("." + h) for h in github_hosts()) or "github.com" in low:
        if not shows_as_is(url):
            say("This skill never writes to GitHub, so it will not restore there. The address given holds a character "
                f"this tool does not print as it is ({to}; {SHOWN_CHANGED}), so no line is given to put it back there "
                "yourself. Make the new, empty repository on GitHub, then run restore --to again with its address.")
            return 2
        # M132: one line a person runs as it is printed: the copy's own folder in the forge is on this computer, so
        # git needs no login to the forge; each part through shlex.quote, and none from a name it does not print.
        # The line pushes branches and tags by name, never --mirror and never with a plus (the maintainer's ruling,
        # 2026-11-27): --mirror would take away every name of a repository that holds names the copy lacks and write
        # over the rest; this form takes nothing away, and git refuses each name it cannot only move forward.
        folder = forge_folder(p, forge, stem) if stem else ""
        if not folder or not shows_as_is(folder):
            say("This skill never writes to GitHub, so it will not restore there. "
                + ("The copy's own folder in your forge could not be found" if not folder else
                   "The copy's folder holds a character this tool does not print as it is")
                + ", so no line is given to put it back there yourself. Run status to see the copies the forge holds, "
                  "and name one of them as owner/name.")
            return 2
        if not cur:                                 # the record can be lost with the disk's state file, and the copy still be there
            say(f"No project {who}{note} is on record here. What follows sends the copy that lies in your forge under the name {stem}: "
                "look what is in it before you send it.")
        large = uses_lfs(folder)
        if large is not False:                      # M450 (G7.25): Gitea keeps large files apart from the copy's folder
            here = "put-back.git"
            spec = " ".join(shlex.quote(x) for x in PUT_BACK_SPEC)
            # M502: with no address said, git lfs asks the server the project's own .lfsconfig names, not the one in the line; the form is git
            # lfs's own: beneath an https address, and for ssh the address itself
            large_at = shlex.quote(re.sub(r"(\.git)?/*$", ".git/info/lfs", url, count=1) if low.startswith("http") else url)
            say("This skill never writes to GitHub, so it will not restore there. "
                + ("This project keeps large files with Git LFS." if large else
                   "Whether this project keeps large files with Git LFS could not be read, so these lines take them along.")
                + " They lie apart from the copy's own folder, and a push from that folder alone would leave them behind. To put "
                  "the project back on GitHub yourself, make a new, empty repository there (made with no README or licence file in "
                  "it). Then run these four lines in a terminal, one after the other, each only when the one before it went well, "
                  "in a folder with room for the whole project and with git lfs installed:")
            say(f"  git clone --mirror {forge.base}/{forge.user}/{stem}.git {here}")
            say(f"  git --git-dir {here} -c lfs.url={forge.base}/{forge.user}/{stem}.git/info/lfs lfs fetch --all origin")
            say(f"  git --git-dir {here} -c lfs.url={large_at} -c lfs.pushurl={large_at} lfs push --all {shlex.quote(url)}")
            say(f"  {typed_git()} --git-dir {here} push {shlex.quote(url)} {spec}")
            say("The first two ask for your own login to your forge, the last two for your own login to GitHub. They send every "
                "large file, then every branch and tag of the copy, with its kept refs, and change nothing in the copy. Where that "
                "repository already holds a name of the copy's, git refuses that name and says so, unless the change only moves a "
                f"branch forward; nothing there is taken away. Afterwards the folder {here} can go. Before you take the mirror off, "
                "clone the new repository once and look at a large file in it.")
            return 2
        say("This skill never writes to GitHub, so it will not restore there. To put this project back on GitHub "
            "yourself, make a new, empty repository there (made with no README or licence file in it), then run this "
            "line in a terminal:")
        say(f"  {typed_git()} --git-dir {shlex.quote(folder)} push {shlex.quote(url)} " + " ".join(shlex.quote(s) for s in PUT_BACK_SPEC))
        say("Run it as it stands: it sends every branch and tag of the copy, with its kept refs, from the copy's own "
            "folder in your forge to the new repository, with your own login to GitHub, and changes nothing in the "
            "copy. Where that repository already holds a name of the copy's, git refuses that name and says so, "
            "unless the change only moves a branch forward; nothing there is taken away.")
        return 2
    if not cur:
        say(f"There is no copy of {who}{note} in the forge. Run status to see the copies it holds, and name one "
            "of them as owner/name.")
        return 2
    # The person's own git login for the new home; the skill's keys are not used there.
    out = run(["git", "ls-remote", url], env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), timeout=120)
    if out.returncode != 0:
        say(f"The new home could not be reached: {last_line(out.stderr)}. Nothing was pushed. Check the address, "
            "and that your own git login reaches it (git ls-remote <the address>), then run restore --to again.")
        return 1
    if out.stdout.strip():
        say("The new home is not empty, so nothing was pushed. Make a new, empty repository and name that.")
        return 1
    work = scratch(p, "restore-to")
    try:
        into = os.path.join(work, "copy.git")
        why = clone_copy(forge, cur["name"], into)
        if why:
            say(f"{who}{note}: {why}. Nothing was pushed. Run restore --check to see what the copy needs.")
            return 1
        try:                                        # M307: read before the push: what is sent is known, or nothing is sent
            mine_all = refs_under(into, "refs/heads", "refs/tags")
        except NamesUnread as e:
            say(f"{who}{note}: {e}. Nothing was pushed. Run restore --check, then restore --to again.")
            return 1
        mine = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        run(["git", "--git-dir", into, "remote", "add", "home", url], env=mine)
        said = uses_lfs(into)
        if said is None:
            say(f"Whether {who}{note} keeps files with Git LFS could not be read from its .gitattributes, so nothing "
                "was pushed. Run restore --check, then restore --to again.")
            return 1
        if said and has_git_lfs():
            # Large files first, to the new home by its own name (git lfs would otherwise ask the forge).
            # M502: and not to a server the project's own .lfsconfig names: git lfs reads that file by HEAD, which names nothing here now
            run(["git", "--git-dir", into, "symbolic-ref", "HEAD", "refs/windstorm/no-branch"], env=mine)
            out = run(["git", "--git-dir", into, "lfs", "push", "--all", "home"], env=mine, timeout=3600)
            if out.returncode != 0:
                say("The large files could not be put in the new home, so nothing else was pushed: "
                    + " / ".join(x.strip() for x in shown_lines(out.stderr)[-3:])
                    + ". Check that the new home takes large files, then run restore --to again.")
                return 1
        specs = ["refs/heads/*:refs/heads/*", "refs/tags/*:refs/tags/*", "^refs/heads/kept/*"]
        out = run(["git", "--git-dir", into, "-c", "core.hooksPath=/dev/null", *push_opts(), "push", "--quiet", "--atomic",
                   "home", *specs], env=mine, timeout=3600)
        if out.returncode != 0:
            say("The push to the new home failed: " + broke_off(" / ".join(x.strip() for x in shown_lines(out.stderr)[-4:]))
                + ". Run restore --to again into a new, empty repository; if it fails the same way, git's words are "
                  "the reason.")
            return 1
        sent = {r: s for r, s in mine_all.items() if not r.startswith("refs/heads/kept/")}
        back = run(["git", "ls-remote", url], env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), timeout=120)
        there = {r: s for s, r in (l.split("\t", 1) for l in lines_of(back.stdout) if "\t" in l)
                 if r.startswith(("refs/heads/", "refs/tags/")) and not r.endswith("^{}")}
        if there != sent:
            say("The new home does not hold what was sent; do not rely on it. Run restore --to again into a new, "
                "empty repository.")
            return 1
        heads = sum(1 for r in sent if r.startswith("refs/heads/"))
        say(f"restored {who}: {heads} branch(es) and {len(sent) - heads} tag(s) to {to}; "
            f"the kept refs stay in your forge{note}")
        # M128: a name GitHub held, in the copy, that the new home did not get is said by name, and the exit is not 0.
        # Only a GitHub branch named kept/... can be one (it shares its name with the copy's own kept refs, M127):
        # every tag and every other branch was sent, and "there != sent" above stops restore before this otherwise.
        held = {written(r) for r in mine_all}
        home = {written(r) for r in there}
        left = sorted(r for r in (rec.get("refs") or {}) if r in held and r not in home)
        # M135: a name GitHub's list held when the sync last read it, which the copy does not hold and so the new home
        # did not get, is said too (a name that is not text, one GitHub added since, one taken out of the copy), with
        # why where the record knows it; the exit is then not 0. What restore pushes does not change.
        seen = last_seen_list(rec)
        lacking = None if seen is None else sorted(r for r in seen if r not in home and r not in left)
        if seen is None:
            say(RESTORE_LIST_UNREAD.format(full=who + note))
        elif lacking:
            odd = sum(1 for r in lacking if written_not_text(r))
            say(RESTORE_LACKS.format(
                n=len(lacking),
                names=shown_names([r[len("refs/heads/"):] if r.startswith("refs/heads/") else "tag " + r[len("refs/tags/"):]
                                   for r in lacking]),
                why=f"; {odd} of them are not UTF-8 text, which the forge cannot hold" if odd else ""))
        if left:
            # Each name stands for itself only where it can be read as it is (rule 31: a name we did not write is
            # never handed to a shell raw): one whole line per name, every name, each part through shlex.quote.
            hidden = [r for r in left if not shows_as_is(r)]
            shown = [r[len("refs/heads/"):] for r in left]                  # only branches: every tag was sent
            say(RESTORE_LEFT_OUT.format(n=len(left), names=shown_names(shown)))
            folder = forge_folder(p, forge, cur["name"])
            if not folder:
                say("The copy's own folder in the forge could not be found, so no line is given to bring them over. "
                    "Run restore --check, and open an issue with these lines if it says the copy is whole.")
                return 1
            if not shows_as_is(url):
                say(RESTORE_TO_HIDDEN)
                say(f"  git --git-dir {shlex.quote(folder)} for-each-ref refs/heads/kept/")
                say(f"Each can be sent from the copy's own folder in your forge with {typed_git()} push, naming the new home and "
                    "the name yourself; that changes nothing in the copy.")
                return 1
            for r in left:
                if r not in hidden:
                    say(f"  {typed_git()} --git-dir {shlex.quote(folder)} push {shlex.quote(url)} {shlex.quote(r)}")
            if hidden:
                say(RESTORE_HIDDEN.format(n=len(hidden)))
                say(f"  git --git-dir {shlex.quote(folder)} for-each-ref refs/heads/kept/")
            say("Run each git line above as it stands, in a terminal: each sends one name from the copy's own folder "
                "in your forge to the new home, with your own login there, and changes nothing in the copy.")
            return 1
        return 0 if lacking == [] else 1
    finally:
        drop_scratch(p, work)


def service(p, verb):
    """Stop or start the forge's own service."""
    if system()[0] == "darwin":                       # G1.17: a stop ends once launchd has let go of the job
        if verb == "stop":
            return launchd_off(p, LAUNCHD_LABEL)[0] == "gone"
        out, _ = launchd_load(p, LAUNCHD_LABEL, p["plist"])
        return out is not None and out.returncode == 0
    else:
        cmd = ["systemctl", "--user", verb, SERVICE]
    return run(cmd).returncode == 0


IN_DUMP = re.compile(r"repos/([^/]+/[^/]+\.git)/(logs/)?(refs/(?:heads|tags)/.+|packed-refs)")      # where the dump holds names


def read_dump(tf):
    """M306 (G7.18): every member of the forge's dump, in one pass forward, and {project's folder: {branch or tag: its
    commit}} as the file itself holds them, since a disk that cannot keep two names apart shows one of them."""
    members, names, packed = [], {}, {}
    for m in tf:
        members.append(m)
        at = IN_DUMP.fullmatch(m.name)
        if at and m.isreg() and not at.group(2):
            text = tf.extractfile(m).read().decode("utf-8", "surrogateescape")
            if at.group(3) == "packed-refs":
                packed[at.group(1)] = {r: h for h, _, r in (x.partition(" ") for x in text.splitlines())
                                       if r.startswith(("refs/heads/", "refs/tags/")) and not h.startswith(("#", "^"))}
            else:
                names.setdefault(at.group(1), {})[at.group(3)] = text.strip()
    for repo, held in packed.items():
        names[repo] = {**held, **names.get(repo, {})}           # a name's own file goes before the packed list
    return members, names


def names_not_back(p, names):
    """M306 (G7.18): for each project whose branches and tags, read on the disk after a restore, are not what the backup
    file holds: (project's folder, [(branch or tag, why)], ""), or (project's folder, [], git's own words) where git
    could not read them, which says nothing about the names (rule 6: a failed read is not a no). The names are read as
    the disk has them, without the rewriting of accented letters that git does on a Mac."""
    out = []
    for repo, held in sorted(names.items()):
        got = git(os.path.join(p["forge"], "data", "gitea-repositories", *repo.split("/")), "-c",
                  "core.precomposeunicode=false", "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/tags")
        if got.returncode != 0:
            out.append((repo, [], last_line(got.stderr) or f"git ended with {got.returncode}"))
            continue
        now = {r: h for h, r in (x.split(" ", 1) for x in lines_of(got.stdout))}
        wrong = [(r, "missing" if r not in now else "at another commit") for r, h in sorted(held.items()) if now.get(r) != h]
        if wrong:
            out.append((repo, wrong, ""))
    return out


NOT_BACK = ("problem: {name}: {n} branch or tag name(s) are not in the copy that came back as the backup holds them "
            "({names}). The usual cause is a disk that keeps Feature and feature as one name, as a Mac's and Windows' do. "
            "Nothing of them is lost while you keep the backup file: setup --from with it brings them back on a computer "
            "whose disk keeps such names apart, a Linux computer say.")
NAMES_UNREAD = ("problem: {name}: the branches and tags of the copy that came back could not be read, so it is not known "
                "whether each is there as the backup holds it (git's words: {said}). Keep the backup file, and run restore "
                "--check, which reads every copy.")


def safe_extract(archive, into):
    """Takes archive out into the folder `into`. M486 (G7.30): the same pass goes on to the gzip's own end, where its check
    sum stands, so a file that was damaged after setup looked at it ends in an error here, before the forge's folder."""
    with open(archive, "rb") as f:
        zipped = f.read(2) == b"\x1f\x8b"
        f.seek(0)
        with (gzip.GzipFile(fileobj=f) if zipped else contextlib.nullcontext(f)) as whole:
            take_out(whole, into)
            while whole.read(1 << 20):
                pass


def take_out(file, into):
    with tarfile.open(fileobj=file) as tf:
        if hasattr(tarfile, "data_filter"):
            tf.extractall(into, filter="data")
            return
        root = os.path.realpath(into)
        for m in tf.getmembers():
            dest = os.path.realpath(os.path.join(into, m.name))
            if not dest.startswith(root + os.sep) or m.issym() or m.islnk() or m.isdev():
                raise SystemExit(f"The backup holds an entry that points outside it ({m.name}); nothing was restored. "
                                 "Name a backup made by this skill's own backup command.")
            if m.isreg():
                # M277 (G7.11): as the filter above does, or a restore that broke off could not go on: git keeps its
                # objects read-only. Apple's python3 3.9.6, read 2026-12-13, has none
                m.mode |= 0o600
        tf.extractall(into)


def cmd_backup(args):
    """G7.4: the forge's own dump, plus the skill's state and settings (never its keys), in one file only the
    person's account and the computer's administrators can read."""
    p = paths()
    st = load_state(p)
    if not st.get("port"):
        say(set_up_first(p, st))
        return 2
    try:
        lock_ok, why = take_lock(p)
    except OSError as e:                           # M282: not one byte free
        say(not_written(e, p["data"]))
        return 1
    if isinstance(why, LockLeft):                   # M321
        say(f"No backup was made: {why}; then run backup again.")
        return why.code
    if not lock_ok:
        say(f"No backup was made: {why}. Run backup again when it has ended.")
        return 3
    try:
        return make_backup(p, st, args.folder)
    finally:
        drop_lock(p)


_ended, _signals = [], {}       # M448: the signal that ended a backup from outside; the handlers that stood before


@contextlib.contextmanager
def ended_in_order():
    """M448 (G7.24): while the forge is off for a backup, a window that closes (SIGHUP), a program that tells this one to
    end (SIGTERM: an agent's own limit) and Ctrl+C all go one road: what must be done at the end is done, so the dump is
    ended, the forge is started again and read, and the lock goes last. A second signal cuts none of it. main() then ends by
    that same signal. A kill by force and a power cut run nothing."""
    def stop(sig, frame):
        if _ended:
            return
        _ended.append(sig)
        if sig == signal.SIGHUP:                    # nobody reads any more, and a line to a closed window raises
            sys.stdout = sys.stderr = open(os.devnull, "w")
        raise KeyboardInterrupt
    if os.name == "posix" and threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            if signal.getsignal(sig) in (signal.SIG_DFL, signal.default_int_handler):        # nohup's own word stands
                _signals[sig] = signal.signal(sig, stop)
    try:
        yield
    finally:
        if not _ended:
            signals_back()


def signals_back():
    while _signals:
        signal.signal(*_signals.popitem())


def end_by_signal(cmd):
    """M448: main()'s last step after ended_in_order: the words, where somebody still reads them, then the same signal."""
    sig = _ended[0]
    with contextlib.suppress(OSError):
        say(f"{cmd} was ended from outside before its own end. A backup that it finished is named above; without such a line it "
            "made none. Run it again, and let it take the time it needs.")
        sys.stdout.flush()
    signals_back()
    _ended.clear()
    signal.signal(sig, signal.SIG_DFL)
    os.kill(os.getpid(), sig)


def started_again(p, port):
    """The forge's start after a backup's dump, whatever the end of it is. Where the backup was cut (M448), the first cut may
    come right here, so the start is told once more then; and since nobody reads the forge after that, it is read now."""
    cut, here = sys.exc_info()[1], None
    try:
        started = service(p, "start")
    except KeyboardInterrupt as e:
        cut = here = e
        started = service(p, "start")
    if isinstance(cut, KeyboardInterrupt):
        with contextlib.suppress(OSError):
            say(forge_not_back(p, port, started) or "The forge was started again, and it answers.")
    if here:
        raise here
    return started


PART = ".part"                                     # M282: the end of a backup's name until the file is whole


def make_backup(p, st, folder):
    """The backup, in a work folder that goes whatever the end is: one that failed held what the dump had written by
    then, up to the size of every copy, and nothing took it away (M281). Only this run's own folder goes: one that an
    earlier run left is named with its size, and stays."""
    folder = os.path.abspath(os.path.expanduser(folder))
    work, at = None, folder
    try:
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            at = p["data"]
            work = scratch(p, "backup")
        except OSError as e:                       # M282: a full disk, a limit, a folder that cannot be written
            say(not_written(e, at))
            return 1
        with ended_in_order():
            return backup_by_way_of(p, st, folder, work)
    finally:
        left = None
        try:
            if work:
                drop_scratch(p, work)
        except OSError as e:                       # the folder is gone; its entry in the record could not be
            left = e
        for d in backup_left(p):
            shown, note = shown_one(d)
            whose = "this backup's" if d == work else "an earlier backup's"
            say(f"problem: {whose} work folder {shown}{note} is still there ({folder_mb(d)}). It is not a backup, and it "
                "may hold a part of every copy. The one next step: remove that folder by hand.")
        if left and not os.path.lexists(work):
            say(f"note: the work folder is gone, but the skill's record of it could not be written ({left.strerror}).")


def not_written(e, folder, need=0):
    """M282: what a backup that could not be written says: why, the room it needs where that is known, the step."""
    shown, note = shown_one(folder)
    if e.errno == errno.EEXIST and os.path.dirname(e.filename or "") == folder:      # M370: a backup's name goes by the second
        return (f"No backup was made: {shown}{note} holds one made in this same second, and none is written over. Wait a "
                "second, then run backup again. Keep every older backup.")
    if e.errno in (errno.ENOSPC, errno.EDQUOT):
        why = disk_full_why(e)
        step = (f"Make at least {need // 1048576 + 1} MB free there, then run backup again." if need else
                "Free enough room there for a second copy of everything, then run backup again.")
    else:
        why = f"the system said: {e.strerror or e}"
        step = "Once that is mended, or with another folder named, run backup again."
    return f"No backup was made: {shown}{note} could not be written to: {why}. {step} Keep every older backup."


def full_stop_words(p, e, cmd):
    """M283 (G6.52): a command met a full disk where it has no words of its own. The disk is named by the file the
    system named, or by the skill's folder of copies when that disk has no room; else it is said as not known."""
    at = e.filename if isinstance(e.filename, str) else ""
    if not at:
        with contextlib.suppress(OSError):
            if shutil.disk_usage(p["data"]).free < 1048576:
                at = p["data"]
    where = "a disk this command writes to" if not at else "the disk that holds {}{}".format(*shown_one(at))
    then = ("run status, which says what stands" if cmd == "upgrade-forge" else
            f"run {cmd} again")
    why = "is full" if e.errno == errno.ENOSPC else "has no room left for this account"
    return f"Stopped: {where} {why}, so {cmd} did not go to its end. The one next step: make room on that disk, then {then}."


def disk_full_why(e):
    return "the disk is full" if e.errno == errno.ENOSPC else "this account's share of the disk is used up"


def backup_left(p):
    """Work folders of a backup in the skill's folder of copies, by the form of their name; read under the skill's
    lock, so no other backup is running."""
    try:
        names = os.listdir(p["data"])
    except OSError:
        return []
    return [os.path.join(p["data"], n) for n in sorted(names) if re.fullmatch(r"backup-[a-z0-9_]{8}", n)
            and os.path.isdir(os.path.join(p["data"], n)) and not os.path.islink(os.path.join(p["data"], n))]


def folder_mb(d):
    total = 0
    for at, _, files in os.walk(d):
        for f in files:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(at, f)).st_size
    return f"{total / 1048576:.1f} MB"


def put_backup(name, parts):
    """M282: the file is written as NAME.part, read to have reached the disk, and only then takes a backup's name. On
    any error, Ctrl-C too, the part this run made goes, or is named as not a backup."""
    part = name + PART
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            with tarfile.open(fileobj=f, mode="w:gz") as tf:
                for path, inner in parts:
                    tf.add(path, arcname=inner)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(part, 0o600)
        if os.path.lexists(name):
            raise FileExistsError(errno.EEXIST, "a file of that name is there already", name)
        os.rename(part, name)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(part)
        if os.path.lexists(part):
            shown, note = shown_one(part)
            say(f"problem: {shown}{note} is not a backup, only a part of one, and it could not be removed. The one next "
                "step: remove that file by hand.")
        raise


def forge_ran_on(p):
    """M423 (G6.84): own_forge_running's answer right after a dump; a read that failed is made twice more, since a whole
    dump is thrown away on it."""
    runs = own_forge_running(p)
    for _ in range(2):
        if runs is None:
            time.sleep(0.5)
            runs = own_forge_running(p)
    return runs


def backup_by_way_of(p, st, folder, work):
    none_made, dump, dumped = None, None, False
    try:
        service(p, "stop")
        # G8.7: "stopped" is read by the door: another program that takes the port meanwhile is not our forge
        # running, and a door that stays unread is not said as either.
        gone = wait_stopped(p, st["port"])
        if gone == "running":
            none_made = ("The forge did not stop, so no backup was made (a backup of a running forge can be torn). Run "
                         "backup again; if the forge still does not stop, run status.")
        elif gone == "unread":
            none_made = (f"Who holds the forge's port 127.0.0.1:{st['port']} could not be read after the forge was told "
                         "to stop, so no backup was made (a backup of a running forge can be torn). Run backup again.")
        else:
            dump = os.path.join(work, "gitea-dump.tar.gz")
            out = gitea(p, "dump", "--type", "tar.gz", "--file", dump, "--tempdir", work)
            full = out.returncode != 0 and [n for n in (errno.ENOSPC, errno.EDQUOT)
                                            if os.strerror(n).lower() in (out.stderr or "").lower()]
            if full:                               # M282: "run backup again" alone would end the same way
                none_made = not_written(OSError(full[0], os.strerror(full[0])), p["data"])
            elif out.returncode != 0 or not os.path.exists(dump):
                none_made = (f"Gitea's dump failed: {last_line(out.stderr)}. No backup was made. Run backup again; if it "
                             "fails the same way, Gitea's words are the reason.")
            elif forge_ran_on(p) is not False:        # M423: started by hand, or by a setup of an older copy
                none_made = ("This mirror's forge runs, or whether it does could not be read, right after its dump was made with "
                             "the forge stopped. So no backup was made: a backup of a running forge can be torn. Run backup again, "
                             "and start neither the forge nor setup until it has ended.")
            else:
                dumped = True
    finally:
        try:
            if not dumped:                         # M281: before the forge starts: on a full disk it needs that room
                with contextlib.suppress(OSError):
                    drop_scratch(p, work)
        finally:
            started = started_again(p, st["port"])
    if none_made:
        say(none_made)
        away = forge_not_back(p, st["port"], started)
        if away:
            say(away)
        return 1
    name = os.path.join(folder, f"windstorm-mirror-backup-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.tar.gz")
    need, at = 0, p["data"]
    try:
        need = os.path.getsize(dump)
        skill = os.path.join(work, "skill")
        os.makedirs(skill)
        shutil.copyfile(p["state"], os.path.join(skill, "state.json"))
        if os.path.exists(p["settings"]):
            shutil.copyfile(p["settings"], os.path.join(skill, "settings.json"))
        write_file(os.path.join(skill, "VERSION"), VERSION + "\n")
        at = folder
        put_backup(name, ((dump, "gitea-dump.tar.gz"), (skill, "skill")))
    except OSError as e:
        with contextlib.suppress(OSError):
            drop_scratch(p, work)                  # before the wait for the forge, as above
        say(not_written(e, at, need if at == folder else 0))
        away = forge_not_back(p, st["port"], started)
        if away:
            say(away)
        return 1
    with contextlib.suppress(OSError):             # make_backup tries once more, and says what stays
        drop_scratch(p, work)                      # before the wait for the forge: it is as large as the backup
    n = sum(1 for r in (st.get("repos") or {}).values() if r.get("forge_id"))
    say(f"backup: {name} ({os.path.getsize(name) // 1024} KB, {n} copies), readable only by your account and this computer's administrators.")
    say("It holds the forge's own secrets, so keep it as private as the forge. Your GitHub keys are not in it.")
    st["last_backup"] = name
    away = forge_not_back(p, st["port"], started)
    if away:
        say("That backup is made and whole: do not make it again for this.")
        say(away)
        return 1
    return 0


def forge_not_back(p, port, started):
    """M279 (G7.13): after the forge was stopped for a moment and its service told to start: "" once the forge answers,
    else what is so, with the one next step. The service manager's "started" is not an answer: it says so before the
    forge listens. G8.7: another program that took the port meanwhile is said as that."""
    if not started:
        return ("problem: the forge's service did not start again, so the mirror stands still. The one next step: run "
                "setup, which starts it and keeps every copy.")
    seen = []
    try:
        if wait_forge(p, port, seconds=FIRST_START_WAIT, seen=seen):
            return ""
    except DoorShut as e:
        return str(e)
    read = seen[0] if seen else forge_service_read(p)       # M329 (G6.60): the service manager's own read
    if read[0] in STOPS_THE_WAIT:
        again = "is not running" if read[0] == "ended" else "did not start again"
        return (f"problem: the forge's service {again}, so the mirror stands still: {service_says(p, read)} "
                "The one next step, once that is mended: run setup, which starts it and keeps every copy.")
    return "problem: " + forge_not_up(p, port, FIRST_START_WAIT, read)


def stopped_left_line(p):
    """M94 (G6.41): what a setup that stopped before its forge ran left on this computer, as read now, and the one
    next step. Only paths that are there are named."""
    unit = p["plist"] if system()[0] == "darwin" else p["unit"]
    items = []
    for words, path in (("the folder of copies", p["data"]), ("the settings folder", p["conf"]),
                        ("the forge's service file", unit)):
        if os.path.lexists(path):
            shown, note = shown_one(path)
            items.append(f"{words} {shown}{note}")
    there = ", ".join(items) if items else "nothing of the skill's that this run could find"
    return (f"Setup stopped before the forge ran. It left on this computer: {there}. The one next step, once the line "
            f"above is mended: {setup_again(p)}; uninstall takes all of it off instead.")


# M92 (G6.40): what restore says of the keys is what status shows at that moment.
RESTORED_NO_KEYS = ("Your GitHub keys are not in a backup. To keep the copies current, make new keys and run key set "
                    "for each owner: {owners}. Until then, nothing of theirs is refreshed, and status names each owner "
                    "with no key as a problem, with its step.")


# M258 (G6.45): a list that no longer holds a project does not say which of the two it is, so both are said, always.
GONE_WORDS = "gone from GitHub (or no longer visible to its key)"


def gone_words(p, rec, public):
    """M534: a project made private is not in the list that GitHub shows without a key, and its line says so, with the way back."""
    owner = rec.get("owner") or ""
    if owner.lower() not in public:
        return GONE_WORDS
    return f"no longer in GitHub's public list (private now, or gone; if private, a key copies it again: {own_command(p, 'key', 'set', owner)})"


def github_count_words(n, read, owners, public=0):
    """M92 (G6.40): the count of sync's line and of status's. A number stands only for owners whose list was read:
    none read is said as that, never as 0; some read names how many of how many. M257 (G6.44): the number is what
    the keys show, and is said as that; what GitHub holds beyond them the tool cannot know."""
    if not read:
        return "nothing read from GitHub"
    show = "your keys show" if not public else "GitHub's public lists show" if public >= owners else "your keys and GitHub's public lists show"
    if read == owners:
        return f"{show} {n} on GitHub"
    return f"{show} {n} on GitHub for {read} of {owners} owners"


def status_count_words(st, s):
    """M257 (G6.44): the count the last sync that asked GitHub for its lists kept, never one made from the copies; the
    number the person's own lists left out of it, beside it. None kept yet (no sync has asked, or the state is from a
    release before this one) is said as that."""
    kept = st.get("github_list")
    if not kept:
        return "no count from GitHub yet (a sync makes it)"
    owners = {o.lower() for o in s.get("owners") or {}} | set(kept["owners"])
    words = github_count_words(kept["shown"], len(kept["owners"]), len(owners), len(public_owners(s)))
    return words + (f" ({kept['left_out']} of them left out by your lists, at the last count)" if kept["left_out"] else "")


def gzip_damage(path):
    """M486 (G7.30): what is wrong in the gzip'd file at path, read to its very end, or "". Its check sum and its length
    stand there, behind the tar's own end, so a listing or a restore alone never reads them: one changed bit gave
    other bytes and no word. "" too for a file that is no gzip. A read that fails is raised, never taken for whole."""
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"\x1f\x8b":
                return ""
            f.seek(0)
            with gzip.GzipFile(fileobj=f) as z:
                while z.read(1 << 20):
                    pass
    except (EOFError, zlib.error, gzip.BadGzipFile) as e:
        return str(e) or type(e).__name__
    return ""


def backup_wrong(path):
    """G7.10 (M95): what a file named to setup --from is, read before setup's first write, by its listing alone:
    (None, "") for a backup of this skill (it holds the forge's dump and the skill's state), else one of four
    answers with why: "not there", "cut short" (M282: it ends before its end, or is damaged), "could not be read"
    (with the system's words) or "not a backup"."""
    try:
        why = gzip_damage(path)                # first: a listing of a damaged file can end early without a word
        if why:
            return "cut short", why
        with tarfile.open(path) as tf:
            files = {m.name for m in tf.getmembers() if m.isfile()}
    except FileNotFoundError:
        return "not there", ""
    except tarfile.TarError:
        return "not a backup", ""
    except (EOFError, zlib.error) as e:
        return "cut short", str(e) or type(e).__name__
    except OSError as e:
        return "could not be read", getattr(e, "strerror", None) or str(e) or type(e).__name__
    if {"gitea-dump.tar.gz", "skill/state.json"} <= files:
        return None, ""
    return "not a backup", ""


def setup_from(p, args):
    """G7.4: a new computer with only the backup file and the skill gets back every copy."""
    had = load_state(p)
    if had.get("port") and had.get("restored_from"):
        # M94 (G6.41): a restore here that stopped before its forge ran is gone on with by setup, never by --from again
        shown, note = shown_one(had["restored_from"])
        say(f"This computer already has a forge of this skill, restored from {shown}{note} at "
            f"{had.get('restored_at') or 'a time not recorded'}; setup --from is for a new one. Nothing was changed. If "
            "that restore stopped before its forge ran, run setup next; it starts the forge from what was restored: "
            f"{setup_again(p, drop=('--from',))}")
        return 2
    if had.get("port"):
        say("This computer already has a forge of this skill; setup --from is for a new one. Nothing was changed. "
            "Run setup --from on the new computer; this one keeps its own forge.")
        return 2
    over = restore_over_stop(p, had)
    if over:
        say(over)
        return 2
    dry = getattr(args, "dry_run", False)
    if not dry and linger_unchosen(args, {}):
        tell([f"After a restart: {linger_step(None, dry=True)[1]}"])
        say(linger_choice(p))
        return 2
    src = os.path.abspath(os.path.expanduser(args.from_file))
    # M95: the file is read before the first write, so "Nothing was changed" is true when it is said.
    with contextlib.suppress(OSError):              # M486: a slow disk takes its time for a large file
        if os.path.getsize(src) >= 200 << 20:
            say(f"Reading the backup file to its end first, {os.path.getsize(src) >> 20} MB: is it whole?")
    wrong, why = backup_wrong(src)
    shown, note = shown_one(src)
    if wrong == "not there":
        say(f"There is no file at {shown}{note}. Nothing was changed. Name the file this skill's own backup command "
            "made.")
        return 2
    if wrong == "cut short":
        say(f"{shown}{note} is only a part of a file, or is damaged ({why}), so nothing can be restored from it. Nothing "
            "was changed. Name another backup: an older one, say.")
        return 2
    if wrong == "could not be read":
        say(f"{shown}{note} could not be read ({why}). Nothing was changed. Make it readable by this account (or copy "
            f"it to a folder of yours), then run setup --from again with it{setup_with(drop=('--from',), lead=', and with')}.")
        return 2
    if wrong:
        say("That file is not a backup of this skill. Nothing was changed. Name the file this skill's own backup "
            "command made.")
        return 2
    pin_for_this_system()                      # M95: a system with no pinned Gitea stops here, before the first write
    if dry:                                    # M278 (G7.12): the same stops, then what it would do, and no write
        say("setup --from --dry-run: nothing is changed.")
        back, note_ = (comes_back_by_itself(dry=True) if system()[0] == "darwin"
                       else linger_step(None, dry=True, allow=not getattr(args, "no_linger", False)))
        tell([f"Setup would {step}." for step in setup_plan(p, {}, backup=shown + note)]
             + [f"After a restart: {note_}" if note_ else "After a restart it starts by itself."])
        return 0
    if os.path.isdir(p["data"]):               # M423: as setup without --from, nothing is written under another command
        code = setup_lock(p, False)
        if code:
            return code
        if load_state(p) != had:
            return setup_anew(p, args)         # that command has changed what stands here: each stop is read again
    take_on_now()                              # M158: the folder is taken on after the last stop before the first write
    keep_lock_claimed(p)
    made = folders_setup_makes(p)
    os.makedirs(p["data"], mode=0o700, exist_ok=True)
    code = setup_lock(p, False, began=True)
    if code:
        return code
    if load_state(p) != had:                   # as above, for a home that was new a moment ago
        return setup_anew(p, args)
    os.makedirs(p["conf"], mode=0o700, exist_ok=True)
    claim(p["conf"], "dir")
    # M277 (G7.11): the mark that a restore began here, kept whole before the first write into the forge's folder and
    # dropped by the save that ends it, the one that puts the port in. While it stands, --from may run again.
    begun = {"made_folders": had.get("made_folders") or [],
             "restoring": {"file": os.path.basename(src), "path": src, "at": now_utc()}}
    record_made_folders(p, begun, made)
    fetch_forge(p, test_setting("WSM_GITEA_BASE"), getattr(args, "download_minutes", None))
    work = scratch(p, "setup-from")
    try:
        old_st, dump, bad = None, os.path.join(work, "dump"), ""
        os.makedirs(dump)
        try:                        # M486 (G7.30): all of it is out and read to its end before the forge's folder is touched
            safe_extract(src, work)
            old_st = load_json(os.path.join(work, "skill", "state.json"), None)
            if old_st and os.path.exists(os.path.join(work, "gitea-dump.tar.gz")):
                with tarfile.open(os.path.join(work, "gitea-dump.tar.gz")) as tf:
                    in_file = read_dump(tf)[1]
                safe_extract(os.path.join(work, "gitea-dump.tar.gz"), dump)
        except (EOFError, zlib.error, gzip.BadGzipFile, tarfile.TarError) as e:
            bad = str(e) or type(e).__name__
        if bad or not old_st or not os.path.exists(os.path.join(work, "gitea-dump.tar.gz")):
            # M95: this is after the first writes, so what stays is said, never "Nothing was changed"
            # M280: this run restored nothing and says so: its mark goes, and one that stood before it stands again
            begun.pop("restoring")
            if isinstance(had.get("restoring"), dict):
                begun["restoring"] = had["restoring"]
            save_state(p, begun)
            say((f"{shown}{note} is only a part of a file, or is damaged ({bad}), and nothing was restored from it. " if bad else
                 "The record inside that file (skill/state.json) could not be used, so the file is not a whole backup of "
                 "this skill and nothing was restored from it. ") + "Name another file this skill's own backup command made. "
                "What setup made here by then, its folders and the forge's program, stays and is used by the next "
                "setup; uninstall takes it off.")
            return 1
        f = p["forge"]
        os.makedirs(f, mode=0o700, exist_ok=True)
        claim(f, "tree:forge")
        if os.path.isdir(os.path.join(dump, "custom")):
            shutil.copytree(os.path.join(dump, "custom"), os.path.join(f, "custom"), dirs_exist_ok=True)
        shutil.copytree(os.path.join(dump, "data"), os.path.join(f, "data"), dirs_exist_ok=True)
        if os.path.isdir(os.path.join(dump, "repos")):
            shutil.copytree(os.path.join(dump, "repos"), os.path.join(f, "data", "gitea-repositories"), dirs_exist_ok=True)
        os.makedirs(os.path.join(f, "log"), exist_ok=True)
        with open(os.path.join(dump, "app.ini"), encoding="utf-8") as fh:
            ini = fh.read()
        old = (re.search(r"^WORK_PATH\s*=\s*(.+)$", ini, re.M) or [None, ""])[1].strip()
        port = free_port()
        if old:
            ini = ini.replace(old, f)
        ini = re.sub(r"^HTTP_PORT\s*=.*$", f"HTTP_PORT = {port}", ini, flags=re.M)
        ini = re.sub(r"^ROOT_URL\s*=.*$", f"ROOT_URL = http://127.0.0.1:{port}/", ini, flags=re.M)
        ini = re.sub(r"^HTTP_ADDR\s*=.*$", "HTTP_ADDR = 127.0.0.1", ini, flags=re.M)
        os.makedirs(os.path.dirname(p["app_ini"]), exist_ok=True)
        write_file(p["app_ini"], ini, 0o600)
        settings = os.path.join(work, "skill", "settings.json")
        if os.path.exists(settings):
            write_file(p["settings"], json.dumps(load_json(settings, {}), indent=1) + "\n", 0o600)
    finally:
        drop_scratch(p, work)
    for step in (["migrate"], ["admin", "regenerate", "hooks"]):
        out = gitea(p, *step)
        if out.returncode != 0:
            raise SystemExit(f"Gitea could not {' '.join(step)}: {last_line(out.stderr)}. The forge's data is in "
                             "place, and the forge is not ready: open an issue with this line.")
    user = old_st.get("mirror_user", MIRROR_USER)
    out = gitea(p, "admin", "user", "generate-access-token", "--username", user,
                "--token-name", "windstorm-mirror-" + time.strftime("%Y%m%d%H%M%S", time.gmtime()),
                "--scopes", MIRROR_SCOPES, "--raw")
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit("Gitea did not give the mirror account a new key; nothing was printed. The forge's data "
                         "is in place, and the sync cannot reach it: open an issue with this line.")
    write_private(p["mirror_key"], secret(out.stdout.strip()) + "\n")
    st = dict(old_st, port=port, version=VERSION, gitea=GITEA_VERSION, restored_from=os.path.basename(src),
              restored_at=now_utc(), made_folders=begun["made_folders"])
    st.pop("keys", None)
    st.pop("restoring", None)
    here = os.path.abspath(__file__)
    if os.path.abspath(p["script"]) != here:
        record_origin(st, here)                     # M271: this computer's, never the one the backup came from
    save_state(p, st)
    if os.path.abspath(p["script"]) != here:
        with made_lock(p):
            copy_whole(here, p["script"])
    not_back = names_not_back(p, in_file)                # read before the forge runs, on the disk itself
    ok, why = install_service(p)
    timer_why = install_timer(p, int(setting(load_settings(p), "interval_min")))[1] if ok else ""
    # M88 (G7.4, rule 24): what restore says is what it read. The person acts on these lines after losing a
    # computer, so "back" and "runs" are said only when the forge itself answered and held the copies.
    shut, seen = None, []
    try:
        up = ok and wait_forge(p, port, seconds=SETUP_WAIT, seen=seen)
    except DoorShut as e:
        up, shut = False, e
    ids = [r["forge_id"] for r in (st.get("repos") or {}).values() if r.get("forge_id")]
    n = len(ids)
    s = load_settings(p)
    owners = ", ".join(sorted(o for o in s.get("owners") or {} if o.lower() not in public_owners(s)))
    name = os.path.basename(src)
    held = unread = 0
    if up:
        forge = Forge(p, st)
        for rid in ids:
            try:
                held += forge.by_id(rid) is not None
            except CouldNotRead:
                unread += 1
        dark = sum(1 for _, _, said in not_back if said)
        part = len(not_back) - dark
        if held == n:
            say(f"Restored from {name}: {n} copies are back" + (f", {part} of them not whole" if part else "")
                + (f", {dark} of them not read" if dark else "") + f", on http://127.0.0.1:{port}/ (this computer only), counted in the forge itself.")
        else:
            say(f"Restored from {name}: the forge holds {held} of the {n} copies in the restored record"
                + (f", and {unread} could not be read" if unread else "") + f", on http://127.0.0.1:{port}/ (this "
                "computer only). Run status: it names each copy that is not there.")
    elif shut:
        say(f"Restored from {name}: {n} copies are in the restored data; they are not counted in the forge, since "
            "nothing was sent to its port:")
        say(str(shut))
        ok = False
    else:
        say(f"Restored from {name}: {n} copies are in the restored data; the forge has not answered, so they are not "
            "counted there yet.")
    whose = {str(r.get("forge_name")).lower() + ".git": r.get("full_name") for r in (st.get("repos") or {}).values()}
    for repo, wrong, said in not_back:
        shown, so = shown_one(whose.get(repo.split("/", 1)[1]) or repo[:-len(".git")])
        if said:
            say(NAMES_UNREAD.format(name=shown + so, said=said))
        else:
            say(not_as_listed_line(wrong, NOT_BACK.replace("{name}", (shown + so).replace("{", "{{").replace("}", "}}"))))
    if owners or not public_owners(s):
        say(RESTORED_NO_KEYS.format(owners=owners or "(none)"))
    for o in sorted(public_owners(s)):              # M534: it needs none
        say(public_only_line(p, o))
    say("Your Gitea password is the one it had on the old computer.")
    if not ok:
        say(f"The forge's service did not start: {why}")
        say(stopped_left_line(p))
    elif up:
        say("The forge runs as your own service.")
    else:                                           # M329 (G6.60): from the service manager's own read, as setup
        ok = False                                  # never "After a restart it starts by itself" while not answering
        read = seen[0] if seen else forge_service_read(p)
        say(forge_not_up(p, port, SETUP_WAIT, read))
        if read[0] in STOPS_THE_WAIT:
            say(stopped_left_line(p))
    if timer_why:
        ok = False
        say(f"The sync's timer is not on, so nothing is copied until it is: {timer_why}")
    if system()[0] == "darwin":
        back, note = comes_back_by_itself()
    else:
        st = load_state(p)
        st.pop("linger_by_setup", None)              # the old computer's record means nothing here
        back, note = linger_step(st, allow=not getattr(args, "no_linger", False))
        save_state(p, st)
    if back and ok:                     # never after a service that did not start (M88)
        say("After a restart it starts by itself.")
    if note:
        say(note)
    for line in open_folders(p, close=True):        # M330 (G7.19): the skill's own folders closed as setup closes them
        say(line)
    # 1: the forge did not answer, or it does not hold every copy, or a copy is not as the backup has it or not read
    return 0 if up and held == n and not not_back else 1


# ---------------------------------------------------------------- G9 upgrades and uninstall

# G1.9: the slowest first answer measured: 25 s, after a restart, on a stock virtual machine with one processor,
# 512 MB and a disk held to 30 MB/s and 80 operations a second (an old laptop's disk). Every wait for a forge's
# first answer is more than three times that, and a forge not answering by then is said with its log's place.
FIRST_START_SEEN = 25
FIRST_START_WAIT = 90
SETUP_WAIT = FIRST_START_WAIT   # seconds setup waits for the new forge to answer before it says so


def not_answering_yet(p, port, waited):
    """G1.9: what 'not answering yet' means, and when the person should look again."""
    return (f"The forge's service is started, and it was not answering yet on http://127.0.0.1:{port}/ after "
            f"{waited} s. On the slowest computer it was tried on, it answered within {FIRST_START_SEEN} s, so "
            f"something is holding it up: run status in 5 minutes. If it still does not answer then, the forge's "
            f"own words are the last lines of {os.path.join(p['forge'], 'log', 'gitea.log')}.")


# M329 (G6.60): what systemd is asked of the forge's service. RECORDED on systemd 255 (2026-12-16, units of the
# maintainer's own account; tests/systemd-show): each answers code 0 with these six, and a service that is not there
# answers code 0 too, with LoadState=not-found.
SERVICE_READ = ("ActiveState", "SubState", "NRestarts", "Result", "ExecMainStatus", "LoadState")
STOPS_THE_WAIT = ("failed", "absent", "ended")


def forge_service_read(p, target=None):
    """M329 (G6.60): the service manager's own read of the forge's service, never the start's code alone: under
    Restart=on-failure (systemd) and KeepAlive (launchd) a forge that cannot start is started again and again, and the
    start that asked for it ends 0. (answer, words): 'running'; 'failed'; 'absent' (the manager holds no such service);
    'ended' (systemd: inactive after the start, whatever its result; launchd: not running, its last exit code 0): a forge
    that ends at once never ran for the person;
    'starting' (neither yet, such as a start still in progress: the wait goes on); 'unread' (the read itself failed or
    ran past its limit). Running is decided first, so a forge that failed once and runs now reads running. words: what
    the manager said, in its own terms. target: the unit or the launchd domain/label read instead (a real-Mac proof)."""
    if system()[0] == "darwin":
        return launchd_job_state(target or f"gui/{os.getuid()}/{LAUNCHD_LABEL}")
    unit = target or SERVICE
    try:
        out = run(["systemctl", "--user", "show", unit, *[x for k in SERVICE_READ for x in ("-p", k)]],
                  timeout=BUS_WAIT)
    except subprocess.TimeoutExpired:
        return "unread", f"systemctl --user show did not answer in {BUS_WAIT} s"
    v = dict(x.split("=", 1) for x in lines_of(out.stdout) if "=" in x)
    if out.returncode != 0 or any(k not in v for k in SERVICE_READ):
        said = [x.strip() for x in shown_lines(out.stderr or out.stdout)]
        return "unread", f"systemctl --user show answered code {out.returncode}" + (f": {said[0]}" if said else "")
    a, sub = v["ActiveState"].strip(), v["SubState"].strip()
    if a == "active" and sub == "running":
        return "running", f"it is {a} ({sub})"
    if v["LoadState"].strip() == "not-found":
        return "absent", "it holds no such service"
    if a == "inactive":                             # by the maintainer's ruling of 2026-12-16: it ended
        return "ended", f"it ended (result: {v['Result'].strip()}), its last exit code {v['ExecMainStatus'].strip()}"
    words = (f"it is {a} ({sub}), its result {v['Result'].strip()}, started again {v['NRestarts'].strip()} time(s), "
             f"its last exit code {v['ExecMainStatus'].strip()}")
    if a == "failed" or sub == "auto-restart" or v["Result"].strip() != "success":
        return "failed", words
    return "starting", words


def launchd_job_state(target):
    """M329 (G6.60) on a Mac: launchctl print's own lines for the forge's job, read at their first level only."""
    try:
        out = run(["launchctl", "print", target], timeout=LAUNCHCTL_WAIT)
    except subprocess.TimeoutExpired:
        return "unread", f"launchctl print did not answer in {LAUNCHCTL_WAIT} s"
    if out.returncode == 113:                       # the family's rule 24: no such job
        return "absent", "it holds no such job"
    top = {}
    for line in out.stdout.split("\n"):
        if line.startswith("\t") and not line.startswith("\t\t") and " = " in line:
            k, v = line[1:].split(" = ", 1)
            top.setdefault(k.strip(), v.strip())
    if out.returncode != 0 or "state" not in top:
        said = [x.strip() for x in shown_lines(out.stderr or out.stdout)]
        return "unread", f"launchctl print answered code {out.returncode}" + (f": {said[0]}" if said else "")
    if top["state"] == "running":
        return "running", "it is running"
    last = top.get("last exit code", "")
    words = f"it is {top['state']}" + (f", its last exit code {last}" if last else "") + (
        f", run {top['runs']} time(s)" if "runs" in top else "")
    code = last.split(" ", 1)[0]
    if code.lstrip("-").isdecimal() and int(code) != 0:
        return "failed", words
    if code.isdecimal() and top["state"] == "not running":     # by the maintainer's ruling of 2026-12-16: it ended
        return "ended", "it ended, its last exit code 0" + (f", run {top['runs']} time(s)" if "runs" in top else "")
    return "starting", words


def service_log_step(p):
    """Where the service manager keeps the forge's start's own words."""
    if system()[0] == "darwin":
        return f"the last lines of {os.path.join(p['forge'], 'log', 'launchd.log')}"
    return f"journalctl --user -u {SERVICE} -n 20 --no-pager"


def service_says(p, read):
    """M329 (G6.60): the service manager's read, in its own terms, and where its start's own words are."""
    who = "launchd" if system()[0] == "darwin" else "systemd"
    return f"{who} says {read[1]}. Its own words: {service_log_step(p)}."


def service_not_up(read):
    """M329 (G6.60): a service that ended is said as not running, never as one that did not start."""
    return "is not running" if read[0] == "ended" else "did not start"


def forge_not_up(p, port, waited, read):
    """M329 (G6.60): what is said after a wait the forge did not answer, from the service manager's own read."""
    answer, words = read
    who = "launchd" if system()[0] == "darwin" else "systemd"
    if answer == "running":
        return not_answering_yet(p, port, waited)
    if answer in STOPS_THE_WAIT:
        return f"The forge's service {service_not_up(read)}: {service_says(p, read)}"
    if answer == "starting":
        return (f"The forge's service has not started yet: {who} says {words}, after {waited} s. Run status in 5 "
                f"minutes; if it still has not started, its own words are in {service_log_step(p)}.")
    return (f"Whether the forge's service runs could not be read ({words}), and the forge did not answer on "
            f"http://127.0.0.1:{port}/ after {waited} s. Run status in 5 minutes.")


def wait_forge(p, port, seconds=FIRST_START_WAIT, again="status", seen=None):
    """G1.9, G8.7: the forge is up only when the door reads it as ours AND its health check answers. Another
    program on the port stops the wait at once (DoorShut); a door that stays unread to the end is said as that.
    M329 (G6.60): with `seen`, a list, the service manager's read of the forge's service is taken every 5 s and once
    more at the end; one that says failed or absent ends the wait at once. `seen` then holds the last read."""
    shut = None
    for i in range(seconds * 2):
        try:
            if door(p, port, fresh=True, again=again) == "mine":
                with forge_opener().open(f"http://127.0.0.1:{port}/api/healthz", timeout=2):
                    return True
            shut = None
        except DoorShut as e:
            if e.kind == "other":
                raise
            shut = e
        except (urllib.error.URLError, OSError):
            pass
        if seen is not None and i % 10 == 9:
            seen[:] = [forge_service_read(p)]
            if seen[0][0] in STOPS_THE_WAIT:
                return False
        time.sleep(0.5)
    if seen is not None:
        seen[:] = [forge_service_read(p)]
        if seen[0][0] in STOPS_THE_WAIT:
            return False
    if shut:
        raise shut
    return False


def wait_stopped(p, port, seconds=30):
    """After the service is told to stop: 'stopped' (no listener on the port AND no process of this account runs
    this forge on this folder), 'other' (another program holds the port AND none of ours runs: the forge did stop),
    'running' (ours still runs at the end), 'unread' (the door or our own processes stayed unread to the end, so
    neither is said). The port alone is never the answer (the owner's rulings F2 and F4, 11-24): a stranger can sit
    on ::1 while our forge still runs on 127.0.0.1, and a forge that has closed its listener can still be writing
    its database while it ends, so a dump or a migration then would read a torn database."""
    kind = "unread"
    for _ in range(seconds * 2):
        try:
            seen = door(p, port, fresh=True)          # "mine" or "none"
        except DoorShut as e:
            seen = e.kind                              # "other" or "unread"
        if seen == "mine":
            kind = "running"
        elif seen == "unread":
            kind = "unread"
        else:
            ours = own_forge_running(p)
            if ours is False:
                return "stopped" if seen == "none" else "other"
            kind = "running" if ours else "unread"
        time.sleep(0.5)
    return kind


def rollback_dir(p):
    return os.path.join(p["data"], "upgrade-rollback")


SQLITE_LEFT = ("-journal", "-wal", "-shm")       # what SQLite keeps beside a database while a write is not ended


def sqlite_left(db):
    """What SQLite left of an unfinished write beside the database at `db`: [(file, "")] for each that is there, and
    (file, the error's class) for one whose presence could not be read. A name that is not there is in no list."""
    out = []
    for end in SQLITE_LEFT:
        try:
            os.lstat(db + end)
            out.append((db + end, ""))
        except FileNotFoundError:
            continue
        except OSError as e:
            out.append((db + end, type(e).__name__))
    return out


def move_aside_sqlite_left(db):
    """M260 (G9.28): before another database is written at `db`, what SQLite left of an unfinished write beside it is
    moved aside, in the same folder, never deleted: it belongs to the database that was there, and SQLite would apply
    it to the one that comes (SQLite's "How To Corrupt An SQLite Database File", 1.4). Three answers for each: not
    there, moved, or not read or not moved; on the last what was moved goes back. Returns ([new places], why or "")."""
    moved, stamp = [], now_utc().replace(":", "").replace("-", "")
    for f, why in sqlite_left(db):
        to = f"{f}.moved-aside-{stamp}"
        if why:
            why = f"whether {f} lies beside the forge's database could not be read ({why})"
        elif os.path.lexists(to):
            why = f"{f} lies beside the forge's database and could not be moved aside ({to} is there already)"
        else:
            try:
                os.rename(f, to)
                moved.append((f, to))
                continue
            except OSError as e:
                why = f"{f} lies beside the forge's database and could not be moved aside ({type(e).__name__})"
        for old, new in reversed(moved):
            with contextlib.suppress(OSError):
                os.rename(new, old)
        return [], why
    return [to for _, to in moved], ""


def put_back_whole(kept, home):
    """M103 with M283: a file kept before the upgrade put back in one rename, so a disk that fills in the middle never
    leaves half a database in its place. With no room for a second copy the kept file itself is moved there, which
    needs none; one that was moved by an earlier try is there already."""
    if not os.path.lexists(kept) and os.path.lexists(home):
        return
    part = home + ".way-back"
    try:
        shutil.copy2(kept, part)
        os.replace(part, home)
    except OSError as e:
        with contextlib.suppress(OSError):
            os.remove(part)
        if e.errno not in (errno.ENOSPC, errno.EDQUOT):
            raise
        os.replace(kept, home)


def way_back(p, st):
    """M103 (G9.1): after an upgrade that failed, the old forge, its settings file and its database as it was are put
    back, and only once the stop wait says the forge has stopped (wait_stopped's own rule: no listener on the port and
    no process of ours): a forge that still runs would have the old database written under it. Anything else copies
    nothing, keeps the copy made before the upgrade and the mark in the state, and ends on the one next step;
    upgrade-forge, run again, comes back here first. True when the forge is as it was before the upgrade."""
    b, rollback = st["way_back"], rollback_dir(p)
    failed = f"The upgrade to Gitea {b['to']} failed: {b['why']}. "
    backup = f" The backup is at {st.get('last_backup')}."
    service(p, "stop")
    gone = wait_stopped(p, st["port"])
    db = os.path.join(p["forge"], "data", "gitea.db")
    aside, left = move_aside_sqlite_left(db) if gone == "stopped" else ([], "")
    if gone != "stopped" or left:
        seen, first = (left, "let this account move that file, or move it out of that folder yourself, and keep it; "
                       "then ") if left else {
            "running": ("the forge was told to stop, and still ran at the end of the wait", ""),
            "other": (f"the forge has stopped, and another program holds its port 127.0.0.1:{st['port']}",
                      "end that program, or give it another port; then "),
        }.get(gone, ("whether the forge has stopped could not be read", ""))
        say(f"{failed}The way back to Gitea {b['from']} is not made yet: {seen}. Nothing was copied back, and the "
            f"database and the settings file as they were before the upgrade are kept in {rollback}. Until the way "
            f"back is made, sync, go, setup and backup do nothing.{backup} The one next step: {first}run upgrade-forge "
            f"again, which makes the way back first: {own_command(p, 'upgrade-forge')}")
        return False
    for kept, home in ((os.path.join(rollback, "app.ini"), p["app_ini"]), (os.path.join(rollback, "gitea.db"), db)):
        put_back_whole(kept, home)
    if aside:
        say("The new forge had left a write to its database unfinished. What it left is not the old database's, so it "
            f"was moved aside before that was put back, and is kept: {', '.join(aside)}")
    st["gitea"] = b["from"]
    del st["way_back"]
    unsaved = state_kept(p, st)
    if unsaved:
        # M283: the state on the disk names the new forge still, which would change the old database again: no start
        st["way_back"] = b
        say(f"{failed}The way back to Gitea {b['from']} is not finished: the database and the settings file as they were "
            f"before the upgrade are back in their place, and {unsaved}; after that, run upgrade-forge again, which "
            f"finishes the way back: {own_command(p, 'upgrade-forge')} Until then the forge stays stopped.{backup}")
        return False
    service(p, "start")
    try:
        back = wait_forge(p, st["port"], seconds=FIRST_START_WAIT)
    except DoorShut:
        back = False
    say(failed + (f"The old forge, Gitea {b['from']}, is back with its database as it was before."
                  if back else f"The old forge, Gitea {b['from']}, was put back but does not answer yet; run status.")
        + backup)
    return True


def way_back_owed(p, st):
    """M259 (G9.27): the words while an upgrade's way back is not made yet, or None."""
    b = st.get("way_back")
    return b and (f"the upgrade of the forge from Gitea {b['from']} to {b['to']} failed, and the way back is not made "
                  f"yet; the database as it was before the upgrade is kept in {rollback_dir(p)}. The one next step: run "
                  f"upgrade-forge again, which makes the way back first: {own_command(p, 'upgrade-forge')}")


UPGRADE_OWN = frozenset(f + x for f in ("gitea.db", "app.ini") for x in ("", *SQLITE_LEFT))   # what upgrade-forge puts there


def not_put_by_upgrade(d):
    """M304 (G9.40): what stands at the top of the folder the old copy is kept in that upgrade-forge does not put there,
    as full paths; OSError when that top cannot be read, never an empty list then."""
    return [os.path.join(d, n) for n in sorted(os.listdir(d)) if n not in UPGRADE_OWN]


def drop_old_copy(p):
    """The folder the copy for the way back was kept in goes; one that stays is taken by the next upgrade (M267),
    which says why when it cannot. M300: never through a mount. M304: never with what upgrade-forge did not put there,
    nor when its top cannot be read; it stays, and the next upgrade names it."""
    d = rollback_dir(p)
    with contextlib.suppress(OSError):
        if not (stat.S_ISDIR(os.lstat(d).st_mode) and not_put_by_upgrade(d)):
            rmtree_whole_path(d)


def old_copy_stays(p):
    """M267 (G9.33): the folder an earlier upgrade kept its copy in is taken away and read gone, while the forge still
    runs: None, or why the upgrade stops. No way back is owed here, so nothing needs that copy. M304 (G9.40): its top
    is read first, as uninstall --delete-copies reads it (M301); a name upgrade-forge does not put there is named and
    kept, and a top that cannot be read stops the upgrade as that, never as an empty folder."""
    d, did, rest = rollback_dir(p), "read", ""
    try:
        there = os.lstat(d)
        if stat.S_ISDIR(there.st_mode):
            others = not_put_by_upgrade(d)
            if others:
                lines = [f"The folder an earlier upgrade kept its copy in, {shown_as_is(d)}, holds what upgrade-forge "
                         "did not put there, as far as it knows:"] + [f"  {shown_as_is(x)}" for x in others[:20]]
                if len(others) > 20:
                    lines.append(f"  and {len(others) - 20} more")
                if not all(shows_as_is(x) for x in [d] + others):
                    lines.append(f"In those names, {SHOWN_CHANGED}.")
                return "\n".join(lines + [
                    "So the forge was not stopped, nothing was upgraded and nothing in that folder was removed. The one "
                    "next step: move each of them out of that folder, to a place of your own. Then run upgrade-forge "
                    f"again: {own_command(p, 'upgrade-forge')}"])
            did = "removed"
            rest = "Nothing needs that old copy. "
            no_mount_inside(d)
            rest = "Nothing needs that old copy, and part of it may be gone already. "
            rmtree_whole_path(d)
            os.lstat(d)
            at, why, step = d, "it is still there after the removal", "this computer's administrator finds why"
        else:
            did = "removed"
            at, why, step = d, "it is not a folder, so it is not what the skill made there", "move it away: it is yours"
    except FileNotFoundError:
        return None
    except OSError as e:
        at, why, step = refusal_words(p, e)
    return (f"The folder an earlier upgrade kept its copy in could not be {did}: {shown_as_is(d)}. Why: "
            f"{shown_as_is(at)}: {why}. So the forge was not stopped and nothing was upgraded. "
            f"{rest}The one next step: "
            + step_then(step, f"run upgrade-forge again: {own_command(p, 'upgrade-forge')}", ". Then "))


def cmd_upgrade_forge(args):
    """G9.1: only to the version this release pins; a backup first; the binary checksum-checked; started and
    checked; on any failure the old binary and the database as it was are put back (way_back)."""
    p = paths()
    st = load_state(p)
    if not st.get("port"):
        say(set_up_first(p, st))
        return 2
    if st.get("way_back"):                          # M103: an upgrade's way back comes before anything else
        ok, why = take_lock(p)
        if isinstance(why, LockLeft):               # M321
            say(f"No upgrade: {why}; then run upgrade-forge again.")
            return why.code
        if not ok:
            say(f"No upgrade: {why}. Run upgrade-forge again when it has ended.")
            return 3
        try:
            if way_back(p, st):
                drop_old_copy(p)
        finally:
            drop_lock(p)
        return 1
    cur, new = st.get("gitea") or GITEA_VERSION, GITEA_VERSION
    if vt(cur) == vt(new):
        say(f"The forge runs Gitea {cur}, the version this release pins. Nothing to do.")
        return 0
    if vt(cur) > vt(new):
        say(f"The forge runs Gitea {cur}, newer than the {new} this release pins. A forge is never moved back. "
            "Nothing was changed. Run self-update for the newest release of this skill.")
        return 2
    try:
        door(p, st["port"], fresh=True, again="upgrade-forge")     # G8.7: before anything is stopped or made
    except DoorShut as e:
        say(str(e) + " Nothing was upgraded.")
        return 1
    try:
        ok, why = take_lock(p)
    except OSError as e:                           # M282: not one byte free
        say(not_written(e, p["data"]) + " Nothing was upgraded.")
        return 1
    if isinstance(why, LockLeft):                   # M321
        say(f"No upgrade: {why}; then run upgrade-forge again.")
        return why.code
    if not ok:
        say(f"No upgrade: {why}. Run upgrade-forge again when it has ended.")
        return 3
    rollback = rollback_dir(p)
    try:
        old_copy = old_copy_stays(p)                # M267: before the backup, whose own stop is the first one
        if old_copy:
            say(old_copy)
            return 1
        say(f"upgrade-forge: Gitea {cur} to {new}. First, a backup.")
        try:
            claim(os.path.join(p["data"], "backups"), "tree:other")
        except OSError as e:
            say(not_written(e, p["data"]) + " Nothing was upgraded.")
            return 1
        if make_backup(p, st, os.path.join(p["data"], "backups")) != 0:
            say("So the forge was not upgraded: its program and its data are as they were. Run upgrade-forge again once "
                "what is said above is dealt with; it makes a backup of its own first.")
            return 1
        save_state(p, st)
        try:
            fetch_forge(p, test_setting("WSM_GITEA_BASE"), getattr(args, "download_minutes", None),
                        again=("upgrade-forge",))
        except SystemExit as e:
            say(f"{e} The forge was not touched. Run upgrade-forge again.")
            return 1
        service(p, "stop")
        gone = wait_stopped(p, st["port"])
        if gone == "other":
            # G8.7 (the owner's condition ii): the forge did stop; another program took its port meanwhile. Not
            # "did not stop": nothing is upgraded, nothing is sent to that program, and the forge stays stopped,
            # since its service cannot start on a port another program holds.
            say(f"problem: the forge stopped for the upgrade, and another program took its port 127.0.0.1:"
                f"{st['port']} meanwhile, so nothing was upgraded and nothing was sent to that program: no key, no "
                "copy. Run setup: it moves the forge to a free port and starts it again; every copy stays. Then run "
                "upgrade-forge again.")
            return 1
        if gone != "stopped":
            started = service(p, "start")
            say("The forge did not stop, so it was not upgraded. Run upgrade-forge again; if the forge still does "
                "not stop, run status." if gone == "running" else
                f"Who holds the forge's port 127.0.0.1:{st['port']} could not be read after the forge was told to "
                "stop, so it was not upgraded. Run upgrade-forge again.")
            away = forge_not_back(p, st["port"], started)
            if away:
                say(away)
            return 1
        db = os.path.join(p["forge"], "data", "gitea.db")
        left = sqlite_left(db)
        if left:                # M261 (G9.29): SQLite has not finished with this database; a copy of it could be unsound
            service(p, "start")
            try:
                back = wait_forge(p, st["port"], seconds=FIRST_START_WAIT)
            except DoorShut:
                back = False
            there, unread = [f for f, e in left if not e], [f"{f} ({e})" for f, e in left if e]
            say("The forge was not upgraded: " + "; and ".join(
                    ([f"beside its database lies {', '.join(there)}, what SQLite leaves of a write that was not ended, so "
                      "a copy of the database taken now could be unsound"] if there else [])
                    + ([f"whether SQLite left a write unended beside its database could not be read: {', '.join(unread)}"]
                       if unread else []))
                + ". The database was not copied, the new Gitea was not started, and what lies beside the "
                  "database was left as it is. "
                + (f"The forge, Gitea {cur}, was started again, so that SQLite can finish its own recovery. The one next "
                   "step: run upgrade-forge again." if back else
                   f"The forge, Gitea {cur}, was told to start again and does not answer yet. The one next step: run "
                   "status."))
            return 1
        os.makedirs(rollback, mode=0o700)           # M267: the old one was read gone before the first stop
        claim(rollback, "tree:other")
        shutil.copy2(db, os.path.join(rollback, "gitea.db"))
        shutil.copy2(p["app_ini"], os.path.join(rollback, "app.ini"))
        # M103 with M283: the mark is saved before the new forge touches the database, while there is room for it: an
        # upgrade cut off here, or a disk that fills, still has its way back, and the old forge's files are kept
        st["gitea"] = new
        st["way_back"] = {"from": cur, "to": new, "why": "it was cut off before its end", "at": now_utc()}
        save_state(p, st)
        why = ""
        out = gitea(p, "migrate")
        if out.returncode != 0:
            why = "Gitea's migration failed: " + last_line(out.stderr or out.stdout)
        else:
            service(p, "start")
            try:
                if not wait_forge(p, st["port"], seconds=FIRST_START_WAIT, again="upgrade-forge"):
                    why = "the new forge did not answer within 90 s"
                else:
                    code, ver = Forge(p, st).call("GET", "/version")
                    if code != 200 or (ver or {}).get("version") != new:
                        why = f"the new forge says it is {(ver or {}).get('version')}, not {new}"
            except DoorShut as e:
                why = ("another program holds the forge's port" if e.kind == "other" else
                       "who holds the forge's port could not be read") + ", so nothing was sent to it"
        if why:
            st["way_back"] = {"from": cur, "to": new, "why": why, "at": now_utc()}
            state_kept(p, st)                       # M283: on a full disk the mark saved above stands for it
            way_back(p, st)
            return 1
        del st["way_back"]
        st["upgraded"] = {"from": cur, "to": new, "at": now_utc(), "backup": st.get("last_backup")}
        save_state(p, st)
        old_bin = os.path.join(os.path.dirname(p["bin"]), f"gitea-{cur}")
        say(f"The forge runs Gitea {new} now. The backup made first is at {st.get('last_backup')}; "
            f"the old binary is kept at {old_bin} until uninstall.")
    finally:
        if not st.get("way_back"):                  # M103: the one copy the way back needs is never removed before it
            drop_old_copy(p)
        drop_lock(p)
    return cmd_status(args)


def cmd_self_update(args):
    """G9.2: the skill's own file, replaced whole in one rename, checked first, and never while a sync runs."""
    p = paths()
    code, raw = gh_public(f"/repos/{SKILL_REPO}/releases/latest")
    if code != 200:
        say(f"GitHub did not show the latest release ({code or 'no answer'}). Nothing was changed. Run "
            "self-update again later.")
        return 1
    rel = json.loads(raw or b"null") or {}
    tag = rel.get("tag_name", "")
    m = re.search(r"mirror\.py SHA-256 ([0-9a-f]{64})", rel.get("body") or "")
    if vt(tag) < vt(VERSION):
        say(f"This is {VERSION}, newer than the latest release ({tag}). Nothing was changed.")
        return 0
    if vt(tag) == vt(VERSION):
        # G9.5: on the latest release, the read is said with the checksum it read, checked against this very file.
        with open(os.path.abspath(__file__), "rb") as f:
            own = hashlib.sha256(f.read()).hexdigest()
        if not m:
            say(f"This is the latest release ({VERSION}). Its notes name no checksum of mirror.py, so this file "
                "could not be checked against it. Nothing was changed.")
            return 0
        if m.group(1) == own:
            say(f"This is the latest release ({VERSION}). Its notes name mirror.py SHA-256 {m.group(1)}, and this "
                "file matches it. Nothing was changed.")
            return 0
        say(f"This is the latest release ({VERSION}) by its number, but this file is not the one it names: the "
            f"release says mirror.py SHA-256 {m.group(1)}, and this file's is {own}. Nothing was changed. To put "
            "the released file back, update the plugin with Claude Code's own plugin update, then run setup.")
        return 1
    if not m:
        say(f"Release {tag} does not name the checksum of mirror.py, so it is not installed. Nothing was changed.")
        return 1
    code, data = gh_public(f"/repos/{SKILL_REPO}/contents/scripts/mirror.py?ref={urllib.parse.quote(tag)}",
                           accept="application/vnd.github.raw")
    if code != 200 or hashlib.sha256(data).hexdigest() != m.group(1):
        say(f"The mirror.py of {tag} did not arrive whole or does not match its checksum. Nothing was changed. "
            "Run self-update again; if it fails the same way, do not install it by hand: open an issue with this "
            "line.")
        return 1
    target = p["script"] if os.path.exists(p["script"]) else os.path.abspath(__file__)
    tmp = target + ".new"
    with open(tmp, "wb") as f:
        f.write(data)
    out = run([sys.executable, "-I", tmp, "--version"], timeout=60)
    if out.returncode != 0 or vt(out.stdout) != vt(tag):
        os.remove(tmp)
        say(f"The new mirror.py did not run as {tag}. Nothing was changed.")
        return 1
    ok, why = take_lock(p)
    if isinstance(why, LockLeft):                   # M321
        os.remove(tmp)
        say(f"No update: {why}; then run self-update again.")
        return why.code
    if not ok:
        os.remove(tmp)
        say(f"No update: {why}. Try again when it is done.")
        return 3
    try:
        os.chmod(tmp, os.stat(target).st_mode & 0o777 if os.path.exists(target) else 0o644)
        os.replace(tmp, target)
        claim(target)
    finally:
        drop_lock(p)
    say(f"self-update: {VERSION} to {tag}, replaced whole at {target}. The forge was not changed.")
    pin = re.search(r'^GITEA_VERSION = "([\d.]+)"', data.decode("utf-8", "replace"), re.M)
    if pin and vt(pin.group(1)) > vt(load_state(p).get("gitea") or GITEA_VERSION):
        say(f"{tag} pins Gitea {pin.group(1)}: run upgrade-forge when you choose (it makes a backup first).")
    return 0


def cmd_uninstall(args):
    """G9.3: everything but the folder of copies goes; that folder goes only on the person's typed word, typed
    at a terminal (it cannot be undone, so nothing piped in counts)."""
    p = paths()
    found = other_install(p)
    # M150: a launch agent file at the skill's path that could not be read never keeps a person from leaving; while
    # it stands, uninstall takes off and removes only what it can show to be this home's own (below).
    limit = found if found and found[2] else None
    # M163 (G9.18; seen 2026-11-26 on a stock Ubuntu 24.04 guest, systemd 255): the forge's unit file at mode 000
    # while systemd held it loaded with this home's start line read as no other install, and uninstall switched off
    # the sync's service, which named another home's copy, and its timer. On Linux the unreadable-file road is
    # taken from the file's own read, never from what systemd shows for it (other_install reads systemd's start
    # line first, and a start line of this home's made it no other install).
    if found is None and system()[0] != "darwin" and os.path.lexists(p["unit"]):
        fstate, fwhy = service_file_state(p, read_made(p)[0], p["unit"])
        if fstate == "could not be read":
            limit = ("", p["unit"], fwhy)
    other = None if limit else other_install_stop(p, "uninstall", found)
    if other:
        say(other)
        return 2
    if args.delete_copies and not sys.stdin.isatty():
        line = in_this_home(own_command(p, "uninstall", "--delete-copies"))
        say("Needs you: deleting the copies cannot be undone, so the person does it themselves: in a terminal "
            f"window of their own, they run {line} and type the number of copies. Nothing was changed.")
        return 2
    # Rule 6 (M65): a record that could not be read is never "setup made nothing": then no folder setup made is
    # taken away, it is said, and the record is never written over.
    def records():
        raw = load_json(p["state"], None) if os.path.exists(p["state"]) else None
        # M377: one entry that no command takes (state_wrong) makes it unreadable here too: the save below would refuse it
        record = ("read" if isinstance(raw, dict) and not state_wrong(raw) else
                  "unreadable" if os.path.exists(p["state"]) else "none")
        st = raw if record == "read" else {}
        # M158 (G6.25): while the record of what the skill made is lost, nothing in the skill's folders is written,
        # removed or made (the state file too), and no new record is started
        lost = read_made(p)[1] if os.path.exists(p["data"]) or os.path.exists(p["conf"]) else None
        return record, st, lost
    record, st, lost = records()
    # Rule 8: a sync that is running is a wait, said with what holds it, never a refusal of a person who wants to
    # leave. With no folder of the skill's left, nothing can be running, and no folder is made again.
    if os.path.exists(p["data"]):
        try:
            ok, why = take_lock(p)
        except OSError as e:                        # M283: a full disk holds no lock either; nothing was taken away yet
            if e.errno not in (errno.ENOSPC, errno.EDQUOT):
                raise
            say(full_stop_words(p, e, "uninstall") + " Nothing was taken away.")
            return 1
        if ok is False:
            holder = lock_holder(p)
            runs = lock_run(p)
            what = f"a sync is running (process {holder})" if runs in ("", "sync") else lock_run_said(p)
            say(f"Waiting: {what}; uninstall goes on as soon as it ends, for up to "
                f"{UNINSTALL_WAIT // 60} minutes.")
            end = time.time() + UNINSTALL_WAIT
            while ok is False and time.time() < end:
                time.sleep(2)
                ok, why = take_lock(p)
            if ok:                                  # M423: a setup it waited for has written both since
                record, st, lost = records()
        if isinstance(why, LockLeft):               # M321
            again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
            say(f"{why}; then run uninstall again. Nothing was removed. The command: {again}")
            return why.code
        if ok is None:
            again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
            say(f"Not now: {why}; then run uninstall again. Nothing was removed. The command: {again}")
            return 3
        if not ok:
            what = f"a sync is still running (process {lock_holder(p)})" if lock_run(p) in ("", "sync") else lock_run_said(p) + ", still"
            say(f"Not now: {what} after {UNINSTALL_WAIT // 60} minutes, "
                "and nothing was removed. Run uninstall again once it has ended.")
            return 3
    if args.delete_copies:
        # M380, M300 and M301: before the forge is stopped and before the number is asked; a mount first, since what is mounted
        # cannot be moved
        in_it = link_stop(p, st) or ("" if lost else mount_stop(p, st) or not_whole_stop(p, record) or not_the_mirrors_stop(p, st, False))
        if in_it:
            if os.path.exists(p["data"]):
                drop_lock(p)
            say(in_it)
            return 1
    removed, linger_said, left_service, foreign, unreadable, kept, told = [], "", [], [], None, [], []
    refused, at = [], None               # M263: every removal the system refused, as its error; the one `stopped` names
    owners = {}                          # M180: what the owner read found not mine, by path
    stopped = stays = None               # M179: the line of a delete the system refused part-way, said last; the
                                         # line of the folder that stays, above the closing sentence
    try:
        uid = str(os.getuid())
        if system()[0] == "darwin":
            # G1.17 and the family's rule 30: both jobs are told off and read first; while either is not read gone,
            # nothing at all is removed (a job launchd still holds would go on starting a program taken from it).
            # M150: while the forge's file could not be read, a job is told off only when launchd shows it running
            # this home's own copy; any other loaded job is named and left loaded, and its file left with it.
            # A job launchd could not answer for is "could not be read" (a reviewer's trial, 11-26): never "loaded",
            # never left while the rest goes; nothing is told off until every job is read.
            both = ((LAUNCHD_LABEL, p["plist"], "the forge's job"),
                    (SYNC_LABEL, os.path.join(os.path.dirname(p["plist"]), SYNC_LABEL + ".plist"), "the sync's job"))
            held = {label: launchd_held(label) for label, _, _ in both} if limit else {}
            unread_jobs = [f"{words} ({label})" for label, _, words in both if limit and held[label] is None]
            if unread_jobs:
                again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                say("Not now: whether launchd holds " + " and ".join(unread_jobs) + ", and what "
                    + ("it runs" if len(unread_jobs) == 1 else "they run") + f", could not be read, and {limit[1]} "
                    f"could not be read either ({limit[2]}), so uninstall cannot show what is this home's. Nothing "
                    f"was removed and nothing was taken off. The one next step: move {limit[1]} out of "
                    f"{os.path.dirname(limit[1])} (into a folder of your own, to keep it), then run uninstall "
                    f"again: {again}")
                return 3
            jobs = []
            for label, plist, words in both:
                got = held.get(label)
                if limit and got == "absent":
                    jobs.append((plist, words, "gone", 0.0, 113))
                elif limit and not job_is_ours(p, label, got[0]):
                    kept.append(f"{words} ({label}), loaded in launchd, which runs another copy than this home's, "
                                f"and its file {plist}")
                else:
                    jobs.append((plist, words, *launchd_off(p, label)))
                    told.append(words)
            if any(answer != "gone" for _, _, answer, _, _ in jobs):
                said = []
                for plist, words, answer, waited, code in jobs:
                    said.append(f"{words} is off, and its file {plist} stays too" if answer == "gone" else
                                f"launchd still had {words} {waited:.0f} s after it was told to take it off"
                                if answer == "there" else f"whether launchd let go of {words} could not be read "
                                f"(launchctl print answered code {code})")
                again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                say("Not now: " + "; ".join(said) + f". Nothing was removed. Run uninstall again in a minute: {again}")
                return 3
            for plist, _, _, _, _ in jobs:
                if limit and plist == limit[1]:
                    continue                    # M150: named on its own below, and left byte for byte
                take_service_file(p, plist, removed, left_service, refused)
        else:
            # G1.18 and the family's rule 30: every unit is told to stop and read stopped first; while one is not,
            # nothing at all is removed (a unit systemd still runs would go on running a program taken from it).
            # M163 (G9.18): while the forge's unit could not be read, a unit is told off only when systemd's own start
            # line for it names this home's copy (the timer with the sync's service); one that names another copy, or
            # none, is named and left as it is, its file with it; one systemd could not answer for is a "Not now".
            only, kept_files, base, left_running = None, set(), os.path.dirname(p["unit"]), []
            if limit:
                both = (("forge", SERVICE + ".service", p["unit"], "the forge's service", (None,)),
                        ("sync", SYNC_UNIT + ".service", os.path.join(base, SYNC_UNIT + ".service"),
                         "the sync's service", (".service", ".timer")))
                held = {which: systemd_parsed(unit) for which, unit, _, _, _ in both}
                unread_units = [f"{words} ({unit})" for which, unit, _, words, _ in both if held[which] is None]
                if unread_units:
                    again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                    say("Not now: what systemd runs for " + " and ".join(unread_units) + " could not be read, and "
                        f"{limit[1]} could not be read either ({limit[2]}), so uninstall cannot show what is this "
                        f"home's. Nothing was removed and nothing was taken off. The one next step: move {limit[1]} "
                        f"out of {os.path.dirname(limit[1])} (into a folder of your own, to keep it), then run "
                        f"uninstall again: {again}")
                    return 3
                # M163, the maintainer's ruling of 11-26 on a guest's finding (the forge's unit not loaded, active, one
                # forge process, said "so it runs nothing"): a unit with no start line shown runs nothing only when
                # systemd itself reads it inactive or failed. In any other state, or one that could not be read,
                # uninstall cannot show whose it is: a "Not now" with its step, before anything is removed or told.
                unseen = []
                for which, unit, f, words, suffixes in both:
                    if not held[which][0]:
                        state, said = unit_state(SERVICE if which == "forge" else unit)    # as systemd_off reads it
                        if state not in ("inactive", "failed"):
                            unseen.append(f"systemd still has {words} ({unit}) {state}" if state else
                                          f"whether systemd still runs {words} ({unit}) could not be read "
                                          f"(systemctl --user answered {said})")
                if unseen:
                    again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                    say("Not now: " + "; ".join(unseen) + "; systemd shows no start line for "
                        + ("it" if len(unseen) == 1 else "them") + f", and {limit[1]} could not be read either "
                        f"({limit[2]}), so uninstall cannot show whose "
                        + ("it is or what it runs" if len(unseen) == 1 else "they are or what they run") + ". "
                        f"Nothing was removed and nothing was taken off. The one next step: move {limit[1]} out of "
                        f"{os.path.dirname(limit[1])} (into a folder of your own, to keep it), then run uninstall "
                        f"again: {again}")
                    return 3
                only = []
                for which, unit, f, words, suffixes in both:
                    if unit_is_ours(p, which, held[which][0]):
                        only += list(suffixes)
                    else:
                        # seen on a stock Ubuntu 24.04 guest, systemd 255, 2026-11-26: uninstall run again after one that took the sync's
                        # files named them as left, though they were gone. Each file is named only where it is; a
                        # unit that runs nothing and has no file left is nothing to leave, and is not named.
                        there = [x for x in ([f] + ([os.path.join(base, SYNC_UNIT + ".timer")] if which == "sync"
                                                    else [])) if os.path.lexists(x)]
                        if not held[which][0] and not there:
                            continue
                        runs = ("which systemd runs another copy than this home's" if held[which][0] else
                                "for which systemd shows no start line, so it runs nothing")
                        timer = f", with the sync's timer ({SYNC_UNIT}.timer)" if which == "sync" else ""
                        if held[which][0]:
                            left_running.append(f"{words} ({unit})")
                        kept.append(f"{words} ({unit}), {runs}{timer}" + (
                            f", and {'its file' if len(there) == 1 else 'their files'} " + " and ".join(there)
                            if there else ", with no file of it left"))
                        kept_files.update(there)
            # M254 (G1.36): while a unit that runs keeps the forge up, systemd starts the forge again at once after a
            # stop, and a read that fell between the two would say stopped: nothing is told off, nothing removed.
            keepers = kept_up_by(SERVICE) if only is None or None in only else []
            if keepers:
                again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                say(f"Not now: systemd names what keeps the forge up, and starts the forge again after every stop: "
                    f"{', '.join(keepers)}. Nothing was stopped and nothing was removed.\nTo go on leaving: "
                    f"{keepers_step(keepers)}\nThen run uninstall again: {again}")
                return 3
            units = systemd_off(p, only) if only is None or only else []
            if any(answer != "stopped" for _, answer, _, _ in units):
                said, no_bus = [], False
                for words, answer, waited, what in units:
                    if answer == "unread":
                        no_bus = no_bus or bool(NO_USER_BUS.search(what))
                again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                if no_bus:
                    # G1.18: with no user bus nothing reached systemd, so nothing was changed: these words stay
                    for words, answer, waited, what in units:
                        said.append(f"{words} is stopped, and its file stays too" if answer == "stopped" else
                                    f"systemd still had {words} {what} {waited:.0f} s after it was told to stop it"
                                    if answer == "running" else f"whether systemd stopped {words} could not be read "
                                    f"(systemctl --user answered {what})")
                    say("Not now: " + "; ".join(said) + ". Nothing was removed. This shell cannot reach your "
                        "account's own systemd (it has no user bus), so run uninstall again from a login of your own "
                        f"to this computer, such as ssh or a terminal at the screen: {again}")
                    return 3
                say(systemd_not_now(p, units, again))
                return 3
            told += [words for words, _, _, _ in units]
            for f in (p["unit"], os.path.join(base, SYNC_UNIT + ".service"), os.path.join(base, SYNC_UNIT + ".timer")):
                if limit and f == limit[1] or f in kept_files:
                    continue                    # M150: named on its own below, and left byte for byte; M163: named
                take_service_file(p, f, removed, left_service, refused)
            run(["systemctl", "--user", "daemon-reload"])
            # M256 (G1.37): read once more before anything else goes; no copy goes under a forge that runs
            started, stands = forge_off_again() if only is None or None in only else (False, "")
            if stands:
                again = in_this_home(own_command(p, "uninstall", *(["--delete-copies"] if args.delete_copies else [])))
                say("Not now: " + ("something on this computer started the forge again after it was stopped, and "
                                   if started else "") + stands + ". "
                    + (f"Gone: {', '.join(removed)}. Nothing else was removed" if removed else "Nothing was removed")
                    + ": the forge's program, the settings, the keys and every copy are where they were.\n"
                    + ("To go on leaving: first find what starts the forge again (a service, a timer or a script on this "
                       f"computer that is not the skill's) and take that off.\nThen run uninstall again: {again}" if started
                       else f"To go on leaving: run uninstall again: {again}")
                    + "\nTo have the mirror running as before instead, run setup again, which keeps every copy: "
                    + in_this_home(setup_again(p)))
                return 3
            if started:
                say("Something on this computer started the forge again while uninstall took its service files. It was "
                    "stopped again before anything else went.")
            # M163 and M186 (the maintainer's rulings of 11-26): one sentence of lingering for
            # every road, from uninstall_linger; what is left running as another copy's keeps lingering on, and the
            # record of it is kept for a later uninstall
            linger_said = uninstall_linger(st, record, left_running)
            if not left_running:
                st.pop("linger_by_setup", None)
            if record == "read" and os.path.exists(p["state"]) and not lost:
                save_state(p, st)
        # Rule 23: what the skill made, by its record, read now (a person's file may have arrived since setup).
        # Rule 8: a person who wants to leave is never refused because of the state of their own data: what the
        # skill did not make stays where it is and is named, and the leave goes on to its end for the rest.
        rec_now, unreadable = read_made(p)
        if rec_now is not None:
            foreign = not_ours(p, unread=refused)          # M264: one it could not read is the skill's, and stays
            leave = [os.path.dirname(p["bin"]), p["cache"], p["conf"], p["script"]]
            theirs = not_mine_in(p, leave)      # M180: read once, before anything of those goes
            owners.update(theirs)
            foreign = sorted(set(foreign) | set(theirs))
            remove_made(p, leave, removed, refused, theirs)
    finally:
        if os.path.exists(p["data"]):
            drop_lock(p)
    n = len([r for r in (st.get("repos") or {}).values() if r.get("forge_id")])
    here, away = copies_read(p, st)        # M303: read from the disk: the record's number is not what is there
    there = n if here is None else len(here)
    rc = 0
    copies_here = os.path.isdir(p["forge"]) and bool(set(os.listdir(p["forge"])) & FORGE_NAMES)
    if args.delete_copies and os.path.exists(p["data"]) and unreadable and copies_on_disk(p) == 0:
        # M179 (seen 2026-11-26): the same command again after a delete that left only what is not the skill's said
        # "with every copy in it" of a folder with no copy in it, and ended 1
        say(f"No copy is in {p['data']}, so none was deleted: there is none to delete. {unreadable[:1].upper()}"
            f"{unreadable[1:]}, so the skill cannot tell which files in that folder it made, and takes none of them; "
            "the folder is yours now, as it is.")
    elif args.delete_copies and os.path.exists(p["data"]) and unreadable:
        # M158 (G6.25): the number is not asked; nothing in the skill's folders goes; the folder is the person's now
        say(f"The copies were not deleted: {unreadable}, so the skill cannot tell which files in {p['data']} it "
            f"made, and deletes none of them. That folder, with every copy in it, is still at {p['data']}, and it is "
            "yours now, as it is.")
        rc = 1
    elif args.delete_copies and os.path.exists(p["data"]) and mount_stop(p, st):
        say(mount_stop(p, st))
        rc = 1
    elif args.delete_copies and copies_here:
        theirs = not_mine_in(p, [p["data"]])   # M180: read once, before the number is asked, so it is named first
        owners.update(theirs)
        if theirs:
            names, changed = named_ten(theirs)
            say(f"Left where they are, with the folders above them (nothing here shows that the skill made them): {names}"
                + (f"; {SHOWN_CHANGED}." if changed else "."))
        made = upgrade_backups(p)
        say((f"To delete the folder of copies ({n} copies, {p['data']}), type the number of copies it holds. Every copy "
             if not away else
             f"To delete the folder of copies ({p['data']}), type the number of copies in the skill's record, {n}. {len(away)} "
             f"of them {'was' if len(away) == 1 else 'were'} not found in it now, and this does not delete "
             f"{'that one' if len(away) == 1 else 'those'}: an uninstall that stopped part-way may have deleted "
             f"{'it' if len(away) == 1 else 'them'} already, or {'it' if len(away) == 1 else 'they'} may still be on a folder "
             "or disk that was mounted there. Every copy that is in it ") +
            "goes, with everything inside it, also what was added to it in the forge, and so does the forge's own database, "
            "with whatever was written there" + ("" if not made else ", and so does the backup upgrade-forge made"
                                                 if made == 1 else f", and so do the {made} backups upgrade-forge made") + ":")
        put(sys.stdout, "> ")
        answer = sys.stdin.readline().strip()       # M255: the end of input is an answer too, and no number
        came = not_the_mirrors_stop(p, st, True) if answer == str(n) else ""     # M301: again, right before the delete:
        if came:                                                                # something may have come while it waited
            stopped, rc = came, 1
        elif answer == str(n):
            foreign = sorted(set(foreign) | set(not_ours(p, unread=refused)) | set(theirs))
            # read again: a file may have arrived
            at, before = take_data(p, removed, f"the folder of copies ({there} copies)",
                                   f"{p['forge']}: " + (f"the {there} copies (the forge's own folders in it)" if there else
                                                        "the forge's own folders in it"), foreign, theirs, refused)
            if at is not None:
                stopped, rc = not_deleted_line(p, at, before, n), 1
            elif os.path.exists(p["data"]):
                stays = folder_stays_line(p, before)
        else:
            say(f"That is not {n}. {untaken(answer)}The copies were not deleted. If you mean to delete them, run "
                f"uninstall --delete-copies again and type {n}.")
            rc = 1
    elif args.delete_copies and os.path.exists(p["data"]):         # no copies left in it: nothing to ask
        theirs = not_mine_in(p, [p["data"]])   # M180: read once, before anything goes
        owners.update(theirs)
        foreign = sorted(set(foreign) | set(not_ours(p, unread=refused)) | set(theirs))
        at, before = take_data(p, removed, "the skill's folder", None, foreign, theirs, refused)
        if at is not None:                                          # M179: never passed over here either
            stopped, rc = not_deleted_line(p, at, before, n), 1
        elif os.path.exists(p["data"]):
            stays = folder_stays_line(p, before)
    if record == "read":
        take_made_folders(p, st, removed, refused)
    stuck = still_stuck(p, refused, foreign, at)
    rc = 1 if stuck else rc
    uninstall_census(p, removed, linger_said, n, st, record, foreign, unreadable, left_service,
                     unread_service=limit, kept_jobs=kept, told_off=told, not_deleted=bool(rc and stopped),
                     stays=stays, owners=owners, stuck=stuck, there=there,
                     away="" if unreadable or rc and stopped else away_line(p, here or [], away),
                     flags=["--delete-copies"] if args.delete_copies else [])
    if unreadable and holds_mirror(p):     # M158: the way to go on, named once, last
        say(USE_FOLDER_STEP + setup_again(p, "--use-this-folder"))
    if stopped:                            # M179: where the delete stopped and the one next step, last
        say(stopped)
    return rc


class Arrived(Exception):
    """M179: what a removal found in the data folder after it that was not there before it (a write that landed after
    rmtree had gone by): its path."""

    def __init__(self, path):
        super().__init__(path)
        self.path = path


def still_stuck(p, refused, foreign, at):
    """M263 (G9.31): what is the skill's and still there because the system refused its removal, or its read (M264):
    path -> the error. Read after the leave: one that went after all is not here, nor one named in another list (as
    another account's, or by the line that says where the delete of the copies stopped)."""
    named = set(map(os.path.abspath, foreign))
    if isinstance(getattr(at, "filename", None), str):
        named.add(os.path.abspath(at.filename))
    stuck = {}
    for e in refused:
        f = os.path.abspath(e.filename) if isinstance(e.filename, str) else p["data"]
        if f not in named and entry_there(f) is not False:
            stuck.setdefault(f, e)
    return stuck


def stuck_lines(p, stuck, flags=()):
    """M263 (G9.31): each thing named, then for each cause why and the one next step."""
    by_cause = {}
    for f in sorted(stuck):
        where, why, step = refusal_words(p, stuck[f])
        by_cause.setdefault((where, why, step), []).append(f)
    lines, changed = ["Not removed, and still there, because this computer refused it:"], False
    for (where, why, step), files in by_cause.items():
        caches = [f for f in files if os.path.dirname(f) == os.path.abspath(p["cache"])]
        for f in files:
            if len(caches) < 2 or f not in caches:
                lines.append(f"  {shown_as_is(f)}")
        if len(caches) > 1:
            lines.append(f"  {shown_as_is(p['cache'])}: {len(caches)} cache repositories the skill made")
        lines.append(f"    Why: {shown_as_is(where)}: {why}. The one next step: {step}.")
        changed = changed or not all(shows_as_is(x) for x in files + [where])
    if changed:
        lines.append(f"In those names, {SHOWN_CHANGED}.")
    it = "it" if len(stuck) == 1 else "them"
    lines.append(f"Then run uninstall again, which takes {it}: {in_this_home(own_command(p, 'uninstall', *flags))}" if tool_copy(p) else
                 f"Then delete {it} yourself, as you delete any file of yours: no copy of this skill is left on this "
                 "computer that could.")
    return lines


def step_then(step, then, join=", then "):
    """M378 (G6.75): a step and what follows it. chmod and chown take every word behind them as one more name, so a step
    that ends in one of them ends its line, and what follows stands on a line of its own; pasted whole on a Mac, the
    line had changed the mode of the tool's own file, and not of the folder."""
    return f"{step}\nThen {then}" if re.search(r": (sudo )?ch(mod|own) ", step) else f"{step}{join}{then}"


def refusal_words(p, e):
    """M179 and M263: for a removal the system refused: (the place, why, the one next step)."""
    at = os.path.abspath(e.filename) if isinstance(e.filename, str) else p["data"]
    if isinstance(e, MountedInside):
        return at, *e.why_and_step()
    if e.errno in (errno.EACCES, errno.EPERM):
        # unlinking a name, or taking a folder out, is refused by the folder that holds it; listing or entering
        # a folder, by that folder itself
        if not (os.path.isdir(at) and not os.path.islink(at) and not os.access(at, os.R_OK | os.X_OK)):
            at = os.path.dirname(at)
        _, why, step = folder_words(p, at)
        return at, f"{why} ({type(e).__name__})", step
    if e.errno in (errno.ENOTEMPTY, errno.EEXIST):
        return (at, f"something put files into it while it was being removed ({type(e).__name__}: {e.strerror})",
                "end the program that is still writing there")
    return at, f"the system refused it ({type(e).__name__}: {e.strerror})", "this computer's administrator finds why"


def take_data(p, removed, what, copies_line, known=(), keep=(), refused=None):
    """The delete: what the record holds in the data folder goes, by name; the record goes last, once nothing it
    names is still here; the folder goes once it is empty. M179: the forge's folder, with the copies, goes first,
    and the rest only once it is gone, so a removal that stops part-way leaves the state and the record, and the
    number asked stays the same. `known`: what in the folder was read as not the skill's before the removal (it stays
    there, and is named). Gives (the first error the system answered, or Arrived for an entry there after the removal
    that was not there before it; the copies on the disk before), or (None, ...) when nothing was refused. M180:
    `keep`, what the owner read found not mine before the number was asked, stays where it is, with the folders above
    it. M263: `refused` takes every error the system answered, the first one too."""
    gone, failed, before = len(removed), [], copies_on_disk(p)
    remove_made(p, [p["forge"]], removed, failed, keep)
    if not failed:
        # a write that landed once the forge's folder had gone by is found while the state and the record are still
        # there to count it against
        new = sorted(set(map(os.path.abspath, not_ours(p, unread=[]))) - set(map(os.path.abspath, known)) - set(keep))
        if new:
            failed.append(Arrived(new[0]))
    if not failed:
        remove_made(p, [p["data"]], removed, failed, keep)
    if not failed:
        rec_left, why = read_made(p)
        try:
            if rec_left is not None and not any(entry_there(k) is not False for k in rec_left
                                                if k != os.path.abspath(p["data"])):
                os.remove(os.path.join(p["data"], MADE_RECORD))
            if not os.listdir(p["data"]) and not mounted_on(p["data"]) and not os.path.islink(p["data"]):
                os.rmdir(p["data"])
        except OSError as e:
            failed.append(e)
    if (not failed and os.path.exists(p["data"]) and isinstance(known, list)
            and not os.path.lexists(os.path.join(p["data"], MADE_RECORD))):
        # the state and the record are gone: what is left is not the skill's, and each entry is named as kept (with
        # the record still there, it is what names the skill's own: seen 2026-11-26, a folder of the person's in the
        # forge's folder had the record and that folder named as not the skill's)
        try:
            known.extend(sorted(set(os.path.join(p["data"], x) for x in os.listdir(p["data"])) - set(known)))
        except OSError as e:
            failed.append(e)
    if failed:
        if refused is not None:
            refused += [e for e in failed if not isinstance(e, Arrived)]
        return failed[0], before
    if not os.path.exists(p["data"]):
        removed[gone:] = [f"{p['data']}: {what} and the record of what the skill did here, each thing the skill "
                          "made in it by name"]
    elif copies_line and (not os.path.exists(p["forge"]) or set(os.listdir(p["forge"])).isdisjoint(FORGE_NAMES)):
        removed.insert(gone, copies_line)
    return None, before


def folder_stays_line(p, before):
    """M179: the delete ended with only what is not the skill's left in the folder of
    copies. The copies are said as deleted and the folder as staying, each entry in it named; the folder is said as
    deleted only once it is gone."""
    copies = ("No copy was on the disk to delete." if before == 0 else
              f"The copies are deleted: the {before} on the disk {'is' if before == 1 else 'are'} gone." if before
              else "The copies are deleted (how many were on the disk could not be read).")
    rec, _ = read_made(p)
    theirs = [os.path.abspath(x) for x in not_ours(p, unread=[])] if rec is not None else []
    try:
        names = sorted(os.listdir(p["data"]))
    except OSError as e:
        return (f"{copies} The folder of copies stays at {p['data']}; what is in it could not be read "
                f"({type(e).__name__}).")
    if not names and os.path.islink(p["data"]):         # M380: the folder itself was moved, with a link left in its place
        return (f"{copies} {shown_as_is(p['data'])} is a link, and the folder it leads to is empty now: "
                f"{shown_as_is(os.path.realpath(p['data']))}. The skill made neither, so both stay: take them away yourself.")
    if not names:
        return (f"{copies} The folder of copies stays at {p['data']}, with nothing in it: another folder or disk is mounted "
                "on it, and only who mounted it takes that off.")
    said, not_theirs, changed, others = [], "what is not the skill's", False, False
    for n in names:
        e = os.path.abspath(os.path.join(p["data"], n))
        if n == MADE_RECORD and rec is not None:
            said.append(f"{n} (the record of what the skill did here, kept while something it names is there)")
        elif rec is not None and rec.get(e) == "dir":
            held = [os.path.relpath(x, p["data"]) for x in theirs if x.startswith(e + os.sep)]
            others = True
            changed = changed or any(not shows_as_is(x) for x in held)
            said.append(f"{n} (the skill's, kept because it holds "
                        f"{', '.join(shown_as_is(x) for x in held) or not_theirs})")
        else:
            changed, others = changed or not shows_as_is(n), True
            said.append(f"{shown_as_is(n)} (not the skill's)")
    return (f"{copies} The folder of copies stays at {p['data']}, because it holds "
            + ("what is not the skill's" if others else "the record of what the skill did here") + "; in it "
            f"now: {', '.join(said)}" + (f"; {SHOWN_CHANGED}." if changed else "."))


def entry_owner(path):
    """M180: the account that owns this entry (the link itself, for a link), by its number."""
    return os.lstat(path).st_uid


def owner_read(path):
    """M180: the owner read, three answers: ("mine", uid), ("another", uid), ("unread", the error's class)."""
    try:
        uid = entry_owner(path)
    except OSError as e:
        return "unread", type(e).__name__
    return ("mine" if uid == os.getuid() else "another"), uid


def whose_words(answer):
    """M180: whose an entry is, as a line says it."""
    kind, it = answer
    return (f"another account owns it, {owner_words(it)}" if kind == "another" else
            f"whose it is could not be read ({it})")


def not_mine_in(p, targets):
    """M180: the one deep read, made only by a command about to remove the skill's trees, before it removes anything
    (the delete: before it asks the number): every entry at or under what the record holds in `targets` that the owner
    read does not answer "mine" for, as {path: answer}. The skill and its forge run as this account, so nothing
    another account owns is theirs. lstat only, no link followed; inside a folder that is not mine nothing is read
    (it stays whole). A folder of mine that cannot be listed is left to the removal (M179's stop names it)."""
    rec, why = read_made(p)
    if rec is None:
        return {}
    targets = [os.path.abspath(t) for t in targets]
    found = {}
    for k in sorted(rec):
        if not any(k == t or inside(k, t) for t in targets) or not os.path.lexists(k):
            continue
        if any(inside(k, x) for x in found):
            continue
        answer = owner_read(k)
        if answer[0] != "mine":
            found[k] = answer
            continue
        if not rec[k].startswith("tree:") or not os.path.isdir(k) or os.path.islink(k):
            continue
        for root, dirs, files in os.walk(k):
            for n in list(dirs) + files:
                e = os.path.join(root, n)
                answer = owner_read(e)
                if answer[0] != "mine":
                    found[e] = answer
                    if n in dirs:
                        dirs.remove(n)
    return found


def named_ten(found):
    """M180: the names of what stays because it is not the skill's: the first ten, each as the tool shows names and
    with whose it is, then "and N more"; and whether a name was shown changed."""
    names = sorted(found)
    said = [f"{shown_as_is(x)} ({whose_words(found[x])})" for x in names[:10]]
    more = len(names) - 10
    return "; ".join(said) + (f"; and {more} more" if more > 0 else ""), not all(shows_as_is(x) for x in names[:10])


def remove_chain(e, keep):
    """M180: remove `e` but what `keep` names in it: a subtree that holds nothing of `keep` goes whole (shutil.rmtree,
    as before); only the folders on the way down to what stays are walked, and they are given back (the skill's own,
    kept because they hold what is not)."""
    if e in keep:
        return []
    inner = [t for t in keep if inside(t, e)]
    if not inner:
        rmtree_whole_path(e) if os.path.isdir(e) and not os.path.islink(e) else os.remove(e)
        return []
    held = [e]
    for c in sorted(os.listdir(e)):
        held.extend(remove_chain(os.path.join(e, c), inner))
    return held


MOUNT_TABLE = "/proc/self/mountinfo"


class MountedInside(OSError):
    """M300: a tree that was not deleted, because another folder or disk is mounted inside it, or because where
    something is mounted could not be read. `mounts`: the places, or None."""

    def __init__(self, path, mounts):
        super().__init__(errno.EBUSY, "another folder or disk is mounted inside it", path)
        self.mounts = mounts

    def why_and_step(self):
        if self.mounts is None:
            return ("whether another folder or disk is mounted inside it could not be read, so nothing in it was "
                    "deleted", "this computer's administrator finds why this computer's list of mounts cannot be read")
        shown = ", ".join(shown_as_is(m) for m in self.mounts)
        off = [f"sudo umount {shlex.quote(m)}" for m in reversed(self.mounts) if shows_as_is(m)]
        why = (f"another folder or disk is mounted inside it, at {shown}, and what is in there is not the skill's to "
               "delete, so nothing in it was deleted")
        return why, ("unmount it: " + "; then ".join(off) if len(off) == len(self.mounts) else
                     "this computer's administrator unmounts it")


def mounts_inside(folder):
    """M300 (G9.36; the family's rule 65): every place strictly inside `folder` where another folder or disk is
    mounted, sorted; [] for none; None when that could not be read. On Linux from the system's own table, since a
    folder of the SAME disk mounted there has no other device number; elsewhere by the device number of each folder
    against the one that holds it."""
    if sys.platform.startswith("linux"):
        try:
            top, found = os.path.realpath(folder), []
            with open(MOUNT_TABLE, "rb") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) < 10 or b"-" not in parts[6:]:     # not the table proc(5) describes
                        return None
                    at = os.fsdecode(re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m.group(1), 8)]), parts[4]))
                    if inside(at, top):
                        found.append(os.path.join(os.path.abspath(folder), os.path.relpath(at, top)))
        except OSError:
            return None
        return sorted(set(found))
    # Ruled 2026-12-14: a folder this account cannot enter, `folder` itself too, is not "could not be read" here.
    # Nothing in it can be deleted either (the removal lists and enters a folder by the same calls), so the removal
    # stops there and names it with the system's reason, in the words it uses on Linux. The walk goes on past it.
    top, found = os.path.abspath(folder), []
    try:
        dev = {top: os.lstat(top).st_dev}
    except OSError:
        return []
    for root, dirs, _ in os.walk(top):          # a folder it cannot list: os.walk leaves it, as the removal stops at it
        keep = []
        for n in dirs:
            e = os.path.join(root, n)
            try:
                dev[e] = os.lstat(e).st_dev
            except OSError:
                continue
            if dev[e] != dev[root]:
                found.append(e)
            else:
                keep.append(n)
        dirs[:] = keep
    return sorted(found)


def mounted_on(folder):
    """M300: whether another folder or disk is mounted on `folder` itself: the person's own choice for the mirror's
    place, so what the skill made in it goes, and the place stays. A read that failed is not a yes."""
    folder = os.path.realpath(folder)
    return folder in (mounts_inside(os.path.dirname(folder)) or [])


def no_mount_inside(path):
    """M300: asked right before each delete of a whole tree: MountedInside is raised, and nothing of it goes, unless
    the read says that nothing is mounted in there."""
    found = mounts_inside(path)
    if found or found is None:
        raise MountedInside(path, found)


def rmtree_whole_path(path):
    """M179: shutil.rmtree, stopping at the first refusal with that error, its file name the whole path of what was
    refused (seen 2026-11-26 on Python 3.12: rmtree's own error names it relative to the folder it was in, so a line
    built from it named the working directory). M309: the first refusal stays the one said, on every Python (seen
    2026-12-14: Python 3.12.13, 3.13.13 and 3.14.5 call the hook a second time, for the folder that held the refused
    file, after the hook had raised, with the error the hook raised and its file name changed to that folder; so the
    words named the one above it). What the first refusal said is kept as values, and each call raises it anew."""
    first = []
    def stop(func, at, exc):
        if not first:
            e = exc if isinstance(exc, BaseException) else exc[1]
            first.append((e.errno, e.strerror, at) if isinstance(e, OSError) and e.errno is not None else e)
        if isinstance(first[0], tuple):
            raise OSError(*first[0]) from None
        raise first[0]
    no_mount_inside(path)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=stop)
    else:
        shutil.rmtree(path, onerror=stop)


def copies_on_disk(p, through=False):
    """M179: how many copies the forge keeps on the disk now (stock Gitea: data/gitea-repositories/<owner>/<name>.git,
    each with its HEAD), read from the disk; None when a folder on the way could not be listed. An owner's folder that is a
    link is not counted, but with `through` (M380), for the words that say where the copies lie."""
    root = os.path.join(p["forge"], "data", "gitea-repositories")
    try:
        owners = [os.path.join(root, o) for o in os.listdir(root)] if os.path.lexists(root) else []
        return sum(1 for o in owners if os.path.isdir(o) and (through or not os.path.islink(o))
                   for x in os.listdir(o) if x.endswith(".git") and os.path.isfile(os.path.join(o, x, "HEAD")))
    except OSError:
        return None


def copies_read(p, st):
    """M303 (G9.39): the copies the state counts, each looked for on the disk now: ([(its name on GitHub, its folder), ...]
    of those that are there, the same of those that are not), under the name the forge keeps it by or the one it was moved
    aside to; (None, None) when that could not be read. The state's number alone says nothing of what is there: the disk
    that held the copies may be off."""
    ours = os.path.join(p["forge"], "data", "gitea-repositories", MIRROR_USER)
    here, away = [], []
    try:
        try:
            names = set(os.listdir(ours))
        except (FileNotFoundError, NotADirectoryError):
            names = set()
        for gid, r in sorted((st.get("repos") or {}).items()):
            if not (isinstance(r, dict) and r.get("forge_id")):
                continue
            full = r.get("full_name") or ""
            stems = [x.lower() for x in (r.get("forge_name"), copy_name(full) if "/" in full else None) if x]
            found = ""
            for n in [x + ".git" for x in stems] + sorted(x for x in names if x.endswith(f"--was-{gid}.git")):
                if n in names and not found:
                    with contextlib.suppress(FileNotFoundError, NotADirectoryError):
                        os.lstat(os.path.join(ours, n, "HEAD"))
                        found = n
            (here if found else away).append((full or (stems or [str(gid)])[0],
                                              os.path.join(ours, found or (stems or [str(gid)])[0] + ".git")))
    except OSError:
        return None, None
    return here, away


def copies_word(n):
    return f"{n} {'copy' if n == 1 else 'copies'}"


def named_folders(p, some):
    """M303: where copies lie, for a person who looks for them on a disk of theirs: from the owner's folder on."""
    top = os.path.join(p["forge"], "data", "gitea-repositories")
    names = [os.path.relpath(f, top) for _, f in some[:10]]
    return (", ".join(shown_as_is(x) for x in names) + (f", and {len(some) - 10} more" if len(some) > 10 else "")
            + ("" if all(shows_as_is(x) for x in names) else f" ({SHOWN_CHANGED})"))


def away_line(p, here, away):
    """M303: the copies the state counts that were not found, never said to be gone or deleted; "" when there are none."""
    if not away:
        return ""
    n = len(away)
    return (f"Not found here now, and not touched by this: {n} of the {copies_word(n + len(here))} in the skill's record. "
            f"If an uninstall before this one stopped part-way, that one may have deleted {'it' if n == 1 else 'them'}. If not, "
            f"{'it' if n == 1 else 'they'} may still be on a folder or disk that was mounted in the folder of copies and is "
            f"unmounted now; look there before you take {'it' if n == 1 else 'them'} for gone. To have "
            f"{'it' if n == 1 else 'them'} gone, delete {'it' if n == 1 else 'them'} there yourself, as any folder of yours: "
            f"{named_folders(p, away)}.")


def mount_stop(p, st):
    """M300: the words that stop a delete of the copies before the number is asked, when another folder or disk is mounted
    inside the folder of copies or that could not be read; "" when nothing is. M303: copies that lie in what is mounted
    are said to be there, to stay there, and how they go."""
    found = mounts_inside(p["data"]) if os.path.exists(p["data"]) else []
    if found == []:
        return ""
    why, step = MountedInside(p["data"], found).why_and_step()
    on_it = [(x, f) for x, f in copies_read(p, st)[0] or [] if any(f == m or inside(f, m) for m in found or [])]
    k = len(on_it)
    if k:
        why = (f"another folder or disk is mounted inside it, at {', '.join(shown_as_is(m) for m in found)}, and "
               f"{copies_word(k)} of your projects {'lies' if k == 1 else 'lie'} in there, so nothing in it was deleted. "
               f"{'That copy stays' if k == 1 else 'Those copies stay'} on that folder or disk when it is unmounted; to have "
               f"{'it' if k == 1 else 'them'} gone too, delete {'it' if k == 1 else 'them'} there yourself, as any folder of "
               f"yours: {named_folders(p, on_it)}")
    return (f"Not deleted: the folder of copies is still at {p['data']}: {why}. The one next step: {step}. "
            + ("" if found is None else "If you made that folder yourself, move it out of the mirror's folder then, with "
               "what is in it. ")
            + "After that, run the same command again: " + in_this_home(own_command(p, "uninstall", "--delete-copies")))


def copies_link(p):
    """M380 (G9.53): the first link on the way to the copies, from the forge's folder to the folder of the copies, or at
    the folder of their large files beside them, and where it leads; None when there is none, or when a folder before it
    could not be read (the reads after this one say that)."""
    data = os.path.join(p["forge"], "data")
    top = os.path.join(data, "gitea-repositories")
    for x in (p["forge"], data, top, os.path.join(top, MIRROR_USER), os.path.join(data, "lfs")):
        try:
            if os.path.islink(x):
                return x, os.path.join(os.path.dirname(x), os.readlink(x))
        except OSError:
            return x, ""
    return None


def link_stop(p, st):
    """M380 (G9.53): the words that stop a delete of the copies before the number is asked, when a link stands on the way to
    them (a person who moved them to a bigger disk): the delete never goes through one, so it can only say what is true, that
    they still lie there. "" when there is none."""
    link = copies_link(p)
    if not link:
        return ""
    x, to = link
    here, first = copies_read(p, st)[0], ""
    large = x == os.path.join(p["forge"], "data", "lfs")
    try:
        os.stat(to or x)
        n = len(here or []) or copies_on_disk(p, through=True) or 0       # the second: the state could not be read, so it counts none
        lies = ("the large files of your copies lie there" if large and os.listdir(x) else "nothing is in it now" if large else
                "what is there could not be read" if here is None else
                f"{copies_word(n)} of your projects {'lies' if n == 1 else 'lie'} there"
                + (f" ({named_folders(p, here)})" if here else "") if n else
                "no copy of the mirror's was found there")
    except (FileNotFoundError, NotADirectoryError):
        lies, first = "nothing is there now (the disk it was on may be off)", "put that disk back, if there is one; then "
    except OSError as e:
        lies = f"what is there could not be read ({e.strerror or type(e).__name__})"
    return (f"Not deleted: {shown_as_is(x)} is a link" + (f", and it leads to {shown_as_is(to)}" if to else "") + f"; {lies}. "
            "This command deletes nothing through a link, so it stopped before it began, and nothing was changed.\n"
            f"The one next step: {first}look in {shown_as_is(to or x)} yourself, delete " + ("those files" if large else "the mirror's copies")
            + " there as any folder of yours, "
            "and take the link away; then the same command again takes the rest, or names what is left for you: "
            + in_this_home(own_command(p, "uninstall", "--delete-copies")) + "\nTo take the mirror off and keep the copies where they are: "
            + in_this_home(own_command(p, "uninstall")))


BACKUP_NAME = re.compile(r"windstorm-mirror-backup-\d{8}T\d{6}Z\.tar\.gz(\.part)?")     # make_backup's own names


def upgrade_backups(p):
    """M301: how many backups upgrade-forge keeps in the skill's own folder: they go with the copies, so the question
    says so. 0 where upgrade-forge made no such folder, and where it cannot be read (then the look has stopped it)."""
    d = os.path.join(os.path.abspath(p["data"]), "backups")
    try:
        return len([n for n in os.listdir(d) if BACKUP_NAME.fullmatch(n)]) if (
            (read_made(p)[0] or {}).get(d) == "tree:other") else 0
    except OSError:
        return 0


def not_whole_stop(p, record):
    """M490 (G9.82): the words that stop --delete-copies before anything goes, where the state, which counts the copies, or the forge's
    database was not read. "" also where no git history, no password or key of the forge and no copy is here (after a plain uninstall), and
    where a delete that stopped part-way (M179) took the forge's folder: it is off the record then."""
    db = os.path.join(p["forge"], "data", "gitea.db")
    lacks = ([] if record == "read" else [f"the mirror's record of its copies, {shown_as_is(p['state'])}, "
                                          + ("is not there" if record == "none" else "could not be read")]) + (
        [] if entry_there(db) is True else [f"the forge's database, {shown_as_is(db)}, is not there or could not be read"])
    try:
        cache = bool(os.listdir(p["cache"]))
    except OSError as e:
        cache = not isinstance(e, FileNotFoundError)
    said, top = " and ".join(lacks), os.path.abspath(p["forge"])
    here = cache or any(entry_there(p[k]) is not False for k in ("password", "mirror_key")) or record != "read" and copies_on_disk(p) != 0
    went = top not in (read_made(p)[0] or {top}) and not os.path.lexists(top)
    if not said or not here or went:
        return ""
    return (f"Nothing was changed. {said[0].upper()}{said[1:]}, so which copies and git histories are here, and "
            "which is the last one of its project, is not known. A disk that is not connected looks the same. The one next step: connect it, "
            f"then run the same command again: {in_this_home(own_command(p, 'uninstall', '--delete-copies'))}\n"
            f"If that is gone for good: copy what you want to keep out of {shown_as_is(p['data'])} first"
            + (f", with the skill's own git history of each project in {shown_as_is(p['cache'])}" if cache else "")
            + f". Then take the mirror off: {in_this_home(own_command(p, 'uninstall'))}\nWhat is in {shown_as_is(p['data'])} after that is yours to delete.")


def not_the_mirrors(p, st):
    """M301 (G9.37): what stands in the folders a delete of the copies takes whole, the forge's and the two upgrade-forge
    makes, and was not made by the mirror as far as it knows: a name that neither stock Gitea, nor git, nor this tool puts
    in one of those two, in the forge's data folder, its settings or its log folder, the folder of the projects, the
    folder of the copies or the top of one copy; and each project that is none of the copies the state counts (so the
    number asked for leaves out nothing that goes), under whatever account it stands.
    Gives ([(path, kind)], [the errors of the folders that could not be read]); kind is "project" or "other". Below the top of a copy nothing is looked at: what is
    put there goes with the copy, and the question says so."""
    found, unread = [], []
    top = os.path.join(p["forge"], "data", "gitea-repositories")
    ours = os.path.join(top, MIRROR_USER)
    counted = {str(g): r for g, r in (st.get("repos") or {}).items() if isinstance(r, dict) and r.get("forge_id")}
    known = {n.lower() for r in counted.values() for n in (r.get("forge_name"), copy_name(r["full_name"]) if "/" in
             (r.get("full_name") or "") else None) if n}        # before and after a rename on GitHub; on the disk in lower case

    def a_copy(stem):
        aside = re.search(r"--was-(\d+)$", stem)                 # place_copy's own name for a copy it moved aside
        return stem in known or bool(aside and aside.group(1) in counted)

    def names_in(folder):
        try:
            return sorted(os.listdir(folder))
        except FileNotFoundError:
            return []
        except OSError as e:
            unread.append(e)
            return []

    def real_folder(path):
        """A link where the forge makes a folder is not its own: what it leads to is somewhere else."""
        if os.path.islink(path):
            found.append((path, "other"))
            return False
        return os.path.isdir(path)

    def look(folder, known_here):
        if real_folder(folder):
            found.extend((os.path.join(folder, n), "other") for n in names_in(folder) if not known_here(n))

    look(os.path.join(p["forge"], "data"), FORGE_DATA_NAMES.__contains__)
    look(os.path.join(p["forge"], "custom"), {"conf"}.__contains__)
    look(os.path.join(p["forge"], "custom", "conf"), lambda n: n == "app.ini" or n.startswith("app.ini."))
    look(os.path.join(p["forge"], "log"), re.compile(r".+\.log(\..+)?").fullmatch)
    rec = read_made(p)[0] or {}                 # the two folders beside the forge's that go whole where upgrade-forge made them
    if rec.get(os.path.join(os.path.abspath(p["data"]), "backups")) == "tree:other":
        look(os.path.join(p["data"], "backups"), BACKUP_NAME.fullmatch)
    if rec.get(os.path.abspath(rollback_dir(p))) == "tree:other":
        look(rollback_dir(p), UPGRADE_OWN.__contains__)
    if real_folder(top):
        for owner in names_in(top):
            o = os.path.join(top, owner)
            if owner == MIRROR_USER:
                continue
            inner = names_in(o) if os.path.isdir(o) and not os.path.islink(o) else None
            found.extend([(o, "other")] if inner is None else
                         [(os.path.join(o, n), "project" if n.endswith(".git") else "other") for n in inner])
    if real_folder(ours):
        for n in names_in(ours):
            c = os.path.join(ours, n)
            if not (n.endswith(".git") and a_copy(n[:-len(".git")])):
                found.append((c, "project" if n.endswith(".git") else "other"))
            elif real_folder(c):
                look(c, lambda x: x in GIT_NAMES or x == "git-daemon-export-ok" or x.endswith(".lock"))
    # what this account does not own stays where it is in any case, and is named by its owner (M180)
    return [(x, kind) for x, kind in found if owner_read(x)[0] == "mine"], unread


def not_the_mirrors_stop(p, st, gone):
    """M301: the words that stop a delete of the copies before the number is asked (`gone` False: nothing was changed) or
    once it was typed (`gone` True: the mirror is off by then, and the lines above these say what went); "" when
    everything there is what the mirror, its forge and git make. Never "yours": a newer Gitea may make a name this
    release does not know."""
    found, unread = not_the_mirrors(p, st)
    if not found and not unread:
        return ""
    again, plain = in_this_home(own_command(p, "uninstall", "--delete-copies")), in_this_home(own_command(p, "uninstall"))
    lines, names = ["No copy was deleted. What uninstall took away before this is named above." if gone else
                    "Nothing was changed."], [x for x, _ in found] + [unread_at(p, e) for e in unread]
    if found:
        lines.append(f"uninstall --delete-copies deletes the forge's folder whole, {shown_as_is(p['forge'])}, and any "
                     "folder upgrade-forge made beside it, and this in there was not made by the mirror, as far as it knows:")
        lines.extend(f"  {shown_as_is(x)}" + (" (a project in the forge that is none of the copies the mirror counts)"
                                             if kind == "project" else "") for x, kind in found[:20])
        if len(found) > 20:
            lines.append(f"  and {len(found) - 20} more")
    if unread:
        lines.append("It could not read what is in here, so it cannot say that nothing else is there:")
        lines.extend(f"  {shown_as_is(unread_at(p, e))} ({type(e).__name__}: {e.strerror})" for e in unread[:20])
    if not all(shows_as_is(x) for x in names):
        lines.append(f"In those names, {SHOWN_CHANGED}.")
    if any(kind == "project" for _, kind in found):
        lines.append("A project's folder holds its files and its whole history: git clone FOLDER NEW-FOLDER opens it. Issues and "
                     "notes written in the forge, and files kept with Git LFS, lie elsewhere in the forge's folder, and are "
                     "deleted with the copies.")
    step = (["move each of them out of that folder, to a place of your own"] if found else []) + (
        ["make the folder it could not read readable for your account"] if unread else [])
    lines.append("The one next step: " + ", and ".join(step) + f". Then run the same command again: {again}")
    if not gone:
        lines.append(f"To take the mirror off and keep all of that where it is, with the copies: {plain}")
    return "\n".join(lines)


def unread_at(p, e):
    return os.path.abspath(e.filename) if isinstance(e.filename, str) else p["forge"]


def not_deleted_line(p, e, before, n):
    """M179: the last line of an uninstall --delete-copies whose removal the system refused part-way, after the person
    typed the number: where it stopped and why (the error's class, never a byte of a file), how many of the copies on
    the disk went before it, that the rest and the record stay, and the one next step, with the same number."""
    at = (os.path.dirname(e.path) if isinstance(e, Arrived) else
          os.path.abspath(e.filename) if isinstance(e.filename, str) else p["data"])
    if isinstance(e, Arrived):
        name, changed = shown_one(e.path)
        why = (f"something put files into it while it was being removed: {name}{changed} is there now, and was not "
               "before the removal")
        step = "end the program that is still writing there"
    elif e.errno in (errno.EACCES, errno.EPERM):
        refused = at
        at, why, step = refusal_words(p, e)
        theirs = next((x for x in (refused, at) if owner_read(x)[0] == "another"), None)
        if theirs:
            # M180: there after the read made before the removal: it is not the skill's and stays; no line changes
            # its owner or removes it, and the same command again reads it first, leaves it and finishes
            shown, changed = shown_one(theirs)
            asked = os.path.isdir(p["forge"]) and bool(set(os.listdir(p["forge"])) & FORGE_NAMES)
            return (f"Not deleted: the folder of copies is still at {p['data']}. Its removal stopped at {shown}"
                    f"{changed}: {whose_words(owner_read(theirs))}, so it is not the skill's and stays where it is "
                    f"({type(e).__name__}); the rest of the folder is still there, with the record of what the skill "
                    "did here. The one next step: run the same command again"
                    + (f" and type {n}" if asked else "") + "; it leaves that where it is and finishes: "
                    + in_this_home(own_command(p, "uninstall", "--delete-copies")))
    else:
        at, why, step = refusal_words(p, e)
    shown, changed = shown_one(at)
    after = copies_on_disk(p)
    asked = os.path.isdir(p["forge"]) and bool(set(os.listdir(p["forge"])) & FORGE_NAMES)   # the number is asked again
    went = ("how many of the copies on the disk went before it stopped could not be read" if None in (before, after)
            else "no copy was on the disk" if before == 0 else
            f"{before - after} of the {before} copies on the disk {'was' if before - after == 1 else 'were'} deleted "
            "before it stopped")
    return (f"Not deleted: the folder of copies is still at {p['data']}. Its removal stopped at {shown}{changed}: "
            f"{why}. {went[0].upper() + went[1:]}; the rest of the folder is still there, with the record of what the "
            "skill did here. The one next step: "
            + step_then(step, "run the same command again" + (f" and type {n}" if asked else "") + ": "
                        + in_this_home(own_command(p, "uninstall", "--delete-copies"))))


def take_service_file(p, f, removed, left, refused):
    """A service file goes only while it is exactly as the skill wrote it (its recorded SHA-256); else it is named
    and left. M263: one the system would not let go is in `refused`, as its error."""
    def take(words):
        try:
            os.remove(f)
        except OSError as e:
            refused.append(e)
            return False
        removed.append(words)
        return True
    if not os.path.lexists(f):
        return
    rec, why = read_made(p)
    state, unread = service_file_state(p, rec, f)
    if state == "no" and rec is None:
        # M158 (G6.25): the record is lost, so the file is read against what this home's setup writes there now
        mine = service_as_written(p, f)
        if mine:
            take(f"{f} (byte for byte what setup writes there for this home)")
        else:
            left.append(f"{f} (" + ("it could not be read" if mine is None else "it is not what setup writes there "
                        "now") + ", and the record of what the skill wrote was not read, so the tool cannot tell "
                        "whose it is; left as it is)")
        return
    if state == "could not be read":
        left.append(f"{f} (it could not be read: {unread}, so the tool could not tell whether it is as the skill "
                    "wrote it; left byte for byte)")
    elif state == "yes":
        if take(f):
            unclaim(p, [f])
    else:
        left.append(f"{f} (not as the skill wrote it: changed since, or written by something else)")


def remove_made(p, targets, removed, failed=None, keep=()):
    """Remove what the record says the skill made at or inside each target: a file by its name, a tree a program
    of the skill's wrote (checked by its top-level names first), a folder only once it is empty. Each removed thing
    is named; nothing the record does not hold is touched. M179: each removal the system refused is put in `failed`
    (the error itself) where a caller gives one; the others go on. M180: what `keep` names (the owner read's answers
    that are not "mine", read before) stays where it is, with the folders above it, which stay the skill's."""
    rec, why = read_made(p)
    if rec is None:
        return
    targets = [os.path.abspath(t) for t in targets]
    mine = sorted((k for k in rec if any(k == t or inside(k, t) for t in targets)), key=len, reverse=True)
    trees = [k for k in mine if rec[k].startswith("tree:")]
    mine = [k for k in mine if not any(inside(k, t) for t in trees)]     # they go with their tree
    gone, caches, as_dir = [], 0, []
    for k in mine:
        kind = rec[k]
        if k in keep:                       # M180: not the skill's, whatever the record says: left as it is
            continue
        try:
            if kind == "file" and (os.path.isfile(k) or os.path.islink(k)):
                # M377: a status that is just writing its own line in the state ends first, and never makes it again
                with made_lock(p, make=False) if k == os.path.abspath(p["state"]) else contextlib.nullcontext():
                    os.remove(k)
                removed.append(k)
            elif kind.startswith("tree:") and os.path.isdir(k) and not os.path.islink(k):
                allowed = FORGE_NAMES if kind == "tree:forge" else GIT_NAMES if kind == "tree:git" else None
                no_mount_inside(k)                    # M300: the whole tree stays, not the one name that holds it
                names = os.listdir(k)                 # read now, at the moment of removal
                other = [x for x in names if allowed is not None and x not in allowed and not x.endswith(".lock")]
                held = [t for t in keep if inside(t, k)]          # M180: another account's, at any depth
                if other or held:                     # what the program wrote goes; the rest and the folder stay
                    for x in names:
                        if x not in other:
                            as_dir.extend(remove_chain(os.path.join(k, x), held))
                    as_dir.append(k)                  # still the skill's folder: it goes once it is empty
                else:
                    rmtree_whole_path(k)
                if other or held:                     # M239 (G9.3): one that stays is not counted as removed
                    pass
                elif kind == "tree:git":
                    caches += 1
                else:
                    removed.append(k)
            elif kind == "dir" and os.path.isdir(k) and not os.path.islink(k) and not os.listdir(k):
                os.rmdir(k)
                removed.append(k)
            if entry_there(k) is False:
                gone.append(k)
        except OSError as e:
            if failed is not None:
                failed.append(e)
    for t in targets:                       # a target folder of the skill's own goes once it is empty
        try:
            if t not in rec and os.path.isdir(t) and not os.path.islink(t) and not os.listdir(t) and t != p["data"]:
                os.rmdir(t)
                removed.append(t)
        except OSError as e:
            if failed is not None:
                failed.append(e)
    if caches:
        removed.append(f"{p['cache']}: {caches} cache repositories the skill made")
    unclaim(p, gone)
    if as_dir:
        with made_lock(p, make=False):
            rec, why = read_made(p)
            if rec is not None:
                rec.update({k: "dir" for k in as_dir})
                write_made(p, rec)


def downloaded_from(here):
    """G9.8 (M63): ("folder", the skill's own folder) when `here` is <folder>/scripts/mirror.py in a copy of the skill's
    repository or Claude Code's plugin folder (it holds skills/mirror/SKILL.md); otherwise ("file", `here`): a script
    run on its own is named as the one file it is, never the folder around it (a home, a downloads folder)."""
    root = os.path.dirname(os.path.dirname(here))
    if (os.path.basename(os.path.dirname(here)) == "scripts"
            and os.path.isfile(os.path.join(root, "skills", "mirror", "SKILL.md"))):
        return "folder", root
    return "file", here


def still_here(p, st, record="read", stuck=()):
    """G9.8 (M63, the family's rule 8, 2026-11-23: an agent invents where the tool is silent): everything still on
    this computer because of the skill that uninstall does not take, with where it is and whose it is to delete."""
    lines = []
    reg, catalog = plugin_record(st)
    root = None if plugin_registry_for(os.path.join(st.get("setup_from") or os.sep, "scripts", "mirror.py")) else st.get("setup_from")
    listed, key = plugin_read(st)
    if reg and listed is not False:
        # G9.14 (M104, the family's rule 29 (e)): named by Claude Code's own list, never by a version folder; the one
        # command whole, with the names the list or the record holds.
        key = key or (f"{PLUGIN}@{catalog}" if catalog else None)
        how = (f"claude plugin uninstall {shlex.quote(key)}" if key and system()[0] != "darwin" else "")
        unread = "" if listed else f", if Claude Code still has them (its list of plugins, {reg}, could not be read)"
        # Seen 2026-11-24 (Claude Code 2.1.331, Linux, a stock virtual machine): its uninstall takes the plugin off its
        # list at once and leaves the folder, marked; the folder's removal 14 days later is its documentation's word.
        lines.append(f"Claude Code's folder for this skill as a plugin, and its entry in Claude Code{unread}. They "
                     "are Claude Code's. Claude Code's own plugin uninstall takes this plugin off Claude Code's list at "
                     "once; its folder in Claude Code's cache stays, and Claude Code's documentation says it removes "
                     "that folder 14 days later. Nothing runs from them now."
                     + (f" Its command for this plugin:\n      {how}" if how else ""))
    elif root and os.path.isdir(root):
        lines.append(f"{root}: the folder the skill was downloaded into (a copy of its repository). It is yours; "
                     "delete it like any folder when you want. Nothing runs from it now.")
    elif st.get("setup_from_file") and os.path.isfile(st["setup_from_file"]):
        lines.append(f"{st['setup_from_file']}: the copy of the script setup was run from. It is yours; delete it "
                     "when you want. Nothing runs from it now.")
    elif not root and not os.path.exists(p["state"]):
        lines.append("The folder the skill was downloaded into, if it is still there (a copy of its repository, or "
                     "Claude Code's plugin folder): no record of where it is is left on this computer. It is yours, "
                     "or Claude Code's for a plugin; nothing runs from it now.")
    made = [d for d in (st.get("made_folders") or []) if os.path.isdir(d)]
    holds = [d for d in made if os.path.exists(p["data"]) and (p["data"] + os.sep).startswith(d + os.sep)]
    if holds and os.path.exists(p["state"]):
        lines.append(", ".join(holds) + ": folders setup made to hold the folder of copies. They stay while it "
                     "stays, and go with it once they are empty.")
    elif holds:        # M181 (seen 2026-11-26): their only record, the state file, went in this run
        lines.append(", ".join(holds) + ": folders setup made to hold the folder of copies. They stay: the skill "
                     "keeps no record of them after this run, so no later run of it removes them; an empty one does "
                     "no harm.")
    for d in made:
        if d not in holds and os.path.abspath(d) not in stuck:
            lines.append(f"{d}: a folder setup made, left because other files are in it now. It is yours.")
    if record == "unreadable":
        lines.append(f"Folders setup made around its own (on a fresh computer, such as {os.path.dirname(p['unit'] if system()[0] != 'darwin' else p['plist'])}): "
                     f"the record of them, {p['state']}, could not be read, so none was removed. Any of them that "
                     "is empty is yours to delete or keep.")
    elif record == "none":
        lines.append("Folders setup made around its own, if any are still here: no record of them is left on this "
                     "computer, so none was removed.")
    if system()[0] != "darwin":
        lines.append("Any lines of the service in this computer's journal (journalctl --user): the system ages them "
                     "out by itself.")
    return lines


def stayed_for(p, foreign):
    """Each of the skill's folders still here because something it did not make is in it: folder -> those things."""
    roots = own_roots(p)
    held = {}
    for f in foreign:
        if not os.path.lexists(f):
            continue
        d = os.path.dirname(f)
        while os.path.isdir(d) and any(d == r or inside(d, r) for r in roots):
            held.setdefault(d, []).append(os.path.relpath(f, d))
            d = os.path.dirname(d)
    return held


def kept_forge_words(p):
    """M216 (G9.3): what of the forge's own stays in the kept folder of copies, each file named only where it is, the
    folder's size, and who can read it: read here, after the removal, and said as read (or that it could not
    be read)."""
    files = []
    for w, f in (("its database", os.path.join(p["forge"], "data", "gitea.db")),
                 ("its settings file, with Gitea's own secrets", p["app_ini"]),
                 ("a signing key file", os.path.join(p["forge"], "data", "jwt", "private.pem"))):
        try:
            os.lstat(f)
            files.append(f"{w} ({os.path.relpath(f, p['data'])})")
        except FileNotFoundError:
            pass                           # not there: not named
        except OSError:                    # an error is never read as an absence (the maintainer's read, 2026-12-08)
            files.append(f"{w} ({os.path.relpath(f, p['data'])}) (could not be read whether it is there)")
    total, unread = 0, []
    for top, dirs, names in os.walk(p["data"], onerror=unread.append):
        for x in dirs + names:
            try:
                total += os.lstat(os.path.join(top, x)).st_size
            except OSError as e:
                unread.append(e)
    size = f"{total / 1048576:.1f} MB" + (" or more: some of it could not be read" if unread else "")
    try:
        st_ = os.stat(p["data"])
        mode = f"{st_.st_mode & 0o777:o}"
        who = (f"Only your account and this computer's administrators can read it (mode {mode})."
               if st_.st_uid == os.getuid() and not st_.st_mode & 0o077 else
               f"It is open to other accounts on this computer (mode {mode}), and it holds the forge's secrets; "
               f"chmod 700 {shlex.quote(p['data'])} closes it to your account and this computer's administrators.")
    except OSError as e:
        who = f"Who can read it could not be read ({type(e).__name__})."
    return files, size, who


def uninstall_census(p, removed, linger_said, n, st=None, record="read", foreign=(), unreadable=None,
                     left_service=(), unread_service=None, kept_jobs=(), told_off=(), not_deleted=False,
                     stays=None, owners=None, stuck=None, flags=(), there=None, away=""):
    """Rule 8: the last thing uninstall prints says what is gone now, what is kept, and (G9.8) what is still on this
    computer because of the skill that uninstall does not take. Run twice, it says so. Rule 23: "gone" only of what
    it removed by name; what it did not make is named as the person's, with each folder that stayed for it."""
    say("uninstall: what is gone, and what is kept.")
    if removed:
        say("Gone now:")
        for r in removed:
            say(f"  {r}")
    if unreadable:
        # M158 (G6.25): said as that; each kept key named, with why it stayed
        keys = []
        try:
            keys = sorted(n for n in os.listdir(p["keys"]) if n.endswith(".key"))
        except OSError:
            pass
        held = ([f"the GitHub key for {n[:-4]} ({os.path.join(p['keys'], n)})" for n in keys]
                + [f"the forge's key for its '{MIRROR_USER}' account ({p['mirror_key']})"] * os.path.lexists(p["mirror_key"])
                + [f"the password of your Gitea account ({p['password']})"] * os.path.lexists(p["password"]))
        say(f"Not taken: {unreadable}, so uninstall cannot tell which files in its folders the skill made, and took "
            "nothing from them; nothing there was deleted or written over. Still there, each as it was: "
            + (f"the folder of copies, {p['data']}, with the forge and its copies; " if holds_mirror(p) else "")
            + ", ".join([w for w, there in (
                (f"the forge's binary ({p['bin']})", os.path.lexists(p["bin"])),
                (f"the copies' caches ({p['cache']})", os.path.lexists(p["cache"])),
                (f"the settings ({p['settings']})", os.path.lexists(p["settings"]))) if there]
                        or ["the other files in those folders"])    # each named only where it is (seen on a stock guest 11-26)
            + ("; and, kept because that record cannot show them to be the skill's to take: " + "; ".join(held)
               if held else "") + ". Nothing of the skill's runs. They are yours, to keep or delete after you look "
            "at them.")
    # M248 (G9.26): each path in one list only, the one that says what became of it, read after the act: what was
    # read as not the skill's before the removal and is not there now is not said to be left where it is
    foreign = [x for x in foreign if os.path.lexists(x)]
    if foreign:
        say("Left where they are (nothing here shows that the skill made them):")
        owners = owners or {}              # M180: whose, from the read made before the removal; never read here
        for x in foreign[:10]:             # M179: a name somebody else chose, through the tool's own name display
            say(f"  {shown_as_is(x)}" + (f": {whose_words(owners[x])}" if x in owners else ""))
        if len(foreign) > 10:
            say(f"  and {len(foreign) - 10} more")
        held = stayed_for(p, foreign)
        if held:
            say("Folders of the skill's that stayed because they hold those:")
            for d in sorted(held):
                say(f"  {d}: holds " + ", ".join(shown_as_is(x) for x in sorted(held[d])[:3])
                    + (", and more" if len(held[d]) > 3 else ""))
        if not all(shows_as_is(x) for x in foreign[:10]):
            say(f"In those names, {SHOWN_CHANGED}.")
    if (left_service or unread_service) and told_off:
        say("Switched off first, and read off before anything was removed: " + "; ".join(told_off) + ".")
    for unit, said in SYSTEMD_LINK_LEFT:
        link = wants_link(p, unit)
        if os.path.lexists(link):
            say(link_left_line(link, unit, said))
    if left_service:
        say("Not taken, and still there: " + "; ".join(left_service) + ". It is switched off; look at it, and keep "
            "or delete it as you choose.")
    if kept_jobs:
        say("Left as they are, because the tool cannot show them to be this home's: " + "; ".join(kept_jobs) + ".")
    if unread_service:
        f, why = unread_service[1], unread_service[2]
        say(f"Not taken, and left byte for byte: {f}. It could not be read: {why}, so the tool could not tell whose "
            f"it is. It is still in {os.path.dirname(f)}, "
            + ("the folder launchd reads at a login" if system()[0] == "darwin" else
               "the folder systemd reads this account's services from") + "; look at it, and keep or delete it as you "
            "choose.")
    for x in stuck_lines(p, stuck, flags) if stuck else []:
        say(x)
    if not (removed or unreadable or foreign or left_service or unread_service or kept_jobs or stuck):
        say("Gone now: nothing; the service, the sync timer, the forge's binary, the settings and the keys were "
            "already gone.")
    if linger_said:
        say(linger_said)
    record_here = os.path.exists(os.path.join(p["data"], MADE_RECORD))
    rec_kept = read_made(p)[0] or {}
    for x in sorted(k for k, v in rec_kept.items() if v == "set-aside record" and os.path.lexists(k)):
        # M158 (G6.25): the record setup --use-this-folder set aside is the person's, and named among what is kept
        say(f"Kept: {x}, the record of what the skill made that could not be read, set aside by setup "
            "--use-this-folder as it was.")
    if unreadable or not_deleted:          # M158; M179: said in its own line, last
        pass
    elif os.path.exists(p["forge"]) and record_here and set(os.listdir(p["forge"])) & FORGE_NAMES:
        # M144: while the skill's own copy is there (or could not be read), the words as before; once it is gone, a
        # way that works with the copy of the tool that is there, and one with no copy of it left. When no copy of the
        # tool was read there (uninstall run from the own copy itself), only what was read: the own copy is gone, and
        # another copy only as an "if" (the maintainer's ruling, 11-25: no new read is made for it)
        how = ("with: uninstall --delete-copies" if path_there(p["script"]) is not False else
               f"with: {in_this_home(own_command(p, 'uninstall', '--delete-copies'))}, in a terminal window of your own (it asks "
               "you to type the number of copies), or, once no copy of this skill is left on this computer, as you "
               "delete any folder of yours" if tool_copy(p) else
               "as you delete any folder of yours; the skill's own copy is gone now, and if another copy of this skill "
               "is on this computer, its uninstall --delete-copies does it, in a terminal window of your own")
        files, size, who = kept_forge_words(p)
        say(f"Kept: the folder of copies, {p['data']} ({n if there is None else there} copies, {size}), with the record of "
            "what the skill did here" + (" and the forge's own data: " + ", ".join(files[:-1]) + (" and " if files[:-1] else "") + files[-1]
                      if files else "") + f". {who} It "
            f"is yours; delete it only when you are sure, {how}. Setup run again later finds this folder and goes on "
            "from it: the mirror account gets a new key, and your Gitea account and its password are left as they "
            "are.")
    elif record_here:
        say(f"Kept: {p['data']}, the record of what the skill did here. It is yours.")
    elif not foreign and not stuck and not away:
        say("Kept: nothing; there is no folder of copies and no record of the skill's on this computer now.")
    if away:                               # M303
        say(away)
    left = still_here(p, st or {}, record, stuck or ())
    if left:
        say("Still on this computer, and not uninstall's to take:")
        for x in left:
            say(f"  {x}")
    if stays:                              # M179: the folder that stays, above the closing sentence (G9.12: the last
        say(stays)                         # line says the mirror is off this computer and that what stayed is named)
    if kept_jobs:
        say("What uninstall could not show to be this home's is named above, and was left as it is; it is yours, "
            "to keep or delete after you look at it.")
    if stuck:                              # M263: never "off this computer" while a thing of the skill's is there
        say("The mirror is not all off this computer: what this computer would not let go is named above, with why and "
            "the one next step.")
    elif kept_jobs or not_deleted:         # the delete that stopped is said last, on a line of its own
        pass
    elif foreign or left_service or unreadable or unread_service:
        say("The mirror is off this computer. What stayed, and why, is named above; it is yours, to keep or delete "
            "after you look at it.")


def cmd_run_forge(args):
    """What the service runs: check the port is still ours to take, then become Gitea."""
    p = paths()
    if not os.path.exists(p["app_ini"]):
        say(f"The forge cannot start: its settings are not at {p['app_ini']}. Run setup.")
        return 3
    port = int(ini_value(p["app_ini"], "server", "HTTP_PORT") or 0)
    if not port or not port_is_free(port):
        say(f"The forge cannot start: port {port} on 127.0.0.1 is taken by another program. "
            f"Run setup again{setup_with()} to pick a free one.")
        return 3
    env = forge_env(p)
    binary = running_bin(p)
    os.execve(binary, [binary, "--config", p["app_ini"], "--work-path", p["forge"], "web"], env)


def one_run(fn):
    """M246 (G1.32): setup's own arguments are held for one run of the tool only: cleared before it and after
    it, whichever way it ends, so no step printed outside that run names them."""
    @functools.wraps(fn)
    def run(argv=None):
        _SETUP_HELD.clear()
        try:
            return fn(argv)
        finally:
            _SETUP_HELD.clear()
    return run


@one_run
def main(argv=None):
    # G1.28 (M208): on Windows the first act, before any other: what is not there yet. Nothing is
    # read or made before it: no lock, no process asked after, no folder.
    if (sys.argv[1:] if argv is None else list(argv)) == ["session-line"]:     # M272: the plugin's hook, silent on Windows
        return 0 if sys.platform == "win32" else cmd_session_line()
    if sys.platform == "win32":
        # G1.28 (M211): first, the streams. Windows gives a pipe its code page (cp1252 on GitHub's runner),
        # which cannot write most of the world's characters; UTF-8 can, and a character no stream can write
        # (half of a pair) is written in a backslash form, never an error.
        for stream, errors in ((sys.stdout, "backslashreplace"), (sys.stderr, "backslashreplace"),
                               (sys.stdin, "replace")):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors=errors)
        say(f"Stopped: Windstorm Mirror for GitHub {VERSION} does not run on Windows yet; none of its commands works "
            "there. Nothing was made. Windows is planned for version 0.2.0; the README's first screen says what works on "
            "Windows today. Until then, run it on Linux or a Mac.")
        return 3
    take_what_comes_in()            # G6.38 (M222), before any command reads what the person types or pipes in
    look_in_the_macs_folders_too()  # G3.36 (M533), before any command starts a program
    # Rule 28: whatever umask it was started with (000 in some containers and job runners), nothing the tool or the
    # forge it starts makes can be written by other accounts; the person's own read bits are left as they are.
    os.umask(os.umask(0o022) | 0o022)
    ap = Parser(prog="mirror.py", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"Windstorm Mirror for GitHub {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="install the forge as your own service")
    s.add_argument("--dry-run", action="store_true", help="say what setup would do and change nothing")
    s.add_argument("--from", dest="from_file", metavar="BACKUP", help="on a new computer: bring every copy back from a backup")
    s.add_argument("--download-minutes", type=download_minutes, metavar="N",
                   help=f"the limit on Gitea's whole download, in minutes (without it, {DOWNLOAD_MINUTES})")
    s.add_argument("--linger", action="store_true",
                   help="on Linux: the person said yes to lingering, so the mirror runs after a restart with no one "
                        "logged in")
    s.add_argument("--use-this-folder", action="store_true",
                   help="the person's own word: go on with a folder that holds a mirror whose record of what the "
                        "skill made is lost (its stop names it)")
    s.add_argument("--new-password", action="store_true",
                   help="the person's own word: give their Gitea account a new password, kept for them (a password "
                        "they set for it themselves stops working)")
    s.add_argument("--no-linger", action="store_true",
                   help="on Linux: do not switch on lingering; the mirror then syncs only while you are logged in")
    s.set_defaults(fn=cmd_setup)
    k = sub.add_parser("key", help="the GitHub keys, one per owner")
    ks = k.add_subparsers(dest="key_cmd", required=True)
    kset = ks.add_parser("set", help="keep one owner's read-only key, read from standard input")
    kset.add_argument("owner", help="your GitHub account, or one organisation")
    kset.set_defaults(fn=cmd_key_set)
    knone = ks.add_parser("none", help="copy one owner's public projects with no key; its private ones are not seen")
    knone.add_argument("owner", help="a GitHub account, or one organisation")
    knone.set_defaults(fn=cmd_key_none)
    c = sub.add_parser("config", help="choose what is copied: include or exclude patterns of owner/name")
    c.add_argument("what", choices=["include", "exclude"])
    c.add_argument("patterns", nargs="*")
    c.add_argument("--clear", action="store_true")
    c.set_defaults(fn=cmd_config)
    y = sub.add_parser("sync", help="copy every chosen repository from GitHub into the forge")
    y.add_argument("--announce", action="store_true", help="before the first copy: say what will be copied")
    y.add_argument("--from-timer", action="store_true", help=argparse.SUPPRESS)
    g = sub.add_parser("go", help="shows you what will be copied and takes your go for the first copy (run it yourself, in a "
                       "terminal window of your own)")
    g.set_defaults(fn=cmd_go)
    lo = sub.add_parser("left-out", help="the names of the projects your include list and exclude patterns leave out")
    lo.set_defaults(fn=cmd_left_out)
    es = sub.add_parser("end-sync", help="end a sync that stands still: the step status prints, with its process number")
    es.add_argument("process", type=int, metavar="N")
    es.set_defaults(fn=cmd_end_sync)
    st_ = sub.add_parser("status", help="what is copied, what is behind, and when the next sync runs")
    st_.add_argument("--check-release", action="store_true", help="ask GitHub for the latest release now")
    st_.set_defaults(fn=cmd_status)
    y.set_defaults(fn=cmd_sync)
    rs = sub.add_parser("restore", help="prove every copy from the forge alone, or put one in a new home")
    rs.add_argument("--check", action="store_true", help="clone every copy from the forge and check it against GitHub's last refs")
    rs.add_argument("--to", metavar="URL", help="a new, empty home for one copy (never GitHub)")
    rs.add_argument("repository", nargs="?", help="owner/name of the copy to put in the new home")
    rs.set_defaults(fn=cmd_restore)
    e = sub.add_parser("expose", help="what opening the forge to other computers would mean (changes nothing)")
    e.set_defaults(fn=cmd_expose)
    b = sub.add_parser("backup", help="the forge's own backup plus the skill's settings, readable only by your account and this computer's administrators")
    b.add_argument("folder")
    b.set_defaults(fn=cmd_backup)
    u = sub.add_parser("upgrade-forge", help="move the forge to the Gitea this release pins (a backup first)")
    u.add_argument("--download-minutes", type=download_minutes, metavar="N",
                   help=f"the limit on Gitea's whole download, in minutes (without it, {DOWNLOAD_MINUTES})")
    u.set_defaults(fn=cmd_upgrade_forge, check_release=False)
    su = sub.add_parser("self-update", help="replace this skill's own file with the latest release, whole")
    su.set_defaults(fn=cmd_self_update)
    un = sub.add_parser("uninstall", help="remove everything but the folder of copies")
    un.add_argument("--delete-copies", action="store_true", help="also delete the copies, after you type their number")
    un.set_defaults(fn=cmd_uninstall)
    r = sub.add_parser("run-forge", help="(used by the service) start the forge")
    r.set_defaults(fn=cmd_run_forge)
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        _SETUP_HELD[:] = setup_held_from(a)     # M246: setup's own arguments, held at its start, before any stop
    floor = root_door(paths(), a.cmd + (f" {a.key_cmd}" if a.cmd == "key" else ""),    # M177: before any read
                      sys.argv[1:] if argv is None else argv)
    if floor:
        say(floor)
        return 2
    _made_start.update(data=os.path.abspath(paths()["data"]), fresh=home_fresh(paths()), use=False)    # M158: read before the command writes anything
    lines, stop = settings_lines()
    for line in lines:
        say(line)
    if stop:
        return 2
    aside = set_aside_folder(__file__)
    if aside:
        # M247 (G9.25): the line is the whole command as it was typed, every argument kept (key set OWNER, backup
        # FOLDER, restore --to URL ...), each quoted to run as printed; one that cannot be shown as it is, never
        typed = list(sys.argv[1:] if argv is None else argv)
        own = paths()["script"]
        line = (": " + own_command(paths(), *map(shlex.quote, typed)) if all(shows_as_is(x) for x in typed) else
                f", with the options you gave it ({SHOWN_CHANGED} in them, so no line is given)")
        say(f"Stopped: this copy of the skill is in a folder Claude Code set aside when its plugin was removed or "
            f"updated ({aside}), and nothing runs from there. Nothing was done. "
            + (f"The skill set up on this computer is {own}; run it there{line}" if os.path.exists(own) else
               "Nothing of the skill's is set up on this computer; to use it, install the plugin again and run "
               "setup."))
        return 3
    floor = folders_floor(paths(), a.cmd + (f" {a.key_cmd}" if a.cmd == "key" else ""))
    if floor:
        say(floor)
        return 2
    try:
        if a.cmd not in ("uninstall", "status", "run-forge", "expose", "end-sync"):
            # M151, M154, M157: the kept files are read first, so a command that cannot read one stops before it
            # changes anything. Uninstall never stops on them (a leave always goes to its end); status says them in
            # its lines.
            load_state(paths())
            load_settings(paths())
        if a.cmd in ("setup", "sync", "go", "restore", "backup", "upgrade-forge"):
            answer, why = forge_ini_read(paths())   # M159: never a new settings file over one in its place
            if answer == "could not be read":
                raise KeptUnread(paths()["app_ini"], why)
        if a.cmd in ("setup", "sync", "go", "backup"):      # M259: nothing is written in a forge that is to go back
            owed = way_back_owed(paths(), load_state(paths()))
            if owed:
                say(f"Stopped: {owed}. {a.cmd} changed nothing; run it again after that.")
                return 2
        return a.fn(a)
    except DoorShut as e:
        say(str(e))
        return 1
    except Unsaved as e:             # M377: in the middle of a command, so never "nothing was changed"
        say(f"Stopped: {e.path} {e.said}, so {a.cmd} did not go to its end, and what it had done by then is not in the "
            f"skill's record. That file was left as it is. The one next step: {unsaved_step(paths(), e)}.")
        return 1
    except OSError as e:             # M283: a full disk, wherever a command met it, ends in words, not in a raw error
        if e.errno not in (errno.ENOSPC, errno.EDQUOT):
            raise
        say(full_stop_words(paths(), e, a.cmd))
        return 1
    except KeptUnread as e:          # a kept file that could not be read stops the command before any change
        say(kept_stop_words(paths(), e, a.cmd))
        return 2
    finally:
        if _setup_held[0]:
            _setup_held[0] = False
            drop_lock(paths())
        if _ended:
            end_by_signal(a.cmd)


if __name__ == "__main__":
    sys.exit(main())
