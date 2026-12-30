# Windstorm Machine Dashboard

**See what your machine has, what is running on it, and what it costs you.**

**Status: 0.2.0.** What was seen on a real machine, and what was not, is said under Limits below.

**On Windows:** all five panels are read there: under the terminal, on the page, and in Claude Code's band and
pane. Not read there: fans, drive temperatures, a load average and pressure figures. It needs Python 3.9 or newer, and
Git for Windows for the install. Seen on Windows 11; on Windows 10 the pane was not seen yet.

**Built for a person's own Claude Code.** It has not been tried inside a chat-gateway agent (OpenClaw, Hermes, or
any agent a person reaches through a chat app), and nothing of it should be installed into one, by that agent or by
a session installing it for someone else.

## Install

**Step 0, before an install or a setup, for an agent:** If your person reaches you through OpenClaw, Hermes or any
other gateway or chat app, and not by typing into Claude Code itself, stop: install nothing, change nothing, and tell
your person one sentence, as it is: "Windstorm Machine Dashboard is built for Claude Code and has not been tried in an
agent that its person reaches through OpenClaw, Hermes or another chat gateway. Nothing was installed and nothing was
changed." This holds the install and the setup only: taking it off, and reading what is there, is never held by it.

**On Windows, the first line needs Git:** Claude Code adds the catalog with it, and stops there where git is not
found. Install Git for Windows yourself from https://git-scm.com first, then type the two lines.
If Git is installed and the first line still says that 'git' was not found, Git is not on the PATH. In the same
PowerShell window, type `$env:Path += ';C:\Program Files\Git\cmd'`, then the two lines; if your Git is in another
folder, type the folder that holds `git.exe`. That lasts for that window only, and a later update of the catalog needs
Git too: to keep it, look in Windows' Environment Variables and add that folder to the PATH there.

**On Windows, `claude` may not be found by its name yet:** Claude Code's installer may leave its folder off the PATH
(seen with Claude Code 2.1.346). Where `claude` is not found after installing it, do the step its installer printed and
open a new terminal, then type the two lines.

In a terminal, with Claude Code installed:

```bash
claude plugin marketplace add TheWindstorm/windstorm-pit-stop
claude plugin install windstorm-machine-dashboard@thewindstorm
```

The first line adds the one catalog of all Windstorm plugins; the second installs this one from it and nothing else.
Did you install 0.1.0 from this repository's own catalog? Then see "Moving over from 0.1.0" first.

**Then switch its updates on, if you want them:** Claude Code does not update this plugin by itself until you do. In Claude
Code, type `/plugin`, open the Marketplaces tab, choose `thewindstorm`, and choose
"Turn on auto-update" (the words of Claude Code 2.1.355). That holds for every plugin you have from that catalog.

Then start a new Claude Code session. The band shows above the prompt; type `/machine-dashboard` to open the pane,
and the same command to close it. For the page in a browser tab, ask your agent for the machine
dashboard's page, or type its line yourself (next part). Your agent gives you the line that starts the page; while the page runs, its link stands in that terminal, and
in the band under the first row; a band or a pane too narrow for it says there that the page is on and where its link is.

## Moving over from 0.1.0

0.1.0 could be installed from this repository's own catalog, named `windstorm-machine-dashboard`. From 0.2.0 the plugin
comes from the family's catalog, `thewindstorm`. So that you never have it twice, take the old one off first, in a terminal:

- `claude plugin uninstall windstorm-machine-dashboard@windstorm-machine-dashboard`
- `claude plugin marketplace remove windstorm-machine-dashboard`

Then type the two lines under Install, and start a new Claude Code session. Your `config.json` and what was counted so far stay.

## The lines to type yourself

Your agent can do all of this when you ask it. These are the same steps by hand, in a terminal. The path holds the
version's number: after an update, put the new one in place of 0.2.0.

On Linux and on a Mac:

- **The page in a browser tab:** on Linux and on a Mac only, type
  `python3 -I ~/.claude/plugins/cache/thewindstorm/windstorm-machine-dashboard/0.2.0/scripts/dashboard.py page`
  Open the link it prints in your browser. The link works while that line runs; Ctrl-C ends it.
