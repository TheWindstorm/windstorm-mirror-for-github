# Windstorm Mirror for GitHub

**A second, always-current copy of all your GitHub projects on a computer you own.**

You can get one back from it. What to do now: on that computer, say to Claude Code the line under "Set it up" below.
Seen on Linux against the real GitHub with a broad login. Not yet seen: a Mac against the real GitHub, and the
narrow key this page tells you to make.

Status: 0.1.4 (2026-12-25)

This is not made, endorsed or supported by GitHub. GitHub is a trademark of GitHub, Inc.

## Set it up

Say this to Claude Code, on the computer that will hold the copy. It is built for a person's own Claude Code, and
was seen set up there; with any other agent: not seen. It has not been tried inside an agent that its person reaches
through a chat app (OpenClaw, Hermes or another gateway): install nothing of it into one, also when you install it
for someone else.

**On Windows:** no part of the mirror works yet. Every command says so in one line and makes nothing. Windows is
planned for version 0.2.0.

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
git clone --branch v0.1.4 https://github.com/TheWindstorm/windstorm-mirror-for-github
```

**Or keep it as a Claude Code plugin**, so the skill is there in every session. To have it in a session, start
Claude Code again after installing the plugin (seen by us); by Claude Code's documentation, `/reload-plugins`
typed in a running session also loads it (not tried by us). The same holds after a plugin update.
The syncs run a copy of the tool that setup made. After a plugin update, the next timed sync puts the newer release in
that copy's place by itself, with nobody asked again, as long as the plugin is marked enabled in the settings of the
scope it was installed in; `status` says when it did, or why it did not and the one step. It never goes back to an
older release. Two copies do not follow: one that 0.1.2 or an older release set up, and one set up from a folder you
cloned. For those, run `setup` with the newer version once; until then `status` says which version the syncs run, as a
problem.

```bash
claude plugin marketplace add https://github.com/TheWindstorm/windstorm-mirror-for-github.git
claude plugin install windstorm-mirror-for-github@windstorm-mirror-for-github
```

**Claude Code does not update this plugin by itself until you switch that on.** To do so, type `/plugin` in Claude Code,
open the Marketplaces tab, choose `windstorm-mirror-for-github`, and choose "Turn on auto-update" (the words of Claude
Code 2.1.355, read 2026-12-22). By Claude Code's documentation, a new version then comes within about ten minutes of
your first message in a session, and works after `/reload-plugins` or the next start.

Then start Claude Code again and say: **set up my GitHub mirror**.

On a Mac, run setup from a session logged in at that Mac's screen: the forge runs as a launch agent, which starts
only in such a session (over ssh into an account no one is logged in to at the screen, setup says so and starts nothing, and the one job file it wrote stays until setup or `uninstall` is run).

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
  runs stays where it is: uninstall names it, with each folder that stayed because of it, and still goes
  to its end for everything that is the skill's. The forge's own folder is another thing: `--delete-copies` deletes it
  whole. So it first looks there for what the mirror did not make, as far as it knows: a project you made in the forge
  yourself, or a file put there by hand. If it finds one, it changes nothing and names it with its path, and you move it
  out first. A file or folder at the top of the forge's own folder is the exception: it is kept and named, and the copies
  still go once you have typed their number. What is put deeper, inside a copy's own folders, goes with that
  copy; inside a cache repository's own folders (under `cache`), it goes with that repository, also at a plain uninstall. So keep nothing of your own in there.
  `upgrade-forge` looks at the top of the folder `upgrade-rollback` before it takes it: if something there is not what
  it put there, it names it with its path and keeps it, and the upgrade waits until you move it out. No folder is
  deleted while another folder or disk is mounted inside it; uninstall names the mounted one, with the command that
  takes it off. Copies that lie on it are not deleted: uninstall says how many there are, and how you delete them there
  yourself.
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
  them; git lfs comes from its own site, https://git-lfs.com, and setup and a `sync` you type
  find it once it is installed (the automatic sync does not yet: row M533 below).
  On Windows: Git for Windows, from https://git-scm.com.
  As of 2026-12-06, not seen by us: a Mac without Apple's developer tools; `xcode-select --install` was run only on
  Macs that already had them.
- **Only public projects? Then you need no key** (from 0.1.6). After setup, your agent runs `key none` and the owner's name, or
  you do. Every public project of that account or organisation is copied and kept current. A private one is not seen,
  so it is not copied and not named; `status` says "public projects only" as long as it is so. Without a key GitHub
  answers 60 questions an hour for your whole internet connection; the mirror asks 4 an hour for an owner with up to
  100 public projects. With `key set` later, the private ones join. Not seen by us yet on a real computer: this road.
- **Make one read-only key for each owner whose projects are to be copied**: your own account, and each
  organisation you name. Each one is a fine-grained key with read-only access to Contents and Metadata. An
  organisation may have to approve a key before it works. The agent shows you the page and the settings. It never
  logs in to GitHub for you.
- **Give each key to the skill yourself, after setup, in a terminal window of your own**, with `key set`, not through your
  agent: whatever runs inside an agent's session, even a command you start yourself, is shown to the agent. The
  key is then kept in a file only your account and this computer's administrators can read. An agent that runs as you could read that file; the
  skill tells it never to, and never to put a key in its output.
- **Watch each key's end date yourself**, on GitHub's key page. 0.1.4 says a key is ending only in `status`, two
  weeks before, and only when it could read the end date; before your go it says, for each key, whether it could, and
  says so there when a key ends sooner than two weeks. A
  key that stops working is said as that, and its copies as not refreshed since their last good refresh.
- **Give the go for the first copy, yourself, in a terminal window of your own**: run `go` there (the agent
  gives you the line). It shows you which projects they are (by name, the first 20, with the whole list in a
  file), how big they are, where they go, what is not copied, what happens after a restart, when each key ends,
  and how private the copy is; the copy starts only after you press Enter there. A yes to your agent is not the
  go. Your go covers that list only: if it changes before the copy starts, nothing is copied and you run `go`
  again. Once your go is kept, the timer's next sync makes the first copy (setup sets the timer to sync every 15
  minutes); to start it at once, run `sync` yourself, or tell your agent. Versions 0.1.0 to 0.1.3 did not: there,
  after your go, run `sync` once yourself (go's last line gives you the line), and the timer keeps the copies up to
  date from then on.
- **Say yes or no to lingering** (see "After a restart"). Setup does not choose for you.
- **Delete the copies, if you ever want to**, yourself, in a terminal window of your own:
  `uninstall --delete-copies` asks you to type how many copies there are, and refuses an answer from anywhere
  else.
- **Type the administrator's command**, if you are the administrator of this computer and it does not let you
  switch lingering on yourself: setup shows the one command. Setup itself never asks for a password.

## What is copied

Every branch and every tag of every repository that you own, or that the organisations you name own. To copy only
some of them, name them with `config include`. Large files are copied too, when git lfs is installed. When GitHub
rewrites or deletes a branch, the old commit is kept in the copy as `kept/<date>/<name>`, for 90 days at least; one that
nothing else in the copy holds stays after that too. One that you delete from the copy in your forge comes back at the next
sync, from the skill's own git history. To be rid of one, take it out of both places before the next sync: delete the branch
`kept/<date>/<name>` on the project's page in your forge, and type `git --git-dir FOLDER update-ref -d refs/kept/<date>/<name>`;
FOLDER is the one folder under `cache` whose file `config` names the project. Git keeps the commit itself for weeks after that, or
longer, so change a password that stood in it. A copy follows GitHub: what you add to one in the forge yourself goes
under `kept/` at the next change on GitHub, so keep work of your own in a project of your own, not in a copy.
When GitHub moves or deletes a tag, the copy's tags follow GitHub's at the next sync, and the commit the old tag
pointed at is kept as `kept/<date>/tags/<name>`. For an annotated tag only that commit is kept, not the tag's own
message; a tag that pointed at a file or a folder, not a commit, cannot be kept, and the sync says so.
On Linux, a branch or tag whose name is not UTF-8 text is not copied, because the forge cannot hold one. Every other
branch and tag of that project is copied, and each sync and `status` name the copy with the names it lacks, as with
large files; `restore --to` names them too, and exits 1. On a Mac, such a project is not copied yet (see "Known, and not right yet" below). A project is called
copied only when every branch and tag in GitHub's own list is in the copy at the commit GitHub lists, or is named as
left out; where one is not, each sync and `status` name the project as a problem and its copy is not moved.
A copy opens on the branch GitHub opens on: when the default branch of a project changes on GitHub, the copy's follows
at that project's next copy. One you set by hand in your forge is set back.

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

As of 2026-12-14, on the Ubuntu guest below, each time with the tool of 0.1.3's line on that day, a stand-in for GitHub
and the real Gitea. With the disk really full while a backup was written, and with not one byte free: backup ended 1,
left no part of a file under a backup's name and no work folder of its own, said the disk is full and to keep every
older backup, and the forge answered again; status and sync ended 1 and named the full disk first, with the next step
(rows M281, M282 and M283; log sha256 76c9afc7ac9cc552). With a folder of the same disk, or another disk, mounted inside
a copy, inside the forge's data folder, as the folder the copies lie in, and inside a cache repository: uninstall
stopped, named the mounted folder and the command that takes it off, and the person's files were all there; run again
once it was off, it went to its end (row M300; log sha256 1a6972bbd6eec2a7). With projects the person had made in the
forge, and folders put there by hand: `uninstall --delete-copies` changed nothing and named each, and after the way out
it gives the person's files were all there; with a folder put at the top of the forge's own folder, or at the top of the
folder of copies, the copies went once their number was typed, and that folder was kept and named (row M301; logs sha256
0b8739d114a6031a and 0ff17108e8e1705c). `self-update` from 0.1.1 to 0.1.2 was seen there the same day (log sha256 912ee35745cdef81).
On 2026-12-16, there, with the tool of 0.1.3's line that day: where the forge's service could not start, setup said so in the service manager's own words, named what it left and the one next step, and ended 1, and so did the run after it (row M329; log sha256 a2143e0ec3240a1e). On a Mac this is read in the code, not yet seen (2026-12-16).
Seen only in the test suite, on this computer and on GitHub's runners below: where git fails as a sync reads a project's
names, with git made to fail at one call, nothing of its copy moves (row M307); and the words for a removal your
computer refuses, with Python 3.12.13 here and Python 3.13 on GitHub's runners (row M309); and where a disk folds two names into one, `setup --from` names what did not come back, with that disk made by hand in the test (row M306): cured in the code, not tried on a Mac.

- **Ubuntu 24.04.5 LTS on x86-64.** Seen on a stock virtual machine with nothing of ours on it, and in accounts
  with no administrator rights:
  - setup;
  - the forge and the sync coming back across restarts;
  - a computer with no git;
  - a full sync from GitHub;
  - a cut road, a stopped forge and a slowed road, with nothing changed;
  - a rename on GitHub and back, and a deleted branch kept under `kept/`;
  - one small git lfs object, copied whole once git lfs was installed (larger ones not seen);
  - `setup --from`, from a backup file, into a second account or a second folder of the same computer; onto a second
    computer: not seen by us;
  - Gitea's own backup, put back by hand on a second Linux computer (not by this skill).
  Python 3.12, git 2.43, Gitea 28.4.0.
- **The test suite, with the real Gitea 28.4.0**, on GitHub's runners: Ubuntu 24.04 on x86-64 with Python 3.9, 3.10 and
  3.13, and macOS 26 on Apple Silicon with Python 3.9 and 3.13, 301 tests in each run. These runs use a stand-in for
  GitHub. A person's setup has not been seen on either.
- **macOS 13.7 on Intel: the Mac's own main account, on a Mac that carries Apple's developer tools.** Seen: two
  stand-in launch agents, shaped like the skill's forge and timer, coming back after a restart, with automatic
  login on and FileVault off. The skill itself was not run there.
- **macOS 13.7.8 on Intel: a test account that can use sudo, on a Mac that carries Apple's developer tools** (its
  python3 3.9.6), logged in at the Mac's screen for the sitting, with no GitHub key. Seen with 0.1.0's own tool
  (2026-12-04): setup, setup run again three times while the forge ran (each time launchd ran the forge again), and
  uninstall, after which neither of the skill's jobs was left. macOS showed its notice "Background Items Added" for
  python3, not by the skill's name.
  Seen on that Mac (2026-12-16), in a test account not logged in at its screen and reached by key only: the
  tool's own read of its forge's launchd job, run on three jobs of the account's own shaped like the forge's
  (started again when they end with an error), said "failed" for a program that ends with code 1 (launchd showed it
  as "spawn scheduled" between tries), "running" for one that runs, "ended" for one that ends with code 0, and
  "absent" once each job was taken off. With no session at the screen those jobs were put by root in the account's
  background domain (user/510), each saying LimitLoadToSessionType Background, which the skill's own job does not;
  the skill itself reads the screen session's domain (gui/UID), and that read has not been seen yet.
- **macOS 27.2.1 on Apple Silicon: a test account that is not an administrator, on a Mac that carries Apple's
  developer tools** (its python3 3.9.6), logged in at the Mac's screen, with no GitHub key. Seen with the tool
  of 0.1.0's branch on 2026-11-24, ten days before its release, and with an earlier one on 2026-11-23: the skill's dry run, setup (the pinned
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
- **The plugin commands above**, with no GitHub key and no GitHub login, on Ubuntu 24.04, not signed in: Claude Code
  2.1.330, installed from its site, and 2.1.353 (what Claude Code's own program said before the commands). The plugin
  is installed and listed, with the skill in place. The short form (`TheWindstorm/windstorm-mirror-for-github`)
  worked the same way on 2.1.353. Versions older than 2.1.330: not seen.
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
  - Windows (no part of the mirror works there yet; planned for 0.2.0): every command of 0.1.4 prints one line there,
    in the tool's own words, that says so, ends with 3 and makes nothing. Seen before this release's last changes, in
    that line's earlier words: on 2026-12-11 on a Windows 11 test laptop, and on 2026-12-12, by the lines this
    page gives for Windows, on a Windows 11 Pro machine with Python from python.org's installer and git put within
    reach by us for that session. This release's own code: on GitHub's Windows runner, as above. Not seen: Windows 11
    Home, and the plugin installed by Claude Code on Windows. On Windows, 0.1.0 and 0.1.1 end with Python's own error
    instead (no module named fcntl);
  - updating from 0.1.3 with `self-update`: not seen by us at this release's tag, nor was 0.1.2 to 0.1.3 (from 0.1.1
    to 0.1.2 it was seen, above). The road that always works: look at `status`
    first, as the changelog's line on updating says, then Claude Code's own plugin update, then `setup`;
- **Known, and not right yet:**
  Every fault we know in 0.1.4 stands in one list, [docs/KNOWN-0.1.4.md](docs/KNOWN-0.1.4.md).
  If you meet one of these, report it at https://github.com/TheWindstorm/windstorm-mirror-for-github/issues; a
  report moves it into the next version.

  **Before an uninstall, a new setup, a move, or a repair by hand: copy the mirror first.** A project that is gone
  from GitHub is only in your mirror, and some faults below can cost you that one. First end every command of the
  mirror that you started yourself. You need as much free room as the mirror takes. On Linux, in a terminal window
  of your own, these lines stop the mirror, copy all of it into the new folder `~/mirror-copy`, and start it again:

      systemctl --user stop windstorm-mirror-sync.timer windstorm-mirror-sync.service windstorm-mirror-forge.service && mkdir -m 700 ~/mirror-copy &&
      cp -aL ~/.local/share/windstorm-mirror ~/mirror-copy/copies && cp -aL ~/.config/windstorm-mirror ~/mirror-copy/settings &&
      ls ~/mirror-copy/settings/forge-mirror-key ~/mirror-copy/copies/state.json ~/mirror-copy/copies/forge/data/gitea-repositories/mirror &&
      touch ~/mirror-copy/whole && echo "The copy is whole."
      systemctl --user start windstorm-mirror-forge.service windstorm-mirror-sync.timer

  Go on only if you read "The copy is whole." Above it stands one folder for each project, such as
  someone--alpha.git: look for those you cannot lose. Are they not your projects? Then another mirror's disk stands
  in the place of yours: connect the right one, and run no `setup` before that. If you do not read it, there is no
  whole copy. Is a folder `~/mirror-copy` there already? A full disk leaves a begun one too: make room then. Give
  that folder another name, and run the lines again. Does ls miss a file or a folder? Then the mirror itself is not
  whole now: if it is on another disk, connect that disk first. After an uninstall the lines copy nothing, since the
  first one fails. The copy holds your GitHub keys: keep it to yourself. It is for keeping: never start a second
  mirror from it, and never put it in the first one's place while the first goes on somewhere else, since both would
  use one port.
  To put the copy back, first end every command of the mirror that you started yourself. It needs the same free room
  once more. Nothing is deleted: what is there now goes into the new folder `~/mirror-aside`:

      systemctl --user stop windstorm-mirror-sync.timer windstorm-mirror-sync.service windstorm-mirror-forge.service
      systemctl --user daemon-reload && ls ~/mirror-copy/whole && mkdir -m 700 ~/mirror-aside && mkdir -p ~/.local/share/windstorm-mirror ~/.config/windstorm-mirror &&
      mv ~/.local/share/windstorm-mirror ~/mirror-aside/copies && mv ~/.config/windstorm-mirror ~/mirror-aside/settings &&
      cp -a ~/mirror-copy/copies ~/.local/share/windstorm-mirror && cp -a ~/mirror-copy/settings ~/.config/windstorm-mirror && echo "The copy is back."
      systemctl --user start windstorm-mirror-forge.service windstorm-mirror-sync.timer

  If you do not read "The copy is back.": your copy in `~/mirror-copy` is untouched. If ls named no file "whole",
  there is no whole copy to put back. Else make room if the disk is full, give `~/mirror-aside` another name, and
  run the lines again.
  After an uninstall the first and the last line say that the services are not there. That is right: once you read
  "The copy is back.", type on Linux `python3 -I ~/.local/share/windstorm-mirror/mirror.py setup --linger`
  (`--no-linger` if you chose that at setup). You need a new key only if the old one has ended or you took it off at
  GitHub. If you set WSM_HOME, XDG_DATA_HOME or XDG_CONFIG_HOME, do not type these lines as they stand: your folders
  are elsewhere.
  We have not tried such lines on a Mac that carries Apple's developer tools, in any account of ours. This line for
  a Mac writes every copy, also of a project that is gone from GitHub, into one new file in the folder you name for
  FOLDER, without your GitHub keys:

  ```bash
  python3 -I ~/"Library/Application Support/windstorm-mirror/mirror.py" backup FOLDER
  ```

  `setup --from` with that file brings the copies back, but only where no mirror's folder is. The file does not hold
  the skill's own git history (`cache`): where a point below sends you to that folder, copy `~/Library/Application
  Support/windstorm-mirror/cache` too, before you go on.

  Unless a line says otherwise, each was seen on Linux, with a stand-in for GitHub and, in many, one for systemd.
  Where a line says `setup --linger`, type `--no-linger` if you chose that at your setup.

  - **a name on GitHub that went from one project to another**, because you deleted or renamed the first one: do not
    use `restore --to` for that name. It can send the older project into the new home and say that all is well.
    Neither is lost: after the next sync your forge has the project that has the name now as `OWNER--PROJECT`. The
    older one is there as `OWNER--PROJECT--was-NUMBER`, or under its own new name if you renamed it. Clone the one
    you want from there with git. Seen with 0.1.3 and 0.1.4. The cure is due in 0.1.5 (row M501);
  - **the disk of a second mirror** was connected here at some time, or stands in the place of this mirror's forge
    now. First look whose copies these are. On Linux, with the mirror in its usual folder:

    `grep -a -o "Copy of github.com/[^ ]* (GitHub id [0-9]*)" ~/.local/share/windstorm-mirror/forge/data/gitea.db | sort -u`

    It names the project of each copy; the forge may be running. If you set WSM_HOME, type
    `"$WSM_HOME/data/forge/data/gitea.db"` in the place of the last path; if you set XDG_DATA_HOME and no WSM_HOME,
    `"$XDG_DATA_HOME/windstorm-mirror/forge/data/gitea.db"`. It shows the name a project had when it was first
    copied, so one that was renamed on GitHub since then stands there under its old name. It can name a copy that
    was deleted. Where both mirrors copy the same projects it cannot tell them apart: look at the disk itself then.
    If it names only projects that this mirror copies or once copied, it is your own disk, and you can go on. If it
    shows nothing, or prints an error (no such file, or a disk that cannot be read), your copies are not there or
    cannot be read: type none of the four commands below, and look for your own disk first.

    If it names projects that this mirror never copied, it is the other mirror's disk. Stop this mirror with
    `systemctl --user stop windstorm-mirror-sync.timer windstorm-mirror-sync.service windstorm-mirror-forge.service`,
    connect the right disk, and start it again with
    `systemctl --user start windstorm-mirror-forge.service windstorm-mirror-sync.timer`. While the other disk stands
    there:

    - Do not run `setup`, although `status` sends you there. After `uninstall`, `setup` makes itself a key in that
      other forge. Where both mirrors have the same port, by chance or because one folder is a copy of the other, a
      sync within a day gives those of the other mirror's copies that have the same number as yours the names of
      your projects, and writes your commits over their branches. What was in them stays in the same copy, under
      names that begin with `kept/` and a date; of a tag with a text of its own only the commit stays. Where the
      ports are different, every sync says that the forge does not answer, and the other mirror's copies stay as
      they are. If you typed both there already: your own copies stay, but with your own disk back nothing is copied
      and `restore --to` sends nothing, although `setup` ends as if all were well. The way out, with your own disk
      there: move the file `forge-mirror-key` out of `~/.config/windstorm-mirror` (`"$WSM_HOME/config"` if you set
      WSM_HOME) to another place, type `setup --linger`, then `key set` for each owner if you have not typed it
      since the `uninstall`, then `sync`.
    - Do not type `restore --to`. It can send the other mirror's project and say that it is yours. With your own
      disk back, wait until a sync has ended with the words "a full pass" (one comes each day by itself), and look
      at what is in the new home before anyone else sees it.
    - If a `setup --from` was cut off, do not type it again there, although `status` sends you to it. It writes the
      backup over that mirror's database. The folders of its copies stay, but its forge does not know them any more.
    - Do not type a number at `uninstall --delete-copies`, and do not follow the step "move each of them out of that
      folder". The number deletes the other mirror's copies and its forge's database. `uninstall` without
      `--delete-copies` deletes no copy, but the skill's own git history (`cache`) goes with it; an old commit can
      stand there last.

    Seen with 0.1.3 and 0.1.4, but the deletion after the step "move each of them out of that folder" with 0.1.4
    alone. The cure is due in a later version (row M479);
  - **`self-update` before `setup`, or after `uninstall`**: do not run it. Started from a folder of your own (a
    clone of this project, say), it writes the new release over the `mirror.py` there, also where you have changed
    it. A file of yours beside it named `mirror.py.new` is lost; if that name is a link, the file it leads to is
    written over. Update the plugin with Claude Code. In a clone, type `git fetch --tags` and then `git checkout
    TAG`, with the release you want for TAG; where you changed `mirror.py`, git refuses and keeps your file as it
    is. Then run `setup`. Seen with 0.1.3 and 0.1.4. Due to be cured in a later version;
  - if you keep two mirrors on one computer: a line that one of them prints does not say which mirror it is for.
    Typed as it stands, it goes to the mirror in your usual folder, also when the path in it leads to the other
    one's folder. For that other one, put its folder in front of the line yourself (`WSM_HOME=...`); type lines for
    the one in your usual folder in a window without WSM_HOME. What such a line then does: (1) `uninstall
    --delete-copies`, where you took both off and kept their copies, deletes the copies in your usual folder. Its
    question names that folder, so stop unless it is the one you mean. (Seen with 0.1.3 and 0.1.4: once the number
    was typed, every copy there was gone. While one of the two ran, the command stopped and changed nothing.) What
    GitHub still has can be copied again; a project or an old commit that GitHub no longer has is lost for good. (2)
    `uninstall` takes the mirror in your usual folder off, its GitHub key with it (its copies stay; seen with a
    later version's code, and 0.1.4 prints the same line). If `uninstall` for one mirror tells you to unset WSM_HOME
    and run `uninstall`, that line takes the OTHER mirror off, its key with it: do not type it unless you mean that
    one. (3) `key set OWNER` replaces that mirror's key for OWNER without a question, and the old key is gone. The
    copies stay, but projects that the new key cannot see are called gone from GitHub (or no longer visible to its
    key), and their copies are not kept current. To put it right, make a new key at GitHub, and on Linux type
    `python3 -I ~/.local/share/windstorm-mirror/mirror.py key set OWNER` in a window without WSM_HOME, give it that
    key, and run `sync`: it covers those projects again, though `status` can go on calling them gone. An OWNER that
    this mirror did not have is added to it, and the next sync copies that owner's projects without asking for your
    go. (4) `config include` with no names empties that mirror's list, and the next sync copies what the list had
    left out. Type the list again with `config include OWNER/PROJECT ...` (we did not run this last step). Point 3
    was seen with 0.1.3 and 0.1.4, point 4 with 0.1.4, and read in the code of 0.1.3. From 0.1.5 the lines that
    `uninstall` prints for its own mirror name its folder (row M513; in 0.1.3 too); the line that unsets WSM_HOME is
    still there in 0.1.5. From 0.1.5 `config include` with no names empties no list; the cure of all other printed
    lines is due in a later version;
  - if another account owns the folder of copies or its `cache`, do not type the number at `uninstall
    --delete-copies`: it deletes the copies there all the same, and it does not always say whose folder it is. `ls
    -ld` with the folder that the question names shows the owner (seen with stood-in owners only). If the mirror
    prints a line with `sudo chown -R`, look first: `ls -ld` with the folder that line names shows its owner. Where
    it is root, the line is right. Where it is another person's account, do not type it: it takes that person's
    files over and can shut them out of them. Ask that person instead (the code for a later version printed that
    line for a real second account's folder; it was read in the code of 0.1.0 to 0.1.4, and we did not type it).
    Both are due to be cured in a later version;
  - a project's copy stops when the branch it opens on is renamed or deleted on GitHub: new commits no longer reach
    it. That branch is main or master where the project has one, as when master is renamed to main. Where it has
    neither, it can be any branch, also a short-lived one that is deleted after its pull request. `sync` and `status`
    name the project and that branch and end 1. What the copy already holds stays. Your other projects go on. Until
    0.1.5: make a branch with that name again on GitHub and leave it there, and the next sync copies the project
    again. The copy can open on another branch than GitHub does, so pick the one you want by name if you clone from
    the copy. The cure is due in 0.1.5 (row M392);
  - do not run `setup` while a backup is being made. What you add or change in the mirror's own forge during that
    time can be missing from the backup, or the backup may not restore at all, and the backup does not say so. If it
    happened, make the backup again. Your copies from GitHub were whole in each such backup we could restore (row
    M423);
  - on a Mac, the automatic sync does not find git lfs, so large files can be missing from those copies. Until
    0.1.5, type `sync` yourself in a terminal once after your first copy, and again each time after you change such
    files. The message that git lfs is not installed can be wrong there (row M533). Read in the code; on one Mac
    (Intel), a Mac that carries Apple's developer tools, a job started in the same way in a test account looked only
    in the system's own four folders; not seen with git lfs installed;
  - large files (Git LFS) can be missing, and nothing says so. The mirror looks for their mark, `filter=lfs`, only
    in the `.gitattributes` at the top of a project's branches and tags. Where the mark stands only in a subfolder,
    or only in older commits: with git lfs on this computer your forge holds the large files, but `restore --to`
    leaves them behind; without git lfs they are not copied at all, while `sync`, `status` and `restore --check` say
    that all is well. Does it concern you? Type in a clone of the project: `git log --all --oneline -G'filter=lfs'
    -- ':(glob)**/.gitattributes'`. If it prints nothing, no. If it prints something, install git lfs; a sync brings
    the files, at the latest the next day's. To put such a project elsewhere, clone its copy in your forge with git
    and `--mirror`, then type in that clone `git lfs fetch --all origin`, then `git lfs push --all NEW-ADDRESS`,
    then `git push NEW-ADDRESS 'refs/heads/*:refs/heads/*' 'refs/tags/*:refs/tags/*'`. A folder on this computer as
    the new address gets no large files. The cure is due in 0.1.5 (row M499; in 0.1.3 too);
  - a project with a file `.lfsconfig` that names a server of its own for its large files (`lfs.url`): the mirror
    can send them to that server and not into your forge. Then either `sync`, `status` and `backup` say that all is
    well while your forge and the backup hold none of them, or the project is not copied and the words blame your
    forge. In our tests neither your GitHub key nor the forge's went to that server. In the first case you can send
    them into your forge by hand: in the project's folder in `cache`, type `git -c
    lfs.url=FORGE/mirror/OWNER--PROJECT.git/info/lfs lfs push --all FORGE/mirror/OWNER--PROJECT.git`, with your
    forge's address for FORGE and your own login there. We ran such a line: the large files were in the forge, and
    none went to the other server. The cure is due in 0.1.5 (row M502; in 0.1.3 too);
  - if the forge itself is ended in the very moment it creates a project's copy (the computer is switched off during
    the first copy, say), that one project can stay without a copy: every sync and `status` name it and end 1, but
    `restore --check` ends 0 and does not name it. `restore --check` looks only at copies that are there; `status`
    says which projects have none. Nothing is lost, and your other projects go on. Seen in a test that set this
    state by hand; how often it happens is not known. 0.1.3 was not tried. The cure is due in 0.1.6 (row M532);
  - if a project's copy is gone from your forge (deleted on the forge's page, say), a later sync, at the latest the
    next day's, makes it anew from GitHub and drops the old commits that were kept under `kept/`, from the skill's
    own git history too; it says that all is well. So before the next sync, copy the mirror with the lines above
    this list. In that copy `grep -l github.com/OWNER/PROJECT.git ~/mirror-copy/copies/cache/*/config` names a file;
    the folder it lies in is that project's history. Clone that folder with git and `--mirror`: the old commits are
    in it, under `refs/kept`. If the sync has run already: git can still have such commits for a while, but not for
    sure: stop the mirror at once, copy the folder `cache`, and ask us with an issue here. The cure is due in 0.1.5
    (row M500; in 0.1.3 too);
  - if your GitHub account gets another name, nothing is copied any more, and `sync` and `status` end well: they say
    that every project is gone from GitHub (or no longer visible to its key), and that the copies are kept. Run `key
    set` with the new name; the same key does. The next sync gives the copies their new names and goes on. From
    0.1.5 the mirror says so when it happens (row M503; in 0.1.3 too). If your projects were already called gone
    before you moved to 0.1.5, it stays silent there too: run `key set` with the new name;
  - if the forge's folder was deleted (`forge` in `~/.local/share/windstorm-mirror`, or `data/forge` where WSM_HOME
    is set), `setup` makes a new forge without the accounts it needs. After `setup` alone, each sync says that the
    forge does not answer. After `uninstall` and then `setup`, each sync can say that the projects are unchanged and
    end well, for up to a day, while the forge holds no copy. Of a project that went from GitHub in that time,
    `sync` and `status` say that its copy is kept, and there is none. So copy the mirror first, with the lines above
    this list: here they cannot say that the copy is whole, since the forge is missing, but `~/mirror-copy` then
    holds all that is left. Look at which folder it is: `grep tree:forge
    ~/.local/share/windstorm-mirror/windstorm-mirror-made.json` prints a line that begins with the folder's own
    name. What was seen to end well after that: `uninstall`; delete the file
    `~/.local/share/windstorm-mirror/state.json`; `setup --linger`; `key set` for each owner; your lists of projects
    to copy or to leave out again, if you had any; `go`. The cure is due in a later version (rows M471, M472 and
    M473; in 0.1.3 too);
  - if the forge's database alone is lost (`forge/data/gitea.db`), do not run `uninstall` and then `setup` over what
    is left. The new forge does not know the copies that lie there; within a day a sync asks it for them, and Gitea
    then deletes each copy's folder, with the old commits kept in it, and makes it anew from GitHub. That sync names
    a problem; the next one and `status` are clean again. `setup` alone, where `status` sends you, brings nothing
    back: each sync then says that the forge does not answer. If you copied the mirror before the loss, put that
    copy back with the lines above this list. If not: run `uninstall`, then `mv ~/.local/share/windstorm-mirror
    ~/mirror-old`, and set the mirror up anew. Each old copy is a git project,
    `~/mirror-old/forge/data/gitea-repositories/mirror/OWNER--PROJECT.git`: clone it with git to open it, with its
    kept branches. The cure is due in a later version (row M474; in 0.1.3 too);
  - if a file of your own named `mirror.py` lies in the folder you give the mirror, `setup --use-this-folder` writes
    over it and says that nothing was written over. Move it out first. The cure is due in a later version (row M494;
    in 0.1.3 too);
  - do not run `setup` while the folder with the settings and the keys is on a disk that is not connected. It makes
    new settings in the empty place, says nothing of the GitHub key that is missing, and ends as if all were well;
    after that no sync copies anything. `status` says 0 behind for the first half hour, and names no missing key
    after that. Connect the disk and run `setup` once more: the next sync goes on. The cure is due in a later
    version (row M470; in 0.1.3 too);
  - if this computer's clock was ahead for a while, the mirror can believe a time that is far away. If GitHub said
    then that its allowance is spent, no sync asks GitHub again until that day; each ends well with `Nothing to do`.
    Or, with no sign of it after the next sync, no full sync comes until that day: `status` says 0 behind, while a
    branch can be missing from the copy. Set the clock right. While no sync runs, copy `state.json` in the mirror's
    folder to another name, then open it in an editor, take out `github_wait_until` and `last_full_pass` if they are
    there, and sync again. The cure is due in later versions (rows M507 and M506; in 0.1.3 too);
  - do not run `setup --from FILE` while a disk of the mirror's is not connected: connect it. Where the mirror's
    record (`state.json`) is on this computer, it says that this computer keeps its own forge, which is on that
    disk, and changes nothing. Where that record is lost too, it puts the backup's copies into the empty place and
    says that they are back; the copies on the disk are not touched. With the disk back, `sync` and `status` go on
    as if all were well, and after the forge's next start they say that it does not answer. The way out, with the
    disk connected, seen to end well in four runs (with `setup` alone, on a computer where lingering was on):
    `uninstall` (do not type the line with `--delete-copies` that it prints); move `state.json` out of
    `~/.local/share/windstorm-mirror` to another place; `setup --linger`; `key set` for each owner; `sync
    --announce`; `go` and Enter; `sync`; `status`; `restore --check`. `restore --check` looks only at copies that
    are there; `status` says which projects have none. If you had a list of projects to copy or to leave out, it is
    gone: set it again before `go`. After that `status` no longer names a project that is gone from GitHub, also one
    copied only after the backup, and a copy with old kept commits has the name `OWNER--PROJECT--was-NUMBER`. All of
    them are still on the disk: git with `clone
    ~/.local/share/windstorm-mirror/forge/data/gitea-repositories/mirror/OWNER--PROJECT.git` gets one out. Seen with
    a folder that was moved away and back, not with a real disk. If the forge's folder was lost and you have a
    backup file, `setup --from FILE` says that this computer keeps its own forge, which is not so, and changes
    nothing. Copy what is left first, with the lines above this list: they cannot say here that the copy is whole,
    since the forge is missing, but `~/mirror-copy` then holds all that is left. Then run `uninstall`, move the
    mirror's folders that are still there to another place of yours, whole, and run `setup --from FILE --linger`:
    every copy in the file comes back. The cure is due in a later version (row M481);
  - if a `setup` was cut off part-way (the power went, or the window was closed), the next `setup` can stop and say
    that a place already holds things the skill did not make. They are its own, from the cut setup: do the one step
    it prints, then type `setup` again. Seen at 12 of 44 places where we cut it; the step worked each time and no
    copy was lost. The cure is due in a later version (row M497; in 0.1.3 too);
  - a project whose name is longer than 98 characters together with its owner's, or ends in .rss, .atom or .wiki,
    cannot be copied: `sync` and `status` name it and end 1. Give it another name on GitHub (row M508; in 0.1.3
    too). If a project on your include list gets another name on GitHub, it is left out from then on, and `status`
    says only that its copy is old, from half an hour on: run `config include` with the new name and all the others
    (row M509; in 0.1.3 too). The cure is due in later versions;
  - new in 0.1.4: if you change the include list or an exclude pattern after your go (`go`) and before the first
    copy was made, `status` goes on saying that your go is kept and that the next sync makes the copy. Where the new
    include list matches no project, no sync makes it, and `status` ends well. Look at two of its other lines: `0
    copied`, and `last good sync: none yet`. Give the right names with `config include` (every name in one command):
    the next timed sync then makes the copies, or `status` asks you for `go` again, for the new list. Nothing is
    copied without a go for the list as it is. The cure is due in 0.1.5 (row M488);
  - before you restore a backup, type `gzip -t THE-FILE`. If it prints nothing, the file is whole. If it prints an
    error, do not restore it: use another backup, and keep the older ones. `setup --from` itself does not see it
    where a backup file was damaged after it was made (a failing disk or stick, a copy that went wrong): it can say
    that the copies are back, and `restore --check` can find them whole, while the text of an issue you keep in the
    forge is another one. Of 400 copies of a backup of ours with one changed bit each, it let 393 through, and 30 of
    those gave other content or a broken database. `gzip -t` named all 400. The cure is due in 0.1.5 (row M486; in
    0.1.3 too);
  - if `backup`, `restore` or `uninstall` tells you to remove one of its folders by hand, look first: `mount | grep
    -F 'NAME'`, with the last part of the folder's name for NAME. While that prints a line, delete nothing there: a
    disk is still mounted, and you would delete what is on it. Go on only when it prints nothing. Never mount a disk
    on one of these folders or inside it: the mirror deletes its work folders by itself. The `mount` line: tried on
    Linux and on one Mac (Intel), a Mac that carries Apple's developer tools, in a test account. To be cured in a
    later version;
  - after the forge's folder was lost, a new mirror does not have the old commits that were kept under `kept/`. They
    are in the skill's own git history, in the folder `cache` that you moved away, and a plain clone of it does not
    show them: give git `-c 'remote.origin.fetch=+refs/kept/*:refs/remotes/origin/kept/*'` with the clone, and `git
    branch -r` lists them. Look there before you delete that old folder. The README is to say so in a later version
    (row M504; in 0.1.3 too);
  - the line that `restore --to` prints to put a project back on GitHub sends its `kept/` branches too, and with new
    work there the mirror then refuses that project. Give them another name on GitHub, and the next sync goes on: in
    a clone made with git and `--mirror`, type `git push ADDRESS refs/heads/kept/DAY/X:refs/heads/old-DAY/X
    :refs/heads/kept/DAY/X`. The cure is due in a later version (row M505; in 0.1.3 too);
  - `backup` typed with WSM_HOME naming a copy of the mirror's folder takes the projects from the folder the copy
    was made from: the forge's settings in the copy still name that first folder. It says "That backup is made and
    whole", then a problem about the forge's port, which does not name the other mirror, and ends 1. That is so
    whether the first mirror's forge runs or is off; if it is off, `backup` starts it. Do not run the `setup` it
    names there, and do not move files out of the copy: setup can then take the first mirror's place, and the first
    mirror stops getting new work from GitHub without a word.

    **If you did it already**, the first mirror's `status` says "the forge does not answer on 127.0.0.1:" with a
    number, and sends you to `setup`. It also says that systemd does not hold the services as setup wrote them, and
    names `uninstall`. That `setup` alone stops and changes nothing; do not type `uninstall` for the first mirror.
    The first mirror's folder is the one you copied FROM.

    Look first which folder the service starts:

    `grep '^ExecStart' ~/.config/systemd/user/windstorm-mirror-forge.service`

    It prints one line. With made-up folders, for a copy in `/home/you/my-copy`:

    `ExecStart="/usr/bin/python3" "-I" "/home/you/my-copy/data/mirror.py" "run-forge"`

    For a first mirror in the usual folders the path in the middle is
    `/home/you/.local/share/windstorm-mirror/mirror.py`. If the line names the first mirror's folder, type nothing
    here: the first line below would switch the first mirror's service off (the second one brings it back). If it
    names the copy's folder, type the two lines in this order, with your own folders written out in full, from the
    first `/` on. If there is no such file, type the second line alone. If you set XDG_CONFIG_HOME, the file is in
    `"$XDG_CONFIG_HOME/systemd/user"`; type the two lines in a terminal that has it set too.

    The first line, for the copy, on Linux, without `--delete-copies`:
    `WSM_HOME='THE-COPY' python3 -I 'THE-COPY/data/mirror.py' uninstall`

    Never type it with `--delete-copies`, and do not type the line with `--delete-copies` that it prints: as it
    stands, that line can go to the mirror in your usual folder.

    The second line, on Linux, for a first mirror in the usual folders:
    `env -u WSM_HOME python3 -I ~/.local/share/windstorm-mirror/mirror.py setup`

    If you set WSM_HOME for the first mirror, type on Linux in its place:
    `WSM_HOME='THE-FIRST-MIRROR' python3 -I 'THE-FIRST-MIRROR/data/mirror.py' setup`

    If you set XDG_DATA_HOME for it, type on Linux in its place:
    `env -u WSM_HOME python3 -I "$XDG_DATA_HOME/windstorm-mirror/mirror.py" setup`

    The first mirror goes on with every copy it had. Type its `status` again: after the next sync it no longer says
    that the forge does not answer.

    This way back was seen on Linux with a stand-in for the service (systemd) and for GitHub, not with a real one;
    it was not tried on a Mac that carries Apple's developer tools, in any account of ours.

    What only the copy holds is not in a backup that was typed for the copy: to keep that, copy the copy's whole
    folder. While `backup` works it stops the forge of the mirror that runs, and a sync in that time says that the
    forge does not answer; the next one goes on. To look into a file you have, with its name for THE-FILE:

    `tar -xzOf THE-FILE gitea-dump.tar.gz | tar -xzOf - app.ini | grep '^WORK_PATH'`

    `tar -xzOf THE-FILE gitea-dump.tar.gz | tar -tzf - | grep -o 'repos/mirror/[^/]*[.]git' | sort -u`

    The first prints the folder the projects were taken from: `~/.local/share/windstorm-mirror/forge` written out in
    full for the usual folder, or `data/forge` in the folder that WSM_HOME named. The second names the projects.
    Where two folders hold the same projects, only the first line tells them apart. Neither line says how old the
    copies in the file are, or whether the file is whole (`gzip -t` does that). We typed both on Linux only. Seen
    with 0.1.4. The cure is due in 0.1.6 (row M459), and in a later version (rows M478 and M531);
  - if you moved the mirror's folder and nothing stands at the old place, `backup` with WSM_HOME naming the new
    place makes no backup. It says `No backup was made`, ends 1, and leaves empty folders under the old name. Before
    you move the mirror back, look first that nothing stands at the old name. If something does, move it to another
    place first, or `mv` puts the mirror inside it. The cure is due in 0.1.6 (row M459);
  - never type `uninstall --delete-copies` while a disk of the mirror's is not connected and the mirror's record
    (`state.json`) is lost. It asks for no number then, takes away the settings, the keys and the skill's own git
    history of each project (`cache`) on this computer, and says that nothing is kept. The copies and the forge's
    database are STILL on that disk, untouched: connect it. What stood in that history alone is gone, and all of it
    is lost if the disk does not come back. Where the record alone is lost, it calls your own copies not made by the
    mirror and tells you to move them: do not, and type no number there. The cure is due in 0.1.5 (row M490; in
    0.1.3 too);
  - `uninstall --delete-copies` does not say which copies are the last ones, and its question does not name them:
    look at `status` first, it names each project that is gone from GitHub. Where a project's copy is missing in the
    forge, that project's old commits, which GitHub does not have any more, go with the skill's own git history.
    Copy the mirror first, with the lines above this list. The cure is due in a later version (rows M491 and M493;
    in 0.1.3 too);
  - keep your own backups outside the mirror's folder: `uninstall --delete-copies` can also take a backup that you
    made into the folder `backups` inside it (after `upgrade-forge` or `setup --use-this-folder`). The cure is due
    in a later version (row M492; in 0.1.3 too);
  - `uninstall` deletes the skill's own git history of each project (`cache`), also of a project that is gone from
    GitHub and whose copy is not in the forge any more: then it was the last one on this computer, and `uninstall`
    does not say so. So copy the mirror first, with the lines above this list. In that copy `grep -l
    github.com/OWNER/PROJECT.git ~/mirror-copy/copies/cache/*/config` names a file; the folder it lies in is that
    project's history. Clone that folder with git. The clone looks empty at first: `git switch main` in it (or
    master, or the project's own branch) shows the files. The cure is due in a later version (row M475; in 0.1.3
    too);
  - if you set the mirror up by a link and that link is gone, or you moved the mirror's folder, or its disk now
    comes up under another name, `uninstall` typed with the folder's plain or new name says that the mirror is off
    this computer too, and leaves your GitHub key there. Make a link at the old place, to where the folder is now
    (look first that nothing stands at the old place: move what stands there, such as the empty folders that
    `backup` can leave, to another place first, or the link is made inside it), and run uninstall with WSM_HOME
    naming that link: that takes the key. Do not type `--delete-copies` before that link is there: with the folder's
    new name, `uninstall --delete-copies` takes away the mirror's own record and says that the copies are deleted
    while they are there, and after that the link does not take the key any more. With the link made first,
    `uninstall --delete-copies` takes all of it (row M464). For a disk's own place, such as one under /media or
    /Volumes, making that link can need an administrator's password. Seen with a folder that was moved, not with a
    disk. The cure is due in 0.1.6 (row M459), for `--delete-copies` in a later version (row M464);
  - `uninstall` can leave a GitHub key behind and not say that it is one. It does so where the folder with the
    settings and the keys is on a disk that is not connected: `uninstall --delete-copies` takes the copies away,
    says that nothing is kept, and names no key. It does so too where the copies are on a disk (`XDG_DATA_HOME`) and
    your account's own folder was given another name since setup: there it calls the skill's own keys not the
    skill's. Connect every disk before you uninstall. Afterwards, once the disk is connected again, or under the
    folder's new name, look into the keys folder: `~/.config/windstorm-mirror/keys` on Linux, or
    `~/Library/Application Support/windstorm-mirror/config/keys`, or `config/keys` in the folder that WSM_HOME names
    if you set one. A file there is a GitHub key that still works: delete the file, and take the key off at GitHub,
    on https://github.com/settings/personal-access-tokens. The cure is due in a later version (rows M466, M467 and
    M468; in 0.1.3 too);
  - `uninstall` typed in a terminal where XDG_CONFIG_HOME names another place than at setup ends well, but leaves
    the mirror's three service files in the place from setup and, with the usual folders, the settings folder with
    your GitHub key, `~/.config/windstorm-mirror`. It says nothing of the key, and calls the folder of the service
    files yours. The services are off. Your copies stay. Type the same `uninstall` once more in a terminal with
    XDG_CONFIG_HOME as it was at setup (without it if you set none); the program in the mirror's own folder is gone
    by then, so start it from where you started setup. Then look: `ls ~/.config/windstorm-mirror/keys` finds no such
    folder once the key is gone. A key you do not need any more also comes off at GitHub, on
    https://github.com/settings/personal-access-tokens. If you set WSM_HOME or XDG_CONFIG_HOME when you set the
    mirror up, set it to the same value in every terminal before you type any line of the mirror's, also one that it
    printed itself: without it the mirror looks at your usual folder, and there `setup --use-this-folder` makes a
    new mirror. The cure is due in a later version (row M482, and row M483 for the printed lines; in 0.1.3 too);
  - do not run `uninstall` in a copy of the mirror's folder (one made with `cp -a`, say). It switches off the live
    mirror, takes away its service files and says that the mirror is off this computer. The live folder keeps its
    copies, its record and its key, and nothing is copied any more. To see which folder is the live one, before such
    an `uninstall` and after it: `grep tree:forge FOLDER/data/windstorm-mirror-made.json`. In the live folder and in
    its copy it prints the same line, and the line begins with the live folder's name. If it has happened, run
    `setup --linger` for the live mirror, with WSM_HOME as you typed it at its own setup (with none if you set
    none): that puts the services back, and every copy and key stays. To be rid of a copy, first run that `grep` in
    the folder you mean to delete. Only when the line names the OTHER folder, and that other folder is there, delete
    the one you looked in, by hand. A GitHub key that is in no other mirror of yours works until you delete it on
    GitHub too. The cure is due in a later version (row M465);
  - if `~/.config/systemd/user` cannot be opened because its rights were changed, do not run `uninstall` for a
    second mirror: it switches the first mirror's forge and sync off and says they were already gone. No copy is
    lost. Open the folder again with `chmod 700 ~/.config/systemd/user`; they start again at your next login. Due to
    be cured in a later version;
  - if you have a second mirror's folder, do not run `uninstall` for it in a terminal where XDG_CONFIG_HOME names
    another place than at setup: it switches the mirror that runs off, does not say so, and ends well. Its copies,
    record and key stay. In a terminal without XDG_CONFIG_HOME the same command stops and names the mirror that
    runs. If it has happened, run `setup --linger` for the mirror that ran, with WSM_HOME and XDG_CONFIG_HOME as
    they were at its own setup (with none of them if you set none): it goes on, and nothing is lost. The cure is due
    in a later version (row M476; in 0.1.3 too);
  - if the forge's service file is gone from this computer, `uninstall` typed for any other folder than your
    mirror's, also for a mistyped WSM_HOME, switches your live mirror off and says that the mirror is off this
    computer. Its copies, its record and its key stay. If it has happened, run `setup --linger` with WSM_HOME as you
    typed it at your own setup (with none if you set none): that puts the service files back and starts the mirror.
    The cure is due in a later version (row M469; in 0.1.3 too);
  - after an `uninstall` that kept your copies, the copies are STILL on their disk when `uninstall --delete-copies`
    says that there are none because that disk is not connected: connect the disk and run the same command again.
    (Where the disk's empty folder was taken away, make that folder again first.) Nothing on the disk was touched.
    The cure is due in a later version (row M484; in 0.1.3 too);
  - type `uninstall` with WSM_HOME as you did at setup. Without it, it says that nothing is kept, while every copy
    lies there untouched. The cure is due in a later version (row M495; in 0.1.3 too);
  - a project's copy stops in the same way when a branch is deleted and another is made whose name needs its place,
    such as feature and then feature/x. Until 0.1.5: name the new one feature-x on GitHub, and the next sync copies
    the project again. The same happens when a branch is only renamed in its upper and lower case (Dev to dev) and
    the copy lies on a disk that takes the two for one name, as a Mac's usual disk does. Renaming it back to its old
    letters on GitHub frees the project (seen on macOS 13.7.8, on a Mac that carries Apple's developer tools, in a
    test account, with a stand-in for GitHub). Another new name does not free it when the branch is the one the
    project opens on. The cure is due in 0.1.5 (row M387);
  - a project that has a branch named kept stops in the same way when any of its branches, kept included, is deleted
    or has its history rewritten: the copy keeps old commits under names that begin with kept/, and git cannot hold
    those beside a branch named kept. `sync` and `status` name the project and end 1; what the copy already holds
    stays, and your other projects go on. Until 0.1.5: put the branch back on GitHub with its old commits in it, and
    the next sync copies the project again. A new branch of that name without those commits does not help. From 0.1.5
    a deleted kept no longer stops the copy. While kept stands and another branch is deleted or rewritten, it still
    stops, and `sync` says to rename kept on GitHub, which frees it;
  - while one of your projects cannot be copied, every sync fetches all your projects from GitHub again, not only the
    changed ones, and, if no sync has ended without a problem yet, from four projects on, says each time that it
    is a first copy. Nothing is lost by it. The
    cure is due in
    a later version (row M420);
  - when another program takes the forge's port in the middle of a sync, that sync stops and says so, but `status`
    can then say that it copied 0 projects and asked GitHub nothing, though it did. The cure is due in a later
    version (row
    M424);
  - while `uninstall --delete-copies` waits for the number, do not run setup in another window: the new setup's forge
    and GitHub key would stay behind without a word. The cure is due in a later version (row M411);
  - on a Mac that carries Apple's developer tools, installed there by another account, an administrator, `status` ends
    with 1 from the first minute, naming the folders of the Python it runs with as problems; nothing needs doing about
    them. Not changed yet: it waits for a report from a person who meets it (row M149);
  - a write of the skill's cut short (a kill, a power cut) can leave beside one of its files a temporary file named
    like `state.json.k3x9a2.tmp` (the file's own name, a dot, random letters, `.tmp`); nothing takes it away yet.
    `setup` stops on it among the things the skill did not make, and `uninstall` leaves it where it is. One
    beside a key file may hold that key: delete it as you delete any file of yours. Not changed yet: it waits for a
    report from a person who meets it (row M168);
  - on a Mac, a project is not copied or refreshed while GitHub holds in it a branch or tag whose name is not UTF-8
    text, two branches or two tags whose names differ only in upper and lower case (Feature and feature), or two that
    differ only in how an accented letter is written. A Mac's disk keeps each such pair as one file, or cannot keep
    the name at all. Each sync and `status` name that project as a problem, with the names that differ or with git's
    own words; its copy stays as it was; the other projects are copied. Seen on Linux on
    2026-11-27, with a stand-in for GitHub and the tool of 0.1.0's branch that day, on a disk made to ignore upper and
    lower case: the project with the case pair was named and its copy was not moved. On a Mac it is not seen by us: before
    this guard, the case pair gave a copy there called whole that held Feature at feature's commit and no feature
    (2026-11-24, macOS 27.2.1, on a Mac that carries Apple's developer tools, in the test account above that is not an
    administrator, with a stand-in for GitHub). Not seen with GitHub itself.
    Not changed yet: it waits for a report from a person who meets it;
  - if a project's default branch is renamed on GitHub to a name that cannot stand beside the old one (feature to
    feature/x, or, on a disk that takes upper and lower case for one, Master to master), the copy keeps the old branch
    as it was, deletes nothing, and does not bring the new one; the project's other branches go on. The sync and
    `status` say so and end 1 until the branch has another name on GitHub;
  - a project whose branches on GitHub include one named `kept/...` is copied once. At the latest from the first sync
    after something changes on GitHub, every sync of that project reads it from GitHub again, then stops with exit 1
    and leaves its copy as it was; its line says so in plain words, and that the way to have it refreshed again is to
    give that branch another name on GitHub. `restore --check` calls such names missing though the copy holds them.
    `restore --to` brings the project back without them, names them, gives one git line for each that brings it over
    from the copy's own folder in your forge (run each as it is printed), and exits 1. A name holding a backtick, a
    dollar-parenthesis or a character no one can see gets no such line, only a line that lists them, so that no line
    this tool prints runs anything when passed on through a shell. Seen with a stand-in for GitHub. A branch named
    `kept` itself stops its project in the same way, once there is an old commit to keep. Not changed yet:
    it waits for a report from a person who meets it;
  - `restore --check` counts a clone from the forge that failed as a difference in the copy, where it should say
    the copy could not be read. Not changed yet: it waits for a report from a person who meets it;
  - when `git lfs` does not answer, a sync makes the copy without its large files and marks it, as if git lfs were not
    installed; the next sync that hears git lfs mends it. Not changed yet: it waits for a report from a person who
    meets it;
  - where the skill's record of what it made is lost, `setup --use-this-folder` can stop and name the skill's own
    `sync.lock` as a thing the skill did not make, if a sync starts while setup reads the folders. Leave that file
    where it is: it is the running sync's. Wait until the sync has ended, then run the same setup line again. Seen
    once, in a test of the coming Windows version; on the systems this version runs on it is read in the code, not seen.
    The cure comes in a later version (row M318);
  - two runs of `setup --use-this-folder` within the same second: the second sets its unreadable record aside under the
    first one's name, and the first is gone. No copy and no project is touched. Wait a second between two runs. Seen in
    a test on Linux, not on a person's computer. The cure is due in 0.1.5 (row M370);
  - on Linux, `setup` (and `setup --from`) can end as done, with code 0, while the timer that starts the syncs is not
    on, so nothing is copied by itself: it takes systemd's code for the switch-on as the answer, and systemd ends with 0
    for a timer it did not start. A setting of your own on that timer that leaves it no time to run does that. After
    setup, run `status`: it says "the sync timer is not running". Take that setting off
    (`systemctl --user cat windstorm-mirror-sync.timer` shows every file the timer is read from), then run
    `systemctl --user daemon-reload` and `systemctl --user restart windstorm-mirror-sync.timer`. Seen with systemd 255
    on a timer made for the try, not on a person's computer. The cure comes in a later version (#417);
  - on Linux, while a sync that the timer started runs, `status` says "the sync timer is on but has no next run" as a
    problem, and ends with 1. It is no problem then: systemd sets the next run when that sync ends. Nothing needs
    doing: run `status` again after the sync, which in a first copy can take long. Where the line is there while no
    sync runs, it is true, but for a computer that has been up for more than 30 days (the next point). Seen with
    systemd 255 on a timer made for the try. The cure comes in a later version (#418);
  - on Linux, once the computer has been up for more than 30 days, `status` says that the sync timer has no next run, and
    ends 1. That is false: the syncs run all the same. The line "last good sync" shows it. Do not set the mirror up again
    and do not restart the computer for it. The cure is due in 0.1.5 (row M390);
  - for a copy of this skill that no catalog installed, such as a clone, `status` says "no release check" in its
    version line. That is not true: read the line "newer release" below it, which says whether a newer one is out. The
    cure comes in a later version (#419);
  - on Linux and on a Mac, a program of yours that listens on the forge's port number at another address stops the
    mirror. If setup says that who holds the forge's port cannot be read, run setup again: it picks a new port. If sync
    says that another program holds the forge's port, a program of yours may be listening on the same port number at
    another address (::1 or a network address): stop it, or run setup again. Seen on Linux; the rest is read in the
    code, and it was not seen on a Mac that carries Apple's developer tools, in any account of ours. The cure is due
    in 0.1.5 (row M360);
  - on Python 3.13 and newer, a backup that cannot be written (a full disk, a file-size limit) can also print a few lines
    of Python's own, ending "RuntimeError: lost gzip_file". They change nothing: no backup was made, as the backup itself
    says, and the part it began is removed. The cure comes in a later version (row M361);
  - on Linux and on a Mac, a sync cut off in its middle (a power cut, a kill) can leave one of git's own lock files in
    the skill's cache of a project. From then on each sync and `status` name that project as a problem and its copy is
    not refreshed; the other projects go on. The line ends in one of two ways, by the git you have: `Unable to create
    '.../refs/heads/main.lock': File exists.` or `fetching ref refs/heads/main failed: reference already exists` (with
    your branch's name for main). Run `sync` yourself; if it says that another sync is running, wait until that one has
    ended and run it again. Once it ends and names the project in one of these two ways, run the line below. It finds
    the lock files that nothing has touched for ten minutes and asks about each one, with its path: type y and press
    Return to delete that file, or n to leave it. Without your y nothing is deleted. Then run `sync` again. If you set
    WSM_HOME or XDG_DATA_HOME, the cache is in the folder they name; put that path in the line. On Linux:
    `find ~/.local/share/windstorm-mirror/cache -name '*.lock' -type f -mmin +10 -ok rm {} \;`.
    On a Mac: `find ~/Library/Application\ Support/windstorm-mirror/cache -name '*.lock' -type f -mmin +10 -ok rm {} \;`.
    Seen on Linux; for a Mac it is read in the code, and it was not seen on a Mac that carries Apple's developer tools,
    in any account of ours. The cure is due in 0.2.0 (row M372);
  - `status` writes the record it read at its start back at its end (0.1.3 does too). If `status` runs at the moment a
    sync ends, it can go on naming the sync before; the copies are not touched, and the next sync puts it right. Seen
    once; the cause is read in the code, and so is the rest here, which was not seen on a person's computer: a `go` you
    give while `status` runs can be lost, and until you give it once more nothing is copied, not by the timer and not
    by a sync you run (both, and `status`, say that your go is waited for); after an `uninstall` that ends while
    `status` runs, one file, state.json, stands in the skill's folder again, and you may delete it; and `setup`, run
    again while a sync ends, does to that sync's record what `status` does. The cure is due in 0.1.5 (row M377);
  - on a Mac, where the mode of a folder stops `uninstall --delete-copies` or `upgrade-forge`, the step is printed on
    one line, "chmod u+rwx FOLDER, then run the same command again: python3 ..." (`upgrade-forge`: "chmod u+rwx FOLDER.
    Then run upgrade-forge again: python3 ..."). Do not paste that line whole: the folder keeps its mode, and the
    skill's own file, mirror.py, gets the new one in its place (your account may do more with it, no other account
    is let in, and nothing is deleted). Type the chmod with the folder alone, without the comma or full stop behind it, press
    Return, then type the second command, from python3 on; a step that begins with "sudo chown" the same way. Seen on
    macOS 27.2.1, on a Mac that carries Apple's developer tools, in the test account above that is not an
    administrator, with the chmod line typed against a folder and a file made for it; on Linux that line pasted whole
    ends with an error and changes nothing. Since 0.1.0. The cure is due in 0.1.5 (row M378);
  - an answer of GitHub's that arrives cut off part-way, or that is not the answer asked for (a web page from a
    proxy in between, or no HTTP at all), ends `sync` in a Python traceback when it is an owner's list of projects;
    every owner's list is read before any project, so no project is refreshed in that sync. `status` (where it asks
    once a day whether a newer release is out), `key set` and `self-update` end the same way. Such an answer of your
    forge's while `sync` copies a project is that project's problem, in words that do not say what it was ("the tool
    met something in this project it was not built for"), and the other projects go on; read in the code, one that
    comes to any other question of a command's to your forge ends that command in a traceback too: `sync` at its
    first question, `status`, `restore`, `go`, `setup`. Your copies are kept as they were. What to do: run the same
    command again; if it stops the same way each time, report it. Seen with stand-ins for GitHub and for the forge
    that break their answers off; not seen from GitHub or a real forge. The cure comes in a later version (#421);
  - `upgrade-forge` has nothing to do in this version: every release so far runs Gitea 28.4.0. Three faults in it
    would show with a release that brings another Gitea, and are due to be cured in that one:
    on a disk that is full at its last step it lets go of the kept copy of the forge's old database too
    early (#412); on a disk that fills earlier it can leave the forge stopped without saying so (#413); and run from a
    copy of the skill in another folder, it leaves the older copy where the syncs run it (#415). So do not run
    `upgrade-forge` from a copy of this version once a newer one is installed;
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
after you type how many copies it holds. Where the mirror's record of its copies (`state.json`) or the forge's database
is not there or cannot be read, as with a disk that is not connected, it changes nothing and says which. Every copy goes, with everything inside it, and the forge's own database with
whatever was written in the forge, such as issues and notes, and what you added to a copy in the forge yourself. While a
project you made in the forge is in there, or a file put there by hand, this command changes nothing and names it: move
it out of that folder first. A file or folder at the top of that folder, or at the top of the forge's own folder in it
(`forge`), is the exception: it is kept and named, and the copies still go once you have typed their number.
To open a project's folder, clone it with git into a new folder, and check that your files are in it.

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

Claude Code's own `claude plugin uninstall` takes the plugin away, but the forge and the sync timer keep running: they
run the copy of the script that setup made in the folder of copies, not the plugin's files. The uninstall line at the
top of this section takes them off, and needs nothing else installed. From then on, `status` and each sync say the
plugin was removed, with that command. Nothing of the skill's runs in your Claude Code sessions, and nothing runs
from the plugin's old folder: a command run from there stops and names the copy setup made.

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

Each prints the skill's name and its version, as `Windstorm Mirror for GitHub 0.1.4`.

An issue is public: leave out every key, the path to a key, and any name you keep private (you may write `~` for
your home folder).

## Family

Part of the Windstorm skills: [Pit Stop](https://github.com/TheWindstorm/windstorm-pit-stop),
[Pit Board](https://github.com/TheWindstorm/windstorm-pit-board),
[Tardigrade](https://github.com/TheWindstorm/windstorm-tardigrade).
