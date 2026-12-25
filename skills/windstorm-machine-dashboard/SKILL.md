---
name: windstorm-machine-dashboard
description: Help for the Windstorm Machine Dashboard's band and pane in Claude Code. Use when the person asks why the machine dashboard is not updating, when the band above the prompt says "not updating", when the person asks where to see the machine dashboard, when the band says "waiting for Python", when the band says "not on Windows yet", or when the person asks to take the machine dashboard off.
---

# Windstorm Machine Dashboard

## On Windows, first

On Windows itself (not WSL), run no python3 line of this text, and never hand on the Store's words:
answer as under "What does the machine dashboard do on Windows?" below. On Windows the first python3 is often the
Microsoft Store's own stand-in, whose words send a person to the Store for Python; this version does not read Windows,
so nothing there is to be started or added for it. And where Python's own manager for Windows has no Python yet, a
python3 line can put one in by itself, even a line whose file is not there.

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

1. The terminal view: on Linux and on a Mac only, run
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py show` and paste what it printed,
   whole. This skill's base directory is the folder that holds this file.
2. The page: on Linux and on a Mac only, tell the person to run
   `python3 -I <this skill's base directory>/../../scripts/dashboard.py page`
   in a terminal of their own. It prints the page's link and keeps the page up until they press Ctrl-C there. Do
   not start the page yourself.

In a folder the person has not trusted, Claude Code loads no mod, so the band and the pane do not show there;
whether to trust a folder is the person's own choice, so never answer that question for them and never change it
in Claude Code's files.

## Why is the machine dashboard not updating?

After three failed starts of its collector in a row, the band above the prompt says
`not updating: ask here "why is the machine dashboard not updating?"`. When the person asks that:

1. On Linux and on a Mac only, run this one command, as it is:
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

## What does the machine dashboard do on Windows?

On Windows itself (not WSL), the band above the prompt says
`not on Windows yet: ask here "what does the machine dashboard do on Windows?"`, and the pane says the same. This
version reads nothing on Windows, makes nothing and starts nothing there. When the person asks that, tell them, and
run nothing:

1. This version of the dashboard does not read a Windows machine yet: the band and the pane say so, and nothing was
   read, made or changed.
2. Under WSL the dashboard is on Linux: a Claude Code session started inside WSL shows it as on Linux.
3. Reading Windows comes in v0.2.0 of the dashboard.

## Taking the machine dashboard off

Only when the person asks, in their own words, to take the machine dashboard off:

On Windows itself (not WSL), run nothing: this version made nothing there to take away. Tell the person to type
these two lines in a terminal of their own, the plugin first, then its catalog, and stop there:
`claude plugin uninstall windstorm-machine-dashboard`
`claude plugin marketplace remove windstorm-machine-dashboard`

1. On Linux and on a Mac only, run this one command, as it is:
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
