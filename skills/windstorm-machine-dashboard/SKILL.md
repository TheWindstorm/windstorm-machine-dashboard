---
name: windstorm-machine-dashboard
description: Help for the Windstorm Machine Dashboard's band and pane in Claude Code. Use when the person asks why the machine dashboard is not updating, when the band above the prompt says "not updating", when the person asks where to see the machine dashboard, when the band says "waiting for Python", when the person asks what a word or a colour on the dashboard means, or when the person asks to take the machine dashboard off.
---

# Windstorm Machine Dashboard

## On Windows, before any python3 line here

On Windows itself (not WSL, which is Linux to this text), run no `python3` line of this text: run the Windows line
written under it for your shell, with a Windows Python found first by the lines here. Every Windows line here begins
with the setting that keeps Python's install manager from putting a Python in by itself, which it does for a launch
when it has none: run each line whole, never without that first part. First ask for `python`:

- Git Bash (Claude Code's Bash tool on Windows): `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; python -I -c "import sys; print(sys.executable)"`
- PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I -c "import sys; print(sys.executable)"`
- cmd: `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I -c "import sys; print(sys.executable)"`

If it ended with no error and printed one line, the full path of a file ending in `.exe`, run the Windows lines below
as they are written, with `python`. If it printed anything else, ask for `py -3`: words about Python not being found or
about the Microsoft Store, that no runtimes are installed (that is Python's install manager with no Python in it: never
run the install it names), an error code with no words, or the shell saying `python` is not found.

- Git Bash: `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; py -3 -I -c "import sys; print(sys.executable)"`
- PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I -c "import sys; print(sys.executable)"`
- cmd: `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & py -3 -I -c "import sys; print(sys.executable)"`

If that ended with no error and printed one line, the full path of a file ending in `.exe`, write `py -3` for `python`
in the Windows lines below and change nothing else of them. If it printed anything else, run no more lines: answer as
under "Why is the machine dashboard waiting for Python?" below, and never hand on the Store's words.

Where that manager has no Python yet, a python3 line can put one in by itself, even a line whose file is not there.
Never start `python`, `python3` or `py` with nothing after it: on Windows the Store's stand-in opens the Microsoft
Store when started bare. Add nothing to a line: no `&&` or `||` between commands and no `NAME=value` before one (the
shells a stock Windows opens refuse them).

## On a Mac, before any python3 line here

On a Mac, before the first `python3` line of this text in a session, run this one line, as it is. It is made of the
shell's own `case`, `command -v` and file tests, so it starts no program, and it prints `ok` on a system that is not a
Mac:
`case "${OSTYPE:-darwin}" in darwin*) p=$(command -v python3); if [ -z "$p" ]; then echo none; elif [ "$p" -ef /usr/bin/python3 ] && [ ! -e /var/db/xcode_select_link ] && [ ! -e /Library/Developer/CommandLineTools/usr/bin/python3 ] && [ ! -e /Applications/Xcode.app/Contents/Developer/usr/bin/python3 ]; then echo no-tools; else echo ok; fi;; *) echo ok;; esac`
If it says `ok`, go on. If it says `none` or `no-tools`, run no `python3` line: answer as under "Why is the machine
dashboard waiting for Python?" below. Wherever python3 itself answers with words about a licence or an install,
stop, give the person those words, and run nothing for it.

## Where to see the machine dashboard

The band above the prompt, the short lines below it (one for each panel, five rows at most, under any status line of the
person's own) and the pane (`/machine-dashboard`) show only once the mod has drawn in this session.
Until the mod has drawn, or wherever they do not show, the dashboard is in two other places:

1. The terminal view: run `python3 -I <this skill's base directory>/../../scripts/dashboard.py show`
   as it is on Linux and on a Mac; on Windows, the line for your shell:
   - Git Bash: `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; python -I "<this skill's base directory>/../../scripts/dashboard.py" show`
   - PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "<this skill's base directory>/../../scripts/dashboard.py" show`
   - cmd: `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I "<this skill's base directory>/../../scripts/dashboard.py" show`

   That is the short form. For every row, when the person asks for all of it, end the same line with `show --full`.
   Paste what it printed, whole. This skill's base directory is the folder that holds this file.
2. The page: tell the person to run, in a terminal of their own,
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py page`
   as it is on Linux and on a Mac; on Windows, the line for the shell that terminal opens:
   - Git Bash: `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; python -I "<this skill's base directory>/../../scripts/dashboard.py" page`
   - PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "<this skill's base directory>/../../scripts/dashboard.py" page`
   - cmd: `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I "<this skill's base directory>/../../scripts/dashboard.py" page`

   It prints the page's link and keeps the page up until they press Ctrl-C there. Do not start the page yourself.

In a folder the person has not trusted, Claude Code loads no mod, so the band and the pane do not show there;
whether to trust a folder is the person's own choice, so never answer that question for them and never change it
in Claude Code's files.

## What the words on the dashboard mean

When the person asks what a word, a colour or a row means, answer from this list, in one or two sentences:

- **Burning**: the programs running on this machine now and what they use of its CPU and memory. Nothing is on fire,
  and nothing there is a warning.
- **Fuel**: the tokens Claude Code used on this machine, as Claude Code itself wrote them down. **Cost** is what they
  would cost at the maker's public API prices, at least; it is not a bill.
- **Our bands**: the dashboard's own colour limits, not the machine's: for a share in use, green under 70%, yellow from
  70%, red from 90%. "Its own limit" means the part itself reports the limit its colour goes by.
- **Listening**: servers waiting for a connection on this machine. In the full form each entry begins with its port
  number, then who can reach it, then the program.
- **"Windstorm Tardigrade is not set up on this machine"**: not a fault, and nothing to do. Tardigrade is another plugin;
  with it set up, the dashboard can also say which sessions run with no window open, which wait on the person and
  which are down. On Windows Tardigrade cannot tell which have no window, and the rest was not yet seen there; the
  dashboard's own words say so.
- **"could not be read"**: the dashboard looked and got no answer. It never means none, and never zero.

## Why is the machine dashboard not updating?

After three failed starts of its collector in a row, the band above the prompt says
`not updating: ask here "why is the machine dashboard not updating?"`, or, where the band is narrow, with the shorter
question "why is the dashboard not updating?". When the person asks either:

1. Run `python3 -I <this skill's base directory>/../../scripts/dashboard.py collect`
   as it is on Linux and on a Mac; on Windows, the line for your shell:
   - Git Bash: `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; python -I "<this skill's base directory>/../../scripts/dashboard.py" collect`
   - PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "<this skill's base directory>/../../scripts/dashboard.py" collect`
   - cmd: `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I "<this skill's base directory>/../../scripts/dashboard.py" collect`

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
python3 on the PATH at all; where the band is narrow the question is shorter, "why waiting for Python?". The dashboard
then starts nothing. When the person asks either:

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

1. Run the lines of "On Windows, before any python3 line here" as it says: the `python` line for your shell, whole,
   then, where that is not answered, the `py -3` line.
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

1. Run `python3 -I <this skill's base directory>/../../scripts/dashboard.py uninstall`
   as it is on Linux and on a Mac; on Windows, the line for your shell:
   - Git Bash: `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; python -I "<this skill's base directory>/../../scripts/dashboard.py" uninstall`
   - PowerShell: `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I "<this skill's base directory>/../../scripts/dashboard.py" uninstall`
   - cmd: `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I "<this skill's base directory>/../../scripts/dashboard.py" uninstall`

   It takes away only the dashboard's own files from its state folder, keeps and names anything else, and ends
   nothing.
2. Paste what it printed, whole. It ends on its next step: one line, or numbered steps, each command last on its
   line. Taking the
   plugin off is the person's own step: tell them to run that line in a terminal of their own. Once they say it is
   done, run this uninstall's own line once more if a step names it, and paste what it printed, whole.
   A step about a catalog is the person's own too: give them its line with its condition and never run it, because
   removing the catalog `thewindstorm` takes off every plugin they have from it. Where it did not name that catalog
   (on Linux and on a Mac), say it so: only if they use no other Windstorm plugin, `claude plugin marketplace remove thewindstorm`.
3. Never delete by hand anything the uninstall kept, nor its folder: what it kept is not the dashboard's own, or
   could not be read.
4. If the shell says the command's file is not there, say plainly that the dashboard's own uninstall is no longer
   on this machine; run nothing else and delete nothing by hand.
