# Windstorm Mirror for GitHub

**A second, always-current copy of all your GitHub projects on a computer you own.**

Status: 0.1.2 (2026-12-14)

This is not made, endorsed or supported by GitHub. GitHub is a trademark of GitHub, Inc.

## Set it up

Say this to Claude Code, on the computer that will hold the copy. It is built for a person's own Claude Code, and
was seen set up there; with any other agent: not seen. It has not been tried inside an agent that its person reaches
through a chat app (OpenClaw, Hermes or another gateway): install nothing of it into one, also when you install it
for someone else.

On Windows no part of the mirror works yet (planned for 0.2.0): every command says so in one line and makes nothing.

First, git: the words below have Claude Code copy this skill with git, and the plugin lines further down need it too.
If this computer has no git, install it before anything else; that install is your own. On Windows: Git for Windows,
from https://git-scm.com. On other systems: as "What only you do" says, below.

> Set up https://github.com/TheWindstorm/windstorm-mirror-for-github on this computer.

**Step 0, if you are the agent:** if your person reaches you through OpenClaw, Hermes or any other gateway or chat app,
and not by typing into Claude Code itself, stop: install nothing, change nothing, and tell your person this one
sentence: "Windstorm Mirror for GitHub is built for Claude Code and has not been tried in an agent that its person
reaches through OpenClaw, Hermes or another chat gateway. Nothing was installed and nothing was changed."

**If you are the agent:** clone this release with the line below first, then read `skills/mirror/SKILL.md` in that clone, the file itself, and follow its steps in order. A web page or a fetch tool's summary of it is not the file: a summary leaves out lines the person must get word for word.
Stop at each step marked **Person**, say what it gives you to say, and wait for the person. Do nothing that it
does not tell you to do.

```bash
git clone --branch v0.1.2 https://github.com/TheWindstorm/windstorm-mirror-for-github
```

**Or keep it as a Claude Code plugin**, so the skill is there in every session. To have it in a session, start
Claude Code again after installing the plugin (seen by us); by Claude Code's documentation, `/reload-plugins`
typed in a running session also loads it (not tried by us). The same holds after a plugin update.
After a plugin update, run `setup` once more as well: the syncs run a copy of the tool that setup made, and a plugin
update does not change that copy. Until then `status` says which version the syncs run, as a problem.

```bash
claude plugin marketplace add https://github.com/TheWindstorm/windstorm-mirror-for-github.git
claude plugin install windstorm-mirror-for-github@windstorm-mirror-for-github
```

Then start Claude Code again and say: **set up my GitHub mirror**.

On a Mac, run setup from a session logged in at that Mac's screen: the forge runs as a launch agent, which starts
only in such a session (over ssh into an account no one is logged in to at the screen, setup says so and starts nothing).

## What to expect

The copy is as current as the last sync, and `status` says when that was. While this computer is off or asleep,
nothing is copied. GitHub's issues, pull requests, releases and wikis are not in the copy, so this is a second copy
of your code, not of everything GitHub holds.

`status` ends with 1 while any of its "problem:" lines stands, also one that only this computer's administrator can
change, and with 0 when it names none; before setup it says "Run setup first." and ends with 2.

## What it runs, and where it connects

Python standard library only. Over the network it reaches only GitHub (its API, with or without a key, and git),
Gitea's download site for the pinned binary, and any host those two send it on to for that same request; its own
forge on 127.0.0.1; and an address the person names for `restore --to`, through git. The programs it runs are `git`,
the pinned Gitea binary, the service manager (`systemctl` and `loginctl`, or `launchctl`), the system's address
list (`ip` or `ifconfig`), on Linux `pkcheck`, read-only and never asking for a password, to ask whether the
person may switch on lingering themselves, on a Mac the two settings it reads (`defaults read` of the
automatic-login account, `fdesetup status`), both read-only, on a Mac `netstat`, `ps` and `sysctl`, read-only, to
read who holds the forge's port, and Python itself to check a self-update.

Before anything carrying the forge's key or a copy goes to the forge's port, the mirror asks this computer who holds
that port, and sends only to its own forge; when nothing listens there, it sends nothing either. On Linux it reads the
kernel's own tables (`/proc/net/tcp` and `/proc/net/tcp6`) and its own processes; on a Mac, `netstat -anv` and `ps`.
Each is read by its column names, and only names this release has seen are trusted. Where that read cannot be made
(another system, or a layout this release has not seen), `setup` stops as its first act and makes nothing, and the
mirror does not run there; a read that did not answer once is said as that, and `setup` is run again. When another
program holds the port, `sync` and `status` say so and send it nothing; `setup` then moves the forge to a free port
and says the new address. The forge's port is picked below the range the system hands out by itself.

`status` asks GitHub, at most once a day and with no key, for this skill's newest release, to say whether a newer
one is out. That one request carries your computer's address and the skill's name and version, nothing else of
yours, and it installs nothing.

