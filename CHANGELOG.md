# Changelog

## 0.2.0 (not yet released)

- **It reads a Windows machine.** On Windows itself (outside WSL) 0.1.0 said that it did not read Windows yet, and
  stopped. The five panels are now read there by Windows' own calls and counters, with Python's standard library
  alone, and the band, the pane, the page and the terminal command work there. What is not read on Windows, what was
  seen there and what was not is in the README, under "On Windows".
- **The context percent is the one `/context` shows.** Claude Code can compact a session long before the model's whole
  window is full, and 0.1.0 counted against the whole window, so it showed a lower percent than `/context`. Where
  Claude Code gives only the share of the whole window, the words say so, with no bar and no colour.
- **While the page is open, the band and the pane always say so.** The page's link has a row of its own. Where the
  terminal is too narrow for the whole link, the row says that the page is on and where its link is.
- **A snapshot that could not be read is no longer called missing.** The page, the terminal view and the band now tell
  "no snapshot yet" from one that is there and could not be read. While it is not known whether a newer version is at
  work, an older one writes nothing over it and its uninstall takes nothing away.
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

## 0.1.0 (not yet tagged)

- **The first release.** A band above the prompt and a pane in Claude Code, a page in a browser tab on this
  machine, and a terminal command, all drawn from one snapshot the dashboard's own collector writes. Five
  panels: Machine, Heat, Burning now, Agents, Fuel and money. Only what this machine answers is shown; what could not
  be read is said in words, and what needs two readings (CPU busy, the rates, throttling) says, until it has them,
  that it comes at the next read. It only looks: it ends, restarts and changes nothing, names programs and never their
  command lines, and nothing it reads leaves the machine. Linux and macOS; Python 3.9 or newer, standard library only.
  On Windows itself (outside WSL) it reads nothing yet: every command but `--version` says so in its own words and
  makes nothing, and the band and the pane say the same line; reading Windows comes in v0.2.0. Under WSL it is on
  Linux.
  Inside Claude Code, the Fuel part also shows each limit window the session reports, with its part used and its
  reset, asked of Claude Code at most once a minute in a session; seen so far only in a session that reported none.
  The band shows every value under the terminal, packed across its width and never dropped for width; where its rows
  are more than Claude Code gives it, its first row says how many are below and how to read them. Shares have a bar
  and a colour in our bands (green under 70%, yellow from 70%, red from 90%), and the session's context stands beside
  its week. The pane shows the same rows, never fewer. A moment (when the machine, a program or a session started,
  when your crontab was read) is shown as a clock time in the machine's own time, so it stays true between redraws.
  What was and was not seen on a real machine is on the release page.
- **Where other accounts are hidden.** On Linux, where /proc is mounted to hide other accounts' processes
  (hidepid), Burning now and Agents say that other accounts' processes and agents are hidden on this computer, in
  place of a count, never 0 or none; your own are shown as always, and the process total says how many you can see,
  not the machine's. A process the system refuses to show is counted
  as could not be read, never taken as ended. Built on made mount tables; not yet seen on a real machine.
- **Old values always say their age.** Where Claude Code stops answering the band's looks, the last values stay up:
  the band and the pane then say "last read N ago", from the time those values were read, and from 5 minutes also that
  they are stale.
