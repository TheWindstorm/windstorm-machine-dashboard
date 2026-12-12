---
name: windstorm-machine-dashboard
description: Help for the Windstorm Machine Dashboard's band and pane in Claude Code. Use when the person asks why the machine dashboard is not updating, when the band above the prompt says "not updating", when the person asks where to see the machine dashboard, when the band says "waiting for Python", or when the person asks to take the machine dashboard off.
---

# Windstorm Machine Dashboard

## On Windows, before any python3 line here

On Windows itself (not WSL, which is Linux to this text), every `python3` line of this text is run with a Windows
Python in its place, found first by the lines below. Before them, so that neither installs a Python by itself (Python's
install manager does that for a launch when it has none), turn its automatic install off by the line of the shell you
run them in:

- Git Bash (Claude Code's Bash tool on Windows): `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0`
- PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'`
- cmd: `set PYTHON_MANAGER_AUTOMATIC_INSTALL=0`

Run that line and each line below in the same call, one to a line, so the shell still has it. The first line:

`python -I -c "import sys; print(sys.executable)"`

If it ended with no error and printed one line, the full path of a file ending in `.exe`, use `python` for `python3`
in the lines below, and run each line you run with it after the shell's line above, in the same call. If it printed
anything else, run the line below: words about Python not being found or about the
Microsoft Store, that no runtimes are installed (that is Python's install manager with no Python in it: never run the
install it names), an error code with no words, or the shell saying `python` is not found.

`py -3 -I -c "import sys; print(sys.executable)"`

and if that ended with no error and printed one line, the full path of a file ending in `.exe`, use `py -3` for
`python3`, and run each line you run with it after the shell's line above, in the same call: by the install manager's
own source, `py -3` installs a Python by itself where it has none, whatever the script's first line says. If it
printed anything else, run no more lines: answer as under "Why is the machine dashboard waiting for Python?" below,
and never hand on the Store's words.

Run no `python3` line of this text as it stands on Windows: where that manager has no Python yet, a python3 line can
put one in by itself, even a line whose file is not there. Never start `python`, `python3` or `py` with nothing after
it: on Windows the Store's stand-in opens the Microsoft Store when started bare. On Windows run one command to a line,
as written here: no `&&` or `||` between commands and no `NAME=value` before one (the shells a stock Windows opens
refuse them).

## On a Mac, before any python3 line here

On a Mac, before the first `python3` line of this text in a session, run this one line, as it is. It is made of the
shell's own `case`, `command -v` and file tests, so it starts no program, and it prints `ok` on a system that is not a
Mac:
`case "${OSTYPE:-darwin}" in darwin*) p=$(command -v python3); if [ -z "$p" ]; then echo none; elif [ "$p" -ef /usr/bin/python3 ] && [ ! -e /var/db/xcode_select_link ] && [ ! -e /Library/Developer/CommandLineTools/usr/bin/python3 ] && [ ! -e /Applications/Xcode.app/Contents/Developer/usr/bin/python3 ]; then echo no-tools; else echo ok; fi;; *) echo ok;; esac`
If it says `ok`, go on. If it says `none` or `no-tools`, run no `python3` line: answer as under "Why is the machine
dashboard waiting for Python?" below. Wherever python3 itself answers with words about a licence or an install,
stop, give the person those words, and run nothing for it.

## Where to see the machine dashboard

The band above the prompt and the pane (`/machine-dashboard`) show only once the mod has drawn in this session.
Until the mod has drawn, or wherever they do not show, the whole dashboard is in two other places:

1. The terminal view: run
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py show`
   as it is on Linux and on a Mac; on Windows, as "On Windows, before any python3 line here" says;
   paste what it printed, whole. This skill's base directory is the folder that holds this file.
2. The page: tell the person to run, in a terminal of their own,
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py page`
   as it is on Linux and on a Mac; on Windows, as "On Windows, before any python3 line here" says,
   PowerShell's line handed to them first. It prints the page's link and keeps the page up until they press Ctrl-C there. Do
   not start the page yourself.

In a folder the person has not trusted, Claude Code loads no mod, so the band and the pane do not show there;
whether to trust a folder is the person's own choice, so never answer that question for them and never change it
in Claude Code's files.

## Why is the machine dashboard not updating?

After three failed starts of its collector in a row, the band above the prompt says
`not updating: ask here "why is the machine dashboard not updating?"`. When the person asks that:

1. Run this one command, as it is on Linux and on a Mac;
   on Windows, as "On Windows, before any python3 line here" says:
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py collect`
   This skill's base directory is the folder that holds this file. The command reads this machine and writes only
   into the dashboard's own state folder; it ends nothing and changes no setting.
2. Paste what it printed, whole. It is one line: its first word says what happened, and after "next:" comes the one
   step to take.
   If its first word is busy, end no process on the strength of it: the holder may be the dashboard's own page or a
   run the person started by hand. End one only when the person asks for that in their own words.
3. If it printed nothing and the shell says python3 was not found, say that python3 is not on this session's PATH,
   so the dashboard cannot run here.
4. If it ended with a Python traceback, paste the traceback's last line and say that this is
   a fault of the dashboard to report.

## Why is the machine dashboard waiting for Python?

On a Mac, the band above the prompt says
`waiting for Python: ask here "why is the machine dashboard waiting for Python?"` where the first python3 on this
session's PATH is Apple's own and Apple's developer tools are not there, or could not be read, or where there is no
python3 on the PATH at all. The dashboard then starts nothing. When the person asks that:

1. Run the Mac line above and say which word it printed.
2. If it printed `none` or `no-tools`: tell the person the two ways, and that either one is theirs to choose: Apple's
   developer tools (installing them is the person's own step, and any licence or agreement its installer shows is
   theirs to accept), or another Python 3.9 or newer first on the PATH. Run nothing for either: no installer, no
   package manager, no download.
3. Say which way comes back by itself: Apple's developer tools, or a Python put into a folder already on this
   session's PATH, within five minutes; a changed PATH only in a new session (a running session's PATH does not
   change).
4. If it printed `ok`: nothing needs to be added. Right after the person put something in place, that is the ordinary
   case: the band comes back by itself within five minutes (for a changed PATH, in a new session, as step 3 says).
   Only if the band still says it is waiting five minutes later does this shell find a python3 that the dashboard's
   own read did not; then the one next step is a new Claude Code session started from a shell where this line says
   `ok`, and if the band says it there too, it is a fault of the dashboard to report, with the word the line printed.
   Run nothing for it.

On Windows the band says the same words where neither `python` nor `py -3` on this session's PATH is a real Python:
the Store's stand-in does not count, and the dashboard starts nothing. When the person asks that on Windows:

1. Run the lines of "On Windows, before any python3 line here" as it says: the line of the shell first, then the
   two lines, in the same call.
2. If neither probe line ended with no error and printed one line, the full path of a file ending in `.exe`: tell the
   person that a Python 3.9 or newer is theirs to put in place, in either of two ways, and that the choice, and any
   licence or agreement its installer shows, are theirs: python.org's installer for Windows (its first choice puts
   Python in for their own account, with no administrator), or Python from the Microsoft Store. Run nothing for
   either: no installer, no package manager, no download.
3. If one of them did: nothing needs to be added. Right after the person put a Python in place, that is the ordinary
   case: the band comes back by itself within five minutes. Only if it still says it is waiting five minutes later: a
   new Claude Code session started after Python was put in place (a new PATH reaches only a new session); if the band
   says it there too, it is a fault of the dashboard to report, with what the two lines printed. Run nothing for it.

## Taking the machine dashboard off

Only when the person asks, in their own words, to take the machine dashboard off:

1. Run this one command, as it is on Linux and on a Mac;
   on Windows, as "On Windows, before any python3 line here" says:
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py uninstall`
   It takes away only the dashboard's own files from its state folder, keeps and names anything else, and ends
   nothing.
2. Paste what it printed, whole. It ends on its next step: one line, or numbered steps, each command last on its
   line. Taking the
   plugin off is the person's own step: tell them to run that line in a terminal of their own. Once they say it is
   done, run any other step's command as it is and paste what it printed, whole. Where it names no command of its
   own to run, stop there.
3. Never delete by hand anything the uninstall kept, nor its folder: what it kept is not the dashboard's own, or
   could not be read.
4. If the shell says the command's file is not there, say plainly that the dashboard's own uninstall is no longer
   on this machine; run nothing else and delete nothing by hand.