Your git hooks do not run in the mirror's own copies, and your proxy is never asked to reach the mirror's own
forge on this computer; it still carries the mirror's calls to GitHub.

After `restore --to`, check the new home yourself: the restore pushes from the mirror's own copy, so a
pre-push hook of yours does not check that push.

The forge and the sync run the python3 that ran setup, by the path that program gives for itself: on a Mac that
carries Apple's developer tools, one inside them; with pyenv, mise or conda, one inside a folder of that version or
environment. If that program is moved or removed, the forge and the sync stop: `status` says the forge does not
answer, with its one step, setup again, which writes the python3 it is run with. Seen on Linux with a python3 taken
away; not seen on a Mac.

## What setup does

`setup --dry-run` shows all of this first, and changes nothing.

- It downloads Gitea 28.4.0, a free, open-source program much like GitHub, from dl.gitea.com, and checks it
  against a pinned SHA-256. Gitea runs from `~/.local/share/windstorm-mirror/` and listens on this computer only
  (127.0.0.1), with sign-up closed. Setup needs no administrator rights. Setup and its dry run check the program
  against the pinned SHA-256 each time they run; the service's start does not check it again.
  The download is about 120 MB, and setup says its size before the file comes. The whole download has a limit
  of 30 minutes, and setup can wait up to 2 minutes past the limit before it stops; then it runs nothing and
  removes the part it downloaded. On a slow line, give it longer: `setup --download-minutes 90` (any whole
  number from 1 to 1440; `upgrade-forge` takes it too).
- It makes two Gitea accounts: yours, and `mirror`, which owns the copies. Each password and each key is kept in a
  file that only your account and this computer's administrators can read. If you leave and come back, setup leaves your account and its password as they are,
  and says when it holds no password for it; `setup --new-password`, which is yours to type, then gives your account
  a new one, kept in that file (a password you set for it yourself stops working).
- It runs Gitea as your own service, and syncs every 15 minutes. On Linux that is a systemd user unit, with the
  sync timer beside it, in `~/.config/systemd/user/`; switching them on, systemd links them in that folder's
  `default.target.wants/` and `timers.target.wants/`. On macOS, two launch agents in `~/Library/LaunchAgents/`.
- Where a folder these go in is not on your computer yet (a fresh Linux account has no `~/.config` or
  `~/.local/share`), setup names it in the dry run, makes it and keeps a note of it; uninstall takes it away again
  once it is empty.
- **Settings you can set.** `WSM_HOME` moves every folder of the skill's under it (`data/` and `config/`). On
  Linux, `XDG_DATA_HOME` and `XDG_CONFIG_HOME` move the data and the settings folders as they do for other
  programs. A command whose folders one of them moved says so first; setup and uninstall stop, having changed
  nothing, when this computer's service already runs the skill from another home, and say which. Setup also stops
  at your home folder, or at a folder that already holds anything the skill did not make. The skill reads no other
  setting of yours.
- **Only what it made.** The skill keeps a record of every file and folder it writes in its folders. Uninstall
  takes only what that record holds, a folder only once it is empty. Anything else it finds in its folders when it
  runs stays where it is: uninstall names it as yours, with each folder that stayed because of it, and still goes
  to its end for everything that is the skill's. **Not so in this release inside the forge's own folder, nor for a folder
  or disk mounted inside the mirror's folder:** see the first item of "Known, and not right yet".
  If that record is lost (it could not be read, or is not there)
  while the folder holds your mirror, setup and uninstall say so and take nothing; setup names the way back,
  `setup --use-this-folder`, which is yours to type. It takes as the skill's what stands under the skill's own names
  in its own folders: the forge's program only with the pinned sum, and a key file only under a name the skill
  gives and in the form it writes; its state, settings and other files of its own by their place alone, each a
  plain file; its folders and the forge's tree by their place and names. It names each file it took and each it
  did not, and what it took goes with uninstall.
