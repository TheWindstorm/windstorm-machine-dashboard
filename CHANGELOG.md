# Changelog

## 0.2.0 (not yet released)

- **It comes from the family's catalog now.** `claude plugin marketplace add TheWindstorm/windstorm-pit-stop`, then
  `claude plugin install windstorm-machine-dashboard@thewindstorm`. If you have 0.1.0 from this repository's own catalog,
  take that one off first; the README's "Moving over from 0.1.0" has the two lines.
- **It reads a Windows machine.** On Windows itself (outside WSL) 0.1.0 said that it did not read Windows yet, and
  stopped. The five panels are now read there by Windows' own calls and counters, with Python's standard library
  alone, and the band, the pane, the page and the terminal command work there. What is not read on Windows, what was
  seen there and what was not is in the README, under "On Windows".
- **Every panel is below the prompt too, in one short line each.** Machine, Heat, Burning now, Agents, and Fuel and money
  stand under the prompt, below any status line of your own, in the five rows at most that Claude Code gives that place.
  A pane too short for every row begins with the same five lines. No setting is read or written for them. The band and
  these lines together take at most half of the terminal; the conversation shares the other half with your prompt and
  Claude Code's own lines.
- **It starts nothing in a session with nobody in it.** In a `claude -p` run or a session a program starts, 0.1.0 read the
  machine on its timer although nobody could see the band. Now no timer, no reading and no command start there,
  until an app joins that session.
- **A disk whose free space could not be read says so.** 0.1.0 would have drawn it as 100% full.
- **A sensor that could not be read is named.** 0.1.0 left it out without a word. A temperature, a fan or a thermal zone
  that did not answer now stands as "could not be read" beside those that did, and a fan that was not read is no longer
  counted as one standing still.
- **It says whether its own updates are on.** Claude Code leaves automatic update off for a catalog a person adds.
  `dashboard.py --version` now says on, off (with the steps that switch it on) or could not be read, and names a
  variable that switches updates off for every catalog. Where settings that a company gives Claude Code bear on it, it
  says could not be read and where Claude Code shows the answer. The dashboard never switches it on itself.
- **Tokens it cannot find are never a 0.** Should Claude Code one day write its records in another form, 0.1.0 would have
  said "today 0 tokens". Now the panel says that the tokens could not be read. A day with no answer stays 0.
- **The page says what the terminal says.** It says that a battery is charging, it shows the firmware's thermal zones
  with the points they name, and on a Mac the memory pressure word, the other volumes by type and the system's thermal
  state, with the line that names macmon where there is none.
- **On Windows its own scheduled jobs stand under one line.** Windows has about a hundred of its own, and they hid the ones
  a person set up. The full size and the page now give their count on one line; on the page a click on it shows them
  all. A job in Windows' own folder that starts a program from anywhere else stays listed by itself.
- **A session file that could not be read is said so.** 0.1.0 counted such a session as one "with no session file".
  The one-line size says it beside its count of agents too, so a count of 0 no longer stands alone while a session it
  could not count is running.
- **On a Mac it says what it does not read there.** The GPU, drive rates, fans, throttling and a few more were only rows
  that were not there. The Machine and Heat panels now name them in the full size and on the page, and the README does.
- **The page's list of programs shows its last column whole.** At some window widths, 1366 to 1540 pixels among them, a
  long program name pushed the "since" time under the next card. The name now breaks inside its own cell.
- **Claude Code is listed as "claude" where its own installer put it.** That installer names the program by the version,
  so the list of programs showed "2.1.353" on a Mac, and on Linux for each one that was started by its file's path. The
  program's path is looked at for that one answer and dropped.
- **What was lost together is said, each by its name.** 0.1.0 left some readings out without a word when they could not be
  read, such as the load, the network rates or your plan. Each now stands as "could not be read", also where several are
  lost at once.
- **On a Mac, drives you may not look at no longer hide your servers.** lsof warns of such drives, and 0.1.0 then said that
  the listening servers could not be read.
- **On a Mac, every kind of core has its own name.** An M5 or an M6 has kinds that 0.1.0 did not know, so it gave the
  count of cores alone. Two kinds or three are now counted, each by the system's own name for it.
- **On Windows the uninstall ends with the steps that are left.** 0.1.0 said "nothing to do now" while the plugin was still
  there. It now names the line that takes the plugin off and the ones for its catalog, and says that removing the family's
  catalog takes off every plugin you have from it.
- **The context percent is the one `/context` shows.** Claude Code can compact a session long before the model's whole
  window is full, and 0.1.0 counted against the whole window, so it showed a lower percent than `/context`. Where
  Claude Code gives only the share of the whole window, the words say so, with no bar and no colour.
- **A limit window that has reset no longer shows its old percent.** 0.1.0 kept the last percent it had read beside "reset
  at 3:17 PM". Now that window has no percent and no bar until Claude Code gives a new reading: "5-hour reset at 3:17 PM,
  not read since".
