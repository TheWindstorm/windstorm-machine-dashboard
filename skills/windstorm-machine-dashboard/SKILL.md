---
name: windstorm-machine-dashboard
description: Help for the Windstorm Machine Dashboard's band and pane in Claude Code. Use when the person asks why the machine dashboard is not updating, when the band above the prompt says "not updating", or when the person asks where to see the machine dashboard.
---

# Windstorm Machine Dashboard

## Where to see the machine dashboard

The band above the prompt and the pane (`/machine-dashboard`) show only once the mod has drawn in this session.
Until the mod has drawn, or wherever they do not show, the same dashboard is in two other places:

1. The terminal view: run `python3 -I <this skill's base directory>/../../scripts/dashboard.py show` and paste
   what it printed, whole. This skill's base directory is the folder that holds this file.
2. The page: tell the person to run `python3 -I <this skill's base directory>/../../scripts/dashboard.py page`
   in a terminal of their own. It prints the page's link and keeps the page up until they press Ctrl-C there. Do
   not start the page yourself.

In a folder the person has not trusted, Claude Code loads no mod, so the band and the pane do not show there;
whether to trust a folder is the person's own choice, so never answer that question for them and never change it
in Claude Code's files.

## Why is the machine dashboard not updating?

After three failed starts of its collector in a row, the band above the prompt says
`not updating: ask here "why is the machine dashboard not updating?"`. When the person asks that:

1. Run this one command, as it is:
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