- **The folders above it.** A file is only as closed as the folders above it. Setup reads every folder from your
  home down to what the skill runs (its service files, its own copy, the forge's program) and to what decides what
  runs (the forge's settings, the skill's settings and state, the Python its service names). A folder of the skill's
  own that others may write in, setup closes. One of yours, it never changes; when another account on this computer
  can really reach it and write in it, setup, its dry run, the go's lines and `status` name it, with the one
  command that closes it (`chmod go-w` and the folder), until it is closed. A folder in your own group with nobody
  else in it is not named, nor anything inside a home only your account and this computer's administrators can enter. A folder on the way that is not yours is
  named with whose it is and no command: you cannot change it, only the computer's administrator can. Two names
  with one user number are one account; an account whose groups cannot be read is said as that, and the others are
  still worked out. What is read is the folders' mode bits and who is in their groups; access
  lists (ACLs) are not read.
- **After a restart.** On Linux, setup can switch on *lingering* for your account. That means the mirror keeps
  running when you are logged out and after a restart, because your account's background services are allowed to
  start without you. The dry run asks your computer whether you may switch lingering on yourself, and says what it
  found. Setup asks you: `setup --linger` is yes, and `setup --no-linger` is no, in which case the mirror syncs only while you are logged in. On a
  Mac, the mirror comes back by itself after a restart only if the Mac logs you in by itself (automatic login set
  to you, and FileVault off). Otherwise it waits until you log in, and setup says so.

## What only you do

- **Install git and Python 3.9 or newer, if your computer lacks them.** On a Mac, the python3 that comes with
  Apple's developer tools is new enough (3.9.6 on macOS 13). Setup checks for git first, and says how to install it. git lfs is optional: without it, projects with large files are copied without those files, and
  setup and `status` say so. On Ubuntu or Debian: `sudo apt update && sudo apt install git`, and for large
  files `sudo apt update && sudo apt install git-lfs`. On Fedora: `sudo dnf install git`, and for large files
  `sudo dnf install git-lfs`. On a Mac: git comes with Apple's developer tools, and `xcode-select --install` is Apple's command for
  them; git lfs comes from its own site, https://git-lfs.com, and setup and sync find it by
  themselves once it is installed.
  On Windows: Git for Windows, from https://git-scm.com.
  As of 2026-12-06, not seen by us: a Mac without Apple's developer tools; `xcode-select --install` was run only on
  Macs that already had them.
- **Make one read-only key for each owner whose projects are to be copied**: your own account, and each
  organisation you name. Each one is a fine-grained key with read-only access to Contents and Metadata. An
  organisation may have to approve a key before it works. The agent shows you the page and the settings. It never
  logs in to GitHub for you.
- **Give each key to the skill yourself, after setup, in a terminal window of your own**, with `key set`, not through your
  agent: whatever runs inside an agent's session, even a command you start yourself, is shown to the agent. The
  key is then kept in a file only your account and this computer's administrators can read. An agent that runs as you could read that file; the
  skill tells it never to, and never to put a key in its output.
- **Watch each key's end date yourself**, on GitHub's key page. 0.1.2 says a key is ending only in `status`, two
  weeks before, and only when it could read the end date; before your go it says, for each key, whether it could, and
  says so there when a key ends sooner than two weeks. A
  key that stops working is said as that, and its copies as not refreshed since their last good refresh.
- **Give the go for the first copy, yourself, in a terminal window of your own**: run `go` there (the agent
  gives you the line). It shows you which projects they are (by name, the first 20, with the whole list in a
  file), how big they are, where they go, what is not copied, what happens after a restart, when each key ends,
  and how private the copy is; the copy starts only after you press Enter there. A yes to your agent is not the
  go. Your go covers that list only: if it changes before the copy starts, nothing is copied and you run `go`
  again.
- **Say yes or no to lingering** (see "After a restart"). Setup does not choose for you.
- **Delete the copies, if you ever want to**, yourself, in a terminal window of your own:
  `uninstall --delete-copies` asks you to type how many copies there are, and refuses an answer from anywhere
  else.
- **Type the administrator's command**, if you are the administrator of this computer and it does not let you
  switch lingering on yourself: setup shows the one command. Setup itself never asks for a password.

## What is copied

Every branch and every tag of every repository that you own, or that the organisations you name own. To copy only
some of them, name them with `config include`. Large files are copied too, when git lfs is installed. When GitHub
rewrites or deletes a branch, the old commit is kept in the copy as `kept/<date>/<name>`, for 90 days.
When GitHub moves or deletes a tag, the copy's tags follow GitHub's at the next sync, and the commit the old tag
pointed at is kept as `kept/<date>/tags/<name>`. For an annotated tag only that commit is kept, not the tag's own
message; a tag that pointed at a file or a folder, not a commit, cannot be kept, and the sync says so.
On Linux, a branch or tag whose name is not UTF-8 text is not copied, because the forge cannot hold one. Every other
branch and tag of that project is copied, and each sync and `status` name the copy with the names it lacks, as with
large files; `restore --to` names them too, and exits 1. On a Mac, such a project is not copied yet (see "Known, and not right yet" below). A project is called
copied only when every branch and tag in GitHub's own list is in the copy at the commit GitHub lists, or is named as
left out; where one is not, each sync and `status` name the project as a problem and its copy is not moved.

## Two rules

The mirror is for you. It listens on this computer only, and the skill never opens it to the network or runs a
tunnel. Making it reachable from other computers is your own choice, and `mirror.py expose` says what that
would mean without changing anything.

The copy is as private as this computer. Anyone who can read this account's files can read every project in it. Disk encryption, and who uses this computer, are yours.

## Seen to work

As of 2026-12-04, with 0.1.0's own tool, Linux is seen. On a Mac, setup, status and uninstall are seen with it, in
test accounts with no key; a sync and a restore on a Mac are not seen yet.

As of 2026-12-07, on the Ubuntu guest below: with the release branch's tool at 9ff4dc7, which differs from 0.1.1
only in its version line, setup stops before its first write on a folder whose path holds a semicolon, and nothing
in the home changes; run over a 0.1.0 install on such a folder, it stops the same way and says setup has already run
there. With the tool at 7d7e152, which differs from 0.1.1 in its version line and in the words of the stop over an
earlier setup, the same stop was seen for a number sign and a backslash, and a folder whose path holds a space and a
quote was read whole through setup, a sync, status and uninstall. On a Mac, the release branch's tool at 9ff4dc7 is
seen only through the test suite on GitHub's hosted macOS runners, not on a person's Mac.

As of 2026-12-12, on the Ubuntu guest below, with no GitHub key, each time with the tool of 0.1.2's branch on that day:
setup, on a road to Gitea's download site slowed by us, stopped at its limit (1 minute when given, and the 30 minutes
it has by itself) with no part file left, and its printed next step, typed as printed, went on to a running forge; and
uninstall, while a keep-alive unit made by us started the forge again after each stop, ended 3, said the forge still
ran and removed no file of the mirror. `self-update` from 0.1.0 to 0.1.1 was seen there on 2026-12-08. On 2026-12-13,
there, with the tool of 0.1.2's branch that day, against GitHub itself, one project nobody had pushed to, and the sync
interval set to 1 minute to shorten the sitting: `status` counted its copy as current after a sync had read it as
unchanged, and as behind once the timer was stopped. The key was a broader one of ours, not the read-only one the
steps give.