- **The pane says why there is no limit window.** Claude Code gives them on a subscription plan, after its first answer.
- **While the page is open, the band and the pane always say so.** The page's link has a row of its own. Where the
  terminal is too narrow for the whole link, the row says that the page is on and where its link is.
- **A snapshot that could not be read is no longer called missing.** The page, the terminal view and the band now tell
  "no snapshot yet" from one that is there and could not be read. While it is not known whether a newer version is at
  work, an older one writes nothing over it and its uninstall takes nothing away.
- **A folder that is not yours is named by every command.** Where the dashboard's own folder belongs to another account, or
  to the administrators on Windows, 0.1.0's terminal view said "no snapshot yet" and its page one sentence with no way
  back. Both now say that the folder is not yours, that nothing was written, and the next step.
- **A session recorded in two project folders is named.** Where a session's record stands in more than one project
  folder, the full view and the page say how many there are, and that a reply standing in both is counted twice.
- **Dropped lines become one line.** In the full view, lines left out next to each other are one line that says how
  many and where they are.
- **The next question fits a narrow terminal.** Where the band waits for Python or is not updating, it names a whole
  question to ask, also in a terminal of 80 columns.
- **On Windows a helper that starts a child is held to its time limit.** A helper program found on the PATH may be a
  launcher (a `.cmd`) that starts a child of its own. On Windows the dashboard now holds the tree it started: at the
  time limit it ends that tree and says the helper did not answer, and when the dashboard itself ends, the tree ends
  with it. A child the launcher starts in the moment before the hold is taken is not ended with the tree; the
  dashboard still stops waiting at the limit. Where the hold cannot be taken, the read goes on as before and the log
  says why.
- **A count agrees with its number.** The band and the page said "1 processes" and "of 1 other accounts"; a count
  now takes its noun's number: "1 process", "1 other account", "1 more program", "1 of 1 fan turning". The same
  words were in 0.1.0.
- **The report line asks Windows for its Python by `py`.** On Windows the name `python3` can reach the Microsoft
  Store's stand-in, whose words a person would paste as their Python's version. The README's "Report a problem" now
  asks Windows, in PowerShell, by `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py --version`, or
  `$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version` where there is no `py`, and says to paste the Store's words as they are when they come: that is
  the answer. It stays `python3 --version` on Linux and on a Mac.
- **Every Python line for Windows is one whole line that turns the manager's own install off first.** Where Python's
  own manager for Windows has no Python yet, a Python line can put one in by itself. Each such line the README and the
  skill's text hand on for Windows now begins with the setting that turns this off, in its shell's form, so a line
  copied alone keeps it; each `python3` line says itself that it is for Linux and a Mac. The dashboard's own version is
  asked on Windows by such a line too: the bare `dashboard.py --version` runs nothing there.
- **On Windows a second page starts beside a live one.** Started while a page was running, the page's program said that
  nothing was listening and stopped: the port option it used lets two programs share a port on Windows. It now asks for
  its port alone there, so no other program can take a live page's port, and a second page has a port of its own.
- **The README says what to do where Windows does not find `claude` by name.** Claude Code's installer may leave
  its folder off the PATH on Windows (seen with Claude Code 2.1.346). The install part now names the next step: do
  what the installer printed, open a new terminal, then type the two lines.
- **A session left open across an update says so.** A session, or a page's program, started before an update keeps the
  version it started with. After a day beside a newer version it now says which version it is, which one is in use on
  this machine, and the one next step: restart this session, or end the page's program and ask for the page again.
- **The page says when a panel could not be drawn.** Where drawing one panel failed, the page left Agents and Fuel out
  without a word, or stopped at that panel. It now says so under the panel's name and draws the others.
- **"Not updating" says since when.** Beside the not-updating and the waiting-for-Python words the band and the pane
  now show when the last reading was made, and the page's line names the one next step once its reading is old.
- **The tests say when Node is not there.** The dashboard never needs Node, but its tests run the page's and the mod's
  own scripts with it. Without Node three tests stopped with an error that named no program, and four left their page
  part out and still read as passed. Each such test is now named as not run, with that reason, and the README says so.
- **Tests changed.** Three tests of 0.1.0 each lose their POSIX mode's check to a test of its own that runs on Unix
  only, beside its Windows counterpart: the small file of the band's rows (the 600 mode of `views.json`); an error is
  never an absence (a parent folder that cannot be searched); and the account file is read again only when it changed
  (a file of mode 0, refused; its counterpart refuses the read by a stand-in, on every system). What each still holds
  runs on Windows too.
- **The uninstall's lines name their folder.** Where XDG_DATA_HOME or LOCALAPPDATA is set in one terminal and not in
  another, the command that the uninstall prints for later now says `--folder` with the folder it is for. Before, the line
  typed in the other terminal took the dashboard's own files from the ordinary folder. The lines for Claude Code carry its
  settings folder in the same way.

## 0.1.0

