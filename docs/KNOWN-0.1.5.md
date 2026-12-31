# Known faults in release 0.1.5, and what to do meanwhile

This list belongs to release 0.1.5 of Windstorm Mirror for GitHub (the tag v0.1.5). It is the README's own list, "Known, and not right yet", in a file by itself, and nine more.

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

- **a power cut, a hard switch-off or a pulled disk while a sync runs, or within the first minute after it,** can
  leave empty files in the copies that this sync wrote. The syncs after it then say "unchanged, 0 problem(s)" over
  such a copy, or can no longer copy that project. Nothing on GitHub is touched. Seen on Linux (Ubuntu 24.04, ext4)
  in virtual machines, not on a real computer. A machine switched off from outside, as in a power cut, 2 seconds
  after a sync that said "0 problem(s)" had none of its 24 copies whole with this version, and only 6 of 24 whole
  with 0.1.4. With only the mirror's disk taken away 2 seconds after a sync it was none of 24 too; with the code of a
  later version, before its cure, the same after 12 seconds, and after 45 seconds all were whole. That is what we
  saw, and no promise of a safe time. Not tried on a Mac. In every version so far. What can be lost for good is an
  old commit that GitHub no longer has and that only your mirror kept, if it was copied shortly before the cut. The
  cure is due in 0.2.0, by January 7, 2027 (row M547): what a sync calls copied is then on the disk, on Linux, and
  each sync looks at the copies and names a damaged one. It is planned to mend a copy too, but only what such a cut
  broke, only where GitHub still has the project and you still copy it, and only where the disk has room for a whole
  copy of it first. Any other damaged copy that it finds it names, with the next step, and does not mend.

  Until then, after every such cut: after a pulled disk connect it again first, and on Linux type
  `systemctl --user restart windstorm-mirror-forge.service`. Wait two minutes after the start, then type these two
  lines, one after the other. The first is an ordinary sync; if it says that another sync is running, wait until that
  one has ended and type it again. The second changes nothing in your copies, and names each copy that it finds not
  whole:

  `python3 -I ~/.local/share/windstorm-mirror/mirror.py sync`

  `python3 -I ~/.local/share/windstorm-mirror/mirror.py restore --check`

  On a Mac type `~/"Library/Application Support/windstorm-mirror/mirror.py"` in the place of
  `~/.local/share/windstorm-mirror/mirror.py`. A project is broken if the second line names it, or if the first says
  of it that an "object file … is empty" or "bad object". If neither names one, we know of nothing more to do; type
  both again after the next new commits. If a line says that `settings.json` is empty, do the step it names first.
  A broken project you can mend on Linux yourself, one project after the other. Or leave it as it is: 0.2.0 is to
  name it with the next step, and to mend it only if that part is ready by then. To mend it yourself, copy the mirror
  first, with the lines at the top of this list. Then type `systemctl --user stop windstorm-mirror-sync.timer`, and
  `systemctl --user is-active windstorm-mirror-sync.service`, again and again until it no longer says `activating`:
  then no sync runs. Copy these lines into a text editor, put the project's name in the place of OWNER/NAME, and
  paste them all at once:

      N=OWNER/NAME; A=~/.local/share/windstorm-mirror
      C="$A/forge/data/gitea-repositories/mirror/$(echo "$N" | sed 's,/,--,' | tr A-Z a-z).git"
      H=$(grep -il "/$N.git\$" "$A"/cache/*/config); H=${H%/config}
      F=$(mktemp -d ~/mend.XXXXXX)
      [ -d "$C/objects" ] && [ -s "$H/config" ] && [ -d "$H/objects" ] &&
      git clone -q --mirror "https://github.com/$N.git" "$F/new" && {
        find "$C/objects" "$H/objects" -type f -size 0 -delete
        for to in "$C" "$H"; do for from in "$F/new" "$C" "$H"; do
          [ "$from" = "$to" ] || cp -Rn "$from/objects/." "$to/objects/" 2> /dev/null; done; done
        git --git-dir "$C" fsck --full && echo "Git finds all of it again: $N" || echo "Not whole yet: $N"; } || echo "Nothing was changed: $N"

  The lines fetch the project from GitHub into a new folder `~/mend.` and six letters, with the login your own git
  has for a private one, and put back what is missing. They need free room for about three copies of the project:
  look with `df -h ~ ~/.local/share` before you begin. They delete only files with no byte in them, and write over
  nothing.

  We ran these lines with this version, with a stand-in for GitHub, on 24 copies that were all broken by taking the
  disk away: where that stand-in still had every new commit, git found all of it again in 24 of 24, and the next sync
  and `restore --check` ended well. In a second try, 12 of the 24 copies also held a commit that had been deleted on
  the stand-in just before the disk went. Those 12 stayed "Not whole yet" and took no new commits; the other 12 were
  whole again and took them.

  What you read at the end:
  - "Git finds all of it again": type the two lines from above once more, `sync` and then `restore --check`. They
    decide: they also look at branches and at large files.
  - "Not whole yet": something is still missing, most often an old commit that GitHub no longer has. Leave this copy
    as it is: 0.2.0 is to name it, with the next step. Until it is whole it can take no new commits.
  - "Nothing was changed": git could not fetch the project (it is gone from GitHub, or git has no login for it), or
    its folders were not found. Does GitHub still have it? Then leave it as it is: 0.2.0 is to name it with the next
    step. Is it gone from GitHub? Then your mirror may hold the last copy: 0.2.0 is to name it, not to mend it. Delete
    nothing of it, keep the copy of the whole mirror that you made with the lines at the top of this list, and open an
    issue.

  The lines leave one new folder for each project; `ls -d ~/mend.*` lists them. Whatever you read, at the end
  delete them, since each holds a copy of a project, and type
  `systemctl --user start windstorm-mirror-sync.timer`. If you set WSM_HOME or XDG_DATA_HOME, your folders are
  elsewhere: `A=` in the first line is then the folder that holds `state.json`;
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
- if you keep two mirrors on one computer: a line that one of them prints does not say which mirror it is for; only
  `uninstall`'s own lines name their folder (row M513). Typed as it stands, it goes to the mirror in your usual
  folder, also when the path in it leads to the other one's folder. For that other one, put its folder in front of
  the line yourself (`WSM_HOME=...`); type lines for the one in your usual folder in a window without WSM_HOME. What
  such a line then does: (1) `uninstall --delete-copies`, where you took both off and kept their copies, deletes the
  copies in your usual folder. Its question names that folder, so stop unless it is the one you mean. (Seen with
  0.1.3 and 0.1.4: once the number was typed, every copy there was gone. While one of the two ran, the command
  stopped and changed nothing.) What GitHub still has can be copied again; a project or an old commit that GitHub no
  longer has is lost for good. (2) `uninstall` takes the mirror in your usual folder off, its GitHub key with it
  (its copies stay; seen with a later version's code, and 0.1.4 prints the same line). If `uninstall` for one mirror
  tells you to unset WSM_HOME and run `uninstall`, that line takes the OTHER mirror off, its key with it: do not
  type it unless you mean that one. (3) `key set OWNER` replaces that mirror's key for OWNER without a question, and
  the old key is gone. The copies stay, but projects that the new key cannot see are called gone from GitHub (or no
  longer visible to its key), and their copies are not kept current. To put it right, make a new key at GitHub, and
  on Linux type `python3 -I ~/.local/share/windstorm-mirror/mirror.py key set OWNER` in a window without WSM_HOME,
  give it that key, and run `sync`: it covers those projects again, though `status` can go on calling them gone. An
  OWNER that this mirror did not have is added to it, and the next sync copies that owner's projects without asking
  for your go. Point 3 was seen with 0.1.3 and 0.1.4. The line that unsets WSM_HOME, and the lines that the other
  commands print, are due to be cured in 0.2.0;
- if another account owns the folder of copies or its `cache`, do not type the number at `uninstall
  --delete-copies`: it deletes the copies there all the same, and it does not always say whose folder it is. `ls
  -ld` with the folder that the question names shows the owner (seen with stood-in owners only). If the mirror
  prints a line with `sudo chown -R`, look first: `ls -ld` with the folder that line names shows its owner. Where it
  is root, the line is right. Where it is another person's account, do not type it: it takes that person's files
  over and can shut them out of them. Ask that person instead (the code for a later version printed that line for a
  real second account's folder; it was read in the code of 0.1.0 to 0.1.5, and we did not type it). Both are due to
  be cured in a later version;
- if the forge itself is ended in the very moment it creates a project's copy (the computer is switched off during
  the first copy, say), that one project can stay without a copy: every sync and `status` name it and end 1, but
  `restore --check` ends 0 and does not name it. `restore --check` looks only at copies that are there; `status`
  says which projects have none. Nothing is lost, and your other projects go on. Seen in a test that set this state
  by hand; how often it happens is not known. 0.1.3 was not tried. The way back: open the forge's page on this
  computer, sign in, delete the unfinished copy of that one project there (its name is OWNER--PROJECT, and it is
  empty), and the next sync copies it. The cure is due in 0.2.0 (row M532);
- if your GitHub account got another name while you had an older version, and `status` calls your projects gone from
  GitHub (or no longer visible to its key), 0.1.5 stays silent about the new name and copies nothing new of them.
  Run `key set` with the new name; the same key does. Due to be cured in 0.2.0;
- of a project that GitHub does not give any more, or that you left out, two lines promise too much: `status` can
  say that the next sync makes its copy again, and `restore --check` that the next sync puts an old commit back. No
  sync does either while GitHub does not give the project. Due to be cured in 0.2.0;
- if the forge's folder was deleted (`forge` in `~/.local/share/windstorm-mirror`, or `data/forge` where WSM_HOME is
  set), `setup` makes a new forge without the accounts it needs. After `setup` alone, each sync says that the forge
  does not answer. After `uninstall` and then `setup`, each sync can say that the projects are unchanged and end
  well, for up to a day, while the forge holds no copy. Of a project that went from GitHub in that time, `sync` and
  `status` say that its copy is kept, and there is none. So copy the mirror first, with the lines above this list:
  here they cannot say that the copy is whole, since the forge is missing, but `~/mirror-copy` then holds all that
  is left. Look at which folder it is: `grep tree:forge ~/.local/share/windstorm-mirror/windstorm-mirror-made.json`
  prints a line that begins with the folder's own name. What was seen to end well after that: `uninstall`; delete
  the file `~/.local/share/windstorm-mirror/state.json`; `setup --linger`; `key set` for each owner; your lists of
  projects to copy or to leave out again, if you had any; `go`. The cure is due in a later version (rows M471, M472
  and M473; in 0.1.3 too);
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
- if `backup`, `restore` or `uninstall` tells you to remove one of its folders by hand, look first: `mount | grep
  -F 'NAME'`, with the last part of the folder's name for NAME. While that prints a line, delete nothing there: a
  disk is still mounted, and you would delete what is on it. Go on only when it prints nothing. Never mount a disk
  on one of these folders or inside it: the mirror deletes its work folders by itself. The `mount` line: tried on
  Linux and on one Mac (Intel), a Mac that carries Apple's developer tools, in a test account. To be cured in a
  later version;
- on a Mac with Apple's git 2.39.3, a project whose push is larger than 2 GB is not copied: every sync names it.
  And a push that you type yourself there, larger than 1 MB, needs the room too: type `git -c
  http.postBuffer=2147483648 push …`. The mirror's own pushes and the lines it prints carry it (row M550);
- after the forge's folder was lost, a new mirror does not have the old commits that were kept under `kept/`. They
  are in the skill's own git history, in the folder `cache` that you moved away, and a plain clone of it does not
  show them: give git `-c 'remote.origin.fetch=+refs/kept/*:refs/remotes/origin/kept/*'` with the clone, and `git
  branch -r` lists them. Look there before you delete that old folder. The README is to say so in a later version
  (row M504; in 0.1.3 too);
- the line that `restore --to` prints to put a project back on GitHub sends its `kept/` branches too, and with new
  work there the mirror then refuses that project. Give them another name on GitHub, and the next sync goes on: in
  a clone made with git and `--mirror`, type `git push ADDRESS refs/heads/kept/DAY/X:refs/heads/old-DAY/X
  :refs/heads/kept/DAY/X`. The cure is due in a later version (row M505; in 0.1.3 too);
- `backup` typed with WSM_HOME naming a copy of the mirror's folder takes the projects from the folder the copy was
  made from: the forge's settings in the copy still name that first folder. It says "That backup is made and whole",
  then a problem about the forge's port, which does not name the other mirror, and ends 1. That is so whether the
  first mirror's forge runs or is off; if it is off, `backup` starts it. Type the folder's name as it was at setup,
  not another name for it (a link, say): with another name, where the forge does not stop as well, the backup can be
  one of a running forge, and it is still called whole. The `setup` it names stops in a copy from 0.1.5 on, and
  changes nothing.

  **If you ran `setup` in a copy with 0.1.4 or an older version**, it can have taken the first mirror's place, and
  the first mirror gets no new work from GitHub. Its `status` says "the forge does not answer on 127.0.0.1:" with a
  number, and sends you to `setup`. It also says that systemd does not hold the services as setup wrote them, and
  names `uninstall`. That `setup` alone stops and changes nothing; do not type `uninstall` for the first mirror. The
  first mirror's folder is the one you copied FROM.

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
  full for the usual folder, or `data/forge` in the folder that WSM_HOME named. The second names the projects. Where
  two folders hold the same projects, only the first line tells them apart. Neither line says how old the copies in
  the file are, or whether the file is whole (`gzip -t` does that). We typed both on Linux only. Seen with 0.1.4.
  The cure is due in 0.2.0 (row M459), and in a later version (row M478);
- if you moved the mirror's folder and nothing stands at the old place, `backup` with WSM_HOME naming the new place
  makes no backup. It says `No backup was made`, ends 1, and leaves empty folders under the old name. Before you
  move the mirror back, look first that nothing stands at the old name. If something does, move it to another place
  first, or `mv` puts the mirror inside it. The cure is due in 0.2.0 (row M459);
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
- for `uninstall`, type the folder's name as it was at setup, not another name for it. After an `uninstall` that
  says files were left, look whether `config/keys` is among them, and delete it yourself. If you set the mirror up
  by a link and that link is gone, or you moved the mirror's folder, or its disk now comes up under another name,
  `uninstall` typed with the folder's plain or new name says that the mirror is off this computer too, and leaves
  your GitHub key there. Make a link at the old place, to where the folder is now (look first that nothing stands at
  the old place: move what stands there, such as the empty folders that `backup` can leave, to another place first,
  or the link is made inside it), and run uninstall with WSM_HOME naming that link: that takes the key. Do not type
  `--delete-copies` before that link is there: with the folder's new name, `uninstall --delete-copies` takes away
  the mirror's own record and says that the copies are deleted while they are there, and after that the link does
  not take the key any more. With the link made first, `uninstall --delete-copies` takes all of it (row M464). For a
  disk's own place, such as one under /media or /Volumes, making that link can need an administrator's password.
  Seen with a folder that was moved, not with a disk. The cure is due in 0.2.0 (row M459), for `--delete-copies` in
  a later version (row M464);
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
- `uninstall` typed in a copy of the mirror's folder (one made with `cp -a`, say) changes nothing from 0.1.5 on
  while the first mirror is there (seen so far on Linux, with the real service manager). The line it
  prints takes the FIRST mirror off: type it only if you mean that one. To be rid of a copy, run `grep tree:forge
  FOLDER/data/windstorm-mirror-made.json` in the folder you mean to delete: the line it prints begins with the name
  of the folder the mirror was set up in. Only when it names the OTHER folder, and that other folder is there,
  delete the one you looked in, by hand. A GitHub key that is in no other mirror of yours works until you delete it
  on GitHub too. If you ran `uninstall` in a copy with 0.1.4 or an older version, it switched the first mirror off:
  run `setup --linger` for the first mirror, with WSM_HOME as you typed it at its own setup (with none if you set
  none); every copy and key stays. The cure of the rest is due in a later version (row M465);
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
- a project that has a branch named kept stops when another of its branches is deleted or has its history rewritten:
  the copy keeps old commits under names that begin with kept/, and git cannot hold those beside a branch named
  kept. `sync` and `status` name the project and end 1; what the copy already holds stays, and your other projects
  go on. `sync` says to rename kept on GitHub, which frees it. The cure is due in 0.3.0 (row M410);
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
- in the first moments after the computer or the forge starts, up to about 90 seconds, `status` can say that the
  forge does not answer and send you to `setup`. Do not run setup for it: wait two minutes and run `status` again.
  The cure is due in 0.2.0 (row M539);
- a project whose download from GitHub takes longer than 10 minutes is not copied: `sync` and `status` name it, with
  "took longer than 600 s". Each such sync leaves up to two half downloads behind; they can fill the disk. Once less
  than 2 GB is free, no project is copied any more. If you see that line, open `settings.json` in
  `~/.config/windstorm-mirror` (on an Apple computer in `~/Library/Application Support/windstorm-mirror/config`;
  with WSM_HOME set, in its folder `config`), put `"git_timeout_s": 7200,` right after the first `{` and save it:
  the limit is then two hours. If `git_timeout_s` already stands there, change its number instead. Half downloads
  that are there already stay for now: their names begin with `tmp_pack_`, in the folder `cache` of the mirror's
  data. Seen with a stand-in for GitHub and a shorter limit. The cure is due in 0.2.0;
- a project that was gone from GitHub's list and is in it again can still be called gone by `status`, for up to 24
  hours. That is not true then: its copy is kept, and nothing needs doing. The cure is due in 0.2.0;
- where GitHub does not hand out one large file of a project (its account's allowance for the month is spent, say),
  that project's new commits do not reach the copy either, until GitHub hands the file out. `sync` and `status` name
  the project. Read in the code, not met by us. The cure is due in a later version;
- on a Mac, a project with about 17,000 or more branches and tags is not copied: a Mac takes no command that long.
  Counted, not met with a real project. The cure is due in 0.2.0;
- Claude Code leaves automatic updates off for this plugin until you switch them on, and `status` does not say so; the
  README's part "Set it up" has the way. The cure is due in 0.2.0;
- two syncs can start in the same few thousandths of a second, so that both write. Seen only when we held two
  processes on purpose. The cure is due in 0.2.0;
- when `git lfs` does not answer, a sync makes the copy without its large files and marks it, as if git lfs were not
  installed; the next sync that hears git lfs mends it. Not changed yet: it waits for a report from a person who
  meets it;
- where the skill's record of what it made is lost, `setup --use-this-folder` can stop and name the skill's own
  `sync.lock` as a thing the skill did not make, if a sync starts while setup reads the folders. Leave that file
  where it is: it is the running sync's. Wait until the sync has ended, then run the same setup line again. Seen
  once, in a test of the coming Windows version; on the systems this version runs on it is read in the code, not seen.
  The cure is due in 0.2.0 (row M318);
- on Linux, `setup` (and `setup --from`) can end as done, with code 0, while the timer that starts the syncs is not
  on, so nothing is copied by itself: it takes systemd's code for the switch-on as the answer, and systemd ends with 0
  for a timer it did not start. A setting of your own on that timer that leaves it no time to run does that. After
  setup, run `status`: it says "the sync timer is not running". Take that setting off
  (`systemctl --user cat windstorm-mirror-sync.timer` shows every file the timer is read from), then run
  `systemctl --user daemon-reload` and `systemctl --user restart windstorm-mirror-sync.timer`. Seen with systemd 255
  on a timer made for the try, not on a person's computer. The cure is due in 0.2.0 (#417);
- on Linux, while a sync that the timer started runs, `status` says "the sync timer is on but has no next run" as a
  problem, and ends with 1. It is no problem then: systemd sets the next run when that sync ends. Nothing needs
  doing: run `status` again after the sync, which in a first copy can take long. Where the line is there while no
  sync runs, it is true. Seen with
  systemd 255 on a timer made for the try. The cure is due in 0.2.0 (#418);
- for a copy of this skill that no catalog installed, such as a clone, `status` says "no release check" in its
  version line. That is not true: read the line "newer release" below it, which says whether a newer one is out. The
  cure is due in 0.2.0 (#419);
- on Python 3.13 and newer, a backup that cannot be written (a full disk, a file-size limit) can also print a few lines
  of Python's own, ending "RuntimeError: lost gzip_file". They change nothing: no backup was made, as the backup itself
  says, and the part it began is removed. The cure is due in 0.2.0 (row M361);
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
- an answer of GitHub's that arrives cut off part-way, or that is not the answer asked for (a web page from a
  proxy in between, or no HTTP at all), ends `sync` in a Python traceback when it is an owner's list of projects;
  every owner's list is read before any project, so no project is refreshed in that sync. `status` (where it asks
  once a day whether a newer release is out), `key set` and `self-update` end the same way. Such an answer of your
  forge's while `sync` copies a project is that project's problem, in words that do not say what it was ("the tool
  met something in this project it was not built for"), and the other projects go on; read in the code, one that
  comes to any other question of a command's to your forge ends that command in a traceback too: `sync` at its
  first question, `status`, `restore`, `go`, `setup`. Your copies are kept as they were. What to do: run the same
  command again; if it stops the same way each time, report it. Seen with stand-ins for GitHub and for the forge
  that break their answers off; not seen from GitHub or a real forge. The cure is due in 0.2.0 (#421);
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
- If the disk or folder that holds the mirror goes away while a sync is running, that sync makes a new folder
  at the same name, can download projects into it again, and says that the forge has no such repository. The
  copies made before are on the disk that went away. Wait until that sync has ended, move the new folder
  aside, and bring the disk or link back: the next sync goes on. On Linux, after a disk that was unplugged or
  failed, type `systemctl --user restart windstorm-mirror-forge.service` first: the forge can still run from the
  disk that was away, and every sync then says that another program holds its port. Planned to be fixed in 0.2.0;
- `restore --to` a repository on a computer of your own can say "There is no copy of OWNER/NAME in the forge" although
  the copy lies there: so it does where the mirror's list of projects (in its `state.json`) was lost. Nothing is sent
  then, and no copy is lost. Delete nothing of the mirror. On Linux, with the mirror in its usual folder, this line
  shows the copies that are there:

  `ls ~/.local/share/windstorm-mirror/forge/data/gitea-repositories/mirror`

  Open the one you want without the tool, before the next `sync` if you can. With its name from that list in the place
  of OWNER--NAME, this line makes a new folder NAME with the project and its history, and needs no login:

  `git clone --no-local ~/.local/share/windstorm-mirror/forge/data/gitea-repositories/mirror/OWNER--NAME.git NAME`

  For a project with large files (Git LFS) type this line instead. `status` names the PORT, and git asks for your own
  login to the forge: your account's name there, and its password (the first one is in
  `~/.config/windstorm-mirror/forge-password`):

  `git clone -c lfs.url=http://127.0.0.1:PORT/mirror/OWNER--NAME.git/info/lfs http://127.0.0.1:PORT/mirror/OWNER--NAME.git NAME`

  With git lfs installed and set up (`git lfs install`), the large files of its newest state come with it.

  If GitHub still shows the project, the next `sync` takes its copy up again where everything in it is on GitHub too.
  Any other copy it moves aside whole, as `OWNER--NAME--was-NUMBER`, and makes a new one from GitHub (read in the
  code): `restore --to` then gives the new one, and the old commits are in the one moved aside. In 0.2.0 the sentence
  is to say what is known, and `restore --to` itself is to find such a copy;
- on Linux, where setup switched lingering on (programs of yours then start with the computer, before you sign in),
  `uninstall` switches it off again and does not look whether another program of yours has come to need it. One
  that does then starts after a restart only once you sign in. Nothing of the mirror's is lost. If you have a
  program that starts by itself, type `loginctl enable-linger` after `uninstall`: that puts it back. Read in the
  code, not met by a person. In every version so far; the cure is due in 0.2.0;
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