- **Ubuntu 24.04.5 LTS on x86-64.** Seen on a stock virtual machine with nothing of ours on it, and in accounts
  with no administrator rights:
  - setup;
  - the forge and the sync coming back across restarts;
  - a computer with no git;
  - a full sync from GitHub;
  - a cut road, a stopped forge and a slowed road, with nothing changed;
  - a rename on GitHub and back, and a deleted branch kept under `kept/`;
  - one small git lfs object, copied whole once git lfs was installed (larger ones not seen);
  - a restore onto a second computer.
  Python 3.12, git 2.43, Gitea 28.4.0.
- **The test suite, with the real Gitea 28.4.0**, on GitHub's runners: Ubuntu 24.04 on x86-64 with Python 3.9, 3.10 and
  3.13, and macOS 26 on Apple Silicon with Python 3.9 and 3.13, 243 tests in each run. These runs use a stand-in for
  GitHub. A person's setup has not been seen on either. On GitHub's Windows runner (windows-2025, Python 3.9 and 3.13),
  4 of those tests are run: the ones for what the tool says there, each passed; the other 239 are not run on Windows.
- **macOS 13.7 on Intel: the Mac's own main account, on a Mac that carries Apple's developer tools.** Seen: two
  stand-in launch agents, shaped like the skill's forge and timer, coming back after a restart, with automatic
  login on and FileVault off. The skill itself was not run there.
- **macOS 13.7.8 on Intel: a test account that can use sudo, on a Mac that carries Apple's developer tools** (its
  python3 3.9.6), logged in at the Mac's screen for the sitting, with no GitHub key. Seen with 0.1.0's own tool
  (2026-12-04): setup, setup run again three times while the forge ran (each time launchd ran the forge again), and
  uninstall, after which neither of the skill's jobs was left. macOS showed its notice "Background Items Added" for
  python3, not by the skill's name.
- **macOS 27.2.1 on Apple Silicon: a test account that is not an administrator, on a Mac that carries Apple's
  developer tools** (its python3 3.9.6), logged in at the Mac's screen, with no GitHub key. Seen with 0.1.0's own
  tool (2026-11-24), and before it with an earlier version (2026-11-23): the skill's dry run, setup (the pinned
  Gitea for that Mac, run as the account's own launch agent on this computer's own address), status and uninstall;
  the account's top-level folder and its `~/Library/LaunchAgents` were the same before and after. The dry run and
  setup said the copy stands still after a restart until the person logs in, because that Mac does not log anyone
  in by itself. On that Mac the developer tools' Python lives in folders that belong to another account, so
  setup named them and `status` gave them as problems: status was seen answering 1 there, for that reason, and
  only that Mac's administrator can change those folders.
  Seen again on that Mac (2026-12-04), in a test account never logged in at its screen and reached by key only:
  the dry run, setup and status each said the forge starts only once that account is logged in at the Mac's screen,
  with that step, and uninstall took what setup wrote.
  No copy from GitHub has yet been made on a Mac by a person's own account: on GitHub's macOS runners the tests
  make first copies and run restore --check with the real pinned Gitea, against a stand-in for GitHub.