- **The first release.** A band above the prompt and a pane in Claude Code, a page in a browser tab on this
  machine, and a terminal command, all drawn from one snapshot the dashboard's own collector writes. Five
  panels: Machine, Heat, Burning now, Agents, Fuel and money. Only what this machine answers is shown; what could not
  be read is said in words, and what needs two readings (CPU busy, the rates, throttling) says, until it has them,
  that it comes at the next read. It only looks: it ends, restarts and changes nothing, names programs and never their
  command lines, and nothing it reads leaves the machine. Linux and macOS; Python 3.9 or newer, standard library only.
  On Windows itself (outside WSL) it reads nothing yet: every command but `--version` says so in its own words and
  makes nothing, and the band and the pane say the same line; reading Windows comes in v0.2.0. Under WSL it is on
  Linux. On Windows, with Python or without it, there is nothing of the dashboard's to take away, and the README and
  the skill name the two lines that take the plugin off, the plugin first, then its catalog.
  Inside Claude Code, the Fuel part also shows each limit window the session reports, with its part used and its
  reset, asked of Claude Code at most once a minute in a session; seen so far only in a session that reported none.
  The band shows every value under the terminal, packed across its width and never dropped for width; where its rows
  are more than Claude Code gives it, its first row says how many are below and how to read them. Shares have a bar
  and a colour in our bands (green under 70%, yellow from 70%, red from 90%), and the session's context stands beside
  its week. The pane shows the same rows, never fewer. A moment (when the machine, a program or a session started,
  when your crontab was read) is shown as a clock time in the machine's own time, so it stays true between redraws.
  What was and was not seen on a real machine is on the release page.
- **The numbers held against the machine's own tools (2026-12-24).** On machines really used the short form was wrong
  or silent where it matters most, and is mended: today's tokens and cost are read before older days, so they are
  whole at the first look; the newest models have their prices, and a model without one is named with its tokens,
  never "$0.00"; in a window of 80 columns nothing is dropped (the graphics card, the heat and the cost had been); the
  strongest card stands first, and an NVIDIA card's busy share is the driver's own average over its last seconds, not one
  instant; while older days are still being read no sum of them is shown; long lists give three names and a count; the first look takes its second reading
  itself; the band and the page open with what matters (processor, memory, card, heat, cost, tokens, agents, programs)
  and every other value follows; a disk is as full as `df` says, and a Mac's memory is Activity Monitor's. Seen on five Linux machines and an
  Intel iMac, each beside `df`, `ps`, `free`, the sensors and a separate count of the tokens; Windows is not read in 0.1.0.
- **What could not be read is never shown as none.** A folder or file of yours that the dashboard could not look at
  or read (a mode, a link it may not follow) is said as could not be read, with the error's kind: never "no Claude
  Code transcripts here", "Tardigrade's setup has not run here", or a token or cost figure that looks whole (those say
  "a part could not be read", and the full size says how many and why). The band's config.json is read and its
  refusal judged by its code: only "not there" gives the default height. Built on planted refusals; config.json's
  refusals seen on Claude Code 2.1.341, steered, not signed in.
- **Values from ahead of the clock are never shown as current.** Where the values' time is ahead of this machine's
  clock (a clock that was wrong and then set right), the band starts a new reading at once, and until it comes the
  band, the pane, the terminal view and the page say "read at a time ahead of the clock here". Built and tested on
  planted clocks; not yet seen on a real machine.
- **The band says when the session gave no limit window.** Where Claude Code gave no limit window, the band now
  says "limits: none given this session" where the windows would stand, as the pane says it in its own words; a
  window that was not given is still never drawn and never shown as 0. Built and tested on a stand-in of the session's
  answer. Seen in the band's first row on a Mac test account on 2026-12-18 (a made-up token, steered) and on
  stock Ubuntu guests in the release walks of 2026-12-18 (never signed in); not yet seen on Windows, where 0.1.0 reads
  nothing, nor with a real account whose session gave no limit window.
- **A limit window whose reset has passed says when it reset.** Where a window's reset time has already gone and no
  new reading has come, the band and the pane say the clock time it reset, "reset at 3:17 PM", "reset Tue 3:17 PM"
  or "reset Dec 2"; before its reset a window counts down as before.
  Built and tested on a stand-in of the session's answer, with the clock's offset handed in; not yet seen on a real
  machine.
- **Each disk under the terminal says its file system's type.** The band and the pane now say each measured file
  system's type after its fullness and size ("/ 60% of 1000 GiB, ext4"), as the page already did, on Linux and on a
  Mac. Built and tested on planted snapshots; not yet seen in the band on a real machine.
- **Where other accounts are hidden.** On Linux, where /proc is mounted to hide other accounts' processes
  (hidepid), Burning now and Agents say that other accounts' processes and agents are hidden on this computer, in
  place of a count, never 0 or none; your own are shown as always, and the process total says how many you can see,
  not the machine's. A process the system refuses to show is counted
  as could not be read, never taken as ended. Built on made mount tables; not yet seen on a real machine.
- **Old values always say their age.** Where Claude Code stops answering the band's looks, the last values stay up:
  the band and the pane then say "last read N ago", from the time those values were read, and from 5 minutes also that
  they are stale.