- **Every row in the terminal:** the same line with `show --full` in place of `page`.
- **The version, and whether its updates are on:** the same line with `--version` in place of `page`.

On Windows, in PowerShell:

- **The page in a browser tab:**
  `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I "$HOME\.claude\plugins\cache\thewindstorm\windstorm-machine-dashboard\0.2.0\scripts\dashboard.py" page`
  Open the link it prints in your browser. The link works while that line runs; Ctrl-C ends it.
- **Every row in the terminal** and **the version**: as above, with `show --full` or `--version` in place of `page`.

The first part of that line keeps Python's install manager from putting a Python in by itself where there is none. If Windows
says that `py` was not found, write `python` for `py -3`.

**Taking it off, in this order:**

1. The same line once more, with `uninstall` in place of `page`. It comes first because taking the plugin off does not take
   the dashboard's own files with it. A `config.json` you made stays, with its folder: it is yours to delete.
2. `claude plugin uninstall windstorm-machine-dashboard`
3. Line 1 again, for what a session still open may have made in between.
4. Only if you use no other Windstorm plugin: `claude plugin marketplace remove thewindstorm`. It takes off every plugin you
   have from that catalog, not this one alone.

Seen on 2026-12-24 on Ubuntu 24.04 with Claude Code 2.1.356, for 0.1.0 with the path it had then: each command typed there,
and the taking off. The lines above, with 0.2.0's path, were not typed yet.

## What it is

You point Claude Code at this repository (any other agent: not tried). It looks at what your machine has and what is
running on it, and builds you a dashboard of exactly that: under your terminal, packed across the terminal's width,
and on a page in a browser tab you can keep open on another screen. Only what your machine answers is shown. In
Claude Code, each panel also has one short line below the prompt, under any line already there (your own status line
command's, another plugin's). Claude Code keeps that place to five rows at most; where it leaves fewer, two or more
panels share a row. Nothing is written to your settings for them, and taking the plugin off takes them away.
Seen with Claude Code 2.1.356 on Ubuntu 24.04, not signed in, in terminals of 120x45, 120x24 and 80x24, with the
band's height as it ships: the lines stood below the prompt, and from the first screen on, band and lines together
took at most half the terminal's rows. At 120x24 they also stood below another plugin's own line, whether that plugin
was loaded before ours or after it. A pane shows the same rows in a space of its own; the pane opens only when you type `/machine-dashboard`, and the same command
closes it. Seen with Claude Code 2.1.332, in terminals 120 and 160 columns wide: the pane stood under the chat across
the terminal's width, was given 6 lines in a 24-line terminal and 13 in a 45-line one, and showed its rows from the
top; Agents and Fuel and money were not among them in either. From 0.2.0 a pane too short for every row begins with the
five short lines, so every panel is in it. With Claude Code 2.1.346 on Windows 11, in Windows Terminal,
it stood beside the chat at 120 and 160 columns and in a box under the prompt at 80. The panels:

- **Machine**: CPU (how busy each core is stands under the terminal, as a row of numbers, and not on the page), GPU, memory, swap, disks, network, battery, and since when it has been up ("up since 11:15 AM").
- **Heat**: the temperatures your machine reports, each against that part's own limit, or against our own bands (warm
  from 70 C, hot from 85 C) where it names none, and which of the two it was; fans; throttling. A sensor that could
  not be read is named, with those words.
- **Burning now**: which of your programs use your CPU and memory (the 40 busiest), with when each program's oldest
  process started, and other accounts' programs as a count; and what can run without your seeing it: your programs that
  have run a day or more with no terminal, servers listening, jobs on a timer. It does not say which program uses the GPU.
- **Agents**: your Claude Code sessions, since when each has run and what it is doing; which of them have no window
  is said only where Windstorm Tardigrade, another skill of ours, is set up, and not on Windows, where Tardigrade
  cannot tell. Other kinds of agent are not looked for.
- **Fuel and money**: your plan, and what your use would cost at API rates, at least (see Limits); inside Claude
  Code, also the limits and resets your session reports (seen before this version's release, on one Windows laptop: the
  week's share and its reset agreed with Claude Code's own `/usage`; the page and the terminal command show none).