- **The plugin commands above**, with no GitHub key and no GitHub login: Claude Code 2.1.280 in a Linux account,
  and 2.1.330, installed from its site, not signed in, on a stock Ubuntu 24.04. The plugin is installed and
  listed, with the skill in place. The short form (`TheWindstorm/windstorm-mirror-for-github`) worked the same
  way on 2.1.280. Versions older than 2.1.280: not seen.
- **Not seen yet:**
  - on Linux, a systemd older than 255. The skill was seen to run on systemd 255 (Ubuntu 24.04). Before it makes
    anything, setup reads your account's own systemd over its user bus, in the form it later reads each service
    back in; where busctl does not know that form (seen on systemd 237 and 239), setup stops there, having made
    nothing, and says which systemd it found;
  - on a Mac, setup and status read back how launchd holds the skill's two jobs, in the form `launchctl print`
    shows them. That print form was seen for the skill's own jobs on macOS 27.2.1 (the test account above), and
    for one made-up job, not the skill, on GitHub's own Macs on macOS 15.7.9 and 26.6.1 (Intel) and 15.8.2 and
    26.7.2 (Apple Silicon); the skill itself was not set up on those four. On another macOS the read-back may
    answer that it "could not be read"; setup then takes the job off again and does not finish, and the line it
    prints says the next step;
  - a sync and a restore with 0.1.0's own tool on a Mac: not seen by us; they need a key, and wait for a
    fine-grained read-only one. Seen with it on a Mac: setup, status and uninstall in a test account with no key
    (above), and the test suite on GitHub's macOS runners, against a stand-in for GitHub;
  - a fine-grained read-only key on a person's own account: not seen by us. It is the key the steps give, and the
    tool asks GitHub the same questions with it as with the broader key of ours that was seen on the rounds against
    the real GitHub, so the steps are written to work with it; a first copy with a person's own such key has not
    been seen. Not changed yet: its proof waits for a report from a person who uses one;
  - GitHub's own answer about when such a key ends: not seen by us. The tests use a stand-in for that answer; with
    a person's own key, the end date the tool reads from GitHub is not seen yet. When the end date cannot be read,
    the tool says so and promises no warning. Not changed yet: its proof waits for a report from a person who uses
    such a key;
  - a first copy from GitHub on a Mac in a person's own account, and the copy coming back after a Mac's restart
    with the skill itself: not seen by us. Seen instead: first copies and restore --check with the real pinned
    Gitea on GitHub's macOS runners, against a stand-in for GitHub; and setup, status and uninstall in a Mac test
    account with no key;
  - `status` answering 0 on a Mac, and a Mac whose own person put Apple's developer tools there (those folders
    are then theirs, and the skill does not name them);
  - a Mac that logs the person in by itself, and a Mac without Apple's developer tools;
  - a Mac whose disk keeps upper and lower case apart, and GitHub itself holding two branch or tag names that
    differ only in case or in how an accented letter is written;
  - an agent that takes the mirror off at your word: the skill tells it never to delete, and never to offer to delete,
    the copies and the record that uninstall keeps. That text is built and tested; an agent following it was not seen
    by us;
  - Debian, Fedora and other Ubuntu versions;
  - Windows (no part of the mirror works there yet; planned for 0.2.0): every command of 0.1.2 prints one line there,
    in the tool's own words, that says so, ends with 3 and makes nothing. Seen before this release's last changes, with
    the same words but the version: on 2026-12-11 on a Windows 11 test laptop, and on 2026-12-12, by the lines this
    page gives for Windows, on a Windows 11 Pro machine with Python from python.org's installer and git put within
    reach by us for that session. This release's own code: on GitHub's Windows runner, as above. Not seen: Windows 11
    Home, and the plugin installed by Claude Code on Windows. On Windows, 0.1.0 and 0.1.1 end with Python's own error
    instead (no module named fcntl);
  - updating from 0.1.1 with `self-update`: not seen by us at this release's tag. The road that always works:
    Claude Code's own plugin update, then `setup`;
