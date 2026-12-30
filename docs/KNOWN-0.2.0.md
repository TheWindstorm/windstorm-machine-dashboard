# Known faults and limits of Windstorm Machine Dashboard 0.2.0

What can cost a person something stands on the release page too. A fix's release is a plan, not a promise of a day.

## Known faults

- If a transcript that was already counted cannot be opened for a moment just after it grew, the tokens and cost of its whole project
  folder are counted again from the start. Until that is done the totals are too low; the panel says that a transcript could not be
  read. If that transcript is deleted before it opens again, what it held stays out of the totals. A fix is planned for a later release.
- When a transcript that was already counted becomes shorter or its beginning changes (a copy put back, a folder another tool keeps in
  step), its project is counted again from the start. If Claude Code deletes another old transcript of that project before the new count
  reaches it (it deletes them after 30 days, unless you set another time), what that transcript held is gone from the token and cost
  totals for good, and no words say so. Our tests found it, no person did. A fix is planned for a later release.
- If two transcripts of one project hold the same reply (a conversation you resumed or branched), and one of them cannot be seen for a
  moment while the other is written anew, that reply can stay out of the token and cost totals. It takes both at once; our tests found
  it, no person did. Taking the dashboard off and putting it on again counts everything afresh, but days whose transcripts Claude Code
  has already deleted are then gone from the totals. A fix is planned for a later release.

## On Windows

- Not read there: fans, drive temperatures, a load average and pressure figures.
- Two scheduled jobs that start the same program stand as two lines that look the same. A fix is planned for a later release.
- `python` must be a Python 3.9 or newer. Where there is none, the band says that it waits for Python and starts nothing.
- What was seen on a real Windows computer and what was not is in the README, under "On Windows".

## On a Mac

- Not read on a Mac: a map of every core, the GPU, how memory is split (app, wired, compressed, cached), drive rates, fans, watts,
  throttling and your crontab; the panels name them. Any drive but the startup disk is listed by its type only, never measured.
- On a Mac where you already have a fuller status line, keep it: the dashboard stands beside it and does not replace it.
- On a Mac the count of processes leaves out those of the system account "nobody" (2 of 749 on the Mac we looked at).

## Limits of your plan

- Seen by us in a signed-in session: the week's window. The 5-hour window was not given in that session and has not been seen by us.
- Not seen by us: what the pane says of the limits in a session signed in by a long-lived token, and in one before its first answer.
- Claude Code's own usage screen also lists a week's window for one model. A session does not give that one to a plugin, so it is not here.

## Known

- In a folder you have not trusted, or in a terminal of your own, no band shows, though the answer of `dashboard.py collect` speaks of
  one. The snapshot is written all the same. A fix is planned for a later release.
- With many sessions open, a slow look can be started by more than one of them at once. A fix is planned for a later release.
- Every open session looks for itself, so the cost is paid once per session. The README has the figures.
- Taking off the catalog `thewindstorm` takes off every plugin you have from it, not this one alone: that is how Claude Code does it.

## Installing on Windows

**On Windows, before the first line:** install Git for Windows yourself from https://git-scm.com, then open a new terminal.
Claude Code adds the catalog with Git.

Two messages on Windows lead back to that step. After the first line: "Failed to clone marketplace repository: Command 'git' not found or
is in an unsafe location (current directory)". After the second: "No marketplace by that name has been added"; it does not name Git, and it
means that the first line had failed. Install Git, open a new terminal, and type both lines again. If Git is installed and still not found, type `$env:Path += ';C:\Program Files\Git\cmd'` in that PowerShell window, then both lines again.
