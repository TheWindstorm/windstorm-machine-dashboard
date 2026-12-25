# Known faults and limits of Windstorm Machine Dashboard 0.1.0

What can cost a person something stands on the release page too. A fix's release is a plan, not a promise of a day.

## Known faults

- A temperature sensor that could not be read is left out without a word, on the band, the pane, the page and the terminal command. A
  fan that could not be read is counted as one that stands still. A fix is due in 0.2.0.
- Under the terminal, in the band and in the pane these are left out without a word when they could not be read: the start time, the CPU's
  model, the load, the pressure, drive and network rates, the network links, the fans, the thermal zones and throttling. The page leaves
  out the network rates the same way, and never shows the pressure or the zones. The one-line view (`show --line`) names only the CPU's
  share and the memory when they could not be read, and it can say "agents 0" while a Claude Code session it could not count is
  running. Seen by the dashboard's own drawing code on made data. A fix is due in 0.2.0.
- Where Claude Code's own account file could not be read, or is longer than the dashboard reads, your plan and the day you first started
  Claude Code are left out without a word, on the page too. A fix is due in 0.2.0.
- A Claude Code session whose own file is there but could not be read is counted as one "with no session file", under the terminal, in the
  band and in the pane. A fix is due in 0.2.0.
- On Linux the page leaves out the thermal zones your machine's firmware reports; the terminal command's full view (`show --full`)
  gives them. A fix is due in 0.2.0.
- The page never says that a battery is charging; the band and the terminal command do. A fix is due in 0.2.0.
- On a Mac the page leaves out the memory pressure word, the types of your other volumes and the system's thermal state; the band and
  the terminal command show them. A fix is due in 0.2.0.
- At some window widths, 1366 to 1540 pixels among them, a long program name on the page pushes the "since" time under the next card. A
  wider window shows it whole, and so do the band and the pane. A fix is due in 0.2.0.
- On a Mac, the list of programs can show Claude Code under its version number, such as "2.1.353". A fix is due in 0.2.0.
- If a transcript that was already counted cannot be opened for a moment just after it grew, the tokens and cost of its whole project
  folder are counted again from the start. Until that is done the totals are too low; the panel says that a transcript could not be
  read. If that transcript is deleted before it opens again, what it held stays out of the totals. A fix is planned for a later release.

## On Windows

Outside WSL every command but `--version` and `--help` says that it reads nothing on Windows yet, and makes nothing; the band and the pane say the
same. Reading Windows comes in 0.2.0. To take the plugin off, use the README's two lines.

## On a Mac

- Not read on a Mac in 0.1.0: a map of every core, the GPU, how memory is split (app, wired, compressed, cached), drive rates, fans,
  watts, throttling and your crontab. Any drive but the startup disk is listed by its type only, never measured.
- On a Mac whose core kinds are not exactly performance and efficiency (an M5 or an M6, for example), the line gives the count of cores
  without the kinds. No M5 and no M6 was looked at with the dashboard. A fix is due in 0.2.0.
- On a Mac where you already have a fuller status line, keep it: the dashboard stands beside it and does not replace it.

## Known

- In a folder you have not trusted, or in a terminal of your own, no band shows, though the answer of `dashboard.py collect` speaks of
  one. The snapshot is written all the same. A fix is planned for a later release.
- On Linux, if XDG_DATA_HOME is set in one terminal and not in another, type the line the uninstall prints in the terminal where you
  ran the uninstall. In the other one it takes the dashboard's own files from your ordinary folder instead; token and cost history of
  days whose transcripts Claude Code has already deleted cannot be counted again. Your config.json stays. A fix is planned for a later release.
- On Windows the tool's own uninstall answers "nothing to do now"; take the plugin off with the README's two lines. Due in 0.2.0.
- On a Mac your listening servers can read as "could not be read" where the system also warns of drives your account cannot look at.
  A fix is due in 0.2.0.
- With many sessions open, a slow look can be started by more than one of them at once.
- Every open session looks for itself, so the cost is paid once per session. The README has the figures.
- A `claude -p` run reads the machine too, in 0.1.0. With nobody there to see it, the dashboard still reads this computer on its timer
  while such a run lasts, and keeps its files in its folder. 0.2.0 does not.
- If two transcripts of one project hold the same reply (a conversation you resumed or branched), and one of them cannot be seen for a
  moment while the other is written anew, that reply can stay out of the token and cost totals. It takes both at once; our tests found
  it, no person did. Taking the dashboard off and putting it on again counts everything afresh, but days whose transcripts Claude Code
  has already deleted are then gone from the totals. A fix is planned for a later release.
- When a transcript that was already counted becomes shorter or its beginning changes (a copy put back, a folder another tool keeps in
  step), or cannot be opened for a moment just after it grew, its project is counted again from the start. If Claude Code deletes another
  old transcript of that project before the new count reaches it (it deletes them after 30 days, unless you set another time), what that
  transcript held is gone from the token and cost totals for good, and no words say so. Our tests found it, no person did. A fix is planned for a later release.

## Installing on Windows

**On Windows, before the first line:** install Git for Windows yourself from https://git-scm.com, then open a new terminal.
Claude Code adds the catalog with Git.

Two messages on Windows lead back to that step. After the first line: "Failed to clone marketplace repository: Command 'git' not found or
is in an unsafe location (current directory)". After the second: "No marketplace by that name has been added"; it does not name Git, and it
means that the first line had failed. Install Git, open a new terminal, and type both lines again. If Git is installed and still not found, type `$env:Path += ';C:\Program Files\Git\cmd'` in that PowerShell window, then both lines again.