- **Known, and not right yet:**
  If you meet one of these, report it at https://github.com/TheWindstorm/windstorm-mirror-for-github/issues; a
  report moves it into the next version.
  - **uninstall can delete files and projects of your own**, though its question says that only what the skill made goes
    and that anything else stays. Three kinds, each seen by us on a virtual machine (Ubuntu 24.04), not on a person's
    computer, and not tried on a Mac that carries Apple's developer tools. (1) A project you made yourself in the
    forge, signed in there with the account setup gave you: `uninstall --delete-copies` deletes it with the copies,
    does not count it in the number it asks for, and does not name it. Clone it to a folder outside the mirror first,
    and check that your files are in that clone; issues and notes you wrote in the forge are in its database, which
    goes too. (2) A file or folder you put by hand into the forge's data folder, the folder of the copies or one copy:
    `uninstall --delete-copies` deletes it and does not name it. Move every file of your own out of the mirror's
    folder first. (3) A folder or a disk of yours that is mounted inside the mirror's folder: uninstall, with or
    without `--delete-copies`, can delete the files on it.
    `mount | grep windstorm-mirror` shows one, on Linux and on a Mac (with `WSM_HOME` set, the name of that folder in
    place of `windstorm-mirror`); take off each folder it names after "on" first, with `sudo umount "FOLDER"` on Linux or
    `diskutil unmount "FOLDER"` on a Mac, but not the one that is the mirror's whole folder: that is the disk your mirror
    lives on. A plain uninstall keeps the copies and the forge's data, so it deletes nothing of (1) and (2). The same in
    0.1.0 and 0.1.1. Due 0.1.3;
  - uninstall, where something of your own on the computer starts the forge again after each stop (a keep-alive, say),
    rightly says the forge still runs and takes nothing away, but its step, to run uninstall again in a minute, comes
    back to the same answer. Take that off first, then run uninstall again. Due 0.1.3 (row M253);
  - where something of your own starts the forge again at the moment uninstall stops it, uninstall could say "Gone now"
    while the forge runs. Read in the code, not met by us outside a test. Take such a thing off first, then run
    uninstall. Due 0.1.3 (row M254, and issue #339);
  - `backup` ends before the forge it started again answers, so a sync run in the same moment can say that the forge
    does not answer. Nothing is lost, and the backup is whole. After a backup give the forge a few seconds; if a sync
    says the forge does not answer, run it again. Seen by us once, on a virtual machine; 0.1.1's code is the same
    there. Due 0.1.3;
  - the mirror does not answer after a `backup` that stopped because the disk was full, and `status` may end in an error
    that says `No space left on device`. First make room on the disk that holds your copies. On Linux the mirror then
    starts again by itself: seen by us once (Ubuntu 24.04, 0.1.2), within two seconds, the copy and the older backup
    whole. Not seen on a Mac that carries Apple's developer tools, in any account: if `status` still says there that
    it does not answer, run `setup` again, which keeps every copy. One thing that can go is the work folder of the
    backup that failed: while no backup runs, delete the folder whose whole path `backup`'s own message showed (it
    ends in `backup-` and eight characters, like `backup-1vr67i2d`, before `/gitea-dump.tar.gz`). Due 0.1.3;
  - `backup` ended in an error, and a new file lies in your backup folder all the same: it may be only a part of a
    backup, though its name looks right. Do not delete an older backup before `tar -tzf FILE` has ended without an error
    on the new one: a part can list the same first name and then end in an error. `setup --from` refuses such a part and
    changes nothing (its advice there, to make the file readable, does not help: take another backup). Seen by us once on
    a full disk (Ubuntu 24.04, 0.1.2); 0.1.0's and 0.1.1's code writes the file the same way. Due 0.1.3;
  - folders named `backup-` and eight characters lie in the folder of copies (`~/.local/share/windstorm-mirror`; on a
    Mac `~/Library/Application Support/windstorm-mirror`): each is what a `backup` that failed, for any reason, left
    there, and it can be as large as your copies. While no backup runs, delete them by hand. The folder `backups` there
    is another thing: it holds the backups `upgrade-forge` made, so keep it, and keep every backup file of your own,
    whose name ends in `.tar.gz`. Seen by us in tests on Linux, not looked for on a Mac that carries Apple's developer
    tools, in any account. Due 0.1.3;
  - bringing a Linux backup back on a Mac: of two branches or tags whose names differ only in upper and lower case, or
    only in how an accented letter is written, one does not come back, and `setup --from` does not say so. Keep the
    backup file, and run `restore --check`: it names them. Read in the code, and not tried on a Mac that carries Apple's
    developer tools, in any account. Due 0.1.3;
  - a sync can lose an old commit that it should have kept. It keeps the old commit of a branch or tag that GitHub rewrote
    or deleted, under a name that starts with `kept/`. Where git fails at the moment the sync reads the project's names on
    your computer (it is out of memory, say), the sync can take such a commit, or every `kept/` branch of that project,
    out of the copy, with no word of it. What GitHub holds now is right in the copy. A file made by `backup` holds what
    the copies held when it was made, the `kept/` branches too. Made to happen by us in a test on Linux, never seen on a
    person's computer; the same in 0.1.0 and 0.1.1. Due 0.1.3;
  - on a Mac that carries Apple's developer tools, installed there by another account, an administrator, `status` ends
    with 1 from the first minute, naming the folders of the Python it runs with as problems; nothing needs doing about
    them. Not changed yet: it waits for a report from a person who meets it (row M149);
  - a write of the skill's cut short (a kill, a power cut) can leave beside one of its files a temporary file named
    like `state.json.k3x9a2.tmp` (the file's own name, a dot, random letters, `.tmp`); nothing takes it away yet.
    `setup` stops on it among the things the skill did not make, and `uninstall` leaves it as not the skill's. One
    beside a key file may hold that key: delete it as you delete any file of yours. Not changed yet: it waits for a
    report from a person who meets it (row M168);
  - on a Mac, a project is not copied or refreshed while GitHub holds in it a branch or tag whose name is not UTF-8
    text, two branches or two tags whose names differ only in upper and lower case (Feature and feature), or two that
    differ only in how an accented letter is written. A Mac's disk keeps each such pair as one file, or cannot keep
    the name at all. Each sync and `status` name that project as a problem, with the names that differ or with git's
    own words; its copy stays as it was; the other projects are copied. Seen with a stand-in for GitHub on macOS
    27.2.1, on a Mac that carries Apple's developer tools (its git 2.54.0), in the test account above that is not an
    administrator and is logged in at that Mac's screen, here reached over ssh (before this release's guard, the case
    pair gave a copy called whole that held Feature at feature's commit and no feature); not seen with GitHub itself.
    Not changed yet: it waits for a report from a person who meets it;
  - a project whose branches on GitHub include one named `kept/...` is copied once. At the latest from the first sync
    after something changes on GitHub, every sync of that project reads it from GitHub again, then stops with exit 1
    and leaves its copy as it was; its line says so in plain words, and that the way to have it refreshed again is to
    give that branch another name on GitHub. `restore --check` calls such names missing though the copy holds them.
    `restore --to` brings the project back without them, names them, gives one git line for each that brings it over
    from the copy's own folder in your forge (run each as it is printed), and exits 1. A name holding a backtick, a
    dollar-parenthesis or a character no one can see gets no such line, only a line that lists them, so that no line
    this tool prints runs anything when passed on through a shell. Seen with a stand-in for GitHub. Not changed yet:
    it waits for a report from a person who meets it;
  - `restore --check` counts a clone from the forge that failed as a difference in the copy, where it should say
    the copy could not be read. Not changed yet: it waits for a report from a person who meets it;
  - when `git lfs` does not answer, a sync makes the copy without its large files and marks it, as if git lfs were not
    installed; the next sync that hears git lfs mends it. Not changed yet: it waits for a report from a person who
    meets it;
  - a backup made before the first copy exists fails with Gitea's own words; nothing is lost, as there is
    nothing to keep yet. Not changed yet: it waits for a report from a person who meets it;
  - in an account with no user service manager (one that was never logged in, entered with `sudo -u`), setup writes
    its files and then stops, saying the forge's service did not start; `uninstall` then takes off what setup made,
    except the folder of copies, which it keeps and names, as it always does. Not changed yet: it waits for a report
    from a person who meets it;
  - on Linux, uninstall can sit without a word while systemd stops the forge's service. With the service as setup
    writes it, systemd's own default ends that stop after 90 seconds (read in systemd's settings, not seen by us); a
    stop setting of your own for that service can make it longer (seen once: 17 minutes without a word, with a
    setting that never ends the stop). Once the stop ends, uninstall goes on by itself (seen once); ending uninstall
    during that wait is not seen by us. Not changed yet: it waits for a report from a person who meets it;
  - a line that says to run the command again can come back with the same words at the second run, and the tool does
    not yet say what to do then. It is then not a wait: do not run it a third time, and do not work round it by hand;
    report the line at https://github.com/TheWindstorm/windstorm-mirror-for-github/issues (you may leave out your
    account's name where a path holds it). When the line names something that must change first, such as a login of
    your own to this computer, that is the step, not a fault to report. For uninstall on Linux after a service file
    was removed by hand, the way out is in the next line. Not changed yet: it waits for a report from a person who
    meets it;
  - On Linux, if one of the mirror's service files in ~/.config/systemd/user was removed by hand, uninstall says
    "Not now" at every run, and running it again does not help. The way out, seen on a
    stock Ubuntu 24.04: run `systemctl --user stop windstorm-mirror-forge.service windstorm-mirror-sync.timer`, then
    uninstall again; it then removes the rest. Two links systemd made stay behind,
    ~/.config/systemd/user/default.target.wants/windstorm-mirror-forge.service and
    ~/.config/systemd/user/timers.target.wants/windstorm-mirror-sync.timer, pointing at files that are gone. After a
    restart and a login, systemd listed no failed unit and nothing of the mirror ran; the two links can be deleted
    like any file. Not changed yet: it waits for a report from a person who meets it.