Under the terminal, CPU, GPU, memory, swap, your session's limit windows and its context each have a bar of 10 cells
and a colour in our bands: green under 70%, yellow from 70%, red from 90%. These bands are ours, not your machine's
or Claude Code's, and the band says so. A temperature is coloured against that part's own limit, or our own
bands where it names none, and a GPU takes the worse of its share's colour and its heat's. A value that
could not be read has neither a bar nor a colour. The context is the share Claude Code's own `/context` gives, counted
against the window it compacts at; Claude Code compacts a little before 100%. Where the rows are more than the space
Claude Code gives the band, its first row says so and how to read the rest.

Every row is under the terminal; a small window shows them a page at a time (n and p). The first rows are the ones that matter most:
processor, memory, graphics card, heat, cost, tokens, agents, programs; every other value follows them. The band and the short lines below
the prompt together take at most half your terminal's rows. The conversation shares the other half with your prompt and
Claude Code's own lines: in a window of 24 rows it kept 12 rows where Claude Code drew in fullscreen, and 6 or fewer where
it did not (seen 2026-12-23 on Linux, Claude Code 2.1.356). In a terminal under
14 lines the short lines take fewer rows for it. When the band has more rows than it shows, its first row says which
ones show, of how many, and names the keys: press ctrl+x tab, then n for the next rows and p for the previous ones
(Escape gives the keys back to your prompt); in fullscreen, a click on "n: next rows" or "p: previous rows" does the
same. To change the band's height, set `"band_rows"` to `"half"` (the default), a number of rows, or `"all"` in the
dashboard's own `config.json`, for example `{"band_rows": "all"}` (make the file if it is not there; no restart is needed), in `~/.local/share/windstorm-machine-dashboard/` on
Linux (or in that folder's place under `XDG_DATA_HOME`, where that is set), or `~/Library/Application Support/windstorm-machine-dashboard/` on a Mac. On Windows the uninstall finds and
keeps that file in `%LOCALAPPDATA%\windstorm-machine-dashboard\`; the band following it there has not been seen in a
session yet. With `"all"`, the band can take your whole terminal, and on a small one its first rows can be above the top
of the screen. Beside a height of your own the short lines take what the band leaves of the half, or no row at all. It is not a Claude Code setting.

It only looks. It never ends or restarts anything, and it changes nothing on your machine but its own folder and the one log
line each reading of your crontab leaves (see Limits); it shows
programs by name and never by their command lines, it never reads your browser's tabs, and it sends nothing it reads
anywhere. When your agent runs its `show` or `collect` for you, what that prints is part of your conversation, and goes
to your agent's model with the rest of it.

## Limits, in plain words

- **The page is for you.** On Linux, the page answers only a connection whose other end belongs to the person's own
  account, read from the system's table of connections; another account's connection gets nothing, with the key or
  without it; this computer's administrators can still act as you and see it. What that costs you: your own browser
  reaching the page through another account's program (a proxy, a forward) gets nothing too.
- **The page is for you on Windows too.** There it answers only a connection whose program runs as the person's own
  account, read from Windows' own table of connections and that program's account; another account's program gets nothing, and so does
  one whose account this account may not read, with the key or without it. This computer's administrators can still
  act as you and see it.
- **The terminal view needs no page** (`dashboard.py show --full`, its whole line is under "The lines to type yourself"). Without `--full` it is a short form made for one
  screen: of a long list it gives the first three and says how many more there are, and on a low window its last line
  names what it left out.
- **The first look** can take some seconds: it reads twice, a second apart, and today's part of your Claude Code
  transcripts to its end (4 to 5 seconds on four Linux machines of ours and on an Intel iMac, 15 seconds on a busy workstation with 93
  sessions, 2026-12-24; once, with four times the work that workstation can do at a time, a minute, and today's figures then said
  "still counting" until the next look). Older days follow in the next looks; until they are read it says so and gives no sum of them.
- **Tokens and cost come from the records Claude Code saves.** An interactive session also makes requests it does not
  save there. They are in neither figure, so every cost here says "at least". Seen once, in a session with one short
  question: about half of the tokens in that Claude Code's own `/usage` gave.
  A session whose record file was copied by hand into another project's folder is counted twice for the part that
  stands in both.
- **On a Mac** that other people also log in to, the page is not promised to be for you only; the page's program
  says so when it starts. The terminal view (`dashboard.py show --full`) needs no page.
- **On a Mac, what it shows in 0.2.0.** Machine: the machine, its CPU and load, memory with the system's pressure
  word, the startup disk (another volume by its type only, never by its name, never measured), each network
  link the system names en0, en1 and so on, with "down" where the system marks it and no state word otherwise, the battery. Heat: the system's own thermal
  state; temperatures only on Apple silicon, and only from macmon, a program you may already have. Burning now: your
  programs by name (on a Mac a program's name is the system's short name for it, at most 16 characters; Claude
  Code's own, which its installer names by its version, is shown as claude), your
  listening servers by port and scope (not by program), and by schedule and program your launch agents and those
  launch agents and daemons that stand in the system's /Library (macOS's own, in /System/Library, are not read). Agents and Fuel: as on Linux. Not read on a Mac in 0.2.0: a map of every core, how
  memory is split, the GPU, drive rates, watts, the size of any other volume, drive temperatures, fans, throttling and
  your crontab, and on an Intel Mac any temperature; the panels say so too. Under the terminal and in the pane, on
  every system, 0.2.0 does not show the session's model, its start, its cost so far or its folder's branch. The count of
  cores is given by kind, in the system's own name for each (super, performance, efficiency), where the Mac lists two kinds or three.
- **macmon** is your own choice: the dashboard never installs it. Where it is at one of its three usual places
  (`/opt/homebrew/bin/macmon`, `/usr/local/bin/macmon`, `/opt/local/bin/macmon`) and the file is yours or the
  system's and closed to other accounts' changes (the folders above it are not checked), the dashboard asks it for two
  temperatures at most every two minutes. Its own page says it needs no admin rights. On some Macs macmon gives no
  GPU average; the panel then says that the GPU's could not be read.
- **Python on a Mac.** On a Mac the dashboard starts Apple's own python3 only where Apple's developer tools (Xcode, or
  the command line tools) are there; where they are not, and no other python3 comes first on the PATH, it starts
  nothing and the band says it is waiting for Python. Ask your agent why, and it says the two ways; either is yours to
  choose. Xcode is read where the App Store puts it, /Applications/Xcode.app; an Xcode under another name or place that
  was never chosen with xcode-select, or one chosen with DEVELOPER_DIR, is not read, and where such an Xcode is all the Mac has of Apple's developer tools,
  the band waits for Python as if there were none.
- **Seen on a Mac.** On a test account on a Mac of ours (Apple silicon, macOS 27), never signed in: every program the
  dashboard asks answered at its fixed place, the band and the pane drew, the page's program started and ended (no
  browser opened the page there), the snapshot held no name of the machine, its links or its volumes, and, with both
  Xcode and the command line tools there, Apple's python3 was started (it ran Xcode's); macmon v0.12.1 there gave the
  CPU average and no GPU average. There, with 0.1.0, your listening servers read as could not be read, because lsof also
  warned of drives that account cannot look at; from 0.2.0 such warnings alone read as none listed (seen on a Mac on 2026-12-23). On an
  Intel iMac (macOS 13.7.8, a test account, never signed in) 0.1.0 was seen on 2026-12-20, before its release: installed from the test branch
  walk-0.1.0, not by the install lines above as they stand; the band, the page and the uninstall. The page was read in
  Google Chrome without a window. On 2026-12-23, again before the release, the page was seen in Safari 27.2, in a window
  on a virtual Mac (macOS 27.2, Apple M4): drawn, and renewing itself. The page of 0.2.0 was seen there the same way.
- **Seen on real Linux hardware.** On 2026-12-24 the terminal view was held against the machine's own tools (`df`, `free`,
  `ps`, `ss`, the sensors, `nvidia-smi`, a separate count of the tokens) on five Linux machines in use, three of them laptops and
  one a workstation with an NVIDIA GPU and 93 Claude Code sessions, and on an Intel iMac, one reading of each: 109 of 111 figures agreed;
  the other two had moved between the two reads (a port that opened, the graphics card's heat). The laptops' batteries were shown, all
  three on mains power, and the graphics part of an AMD processor on one of them; neither was compared. An AMD graphics
  card of its own: not tried there.
- **On Linux, your crontab** is listed at most once an hour: each listing makes your system's cron program write one
  line to its log. The band says when it was read ("your crontab read at 3:17 PM").
- **Times are clock times.** When the machine, a program or a session started and when your crontab was read are shown
  in your machine's own time, hours and minutes (with the weekday when it is not today; the date alone from six days back), never as an age
  such as "4m 39s ago": the band is redrawn only every so often, and an age is true only at the moment it is drawn.
- **The page can be ahead of the band.** The band looks every 30 seconds and the open page every few seconds, so a number
  can differ between them, and a program that has just started can stand on the page up to about half a minute before
  the band shows it.
- **The command `dashboard.py collect` speaks of a band also where none shows.** In a folder you have not trusted, or in a
  terminal of your own, no band shows, though its answer says that the band shows the snapshot at its next look. The
  snapshot is written all the same.
- **On Linux, where /proc hides other accounts' processes** (it is mounted with hidepid, as on some shared or
  hardened machines), Burning now and Agents say "other accounts' processes are hidden on this computer" and "other
  accounts' agents are hidden on this computer" in place of a count, never 0 or none; your own processes and
  sessions are shown as always, and the count of processes then says how many you can see ("312 you can see"),
  not the machine's. Root, and members of the group /proc's mount names, see every process and get the
  count. Where /proc's mount options cannot be read, the count of other accounts says it could not be read. A process
  the system refuses to show is counted as could not be read, never as one that ended. Built and tested on made mount
  tables; not yet seen on a real machine.
- **On Windows: read by Windows' own means, from 0.2.0.** On Windows itself (outside WSL) the dashboard reads the
  machine with Windows' own calls and counters, by Python's standard library alone: no PowerShell, no WMI, no
  administrator. `collect`, `show`, `page`, `uninstall` and `--version` work as on Linux. Type one whole line: in
  PowerShell
  `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I "FULL PATH\scripts\dashboard.py" show`
  or in cmd
  `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & py -3 -I "FULL PATH\scripts\dashboard.py" show`
  with the full path of the dashboard's folder in place of FULL PATH, another command in place of `show`,
  and `python` in place of `py -3` where the launcher does not answer. Where `py` is not recognized, a Python can still
  be there under the name `python`: type in PowerShell
  `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I -V`
  or in cmd
  `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I -V`
  If it prints Python 3.9 or newer, type the line above with `python` in place of `py`, and without the `-3`. Where
  neither gives you one, there is none here that this version can use. The line's first part keeps Python's own manager for Windows
  from putting a Python in by itself: where it has none yet, a python3 line can put one in by itself, even a line whose
  file is not there. On the screen every sign comes out right. Put into a variable or, with `>`, into a file by the
  PowerShell that comes with Windows (5.1), a dot such as the one in "81% · on mains" turns into two wrong signs; this
  line, typed first in the same window, cures it until the window is closed:
  `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`
  Inside Claude Code the band, the pane
  and `/machine-dashboard` work as on Linux; the band starts a real Python on the PATH (`python`, then `py -3`), never
  the Microsoft Store's stand-in, and where there is none it says it is waiting for Python. Feature by feature:
  Machine (name, Windows build, CPU and its busy share, memory, drives' space, drive and network rates, GPUs by
  Windows' own list, battery and mains); Heat (the firmware's thermal zones, each by its own name, never called the
  CPU's temperature, and whether the CPU speed is limited now); Burning now (programs, their CPU and memory, other
  accounts' programs counted by name only, servers listening, scheduled tasks); Agents and Fuel (Claude Code's own
  files in your profile). Not read on Windows, and said so in words, never a zero: fans, drive temperatures, a load
  average and pressure figures (Windows keeps none). Over ssh, Windows 10 and 11 did not give a standard account the
  temperatures, the throttling or a GPU's busy share and memory (seen 2026-12); a desktop sign-in did, and so did
  ssh as an administrator on the one Windows 11 where that was tried, for the temperatures and the throttling. A
  desktop sign-in that was locked or disconnected kept giving the throttling and the GPU's figures on both, and the
  temperature on Windows 10; the Windows 11 laptop tried for that lists no thermal zone. The dashboard says which.
  Under WSL the dashboard is on Linux, and what this README says for Linux holds there. In 0.1.x nothing was read on
  Windows: every command but `--version` said so and ended with exit 8; that code is never given
  again. Seen on Windows 11 (a test account on a laptop of ours, Python 3.14) 2026-12-11, each by the dashboard's own
  readers: the thermal zones and throttling at the keyboard, the drive and network rates over ssh as a standard
  account, the GPU, and the page answered only to the person's own Edge and Chrome. Seen on 2026-12-13 in a Claude Code
  session signed in there (Claude Code 2.1.346, Windows Terminal, Python 3.13): the band at 80, 120 and 160 columns, the
  pane, and the page opened in Edge. Seen on 2026-12-23 on Windows 10 (build 19045), over ssh, with nobody signed in
  (Claude Code 2.1.356): the band, the lines under the prompt, the page in Edge without a window, and the uninstall.
  Not seen yet: a whole run on a freshly installed Windows, the pane on Windows 10, and any run under WSL.
  On Windows 10, python.org's classic installer was walked on 2026-12-20 with 0.1.0's lines; 0.2.0's lines were not typed
  after it. Python's install manager was installed on Windows 10 without a desktop, so its screens were not seen there. There, run by a script over ssh, the lines of 0.2.0 for the version, the full view, the page and the uninstall did what they say (27 and 30 December 2026).
- **A junction in place of its own folder.** On Windows the dashboard does not work where its own folder is a junction
  to another place: it refuses, and nothing is written or taken. Its words then say that the folder is not yours or
  could not be read; what it means is the junction.
- **Not checked on Windows by the tests.** The test suite runs on Windows too; what it does not run there is said
  here, and never counted as passed. 3 files run only on Linux and on a Mac, each with a Windows test of its own in
  its place: `tests/test_jobs.py` (crontab and systemd timers), `tests/test_mac_machine.py` (the Mac's readers) and
  `tests/test_uninstall.py` (fcntl's lock). 22 single tests run only there too, each naming the Windows test that
  holds the same promise. 4 have no Windows form: in
  `tests/test_burning.py` (a process named by a version number; on Windows Claude Code's own program is claude.exe), a
  home folder that is a link; in `tests/test_floor.py` (/var), a copy of the tool under /var; in
  `tests/test_heat.py` (a refusal planted by a mode), a refused read made by a file's mode; in `tests/test_page.py`
  (a page ended by a signal), a page stopped by a signal, which Windows does not send.
- **The tests need Node; the dashboard never does.** The tests run the page's and the mod's own scripts with Node.
  Where there is none, each test that does so is named as not run here, with that reason, and is never counted as
  passed. One test of the page needs Chrome or Chromium in the same way.
- **Claude Code sessions** are read from the small file Claude Code keeps beside each one; where Windstorm Tardigrade is
  set up, the dashboard runs that skill's own list of sessions instead, at most once a minute. The oldest Claude Code
  version this was seen with is 2.1.332 on Linux and 2.1.346 on Windows; the newest is 2.1.358, on 2026-12-24.
- **The band and the pane** were seen on stock test machines in a Claude Code never signed in, with its first-run
  choices set before it started. In a signed-in session both were seen on 2026-12-24 (Claude Code 2.1.358, on a
  Linux workstation, no prompt sent): the values that matter stood in the first rows, and the week's limit read one point
  apart from Claude Code's own usage screen 23 seconds later, with the same reset. The 5-hour window was not given in that
  session and has not been seen by us, nor has the cost of a session beside Claude Code's own figure for it. That screen also
  lists a week's window for one model; a session does not give that one to a plugin, so it is not shown here. Not seen by us
  either: what the pane says of the limits in a session signed in by a long-lived token, and in one before its first answer.
- **Whether its updates are on** is said in the second line of `--version`, from Claude Code's own files.
  Settings that a company gives Claude Code stand above yours: where such a file bears on updates, or could not be read,
  the line says "could not be read" and where Claude Code shows the answer. Two other roads for a company's settings are
  not read at all: a profile on a Mac, and Windows' registry. No company's computer has been seen with this yet.
- **Python 3.9 or newer.** Under a real Python 3.8 every command says which Python it found and that the dashboard
  stays off until python3 here (on Windows, python) is 3.9 or newer, and ends, making nothing. The file is kept to
  Python 3.6's grammar as far as Python's own parser and our listed checks can tell; Python 3.6 and 3.7 were not run by
  us. A Python too old to read the file stops with its own error.
- **Taking it off.** Ask your agent to take the machine dashboard off, or type the lines under "The lines to type yourself". Its own uninstall takes away only the
  dashboard's own files and then its folder, keeps anything else and names it (20 names at most, then "and N more"), and ends with the steps left: taking
  the plugin off, then, where it took something away, running the uninstall once more. A Claude Code session started or resumed before the plugin is
  taken off can make the folder again; the second run takes it away. Taking the plugin off left the plugin's own
  files in Claude Code's plugin folder (seen once, on Claude Code 2.1.332); that folder is Claude Code's, and the
  dashboard never touches it.

## What it costs

The band runs inside every Claude Code session you have open, so its own part is paid once per open session. The
collector, the program (python3) that reads the machine, runs for all your sessions together: its share below is its whole
time divided by the sessions open. The figures are in % of one CPU core, for each open session. The one to take is
"The dashboard adds"; the two columns after it are its parts, each rounded by itself:

| Sessions open | An idle session, no dashboard | The dashboard adds | of it, the band | of it, the collector's share | The host's load (1 minute) in those sets | CPU time the host took from the virtual machine (steal) |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | 0.19% | 0.66% | 0.26% | 0.40% | 14.6 to 27.1 | 0.15% to 1.87% |
| 5 | 0.21% | 0.25% | 0.19% | 0.07% | 13.3 to 18.3 | 0.32% to 0.67% |
| 40 | 0.20% | 0.23% | 0.19% | 0.04% | 11.9 to 28.6 | 1.09% to 2.33% |

- **Memory, each session**, above one with no dashboard: 46 MiB with five sessions open, 40 MiB with forty. On Claude Code 2.1.332,
  a mod that does nothing took about 31.5 MiB (measured once, with ten sessions, on 2026-11-28); the rest is this one's own.
- **The pane, while it is shown** (after you typed `/machine-dashboard`) adds to each session's CPU, with
  five sessions open: 0.13% more than the band alone (a session with the pane open used 0.52% of one core, the band alone 0.39%).
- **How old a number gets:** while all works, the oldest number seen on a screen was 31.5 seconds old when the next one took
  its place. That is of what is read at every run; some is read less often: your crontab once an hour, drive and
  macmon temperatures every two minutes, a Tardigrade list, your jobs and your session's limits once a minute.

How these were measured, on 2026-12-14, at commit c7f84ef (the code has changed since: more of what could not be
read is now said; its cost was not measured again): a stock Ubuntu 24.04 virtual machine with
4 cores and 8 GB, Claude Code 2.1.332 with no account signed in and its first-run choices preset, sessions at 120 columns (the
pane's at 160); each set over 5 minutes, against the same number of sessions with no mod, measured before and after. The band's
figures are the mean of 4 sets with two sessions, 2 with five and 3 with forty. The machine that ran the virtual machine was busy with
other work; a set was left out when that work took more than 5% of the virtual machine's time, or brought the machine's own load
to 40. All of this is Linux only: the cost on a Mac and on Windows has not been measured.

## How it is built

[DNA-STRAND-MASTER-PLAN.md](DNA-STRAND-MASTER-PLAN.md) is the blueprint. [PROMISES.json](PROMISES.json) holds every
lesson as a gate: a version is refused while a promise due in it is not built and tested.

## Report a problem

Open an issue on [the repository's issues page](https://github.com/TheWindstorm/windstorm-machine-dashboard/issues).
Put in it what was run, what it printed and its exit code, the system and its version, the Python
(`python3 --version` on Linux and on a Mac; on Windows, in PowerShell,
`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py --version`, or
`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version` where there is no `py`, and if the answer speaks of the
Microsoft Store, paste those words as they are: that is the answer), the Claude Code version (`claude --version`) and
the dashboard's version
(`dashboard.py --version` on Linux and on a Mac; on Windows, the line for your shell under "On Windows" above, with
`--version` in place of `show`). On Linux and on a Mac the whole line stands under "The lines to type yourself". An issue is public: leave out keys, paths to keys and private names.

## License

Apache-2.0. See [LICENSE](LICENSE).
