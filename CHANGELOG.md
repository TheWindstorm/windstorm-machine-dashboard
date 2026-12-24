# Changelog

## 0.1.0 (not yet tagged)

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