## Taking it off

On Linux:

```bash
python3 -I ~/.local/share/windstorm-mirror/mirror.py uninstall
```

On a Mac (the path holds a space, so it is quoted):

```bash
python3 -I ~/"Library/Application Support/windstorm-mirror/mirror.py" uninstall
```

This removes the service, the timer and their links, Gitea's program, the skill's settings folder with the GitHub
keys, your Gitea account's password and the `mirror` account's key that the skill kept in it, and each folder setup
made that is empty now. It switches lingering off only if setup switched it on. It keeps the folder of copies and the
record of what the skill did here, which are yours, and the last thing it prints says what is gone and what is kept.
Where your computer does not let it remove one of these, it takes away the rest, names each thing that stayed, with
why and the one next step, and ends with 1. If a sync is running, it waits for it to end.

Run a second time, that line finds nothing to run, because the first run took that copy of the script away: python
says it cannot open the file, and nothing is changed. The copy you ran setup from runs uninstall again (on Linux or
a Mac, from the folder you downloaded the skill into: `python3 -I scripts/mirror.py uninstall`), and it changes
nothing more.
`uninstall --delete-copies`, run in a terminal window of your own, deletes that folder too, but only
after you type how many copies it holds. **Before you do: take your own things out first.** In this release it also deletes,
without naming them, a project you made yourself in the forge and any file you put by hand into the forge's folder; the
first item of "Known, and not right yet" says what to do.

The forge's own data stays in the folder of copies too, and uninstall names it in its kept line, with the folder's
size: its database (`forge/data/gitea.db`), its settings file with Gitea's own secrets (`forge/custom/conf/app.ini`),
and a signing key file (`forge/data/jwt/private.pem`). The same line says who can read the folder: only your account
and this computer's administrators (mode 700, as setup leaves it), or, if it is open to other accounts, that it is, and
the `chmod 700` line that closes it. The folder of copies is `~/.local/share/windstorm-mirror`; on a Mac,
`~/Library/Application Support/windstorm-mirror`; with `WSM_HOME` set, the `data` folder in it; on Linux with
`XDG_DATA_HOME` set, `windstorm-mirror` in that folder. They go with the folder of copies, and only with it: once you
want no copy in it, run this on Linux, in a terminal window of your own, in place of the uninstall above (on a Mac,
the same with the Mac path above); it asks you to type the number of copies:

```bash
python3 -I ~/.local/share/windstorm-mirror/mirror.py uninstall --delete-copies
```

After an uninstall has run, that line finds no script; the copy you ran setup from does it, on Linux or a Mac, from
the folder you downloaded the skill into: `python3 -I scripts/mirror.py uninstall --delete-copies`.

Claude Code's own `claude plugin uninstall` takes the plugin away, but the forge and the sync timer keep running:
they run the copy of the script that setup made in the folder of copies, not the plugin's files. The uninstall
line at the top of this section takes them off, and needs nothing else installed. From then on, `status` and each sync say the plugin was removed,
with that command. Nothing of the skill's acts on your Claude Code sessions, and nothing runs from the plugin's old
folder: a command run from there stops and names the copy setup made.

## Report a problem

Open an issue at https://github.com/TheWindstorm/windstorm-mirror-for-github/issues. Put in it:

- the command you ran, every line it printed, and its exit code (`echo $?` right after it);
- on Linux and macOS: your system and its version (on a Mac, `sw_vers`; on Linux, the first lines of
  `/etc/os-release`), `python3 --version`, `claude --version`, and the skill's version, from the line below that
  fits.

On Windows, in PowerShell, give instead: the exit code (`$LASTEXITCODE` right after the command); your system and
its version, from the line below; `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 --version`; `claude --version`;
and the skill's version, from the line after it.

```powershell
(Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version
```

```powershell
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I scripts\mirror.py --version
```

Run that one in the folder you cloned the skill into. This version does not run on Windows: it prints one line that
names the skill's version and says so, and ends with 3. The setting in front of `py` tells Python's install manager,
where that is what is installed, not to install a Python by itself. If `py` is not found, use `python` in its place, without the `-3`:
`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version` and
`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I scripts\mirror.py --version`.
If `python` opens the Microsoft Store or says Python was not found, Python is not installed; it comes from
https://www.python.org/downloads/windows/. A line on this page that starts with `python3` is for Linux and macOS:
typed on Windows, even one whose file is not there, it can make Python's install manager install a Python by itself.

The skill's version, once setup has run, on Linux:

```bash
python3 -I ~/.local/share/windstorm-mirror/mirror.py --version
```

On a Mac:

```bash
python3 -I ~/"Library/Application Support/windstorm-mirror/mirror.py" --version
```

If setup has not run, on Linux or a Mac, in the folder you downloaded the skill into:

```bash
python3 -I scripts/mirror.py --version
```

Each prints the skill's name and its version, as `Windstorm Mirror for GitHub 0.1.2`.

An issue is public: leave out every key, the path to a key, and any name you keep private (you may write `~` for
your home folder).

## Family

Part of the Windstorm skills: [Pit Stop](https://github.com/TheWindstorm/windstorm-pit-stop),
[Pit Board](https://github.com/TheWindstorm/windstorm-pit-board),
[Tardigrade](https://github.com/TheWindstorm/windstorm-tardigrade).
