# Windstorm Machine Dashboard · DNA Strand Master Plan

**Plan version 0.2 · 2026-11-28 · The Windstorm**

Every date in this plan and in PROMISES.json is the calendar day in New York (Eastern time).

> See what your machine has, what is running on it, and what it costs you.

This document is the blueprint for Windstorm Machine Dashboard. Everything that gets built is built from here. If
you are an agent building a part of this, read **Part 0** first and follow it exactly. If you are a person, read
**Part 1**. The plan is modeled on how life builds: one strand of instructions, each instruction (a codon) small
enough to check, each one checked by a test that carries its number.

Nothing in this plan is built yet. Every codon says the name its test will have, written plainly after "planned:"
until the test exists, and in `code` form once it does (Part 0, rule 2).

---

## Contents

- Part 0. Rules for builders
- Part 1. The organism on one page
- Part 2. Words used in this plan
- Part 3. Invariants that are never broken
- Part 4. Architecture
- Part 5. The genes: G1 Look at this machine · G2 The collector and its snapshot · G3 Machine · G4 Heat ·
  G5 Burning now · G6 Agents · G7 Fuel and money · G8 The terminal view · G9 The page · G10 Under the terminal ·
  G11 Layout by talking · G12 Words to the person · G13 Setup, uninstall, self-update · G14 Tests, CI and the
  promise gate
- Part 6. Repository layout
- Part 7. Platform contracts to check before coding
- Part 8. Milestones and acceptance
- Part 9. How we know it works
- Part 10. Decisions already made, and why
- Part 11. Open questions
- Part 12. What already exists, and what this adds
- Appendix A. Changing this plan

---

## Part 0. Rules for builders

1. **The plan wins.** If the code and this plan disagree, the code is wrong. If the plan is wrong, change the plan
   first (Appendix A), and only then the code.
2. **Every claim has an ID** like `G3.4` (gene 3, codon 4) or `INV2`. Every codon gets at least one test whose name
   carries the ID: `test_G3_4_...`. Until the test exists the plan writes its name plainly after "planned:"; the
   change that adds the test writes it in `code` form. `tests/test_strand.py` refuses a test the plan names in
   `code` form that does not exist, and a codon test the plan does not name.
3. **Build genes in the order of Part 8.** A gene starts only when the genes it depends on pass.
4. **Python 3.9 or newer, standard library only,** for the tool (3.9 is the python3 of Apple's developer tools, the
   floor on a Mac). Tests use the standard `unittest`. The page is one HTML file with its script inline: no
   download, no package, no build step. Optional helpers are used only when the person already has them (Part 10).
5. **Never invent a field, command, flag or path** that is not in this plan. Need one: change the plan first.
6. **Dumb tool, smart agent.** The tool reads and reports facts in plain lines and files; the agent, guided by the
   skill, lays them out and explains them to the person. The tool never guesses on the person's behalf.
7. **Never read, print, log or pass a secret.** The tool does not open login files, key folders, keychains,
   another program's credentials, a process's environment or its command line.
8. **Check Part 7 before writing the code that leans on it,** and write what was seen in `docs/CONTRACTS.md` with
   the date, the version and the machine kind.
9. **Do not grow the product.** It shows one machine: what it has, what runs on it, what it costs. It is not a
   process manager, a virus scanner, a console for many machines or a tuning tool. Ideas go to Part 11 or `TODO.md`.

---

## Part 1. The organism on one page

### The want

Restated from what the person who asked for it said:

1. A person points any AI agent at this skill. The agent looks at what THIS machine has and what runs on it, and
   builds that person a dashboard of it: a few lines under the terminal, and a page in a browser tab they can keep
   open on another screen. Nobody fits someone else's dashboard to their machine.
2. Everything that can be measured is listed. The person decides what matters to them, not the tool.
3. The key figures are bars, coloured green, yellow and red: context, the week's use, time to the next reset, the
   plan, CPU, cores, GPU, memory, swap, disks. Temperatures matter most.
4. Cost: since the first day, at API rates, per day and per month on average, the start date and the age.
5. No blank spots: a row is shown only where this machine answered it.
6. It works for any agent harness: where no reader for that harness exists, the page says so in words and still
   shows the machine.
7. The person changes it by telling their agent.
8. People who install it find out what is burning their compute that they did not know about: programs with no
   window, terminals nobody is looking at, servers left listening, jobs on a timer.

### The shape

One collector reads the machine and writes one snapshot file. Views only read that file: a terminal command, a
page on this machine's own loopback address, and in Claude Code a band above the prompt and a docked pane drawn by
the skill's mod. A profile written at setup says which rows this machine answers. A layout file says what the
person wants first, hidden or in other units; the agent edits it when the person asks.

### What it is not

It ends nothing, restarts nothing, cleans nothing and changes no setting of the machine (INV1). It is not a virus
scanner and never reads as one (INV6). It sends nothing anywhere (INV5).

---

## Part 2. Words used in this plan

- **Read**: one question the collector asks the machine (a file, a program's answer). Every read has three answers:
  a value, not present, could not be read (INV8).
- **Row**: one thing a person sees, made of one or more reads.
- **Panel**: a group of rows under one heading: Machine, Heat, Burning now, Agents, Fuel and money (Health and the
  person's own panels come later).
- **Snapshot**: the collector's one file: every row's answer and how old it is.
- **Profile**: the list of rows THIS machine answers, written at setup and again on the person's word.
- **Layout**: the person's order, hidden rows, sizes and units; the only file the agent edits.
- **Program name**: what the system names a running program (on Linux `comm`, or the program file's name when
  `comm` is cut at 15 bytes); never the command line.

---

## Part 3. Invariants that are never broken

| ID | Invariant | Tests (a source scan is a floor: the row claims no more than these hold) |
|---|---|---|
| INV1 | READ ONLY. No code ends, signals, restarts, renices or cleans a process, and changes no setting, file or service of the machine or of another program. No button or line of the page acts on the machine. The tool says in words what a person can ask their agent. | `test_G10_2_the_mod_starts_only_the_collector_by_one_fixed_line`, `test_G10_5_every_write_of_the_mod_is_under_the_state_folder`, `test_G10_16_the_mod_registers_one_command_whose_handler_starts_nothing_and_writes_nothing`, `test_INV1_no_code_ends_signals_or_renices_a_process_and_every_write_is_in_the_state_folders_writers` |
| INV2 | Program names, never command lines or environments. Of a process's open files the tool reads only the socket entries of the person's own processes, to name a listening server; no path of an open file is kept, logged or shown. | `test_G5_7_no_command_line_environment_or_open_file_is_ever_opened`, `test_G6_4_the_own_read_never_opens_a_processs_arguments_or_environment`, `test_G5_3_the_marker_of_an_open_file_reaches_no_snapshot_counter_log_or_error` |
| INV3 | Another account's processes are counted by program name; nothing else of them is read or shown. | `test_G5_6_another_accounts_processes_are_counted_by_name_and_nothing_else_is_read`, `test_G5_3_ports_and_scopes_the_persons_own_named_and_another_accounts_counted` |
| INV4 | A browser is its processes' CPU and memory. Tab titles, addresses and history are never read. | `test_INV4_no_read_names_a_browsers_profile` |
| INV5 | Nothing leaves the machine. The page listens on the loopback address only, on demand, and answers only requests that name the loopback address as their host. No network call is made by the tool. | `test_G10_4_the_mod_calls_no_network`, `test_G9_1_a_host_that_is_not_the_loopback_gets_nothing`, `test_G9_2_the_server_listens_on_the_loopback_address_only`, `test_INV5_the_tool_opens_no_connection_but_its_own_pages_check_on_the_loopback_address` |
| INV6 | A health or security row names the program whose answer it shows and quotes its words. No line says "safe", "clean", "protected", "no issues", "zombie", "rogue" or "malware" unless the system's own tool used that word. "Could not be read" is an answer of its own. | `test_INV6_no_drawn_line_says_safe_clean_protected_or_the_like` |
| INV7 | No account email is shown unless the person switches it on in the layout. | `test_G7_1_a_planted_account_file_leaves_only_plan_and_start` |
| INV8 | Three answers per read. An error is never an absence: "could not be read" is never shown as zero, empty, off or "none". | `test_G1_1_every_read_has_three_answers`, `test_G8_4_could_not_be_read_is_drawn_in_words_and_not_present_is_not_laid_out`, `test_G3_4_busy_needs_two_readings_and_never_shows_a_made_up_zero`, `test_G4_1_a_sensor_that_refuses_is_could_not_be_read_never_zero` |
| INV9 | A view never collects. The views read the snapshot only, so a view that is cut off at any moment leaves nothing behind (the status line rule). | none yet |
| INV10 | 0.1.0 holds no code that reads, writes or wraps Claude Code's `statusLine` setting (the maintainer's ruling of 2026-11-28: under the terminal is a mod). It comes back only if a later release wants a status line segment, and then only on the maintainer's ruling. | `test_INV10_no_code_names_claude_codes_status_line_setting` |
| INV11 | Standard library only. An optional helper is used only when already on the machine, by its own name on the PATH; nothing LGPL, GPL or MPL is bundled or required. | `test_INV11_every_import_is_on_the_written_out_list_of_the_standard_library` |
| INV12 | Running where you cannot see it is a list of facts with their numbers, never a verdict: a hidden program may be exactly what its owner wants. | `test_G8_7_facts_not_verdicts` |
| INV13 | The skill never writes Claude Code's own files: not the home's `.claude.json` (first-run choices, theme, a folder's trust), not its settings. Presetting first-run choices was a trial's tool on a lab account only and appears in no setup, no line given to a person or an agent. | `test_G10_7_the_skill_says_trust_once_and_never_writes_it`, `test_INV13_no_code_names_claude_codes_own_settings_or_login_files` |

---

### What 0.1.0 fixes forever (G2.12)

What a release does beside a newer version cannot be changed after it is released, so these are fixed from 0.1.0 on;
`test_G2_12_what_0_1_0_fixes_forever_is_pinned` holds each one that is a value in the code, and its failure says that a
change there changes what an already released version relies on:

- the state folder's place (`~/.local/share/windstorm-machine-dashboard`, or under `$XDG_DATA_HOME`; on a Mac
  `~/Library/Application Support/windstorm-machine-dashboard`);
- the lock: `collector.lock`, a regular file taken with `flock`, holding the running run's process number;
- `snapshot.json`, with `tool`, `version`, `format` and `at`, written at every run by every later version, its format
  number rising whenever a 0.1.0 show or page could not draw it rightly (an older show and an older page draw a known
  format as it is);
- `views.json`, with `tool`, `version`, `format` and `at`, its format number rising whenever a 0.1.0 mod could not
  draw it rightly;
- `page.json`'s name, and that a page writes it only while it carries that start's own key (G9.8);
- the exit codes and what each means: 3 refused, 4 busy, 5 taken off, 6 a newer version at work, 7 below Python's
  floor;
- the version's form and order (dotted whole numbers, at most 32 characters, compared number by number, a prefix
  older);
- that a later version at work renews its snapshot well inside two minutes;
- the index's form: `usage-N.json`, `usage-ids-N` (a real folder of 16-hex names), `usage-answer-N.json`, with any
  number N the tool's own; and the pair of today's number, 2, with the thresholds the pinned price table gives
  under it: other thresholds need a new number.

The rules a later version keeps, written now so a later release starts from them:

- a version whose index an earlier release would count anew (another format, or other thresholds) keeps it under a
  new number, and never removes the older numbers' files (only uninstall removes them);
- every other file in the folder is one version's own: a later version that changes a file's shape uses a new name;
- a mod starts its collector whenever the views were written by an OLDER version, or by none, fresh or not, and a
  collector calls only its own version's snapshot fresh (otherwise an older session's timer would hold the folder);
  built from 0.1.0 on, and held by G2.12's tests;
- the newer check comes after the folder check and reads only the head fields, whatever the snapshot's format.

## Part 4. Architecture

```
          setup (once, and on the person's word)
               |
               v
   +-----------------------+      profile.json: rows this machine answers,
   |  look  (G1)           |----> and what could not be read and why
   +-----------------------+
               |
   +-----------------------+      snapshot.json: every row's answer and age,
   |  collect  (G2)        |----> written whole under another name, then renamed
   |  run on demand by a   |
   |  view, at most one at |
   |  a time, never by the |
   |  status line          |
   +-----------------------+
        ^           |
        | ask       | read only
   +----+-----+ +---+---------------+ +---------------------------+
   | show (G8) | | page (G9)         | | mod: band + pane (G10)    |
   | terminal  | | 127.0.0.1, on     | | Claude Code only; reads   |
   | 1 line /  | | demand; one HTML  | | the snapshot on its own   |
   | compact / | | file              | | timer; starts the         |
   | full      | |                   | | collector when the        |
   |           | |                   | | snapshot is old; writes   |
   |           | |                   | | the session's usage       |
   +-----------+ +-------------------+ +---------------------------+
                     layout.json (G11): the person's order, hidden rows, units
```

- **Where things live.** One folder of the skill's own under the person's home (the system's data folder for the
  person: `~/.local/share/windstorm-machine-dashboard` on Linux, `~/Library/Application Support/...` on a Mac),
  holding profile, snapshot, layout and a bounded log. Setup records what it made; uninstall leaves the home as
  setup found it.
- **Slow reads are cached** with their age (a drive's temperature is a command to the drive: one reader, at most
  every two minutes). The snapshot carries the age of every value; a value older than its limit is shown as old.
- **Who runs the collector.** The view that needs a fresh snapshot starts one run of it: the page and the
  terminal command wait at most a short bound (G2.5); the mod starts it by one fixed line and never waits (G10.2).
  The collector's own lock and its freshness check keep it to one run per interval for the whole machine, however
  many views and sessions ask (G2.4, G2.7). No timer, no service, no boot job in 0.1.0: a background job would be
  a setup and uninstall object, and it is the maintainer's ruling.

---

## Part 5. The genes

Panels 1 to 5 below hold the rows read on 2026-11-28 (the panel list sent to the maintainer and read by the
maintainer that day).

### G1 Look at this machine

`look` asks every read once and writes the profile: the rows that answered, and for each read that did not, which of
the two other answers and why. `look --unreadable` prints that second list.

| Codon | Claim | Test |
|---|---|---|
| G1.1 | Every read returns exactly one of three answers: a value, not present (the file, the program or the device is not there), or could not be read (it is there and did not answer: refused, cut short, timed out, not the format), with the reason in words that carry no value the tool did not write. | `test_G1_1_every_read_has_three_answers` |
| G1.2 | A missing file is "not present", never "could not be read"; a file that is there and cannot be opened, is empty where its format has no empty form, or is not the format, is "could not be read". | `test_G1_2_missing_is_not_unreadable` |
| G1.3 | The profile lists each row with its answer at `look`; a view lays out only the rows whose answer was a value, so no box is ever empty. | planned: test_G1_3_only_rows_that_answered_are_laid_out |
| G1.4 | `look --unreadable` prints every row that could not be read, with why, and every row not present, with what was looked for; it prints no command a person must type. | planned: test_G1_4_look_unreadable_lists_the_other_two_answers |
| G1.5 | `look` changes nothing: it makes no folder and no file unless `setup` called it; run alone it prints and writes nothing to disk. | planned: test_G1_5_look_alone_writes_nothing |
| G1.6 | Every read goes through one function that takes the machine's root as an argument, so a test hands the tool a planted machine and the real one is never read by a test. | `test_G1_6_every_read_takes_the_root_it_is_handed` |
| G1.7 | A program the tool asks (an optional helper, the service manager) is run with the person's own environment and LC_ALL=C.UTF-8 with LANGUAGE taken out, for that call only; its answer is read from its standard output alone; a read that hangs on its words names the program and the version seen in the repo's list of phrases. A helper is started only with one of the argument lists written in the tool for it (crontab: the listing alone; nvidia-smi: its two queries), with its standard input closed; any other list, or none, starts nothing and is said in one line (row D39). | `test_G1_7_a_helper_runs_with_the_persons_environment_and_one_locale`, `test_G1_7_the_tool_holds_each_helpers_lists_and_every_call_names_one`, `test_G1_7_any_other_list_starts_nothing`, `test_G1_7_a_helper_is_started_with_its_list_and_its_input_closed` |
| G1.8 | A file is read up to 1 MiB; a longer one is could not be read, saying so, never parsed as if its first part were all of it. | `test_G1_8_a_file_longer_than_the_cap_is_could_not_be_read_never_cut` |

### G2 The collector and its snapshot

One run reads every row in the profile and writes the snapshot whole (another name, then a rename). A rate is the
difference between this run's counters and those an earlier run kept, at least three seconds older. A cut run leaves only a temporary file that the next run clears.

| Codon | Claim | Test |
|---|---|---|
| G2.1 | The snapshot is written whole under a temporary name and then renamed; a run cut at any write leaves either the old snapshot or the new one, and a temporary file the next run clears. | `test_G2_1_a_cut_run_leaves_a_whole_snapshot` |
| G2.2 | Every value in the snapshot carries the time it was read, and the snapshot its format number; a view shows a value older than its limit as old, with its age. | `test_G2_2_every_value_carries_its_age` |
| G2.3 | A rate (CPU busy, disk and network throughput) is a difference of two readings at least three seconds apart, kept by the collector from run to run; with one reading, or two too close, it could not be read and says why, never a number. Readings kept more than ten minutes make no rate. | `test_G2_3_a_rate_needs_a_window_of_three_seconds`, `test_G2_3_the_collector_keeps_counters_across_runs_for_a_window_of_three_seconds` |
| G2.4 | At most one collector runs at a time: the system's own file lock (`flock`), which the kernel frees when a run ends however it ends, so a lock is never left stale; the lock file names the running process, and a run that finds a number there from a run that ended early says so in the log. | `test_G2_4_one_collector_at_a_time` |
| G2.5 | A view that wants a fresh snapshot starts one collector run and waits at most two seconds; past that it shows the snapshot it has, with its age. | planned: test_G2_5_a_view_waits_at_most_two_seconds |
| G2.7 | A run asked for while the snapshot is younger than the interval does nothing and says so in one word; with the lock (G2.4) the collector runs at most once per interval for the whole machine, however many sessions' mods ask. A snapshot from the future (a clock set back) is not fresh. | `test_G2_7_a_fresh_snapshot_starts_no_run` |
| G2.8 | The state folder is mode 700, made so again on every run, and every file in it is written 600: the snapshot, the kept counters, the lock and the log (with G9.1). | `test_G2_8_the_state_folder_is_700_and_its_files_600` |
| G2.9 | A read that raises is its own row's could not be read, named by the error's class only (an error's text can carry a path); every other row lands and the snapshot is written. A field a reader converts is checked first. The test makes every function of the tool raise in turn, all but its own folder and file work, which it names, so a read added outside the fence turns it red. | `test_G2_9_a_read_that_raises_is_its_own_rows_answer_and_the_rest_land` |
| G2.10 | A state folder that is not the person's own, whose owner could not be read, or that could not be made (a parent that refuses, a file where the folder should be) is refused: the collector says so in one line, with the error's class where it could not be made, exits 1 and writes nothing. The lock and the log are opened without following a link; a link planted in their place keeps its target's bytes. | `test_G2_10_a_state_folder_that_is_not_the_persons_is_refused_and_nothing_is_written`, `test_G2_10_a_state_folder_that_cannot_be_made_is_refused_with_its_class`, `test_G2_10_a_lock_or_a_log_that_is_a_link_is_never_followed` |
| G2.11 | Only another run holding the lock is "busy"; any other error taking the lock is said as "unlocked" with the error's class in the log, and nothing is read (on a file system with no locks "busy" would be said for ever). | `test_G2_11_only_another_run_is_busy_and_any_other_lock_error_is_said` |
| G2.12 | Two versions, one state folder (the maintainer's ruling of 2026-11-29). A version is a dotted run of whole numbers of any length, compared number by number, a prefix being older (0.1.0 < 0.1.0.1 < 0.1.1); anything else is no version and never newer. After the folder check and before anything is opened or written (also under --now), the collector reads the snapshot's head fields only (tool, version, at, whatever its format): written by a newer version less than two minutes ago and not in the future, the run makes nothing and writes nothing (no lock opened, no log line, no litter cleared), and its word is "newer", exit 6, a numbered block printed last: what was read (version B wrote here N ago; this copy is version A), restart this session to see it, and if a restart changes nothing, A is the version installed and its rows come back by themselves a few minutes after the last session on B ends. The same check runs again under the lock before the run's process number is written, so two runs that start together end the same way. A newer snapshot older than two minutes is taken over; the newer version at work never stands down to an older one. The index's files carry its number in their names (usage-2.json, usage-ids-2, usage-answer-2.json), so two versions in turns each keep their own and count the history once per version. The mod draws views of a format it knows whatever their version, with the usual age words; exit 6 makes no mark and counts no failure (never the not-updating words) and waits by its own count up to the five-minute cap; only where the format is unknown it draws one whole line of what was read: this session's dashboard is version A, version B is in use on this machine, restart this session to see it, in shorter whole forms. An older show draws a known format and prints the block for an unknown one, exit 6 both; an older page serves a known format as it is and, for an unknown one, its own answer naming the two versions, and keeps asking. views.json carries the version. A snapshot is fresh only for the version that wrote it: an older version's, or one whose version is no version (a text of more than 32 characters included, so one planted file never ends every later run), is written over at once; the mod starts its collector beside views of an older version, or of no version, whatever their age, comparing versions in the collector's order; so an older session's timer never holds a newer version out, whatever their phase. Every exit 6 says why, the block last: an older show beside a newer snapshot of a known format draws it and then prints the block; an older page's program beside a newer version at work starts nothing (nothing listens, page.json untouched) and prints the block; an older page already running, for an unknown format, says to end its program and ask for the page again in a session started since the update. Named limit: while any session on a newer version stays open, that version keeps the folder, also after a release was taken back; a faulty release is cured by a higher number, which takes the folder (row D54). | `test_G2_12_two_versions_in_turns_never_count_the_history_anew_after_their_first_catch_up`, `test_G2_12_an_older_page_serves_a_known_format_and_its_own_answer_for_an_unknown_one`, `test_G2_12_a_newer_version_at_work_is_no_failure_no_mark_and_its_wait_reaches_the_cap`, `test_G2_12_the_newer_line_says_what_was_read_in_whole_forms`, `test_G2_12_rows_of_a_known_format_are_drawn_whoever_wrote_them_and_the_line_only_for_an_unknown_one`, `test_G2_12_one_version_in_the_tool_the_mod_and_the_manifest`, `test_G2_12_a_version_is_dotted_numbers_of_any_length_and_a_prefix_is_older`, `test_G2_12_the_older_writes_nothing_while_the_newer_is_at_work_and_takes_over_after_stale_s`, `test_G2_12_a_snapshot_that_is_not_a_newer_versions_at_work_holds_nothing`, `test_G2_12_two_runs_together_end_the_same_way_through_the_check_under_the_lock`, `test_G2_12_the_newer_word_is_a_numbered_block_and_its_exit_is_6`, `test_G2_12_an_older_show_draws_a_known_format_and_says_the_block_for_an_unknown_one`, `test_G2_12_the_snapshot_carries_the_scripts_own_version`, `test_G2_12_the_newer_asking_one_second_after_the_olders_write_writes`, `test_G2_12_two_timers_in_phase_end_with_the_newer_holding_from_its_first_look`, `test_G2_12_a_snapshot_whose_version_is_no_version_is_never_fresh`, `test_G2_12_a_version_past_32_characters_is_no_version_and_never_ends_a_run`, `test_G2_12_the_mods_order_of_versions_is_the_collectors`, `test_G2_12_fresh_rows_of_an_older_version_make_a_start_due`, `test_G2_12_an_older_page_beside_a_newer_at_work_starts_nothing_and_says_why`, `test_G2_12_what_0_1_0_fixes_forever_is_pinned` |
| G2.6 | One run of the collector on the stock machine of Part 9 takes under one second of CPU and holds no core for more than a second. Seen once, 2026-11-28, on a stock Ubuntu 24.04.5 guest (4 vCPU): about 0.03 s of CPU per run, the reads 0.002 s. | planned: test_G2_6_one_run_costs_under_a_second_of_cpu |

### G3 Machine · G4 Heat · G5 Burning now · G6 Agents · G7 Fuel and money

One gene per panel, one codon per row of the panel list. Each row says its reads on Linux and on a Mac and is
coloured against the part's own limit where the part reports one, and against named fixed bands otherwise. The
panel list of 2026-11-28 is the base for panels 1 to 5 (the maintainer's reading of it that day). The codons:

| Codon | Claim | Test |
|---|---|---|
| G4.1 | Every temperature the hardware monitors report, each with the limits that part reports of its own (max, crit, emergency; a limit of 0 is none); drives are left to G4.4; a sensor that refuses its read could not be read, never zero. | `test_G4_1_every_temperature_with_its_own_limits_and_drives_left_out`, `test_G4_1_a_sensor_that_refuses_is_could_not_be_read_never_zero` |
| G4.2 | The firmware's thermal zones, each with its temperature and the critical, hot and passive trip points it names. | `test_G4_2_thermal_zones_with_the_trip_points_they_name` |
| G4.3 | A part is banded against its own limit (ok, warm within 10 degrees of it, hot at it, critical at its crit); only a part that reports no limit gets our fixed bands (warm from 70, hot from 85), and the row says the bands are ours. | `test_G4_3_a_part_is_banded_against_its_own_limit_and_ours_only_where_it_has_none` |
| G4.4 | A read that is a command to a device (a drive's temperature, its health) is made by one reader at a time, at most every two minutes; every view shows the saved value with its age (row D10). On Linux the NVMe and SATA drive monitors (`nvme`, `drivetemp`) are such reads; inside two minutes the drive is not asked at all. | `test_G4_4_a_device_command_has_one_reader_and_a_two_minute_cache` |
| G4.6 | Every fan the hardware monitors report, in rpm, and as a share of its own range where it names one; a cooling device that is not a fan is not shown as one. | `test_G4_6_fans_in_rpm_and_as_a_share_of_their_own_range` |
| G4.7 | Throttling is the CPU's own count of throttling events between two runs: throttled since the last run, or not; one reading, or counts that went back, could not be read; where the CPU keeps no counts, not present. Heat is a panel of its own in the snapshot. | `test_G4_7_throttling_since_the_last_run_from_the_cpus_own_counts`, `test_G4_7_the_collector_puts_heat_in_its_own_panel` |
| G5.1 | A program's name is the system's own short name, and the program file's name only where the short name was cut at its 15-byte limit and the file's name begins with it, so a program file named by its version never names the program (row D9). | `test_G5_1_a_program_is_named_by_its_short_name` |
| G5.4 | The person's own processes, grouped by program name, the busiest first: how many, CPU now (from two readings at least three seconds apart; none with fewer), CPU since start, memory, the oldest one's age, how many have a terminal; and, as facts with their numbers, never verdicts: how many ran a day or more with no terminal, how many were left running by what started them (their parent is the init system and they are no service), and how many entries the kernel itself marks a zombie. The collector keeps each process's ticks for the next run. | `test_G5_4_programs_grouped_with_their_cpu_memory_age_and_terminal`, `test_G5_4_running_where_you_cannot_see_it_is_facts_with_their_numbers`, `test_G5_4_the_collector_keeps_ticks_and_says_cpu_now_on_the_next_run` |
| G5.5 | Who started a process is read from its control group: a service, your services, a login session, an app, a container, a virtual machine, or other. | `test_G5_5_who_started_it_from_its_control_group` |
| G5.6 | Another account's processes are counted by program name, with the number of accounts; of them only the Name and Uid lines of their status file are read (INV3). | `test_G5_6_another_accounts_processes_are_counted_by_name_and_nothing_else_is_read` |
| G5.7 | The process read opens no process's command line, environment, open-files folder, memory maps, working folder or I/O counts (INV2; G5.3 alone lists the open-files folder, of the person's own processes); a planted secret in each is in no snapshot and no kept counter. | `test_G5_7_no_command_line_environment_or_open_file_is_ever_opened` |
| G5.2 | On Linux, a job on a schedule shows its schedule and its program's name, never its line (row D24): the system's (root's lines in `/etc/crontab` and `/etc/cron.d`, the `cron.hourly` to `cron.monthly` folders, the enabled system timers), the person's own (their lines there, their enabled user timers, their crontab through `crontab -l`, the only way a person can read their own), and another account's as a count. A crontab line and a service's start line are command lines: read for the program's name and dropped in the function that read them; an environment line is never read past its name. The program is the one the line starts, past a step that only tests, sets or moves (test, `[`, cd, `.`, an assignment, `command -v`) and past a program that starts another (nice, ionice, nohup, timeout, flock, env, exec); a line with more steps says how many. A timer is found by its name in the unit folders under the root it is handed, never by following its link. A line that is neither a job nor a setting is counted, never dropped silently. Read at most once a minute; inside the minute the saved read answers with the time it was made. The person's crontab is asked at most once an hour, and once by `look`, and its rows are shown with their age: reading the table makes the system's cron program write one line to the system log each time (seen once, on Ubuntu 24.04) (row D39). A crontab that fails is said by its kind only. Nothing is claimed for a Mac. | `test_G5_2_a_jobs_line_is_dropped_at_the_read`, `test_G5_2_the_collector_puts_jobs_in_burning_now_and_no_line_anywhere`, `test_G5_2_a_program_is_named_past_tests_wrappers_and_assignments`, `test_G5_2_jobs_are_read_at_most_once_a_minute`, `test_G5_2_your_crontab_is_asked_at_most_hourly_and_shown_with_its_age`, `test_G5_2_a_crontab_that_fails_is_said_by_its_kind_only`, `test_G5_2_a_timer_link_is_never_followed_to_the_machine`, `test_G5_2_nothing_planted_is_no_job_at_all` |
| G5.3 | On Linux, a listening TCP server shows its port and its scope (loopback, all interfaces, one address) from the system's socket tables; with no tables, not present. The person's own servers show their program's name, found from the socket entries among the open-file links of the person's own processes, because the system gives no other way to tie a socket to its program. That folder is listed only when the tables hold a listening socket of the person's own, at most once a minute, within one second; a link that is not a socket's is dropped in the statement that read it, only the socket's number is kept, and nothing else of a process is opened. Past the limit a server reads "program not named in time"; one no process of the person's could be tied to reads "program could not be named"; inside the minute a new one reads "program not named yet". Another account's listening servers are a count, and nothing of their processes but the status file is opened. An error while naming is said by its class only. Nothing is claimed for a Mac (rows D25, D38, INV2). | `test_G5_3_ports_and_scopes_the_persons_own_named_and_another_accounts_counted`, `test_G5_3_with_no_listening_socket_of_the_persons_no_fd_folder_is_opened`, `test_G5_3_a_refused_fd_folder_says_could_not_be_named_never_left_out`, `test_G5_3_past_the_time_limit_the_rest_read_not_named_in_time`, `test_G5_3_names_are_looked_for_at_most_once_a_minute`, `test_G5_3_the_marker_of_an_open_file_reaches_no_snapshot_counter_log_or_error`, `test_G5_3_an_error_while_naming_is_said_by_its_class_only`, `test_G5_3_no_table_is_not_present` |
| G3.9 | Each GPU's busy share, memory, temperature, power, fan and clock: NVIDIA's from `nvidia-smi`, the driver's own tool, only when it is on the PATH, with fixed arguments and a 3 s limit; AMD's and Intel's from the kernel's own files. The row names the source that answered. Its temperature limits are the tool's own, absolute where the driver gives degrees, or the newer driver's T.Limit figures, never converted by us; asked at most hourly. A tool that fails is could not be read in its own words; a card the kernel sees is still listed. | `test_G3_9_nvidia_gpus_from_the_drivers_own_tool_with_their_own_limits`, `test_G3_9_the_limits_are_asked_at_most_hourly`, `test_G3_9_a_failing_tool_is_could_not_be_read_in_its_own_words`, `test_G3_9_a_tool_that_does_not_answer_is_stopped_at_its_time_limit`, `test_G3_9_amd_and_intel_gpus_from_the_kernels_own_files` |
| G3.10 | A file system whose type is on the tool's list of network types (NFS, SMB, SSHFS, 9P and the like) is listed and never measured, so a share of a listed type whose server is gone cannot hold a run (a read blocked inside the system cannot be stopped by a time limit); it reads "network share, not measured". An automount point is never asked for its size. The limit, in plain words: a file system whose type is not on the list and that stops answering holds the run until it answers; later runs answer busy, and every view shows the snapshot with its age. | `test_G3_10_a_network_share_is_listed_and_never_measured` |
| G3.1 | On Linux the split of performance and efficiency cores may answer "could not be read" in 0.1.0; it is never guessed from the core count. | `test_G3_1_no_core_split_is_guessed` |
| G3.2 | The machine says what it is: system, kernel, maker, model, a kind from the SMBIOS chassis number (never guessed where there is none), and whether it runs under a hypervisor by the CPU's own flag. No serial number or id of the machine is read. Uptime in seconds. | `test_G3_2_the_machine_says_what_it_is_and_never_its_serial`, `test_G3_2_a_virtual_machine_says_so_from_the_cpus_own_flag` |
| G3.3 | The CPU names each model once and counts the logical CPUs the system lists. | `test_G3_3_the_cpu_names_its_model_once_and_counts_logical_cpus` |
| G3.4 | CPU busy, total and per core, comes from two readings the collector keeps from run to run, so no read sleeps; with one reading, or counters that went backwards, it could not be read, never zero. Load is the system's three averages. | `test_G3_4_busy_needs_two_readings_and_never_shows_a_made_up_zero`, `test_G3_4_load_is_three_numbers` |
| G3.5 | Memory and swap in bytes, used being total less what the kernel calls available; pressure is the kernel's own 10 second figure, not present where the kernel has none. | `test_G3_5_memory_and_swap_in_bytes`, `test_G3_5_pressure_is_not_present_where_the_kernel_has_none` |
| G3.6 | Each real file system once, by its own name (escapes undone), sized; a mount the system will not measure could not be read, never empty. Drives say whether they spin; a virtual machine's drive says virtual. Disk rates need two readings and leave out what went backwards. | `test_G3_6_each_real_file_system_once_with_its_own_name`, `test_G3_6_drives_say_spinning_or_not_and_a_virtual_drive_says_virtual`, `test_G3_6_disk_rates_need_two_readings_and_skip_what_went_backwards` |
| G3.7 | The links a person would call theirs (not loopback, bridges, containers' or virtual machines' links): state, speed where reported, Wi-Fi or not; the Wi-Fi network's name is never read. Rates as for disks. | `test_G3_7_links_a_person_would_call_theirs_and_never_the_wifi_name`, `test_G3_7_link_rates` |
| G3.8 | Power: the machine's own batteries (not a mouse's), percent, charging, health as full charge of design, cycles; mains on or off. A desktop with neither has no power row. | `test_G3_8_a_desktop_with_no_battery_has_no_power_row`, `test_G3_8_a_laptops_battery_and_not_a_mouses` |
| G4.5 | Mac temperatures come only from macmon, when the person already has it. The tool never reads Apple's private sensor interface and never installs a helper. Without macmon, Heat on a Mac shows the system's own thermal state and one line that names macmon as the person's own choice, saying "its own page says it needs no admin rights" until it is seen on a Mac (row D23). | planned: test_G4_5_a_mac_without_macmon_shows_the_thermal_state_and_one_line |
| G6.1 | Where Windstorm Tardigrade is set up, panel 4's Claude Code rows come from the copy Tardigrade's own setup installed, at the path its README names (`~/.local/share/windstorm-tardigrade/tardigrade.py`), never from a plugin cache folder (Claude Code removes an old cache folder some time after an update, so that path is no contract). Where the plugin is there and its setup never ran, the tool's own read answers and says so. The copy is run as `python3 -I tardigrade.py census --json` and nothing else (never `--save`, never another command), at most once a minute (on a stock guest with ten sessions one census run cost about as much as one and a third of the collector's own runs, seen once at fea1556 on 2026-11-28: about 0.2% of one core at this pace), with a 10 second limit, its input closed. A slow or failed call is "could not be read", and the last good answer is shown with its age (row D26). | `test_G6_1_the_census_is_called_one_way_with_a_time_limit`, `test_G6_1_a_slow_or_failed_census_is_could_not_be_read_and_the_last_good_answer_shows_its_age`, `test_G6_1_only_the_copy_tardigrades_setup_installed_is_called` |
| G6.2 | From the census the collector takes named fields only (name, status, window or not, folder, start time, last change, session id, and the counts) and drops the rest at the read: the account label, the carried environment's names and the login token's fingerprint never reach the snapshot, a log or a view (row D27). The session id is kept because it names the session's transcript (G7.4); it is drawn nowhere: not in the band, the pane or the page. | `test_G6_2_a_planted_census_leaves_no_account_or_token_field_in_the_snapshot`, `test_G6_2_the_session_id_is_kept_for_the_transcripts_and_drawn_nowhere` |
| G6.3 | The census has no format number, so Tardigrade's version is read first, from its copy's own `VERSION = "..."` line as text, never by running it; a missing field or an unknown shape is "could not be read", never a guess. Then the tool's own narrower read answers, and the panel says which one answered (row D28). | `test_G6_3_an_unknown_census_shape_falls_to_the_own_read_and_says_so` |
| G6.4 | Where Tardigrade is not set up, or its census could not be read, the dashboard's own narrower read answers: the person's own processes that Tardigrade's census counts as Claude Code (program name `claude`, or a name made of a version number), each with the named fields (name, status, folder, start, last change, session id) of the file Claude Code keeps beside it, `sessions/<pid>.json` in its folder; of that folder only the files of the person's own running processes are opened, every other file passed over by name. A process with no such file is counted; whether a session has a window, and whether it waits on the person, are not read without Tardigrade, and the full size says so (the word it once counted, "waiting", was carried by no session file read so far, and no file was yet read at a question, 2026-11-28); another account's are a count by program name. A process's arguments and environment are never opened. That file's format is Claude Code's own: its sighting is the ten unsigned sessions of the mod's trial, and the README names the oldest version seen (row D41). | `test_G6_4_the_own_read_takes_named_fields_of_the_persons_own_sessions`, `test_G6_4_the_own_read_never_opens_a_processs_arguments_or_environment`, `test_G6_4_of_the_sessions_folder_only_the_persons_own_processes_files_are_opened` |
| G6.5 | Panel 4's views say the count of Claude Code sessions, how many wait on the person, have no window or are down, and which read answered ("by Windstorm Tardigrade <version>" or "by the dashboard's own read"); the full size adds each session's folder, the sessions that are down, why the census did not answer, and the census's age when it is old (row D42). | `test_G6_5_the_views_say_the_sessions_and_who_answered`, `test_G6_5_the_own_read_says_what_it_cannot_read` |
| G7.1 | From Claude Code's own account file the collector takes the plan's name and the first-start time and nothing else; the email in the same object never enters the snapshot unless the person switched it on (row D29, INV7). Each of the two has its own three answers (no account signed in is not present, never a blank plan); the file is read again only when its size or time changed, and at most every 5 minutes, up to 32 MiB (it keeps every folder's history); between, a small file in the state folder holds the two and nothing else, and a read that failed is kept and believed for 5 minutes at most, never by the file's size and time alone (a refused read may be put right with the same size and time); a value stands while the size and time are the same. The snapshot carries them under panel 5's `account`; no view draws them before the cost's words are ruled. | `test_G7_1_a_planted_account_file_leaves_only_plan_and_start`, `test_G7_1_each_of_the_two_has_three_answers`, `test_G7_1_the_file_is_read_again_only_when_it_changed_and_at_most_every_five_minutes` |
| G7.2 | From a transcript the collector takes the usage numbers, the model's name and the time; no message text enters the index (row D30). | `test_G7_2_a_planted_transcripts_marked_text_is_not_in_the_index` |
| G7.3 | The tool never reads a login token, a key or a login file's secret. A figure that needs one (such as the Fable quota left) is said in words: "not readable without your login token; this tool does not read it" (row D31). | `test_G7_3_no_read_opens_a_secret_file` |
| G7.4 | The collector reads the person's Claude Code transcripts (`~/.claude/projects/<project>/<session>.jsonl` and the subagents' files below them) as numbers: per local day and model the input, output, cache-write and cache-read tokens; per session its model, its last context in tokens (input + cache write + cache read of its last reply) and the time. Only a line that names a reply's usage is parsed; one that names it and does not parse is passed over and counted, and so is a line longer than 8 MiB. A reply Claude Code writes as several lines, or that sits in two files of one project folder (a subagent's file, a history carried into a new file), is counted once, by its id kept only as a hash in that folder's id file. A subagent's numbers count in the day, never in a session's context. Between looks the last answer stands, read from a small file; the index is read only at a look. Once caught up a look comes at most every 30 s; while history waits every collector run looks. A look reads only what was added since the last, whole lines only, newest transcripts first, within 0.25 s of reading, 64 MiB and 100 project folders, and says how many bytes wait. A half-written last line waits. A transcript is known by its name and its first 4 KiB, so the same bytes under a new file number (a home restored or moved) are not counted again; a transcript shorter than what was read, or whose first bytes changed, sends its folder to be counted again, and what was counted from a file no longer on disk stays counted, its numbers and its ids kept. A transcript nothing was read from yet (new, empty when seen, or waiting in a recount under way) is only a file not yet read, never a reason to count its folder again; a file counted again gets a new number, and a folder's ids are kept only for numbers the index still holds, so a first catch-up and a recount larger than one look go on from where they were and end. An index that is gone, or there and not JSON, means nothing is counted yet: the folders' id files go before anything is read (only names of the tool's own form, 16 hex characters, regular files, in a real folder; a usage-ids that is a link is taken away as a link, never walked); a usage-ids found as a link at any look is never written through: it goes, and the count starts over as for a lost index; an index there whose read failed may be whole, so that look counts nothing, writes nothing and says the index could not be read. A session's context is its own file's last reply, also when that reply was counted in another file. A look writes the index first, then the folders' ids, then the answer, so a look ended between them can count a reply twice, never lose one. The answer holds the last 35 days, the total of every day counted and the latest 50 sessions, beside them every running session however long it was quiet, and says how many more sessions there are; the index keeps every day it counted. Measured on a planted root of 10,000 transcripts in 700 folders (1 GiB), 2026-11-28, at head c17ad0c: whole after 21 looks (1.8 minutes, 5 s of CPU in all, the costliest look 326 ms of CPU), every output token planted counted once; after that a look with nothing new costs about 120 ms of CPU every 30 s, and a run between looks about nothing (row D44). The same root at head b920f10, before the cure: nothing counted after 61 looks, all of it still waiting, and every run looking at about 0.5 s of CPU. | `test_G7_4_the_numbers_of_each_session_and_of_each_day`, `test_G7_4_only_what_was_added_is_read_and_a_half_written_line_waits`, `test_G7_4_a_run_reads_a_bounded_amount_and_says_how_far_behind_it_is`, `test_G7_4_a_rewritten_transcript_is_read_again_from_its_start`, `test_G7_4_a_message_written_as_several_lines_is_counted_once`, `test_G7_4_a_subagents_numbers_count_in_the_day_but_not_in_the_sessions_context`, `test_G7_4_a_line_longer_than_a_runs_reading_is_read_whole_and_one_past_the_cap_is_counted_unread`, `test_G7_4_the_transcripts_are_looked_at_most_every_30_seconds`, `test_G7_4_the_answer_holds_the_last_35_days_and_the_index_keeps_the_rest`, `test_G7_4_only_a_line_naming_a_replys_usage_is_parsed_and_one_that_does_not_parse_is_counted`, `test_G7_4_a_reply_in_two_files_of_one_folder_counts_once_and_a_rewritten_file_counts_its_lines_again`, `test_G7_4_between_looks_only_the_small_answer_is_read_and_while_history_waits_every_run_looks`, `test_G7_4_a_look_stops_at_its_time_limit_and_says_what_waits`, `test_G7_4_a_look_loads_a_bounded_number_of_folders`, `test_G7_4_what_was_counted_from_a_file_that_is_gone_stays_counted`, `test_G7_4_the_same_file_under_a_new_file_number_is_not_counted_again`, `test_G7_4_a_look_ended_at_any_write_loses_no_reply`, `test_G7_4_a_sessions_context_is_its_own_files_last_reply_even_when_counted_elsewhere`, `test_G7_4_past_fifty_sessions_the_answer_says_how_many_more`, `test_G7_4_the_answer_holds_every_days_total`, `test_G7_4_a_first_catch_up_over_several_looks_ends_with_the_whole_total`, `test_G7_4_a_recount_larger_than_one_look_goes_on_where_it_was_and_ends`, `test_G7_4_a_recount_ended_after_the_index_write_over_several_looks_loses_no_reply`, `test_G7_4_a_file_seen_empty_that_grows_recounts_nothing`, `test_G7_4_an_index_that_is_gone_counts_everything_again_though_the_ids_stay`, `test_G7_4_an_index_that_does_not_parse_counts_everything_again`, `test_G7_4_an_index_there_that_could_not_be_read_counts_nothing_and_writes_nothing`, `test_G7_4_the_ids_removed_with_a_lost_index_are_only_the_tools_own_files_in_a_real_folder`, `test_G7_4_a_usage_ids_that_is_a_link_is_never_written_through_and_the_count_starts_over`, `test_G7_4_a_running_session_quiet_for_days_keeps_its_context_in_the_answer` |
| G7.5 | Panel 5's views for Claude Code, in the maintainer's ruled words. The band: "tokens today 4.1 M in · 52 k out" (in is the input, the cache written and the cache read); while earlier transcripts wait to be read, every size says "(still counting)" after the figure, since today's replies may sit at the end of files begun weeks ago. Compact: "Fuel today 4.1 M tokens in · 52 k out · 96% of the input read from cache · most: <model>"; then "context at last reply:" with each session panel 4 lists as running, by its name from panel 4 ("no name" without one; the id is drawn nowhere), the largest first, in tokens only, never a percent; at most ten are carried, and the line says "+N more" for the rest, never "on the page". Full adds the models of today, one line per earlier day of the last seven, "all days … in · … out, counted since <first day>, the oldest transcript kept here", the history still being read, the sessions not shown, how many running sessions have no context figure yet, the lines not read, the fixed sentence "Tokens as Claude Code wrote them in its transcripts on this machine; use on another machine or on the web is not here." and the quota words of G7.3. No transcripts: nothing is laid out; could not be read: said (row D46). | `test_G7_5_the_band_says_what_is_counted_on_both_sides`, `test_G7_5_compact_today_and_the_context_at_last_reply_of_running_sessions`, `test_G7_5_full_adds_the_days_the_models_all_days_and_the_fixed_words`, `test_G7_5_full_says_what_waits_what_was_not_read_and_what_is_not_shown`, `test_G7_5_no_transcripts_lays_out_nothing_and_could_not_be_read_is_said`, `test_G7_5_a_hundred_running_sessions_the_largest_that_fit_then_how_many_more`, `test_G7_5_a_token_figure_while_history_waits_says_so_at_every_size` |
| G7.6 | Cost at API rates, from the tool's own price table (`scripts/prices.json`): read once by hand from the maker's public pricing page, dated, changed only by hand in a release, never fetched by the tool. Every rate is written out per model as the page gives it (input, 5-minute cache write, 1-hour cache write, cache read, output), with every model id it stands for written out, matched whole, never by prefix; the page names no ids, so they are as the maker's API reference lists them (the model list bundled with Claude Code, named in the table by its version and its file's sum): the documentation's list, not seen by us on a bill. An id the table does not hold (a dated form, a bracket form, a newer model) is never matched by its beginning: its tokens are shown, it is named as having no price in the table of DATE, and that day is "at least". The transcripts' replies are binned per local day, model and the reply's three price words (speed, service tier, inference geography): input, output, cache read, 5-minute writes, 1-hour writes, and writes that do not say how long they were kept; only the four top-level counts are summed, nothing from iterations or the output details. A reply whose prompt (all of its input: input, cache reads, cache writes, as the page counts it) is over its model's long-context threshold goes in bins of its own, only for a model the table gives such a rate. A reply carrying none of the three words is priced as standard. The index's format number rose with these bins: an older index, or one made under other thresholds, is counted anew, never mixed. A figure is "at least" where part of it is a lower bound, and the full size says why: writes that do not say how long they were kept are priced at the 5-minute rate; a speed or a place the page prices above the standard rate is priced at it; a word the table has no price for is not priced; a model with no price has its tokens counted and its cost not ("no price for MODEL in the table of DATE"); a model whose counted tokens are all zero says nothing. Web searches, which the page charges apart, are said as a count only when there were some. A table that is missing or does not read in every part leaves the tokens and says the cost could not be read; it is an error, not an absence, so the index stands, new replies go in the bins by the thresholds it was made under, and nothing is counted anew for it. The words: every figure on the line that says "at API rates (list prices of DATE)", today, "since DATE, the oldest record this dashboard has read", and the averages a day and a month; while earlier transcripts wait to be read, today's figure and the since-figure each carry "(still counting)" and no average is drawn; G7.1's plan and first start beside them as plain facts, and, where the first start is earlier and nothing waits, "Claude Code was first started here on DATE; this dashboard found no record older than DATE on this machine" (what was read, never what happened to older records); the full size says once "These figures are list prices times the tokens counted on this machine. They are not a bill; a subscription plan is billed differently."; no money owed, no plan arithmetic; the band says no cost. "This session" waits: the index holds no bounded per-session cost yet (row D51). | `test_G7_6_the_table_is_written_out_per_model_and_dated`, `test_G7_6_a_table_that_does_not_read_is_could_not_be_read`, `test_G7_6_costs_from_planted_counts`, `test_G7_6_a_model_whose_counted_tokens_are_all_zero_says_nothing`, `test_G7_6_a_table_that_does_not_read_leaves_the_tokens_and_says_the_cost_could_not_be_read`, `test_G7_6_an_index_of_an_older_format_is_counted_anew_never_mixed`, `test_G7_6_every_figure_is_said_at_api_rates_with_the_tables_date`, `test_G7_6_at_least_and_what_has_no_price_are_said`, `test_G7_6_web_searches_are_said_only_when_there_were_some`, `test_G7_6_the_plan_and_the_first_start_are_plain_facts_and_older_records_are_said_as_read`, `test_G7_6_a_cost_that_could_not_be_read_is_said_and_the_tokens_stay`, `test_G7_6_an_id_the_table_lacks_is_never_matched_by_its_beginning`, `test_G7_6_a_table_that_does_not_read_never_throws_the_index_away`, `test_G7_6_while_history_waits_every_figure_says_still_counting_and_no_average_or_older_sentence`, `test_G7_6_the_full_size_says_once_that_the_figures_are_not_a_bill`, `test_G7_6_a_reply_carrying_none_of_the_three_words_is_priced_as_standard` |

### G8 The terminal view

`show` prints the panels in three sizes: one line, compact, full. A value that does not fit is dropped whole with
"N more on the page"; nothing is cut in the middle of a word.

| Codon | Claim | Test |
|---|---|---|
| G8.1 | `show` asks the collector for one run (a fresh snapshot is used as it is; while another run holds the lock, the snapshot there is drawn as it is), then draws the snapshot. The drawing reads the snapshot and nothing else (INV9). With no snapshot, or one whose format is not the tool's, it says so in one line and exits 1. | `test_G8_1_the_drawing_reads_the_snapshot_and_nothing_else`, `test_G8_1_no_snapshot_or_an_unknown_format_is_said_in_one_line`, `test_G8_1_show_runs_the_collector_on_the_root_it_is_handed` |
| G8.2 | Three sizes: one line (`--line`), compact (the default: each panel in a few lines, the busiest programs first) and full (`--full`: every row the snapshot holds). The width is `--width N`, else the terminal's, else 80. | `test_G8_2_three_sizes_from_one_snapshot` |
| G8.3 | No line is wider than the width (a wide character counts two). An item that does not fit is dropped whole and the line ends "+N more on the page"; a word is never cut; an empty fact leaves no gap. | `test_G8_3_no_line_is_wider_than_the_width_and_no_word_is_cut`, `test_G8_3_an_empty_fact_leaves_no_gap_in_a_line` |
| G8.4 | Three answers in the drawing (INV8): a row that could not be read is drawn as "could not be read", with its reason in the full size, never as 0 or blank; a row that is not present is not laid out. | `test_G8_4_could_not_be_read_is_drawn_in_words_and_not_present_is_not_laid_out` |
| G8.5 | The snapshot's age is always drawn, as "last read N ago" (the same words on the terminal view, the page, the band and the pane), so the words alone say the numbers are not current and from when. | `test_G8_5_the_age_is_always_drawn_and_an_old_snapshot_says_so` |
| G8.6 | A name from the machine (a program, a mount, a sensor, a model) is drawn with its control characters taken out, so a planted name cannot move the cursor, clear the screen or set the terminal's title. | `test_G8_6_a_planted_escape_in_a_name_is_never_drawn` |
| G8.7 | Facts, never verdicts (INV6, INV12): a heat band says whose bands it is, ours or the part's own; the drawing holds no verdict word. | `test_G8_7_facts_not_verdicts` |

### G9 The page

`page` serves one HTML file and the snapshot on 127.0.0.1 and prints its link once. It stops when the person ends
it. The page redraws from the snapshot every few seconds and lays out only the rows in the profile.

| Codon | Claim | Test |
|---|---|---|
| G9.1 | The page is for the person only. "Loopback only" still lets every other account on the machine open the port, so the page's address carries a random key (32 random bytes, made new at every start of the page's program and kept 600 in the state folder while it runs, so the band can show the link; a program that ends keeps the port and no key), and without it the server answers nothing: the connection is closed with no byte sent. The same holds for any other path, any method but GET, and a request whose Host does not name the loopback (so a web page elsewhere cannot reach it through a name that points here). The key is compared in constant time and never logged; no request is logged. The snapshot is mode 600 and the state folder 700. The page stops asking for good at the first answer that is not this server's snapshot (a failed request, a status other than 200, not JSON, another tool or format) and says in plain words that the page's program has stopped. What that costs the person: a tab left open stops when the program ends, and is opened again from the new link the program prints. A request's head has one deadline for the whole head, not one per read. Seen: a key kept from run to run, with a tab that asked for ever, would hand the key to whatever program next listened on the port, and any account may listen on a free port (the maintainer's read of the page's push, 2026-11-28). The band's link carries the key (row D32). | `test_G9_1_a_request_without_the_key_gets_nothing`, `test_G9_1_with_the_key_the_page_and_the_snapshot_and_nothing_else`, `test_G9_1_a_host_that_is_not_the_loopback_gets_nothing`, `test_G9_1_the_key_is_random_kept_600_and_never_logged`, `test_G9_1_each_start_makes_a_new_key_and_the_old_one_gets_nothing`, `test_G9_1_after_one_bad_answer_the_pages_script_sends_no_further_request`, `test_G9_1_a_request_head_has_one_deadline_for_the_whole_head` |
| G9.2 | The server listens on 127.0.0.1 only, on the port kept from its last run where it is free, and prints its link once, at once, also when its output goes to a file (seen on a stock guest: a buffered link never reached the file); it stops when the person ends it. | `test_G9_2_the_server_listens_on_the_loopback_address_only`, `test_G9_2_page_prints_its_link_once_at_once_even_into_a_file` |
| G9.3 | The page is one file that loads nothing from elsewhere: its Content-Security-Policy is `default-src 'none'`, its own script and style allowed by their hashes, `connect-src 'self'`; it builds its text with textContent only, never as markup, so a planted name stays text. It asks for the snapshot by a relative address, under the key's own path, every few seconds and only after the last request was answered by this server (G9.1), and shows its age. | `test_G9_3_the_page_draws_text_only_and_loads_nothing_from_elsewhere` |
| G9.4 | When the page asks for the snapshot, the server asks the collector for a run first (a fresh snapshot or a run in progress runs nothing), so a page left open stays current with no other process; the page itself, and a request without the key, start no run. | `test_G9_4_asking_for_the_snapshot_asks_the_collector_for_a_run` |
| G9.5 | On Linux, the page answers only a connection whose other end belongs to the person's own account, read from the system's table of connections; another account's connection gets nothing, with the key or without it. Three answers, each read at the moment the connection is accepted, in both tables (IPv4 and IPv6: a dual-stack client of the IPv4 loopback is listed in the IPv6 table alone): the person's own, another account's, or could not be read (a table not read, no row, more than one row, a row that does not parse); only the first is answered. A closed end is listed with account 0, so a row of account 0 counts only in the open state. Before its link is printed the page's program makes one connection to its own port and must read it as the person's own; it judges only that connection (the accepted end whose peer is its own socket's address), and any other connection it takes from the queue meanwhile (a program of any account still calling a kept port) gets no byte, is closed and is not its answer, all within one 2 second limit; if it cannot read its own as the person's, it stops, nothing stays listening, and it says what happened in one sentence with the next step (the terminal view), never a cause it did not read. Each table is read up to its own cap of 32 MiB (about 200,000 connections at about 150 bytes a row), not the 1 MiB of the other reads, which a table passes at about 7,000 connections; past its cap a table is could not be read. A refusal is silent toward the connection and said on the page program's own terminal in fixed words, once per kind in a run, with the counts at the end and nothing else. What it costs the person: their own browser reaching the page through another account's program (a proxy, a forward) gets nothing, and the terminal view shows the same. On a Mac that other people also log in to, the page is not promised to be for the person only; the page's program says so when it starts there, and the README says it; the terminal view shows the same. Seen: a second account that had come by the page's key was answered, seen once on a stock Linux machine with a stand-in for the browser (row D43). | `test_G9_5_three_answers_the_persons_own_another_accounts_could_not_be_read`, `test_G9_5_a_dual_stack_client_is_found_in_the_ipv6_table`, `test_G9_5_a_closed_end_carries_account_0_and_is_never_the_person`, `test_G9_5_the_tables_are_read_from_the_root_they_are_handed`, `test_G9_5_another_accounts_connection_gets_nothing_with_the_key_or_without_it`, `test_G9_5_a_refusal_is_said_on_the_pages_terminal_once_per_kind_with_a_count`, `test_G9_5_a_start_whose_own_check_fails_stops_and_says_the_next_step`, `test_G9_5_on_a_mac_the_page_says_its_limit_when_it_starts`, `test_G9_5_on_linux_the_default_check_is_the_table_of_connections`, `test_G9_5_the_start_check_judges_only_its_own_connection_and_one_ahead_of_it_gets_nothing`, `test_G9_5_the_stop_sentence_says_only_what_happened`, `test_G9_5_a_table_past_the_files_read_cap_is_still_read_up_to_its_own_cap` (table lines copied from a stock guest, kernel named in the test) |
| G9.6 | The page serves at most 32 connections at once; past that a connection is closed with no byte, at once, and the cap frees as connections end. Another account's connection is refused before any byte is read (G9.5), and one of the person's own that sends its head slowly is held at most 2 seconds, so 32 at once is far past what one tab asks for (row D45). | `test_G9_6_past_its_cap_of_connections_at_once_a_connection_gets_nothing_at_once` |
| G9.7 | The page shows panels 4 and 5, Agents and Fuel (with the cost), as the collector's own full-size rows: the same functions that draw the terminal's full size write them into the snapshot under its own key, `page`, apart from the views the mod reads, so views.json does not grow; the page draws each row as text, its head and its items. One set of words for both surfaces, held by the tests of G6.5, G7.5 and G7.6. The server sends the page the snapshot without the values of those two panels, so no session id and no transcript's session list reaches the browser; the snapshot itself keeps them (G6.2, G7.4). Nothing new is read for it (row D52). | `test_G9_7_the_pages_agents_and_fuel_are_the_full_sizes_own_rows`, `test_G9_7_the_served_snapshot_carries_no_session_id_and_no_value_of_panels_4_and_5`, `test_G9_7_a_run_writes_the_pages_rows_and_the_mods_file_does_not_carry_them`, `test_G9_7_the_pages_script_draws_panels_4_and_5_as_text` |
| G9.8 | One page.json, several starts: the page's program renews page.json, and clears its key when it ends, only while page.json carries this start's own key. Once another start of the page's program (of this version or another) has written its own, this one writes it no more and leaves it whole when it ends, says once on its terminal that another start now holds the link the band shows, and keeps answering the tab it opened (row D53). | `test_G9_8_a_page_never_renews_or_clears_a_page_json_of_another_start`, `test_G9_8_the_beat_stops_at_the_first_refusal_so_the_words_are_said_once` |

### G10 Under the terminal (Claude Code)

A mod: a band of one to three lines above the prompt and a pane docked beside the transcript, both drawn from the
snapshot on the mod's own timer, with no turn and no model call (seen once on a stock machine, 2026-11-28, with the
first-run choices preset: Part 7 C1). The mod is THIN: it reads one snapshot file and draws, and when that file
is older than the interval it starts the skill's own collector by one fixed line (G10.2). The collector, in
standard-library Python, feeds all three views (band and pane, page, terminal command) from that one snapshot.
The current session's context, rate-limit windows and cost, as Claude Code hands them to a mod (C3), come with
panels 4 and 5 (G6, G7); a write they need is held to G10.5 then. The band draws the one-line size and the page's
link; the pane, opened at the session's start, draws the compact size fitted to its own body.

The timer: every 5 seconds by default; the person may slow it in the layout (never faster than 2 seconds). A
state write redraws every site that read it (the mod API's types on 2.1.332 say so and do not say an equal value
is skipped), so a tick first compares the snapshot's stamp with the one it holds and, when equal, writes nothing.
Its cost was seen once: about 1.2% of one core at a 2 second timer (one run with the mod, one without).

| Codon | Claim | Test |
|---|---|---|
| G10.1 | Until the mod has drawn once in a session, the skill says where to see the dashboard instead (the terminal command and the page's link); nothing of the skill leans on the band being there. The terminal view is run by the agent; the page is started by the person in a terminal of their own, since it runs until Ctrl-C, and never by the agent (row D11). | `test_G10_1_the_skill_names_the_other_views_until_the_band_has_drawn` |
| G10.2 | The mod starts no process but the skill's own collector, by one fixed line: its fixed path and fixed arguments, with nothing from the snapshot, the layout or the session in that line; only when the rows it reads (G10.13) are older than the interval and the mark of failed starts does not say to wait (G10.15); and it never waits for it: the next tick draws what came. The mod API's types on 2.1.332 offer `$.process.run`, an argument vector run with no shell; the mod does not await it (row D12). | `test_G10_2_the_mod_starts_only_the_collector_by_one_fixed_line` (reads the module's source: the line is `python3 -I <plugin folder>/scripts/dashboard.py collect`, started with `void`, its failure caught, only when the rows are older than the interval and no start of this mod's is running; `claude plugin validate` on 2.1.332 listed `$.process.run` once, via the tick: a reading of its report, not a test) |
| G10.3 | The mod makes no model call (row D13); of `$.command` it uses only the registration of its one command (G10.16), whose answer it marks for display only (`isTextDisplayOnly`). The engine's types say such a row goes in no request, with the exceptions they name: that is the engine's claim. Seen on a stock guest with no account: the session's record keeps the answer as a display-only system row. Not seen by us: a request to the model after the command (it waits for the signed-in sighting, G10.9). | `test_G10_3_the_mod_calls_no_model` |
| G10.4 | The mod makes no network call (row D14). | `test_G10_4_the_mod_calls_no_network` |
| G10.5 | The mod writes nothing outside the skill's own state folder; there it writes one file, the mark of failed starts (G10.15), and only where it has just read rows of this tool in that folder at that tick; it makes no folder (the state folder is made by the collector only); every use it makes of the engine is on a list the test holds, each with its reason (row D15). | `test_G10_5_every_write_of_the_mod_is_under_the_state_folder`, `test_G10_5_every_use_of_the_engine_is_on_the_list` |
| G10.6 | The mod holds no collector logic: it reads the rows the collector made (G10.13), page.json and the mark of failed starts, and draws; every figure it shows is in the snapshot or in `$.session.usage()`. The collector writes the rows of the three sizes into the snapshot (`views`), each item with the terminal columns it takes, and the mod fits a row to its width by the terminal command's own rule (G8.3), so the band and the terminal command draw the same line at the same width (row D16). | `test_G10_6_the_mod_reads_only_its_three_files_of_the_state_folder`, `test_G10_6_the_mods_fit_draws_what_the_terminal_command_draws` (the mod's fit run in node against Python's on planted rows), `test_G10_6_the_snapshot_carries_the_rows_the_terminal_command_draws` |
| G10.7 | In a folder the person has not trusted, Claude Code loads no hooks module, so nothing of the mod draws (seen in the trial's debug log). The skill says that in one sentence and never answers or presets trust (row D17, INV13). | `test_G10_7_the_skill_says_trust_once_and_never_writes_it` |
| G10.8 | The dashboard claims nothing for print mode: there a mod's pane is registered and not placed (C2, row D18). | `test_G10_8_no_text_claims_print_mode` |
| G10.9 | The band and pane row reads "seen once, on a stock guest, unsigned, steered by preset first-run choices" until a real signed-in session shows them; 0.1.0's tag waits for ONE signed-in sighting of the band, the pane and the figures of `$.session.usage()` beside `/usage` on the same screen, a sitting the maintainer orders (row D19, `proof_owed`). | test_G14_2 reads `proof_owed`; the sighting itself is the maintainer's |
| G10.11 | Every open session runs its own mod, so its cost is paid once per open session: a person with twenty sessions open pays it twenty times. The README says so in plain words ("the band costs an open session no more than the session costs sitting idle"), with figures measured on a stock guest: forty sessions rule (at most 0.20 point of one core a session, the mean of the mod runs above the mean of the no-mod controls measured before and after, the collector apart), ten beside it for a small machine; the CPU and the memory a session, the memory split into what Claude Code takes for any mod and what is this mod's own; the collector's share said apart, once per machine, with its starts a minute; the pane's apart. Every figure the README gives is one the row's proven line holds (row D33). | `test_G10_11_the_readme_says_the_cost_is_per_session` |
| G10.10 | A look whose drawing is unchanged (the rows, the age said when old, the link) writes no state, so it redraws nothing; the band and the pane each hold their own drawing, so a change of the pane's rows does not redraw the band. One timer ticks every 10 s for both: each tick is a look of the band, and of the pane while it is placed; the person may slow it (row D20). | `test_G10_10_an_unchanged_snapshot_writes_nothing` (reads the source; that nothing redraws is the engine's, seen at the trial) |
| G10.12 | The band shows the page's link only while the page's program runs: the program renews page.json every 5 seconds, and a stamp older than three of those shows no link, so a kept link whose program is gone is never shown; a link too wide for the band is left out whole, never cut. After a kill that cannot be caught, page.json keeps a key that is dead at the next start and a stamp that goes old, so the link can show for up to 25 seconds after such an end (three stamps and one look, every 10 s since G10.10's one timer; with a look every 5 s it was seen at 20 s on a stock guest at fea1556, 2026-11-28); after an ordered end it is gone at the band's and the pane's next look (looks are 10 seconds apart; seen at 11 s with the screens sampled each second, and at 20 s after a kill, on a stock guest at f02cd83, 2026-11-28) (the maintainer's ruling of 2026-11-28 on the page's key; row D40). | `test_G10_12_the_page_renews_its_stamp_while_it_runs_and_drops_it_when_it_ends`, `test_G10_12_the_band_shows_the_link_only_while_the_page_program_renews_it` |
| G10.13 | At each run that writes the snapshot the collector also writes the rows the band and the pane draw (the line and compact sizes) alone, with the tool's name, the format and the time, in a small file (`views.json`, mode 600) that carries no full size (the page's and the terminal view's, read from the snapshot); a session's mod reads that file, never the whole snapshot (measured with ten sessions on a stock guest, 2026-11-28: reading the whole snapshot at each tick was about 2.6 points of one core over the ten) (row D47). | `test_G10_13_the_collector_writes_the_rows_alone_in_a_small_file`, `test_G10_13_the_small_file_carries_no_full_size` |
| G10.14 | The band's and the pane's text change only when they say something new: the collector holds the band's items (`band.json`) and the pane's rows (`pane.json`) 30 s while their shape is the same, by one rule for both: a measured number (one with a decimal point, or followed by %, a unit of size, of heat or of time) is the held part, and every word, every count and the number of items are the shape, so a word, a colour class, a count of agents or an item come or gone shows at once; a kept hold that does not read, or a clock moved back, makes it anew. The mod says the age only when the rows are older than four looks (40 s), in whole minutes, as "last read under a minute ago", "last read 3 min ago", so one late run with one session open says nothing of the age, and makes the pane's rows only while `$.ui.panes()` says the pane is placed (row D48). | `test_G10_14_the_bands_numbers_are_held_30_seconds`, `test_G10_14_a_count_a_colour_class_or_a_new_item_shows_at_once`, `test_G10_14_a_kept_band_that_does_not_read_is_made_anew`, `test_G10_14_the_panes_numbers_are_held_and_a_count_or_a_word_shows_at_once`, `test_G10_14_one_shape_rule_holds_measures_and_shows_counts`, `test_G10_14_the_age_words_say_the_numbers_are_not_current_and_from_when`, `test_G10_14_the_band_is_looked_at_every_10_s_and_the_pane_only_while_placed` |
| G10.15 | A start of the collector that failed (an exit that is not 0) or was ended at its limit makes the next start wait longer: the mod writes a mark in the state folder (`starts.json`: the failures in a row and the time of the next try), every session reads it before a start, the wait doubles from 10 s to at most 5 minutes, and a run of the collector that writes the snapshot removes the mark. Each session also holds its own count and time of the next try, and waits for the later of the two, so a state folder where the mark cannot be written (the very fault that may fail the start) still slows every session. The mod writes the mark only where it has just read rows of this tool in that folder at that tick; otherwise, and when the collector refused the state folder (its own exit code, 3), it writes nothing and waits by its own count. A start that answered busy (another run holds the collector's lock: its own exit code, 4) never touches the shared mark: the session keeps in memory the time of the rows it saw at that start; rows of this tool other than those at a later look clear it with no count, and rows still the same count one failed start, by the session's own count only. Every count is cleared by rows of this tool other than those its start saw (other, not only newer, so rows written after a clock moved back clear it too; a look with no rows clears nothing), never by the rows' age, and rises once per round: a session whose start failed while a believed mark is still waiting takes the mark's count and time and adds nothing. A time of the next try further ahead than the longest wait (a clock moved back, a damaged mark) is not believed: the try is due. These orders are held by one small function with no engine call in it (between `// decide:start` and `// decide:end` in the mod), which the test runs in node. After three failed starts in a row the band and the pane say `not updating: ask here "why is the machine dashboard not updating?"` in place of the age, the quoted question shown whole or not at all: the band and the pane are fitted to the cells the engine gives them (its `bodyColumns`, the band's column less the five of the engine's `[-]` mark, less one cell of margin; the viewport less six where it is absent), and the not-updating words are drawn whole or in a shorter whole form (the question whole without "here", then the words "not updating" alone), the items giving way to them, never cut; where the name alone gave way to them, no count stands for it ("+1" says nothing a person misses); the skill's text (`skills/windstorm-machine-dashboard/SKILL.md`, its description naming that question) tells the person's agent to run `collect` and paste what it printed, whole, and what to say when python3 is not on the session's PATH or the run ended in a traceback. Every word `collect` prints says what happened and the one next step ("word: what happened; next: step"); the busy word names the lock's holder in one of three answers (held by process N and its program name, the name only where the process is the person's own and never its arguments; held with no holder named; its holder could not be read, which is also the answer on a machine with no process table to read, such as a Mac) and says: ask again in a minute; if the same process still holds it then, that run is stuck, and whether to end it is the person's own decision, never an agent's; the skill's text tells the agent to end no process on the strength of the busy word, only when the person asks for that in their own words (the holder may be the page's own program or a run the person started by hand); this tool ends nothing (row D49). | `test_G10_15_a_good_run_clears_the_mark_of_failed_starts`, `test_G10_15_a_failed_start_makes_the_next_wait_longer_and_three_say_so`, `test_G10_15_a_busy_answer_beside_a_healthy_run_counts_writes_and_says_nothing`, `test_G10_15_a_hung_lock_slows_each_session_by_its_own_count_and_says_so_after_three`, `test_G10_15_the_count_rises_once_per_round`, `test_G10_15_a_count_is_cleared_by_newer_rows_not_by_age`, `test_G10_15_rows_other_than_those_counted_clear_it_after_a_clock_moved_back`, `test_G10_15_a_mark_too_far_ahead_is_not_believed`, `test_G10_15_no_mark_after_a_refusal_or_beside_no_rows_of_this_tool`, `test_G10_15_every_word_collect_ends_on_names_what_happened_and_the_one_next_step`, `test_G10_15_busy_names_the_locks_holder_with_three_answers`, `test_G10_15_the_question_the_band_names_is_the_one_the_skills_text_answers`, `test_G10_15_the_question_is_shown_whole_or_not_at_all`, `test_G10_15_the_not_updating_words_are_whole_or_a_shorter_whole_form_at_every_width` |
| G10.16 | The mod does not open the pane by itself: the pane opens only when the person types the mod's one command, `/machine-dashboard`, and the same command typed again closes it. Its handler opens or closes the pane, reads whether it is placed, and answers one line, marked for display only (open, said only when the engine says the pane is placed; could not be placed, with the engine's reason where it gives one; could not be read; closed, said only when the panes read again show it not placed; could not be closed, when the close failed or the read shows it still placed; whether it closed could not be read, when that read failed), and nothing else: no model call, no network call, no write, nothing started; the line names the command only, never the engine's keys, which a person may change (row D50). | `test_G10_16_the_mod_registers_one_command_whose_handler_starts_nothing_and_writes_nothing` |

### G11 Layout by talking

One layout file: order, hidden rows, the size under the terminal, Celsius or Fahrenheit, the email switch. The skill
tells the agent which keys exist; the tool refuses a key it does not know, naming it.

### G12 Words to the person

What the person must hear is printed by the tool as one numbered block, short enough for the smallest model to
paste whole, with the line before it saying to give it whole.

### G13 Setup, uninstall, self-update

0.1.0 has no `setup` (the maintainer's ruling of 2026-11-29): a session's first look makes the state folder.
`uninstall` takes away the tool's own files from the state folder, keeps and names anything else, and says in one
numbered block what is left to do; once the folder is gone, no session already open makes it again.
`self-update` updates the skill itself.

| Codon | Claim | Test |
|---|---|---|
| G13.1 | The floor is Python's (the maintainer's ruling of 2026-11-29: no setup in 0.1.0, so the check is the tool's first act). Every command's first act, before anything is read or made, reads the Python running it; below 3.9 it prints that the tool runs on Python 3.9 or newer, on Linux and macOS, the version found and where it was started from, and that nothing was made or changed, and, last, its one next step: nothing to do now, the dashboard stays off here until python3 on this machine is 3.9 or newer, and the system's own python3 is never to be replaced for it; exit 7. What was seen: a real Python 3.8 says the words and makes nothing, in CI at every push (a job of its own, setup-python's 3.8.18 on the named image, running only the tool's commands) and on a development machine. The file is kept to Python 3.6's grammar as far as Python's own parser (its older-grammar mode, best effort by its own documentation) and the listed scans check it (no walrus, no positional-only marks, no self-documenting f-strings, no match, no parenthesized context managers, no decorator that is any expression); Python 3.6 and 3.7 were not run by us, and nothing is promised of them. A Python too old to read the file stops with its own error, and the README says so. Held under the current Python with its version set below the floor, for every command, and by a real Python 3.8 where one is on the machine. Claude Code's version is no check of the tool: the README names the oldest version seen to work, 2.1.332 today, nothing older; an older number from a page is a page's claim (row D21). | `test_G13_1_below_pythons_floor_every_command_says_so_and_makes_nothing`, `test_G13_1_the_whole_file_reads_under_the_older_grammar`, `test_G13_1_ci_runs_the_tools_commands_under_a_real_python_below_the_floor` |
| G13.2 | Taken off stays off. `collect --if-made` never makes the state folder: with no folder there it says `off`, that the folder is not there so the dashboard was taken off here, that nothing was read or made, and its one next step, and ends with exit 5; a folder taken away while a run reads ends that run on the same word, and no write of the run makes the folder again (the one folder the tool makes inside it, for the usage ids, is made by `mkdir` alone, so its parent must already be there). The mod's first look after its module loads starts `collect`, which may make the folder; every later look starts `collect --if-made` (the maintainer's ruling of 2026-11-29), so a session already open when the folder was taken away never makes it again; a session started or resumed later does, at its first look. Exit 5 is no failure: no mark, no count, a wait by its own count that doubles from 10 s to the five-minute cap, and the not-updating question is not shown, whatever was counted before, until a look succeeds. A failed start while the collector's own file reads as absent (the plugin's files taken away under an open session) is the same as exit 5; where the engine cannot say, it is an ordinary failure. | `test_G13_2_with_no_state_folder_if_made_says_off_and_makes_nothing`, `test_G13_2_a_folder_taken_away_midway_ends_on_off_and_nothing_makes_it_again`, `test_G13_2_the_off_word_and_its_exit_is_5`, `test_G13_2_taken_off_is_no_failure_no_mark_and_its_wait_reaches_the_cap`, `test_G13_2_with_the_collectors_file_gone_the_question_is_never_shown`, `test_G13_2_the_first_look_after_the_module_loads_alone_may_make_the_folder` |

### G14 Tests, CI and the promise gate

PROMISES.json from the first commit; `tests/test_strand.py` counts only what the runner reports as passed; every
test runs the tool in a temporary home of its own; CI on GitHub's standard runners.

| Codon | Claim | Test |
|---|---|---|
| G14.1 | The gate counts only tests the runner collected and reported as passed, from the runner's own result: never a name found as text or printed in the runner's form, a skipped test, a test after a return, under `if False:`, renamed out of collection, failing, or shadowed by a twin of its name. | `test_G14_1_the_gate_counts_only_tests_that_ran` |
| G14.2 | One function decides: a row is proven only with a 'proven' line and nothing in 'proof_owed'; a 'filed' row must open with whose word it was and the date; an unbuilt filed row is due in no version; a built filed row's test must still pass. A row's 'test' is one test's name or a list of names: the row is built when it names at least one, every test it names must have run and passed, and anything else in the field is a finding. | `test_G14_2_the_gate_reads_filed_and_proof_owed_as_the_plan_says` |
| G14.4 | Green is decided outside the test processes: `tests/run_all.py` runs every test file in a process of its own, and a file is green only with exit 0 AND the finish line its own result wrote after its last test. A test that ends the process early (`os._exit(0)`) is refused, whatever it printed. | `test_G14_4_a_run_that_ends_early_is_never_green` |
| G14.5 | No test skips or ends whatever the machine: an unconditional skip mark, a `skipIf` or `skipUnless` whose condition names nothing of the machine, a return or `skipTest` first or under an `if` that names nothing of the machine, are refused. Only a skip on a condition of the machine is "not run here", and it is never a pass. | `test_G14_5_no_test_skips_or_returns_whatever_the_machine` |
| G14.6 | CI runs `tests/run_all.py` on every pull request and every push to main, on GitHub's standard runners on a named image (`ubuntu-24.04`, never "latest", never self-hosted), on every Python the plan names (3.9 and the newest, 3.13). | `test_G14_6_ci_runs_every_file_on_a_named_image_and_every_python` |
| G14.3 | Every test runs with a temporary home and loud stand-ins for the programs that answer for this account or this machine; a test that reaches the real home or such a program fails the run. Every program the tool can start is written in its source and held by the guard to a stand-in or a written reason. | `test_G14_3_the_guard_catches_a_test_that_reaches_this_machine`, `test_G14_3_every_program_the_tool_starts_is_on_a_guard_list` |

---

## Part 6. Repository layout

```
README.md                     what it is; until release-0.1.0, that nothing can be installed yet
DNA-STRAND-MASTER-PLAN.md     this plan
PROMISES.json                 every lesson as a gate
CHANGELOG.md  LICENSE  NOTICE
scripts/dashboard.py          the tool (look, collect, show, page, setup, uninstall, self-update)
page/index.html               the page
mod/                          the Claude Code mod (band and pane)
skills/windstorm-machine-dashboard/SKILL.md
tests/                        unittest; the strand gate; the home guard
docs/CONTRACTS.md             what each platform was seen to answer
```

---

## Part 7. Platform contracts to check before coding

| ID | Contract | Seen |
|---|---|---|
| C1 | A plugin's mod draws a band above the prompt and a docked pane in the terminal, with no sign-in, and redraws them on its own `$.clock.every` timer with no turn. | Seen once, 2026-11-28, Claude Code 2.1.332 on a stock Ubuntu 24.04.5 virtual machine, STEERED: the first-run choices preset in the home's Claude Code file; without them the session stood at its text-style screen and the mod's start never ran. 37 ticks in 74 s; the mod added about 1.2% of one core over the same session without it (one run each). |
| C2 | In print mode with no sign-in a mod's `session.start` runs and its pane is registered, not placed. | Seen once, the same run. |
| C3 | `$.session.usage()` returns the CURRENT session's context fill, rate-limit windows (`five_hour`, `seven_day`) and cost, free in its plain form. Other sessions (panel 4) and money since the first day (panel 5) are the collector's own reads. | Read in the mod API's types on 2.1.332, not seen. Seen only at the signed-in sighting the maintainer orders (G10.9). |
| C6 | Claude Code loads no hooks module in a folder whose trust is not accepted. | Seen once, 2026-11-28: the trial's debug line in the fresh session. |
| C4 | The Linux reads of panels 1 to 5 answer as the panel list says on a stock machine. | Seen once, 2026-11-28, stock Ubuntu 24.04.5 virtual machine, by the read-only probe. |
| C5 | The Mac reads of panels 1 to 5. | NOT seen. |

---

## Part 8. Milestones and acceptance

- **M1 (0.1.0, first milestone):** G1, G2, G3, G4, G5 and G8 on Linux; the page (G9); seen on a stock Ubuntu guest.
- **M2 (0.1.0):** G6 and G7 for Claude Code; G10; a Mac under a clean test account; the cold starts.
- **0.2.0:** panel 6, Health. After that: more harness readers, Needs you, the person's own panels.

## Part 9. How we know it works

A stock machine first, then a lived-in one (a home with many settings, another status line, other plugins), then
a Mac under a clean test account. A cold start: an agent given only the repository's address builds the dashboard
on a machine it has not seen, and the person sees no blank spot.

## Part 10. Decisions already made, and why

- One dashboard made of panels; a panel appears only where the machine has something for it (the maintainer's
  ruling of 2026-11-28).
- Build, thin, and borrow ideas: each half exists elsewhere, nothing seen puts the machine and the agent in one
  place laid out for the one machine (the look of 2026-11-28, Part 12).
- Optional helpers, never required: `nvidia-smi`, `sensors`, fastfetch, macmon, each only when already there.
- Under the terminal is a mod (band and docked pane), and 0.1.0 has no status line code at all: the maintainer's
  ruling of 2026-11-28, on the trial's log (C1; INV10). The mod stays thin (G10.2 to G10.6).
- The product never writes Claude Code's own files; a preset was a trial's tool (INV13).
- Panel 4 and Tardigrade: its installed census, one way, named fields only, its version read first, our own read
  behind it (G6.1 to G6.3; the maintainer's ruling of 2026-11-28). One census run on a busy machine took well under a
  second.
- Mac temperatures: macmon only, never Apple's private interface, never an installed helper (G4.5).
- 0.1.0's tag waits for one signed-in sighting the maintainer orders (G10.9).

## Part 11. Open questions

- The cost per session (G10.11): whether a mod's timer can rest while nobody looks. What the types of 2.1.332
  offer: the hooks module's `$.ui.panes()` says per pane whether it is placed and whether it is the one shown, so
  the pane's part can rest when it is not shown; `isWindowFocused` reaches only a drawing module (a `Client`), and
  reads true where the terminal does not report focus. Nothing in them tells the band that its terminal is not on
  screen (a detached terminal session, a covered window). Not seen on a machine; the measured figure decides
  whether resting is worth a drawing module.
- The mod starting the collector (G10.2) leans on `$.process.run` as the types of 2.1.332 describe it: read, not
  seen. The mod trial of M2 owes the sighting on a stock guest: the collector really starts; no question is put
  to the person for it; a call that fails or times out, not awaited, leaves the band drawing the snapshot it has.
- The band in a signed-in session and the real figures of `$.session.usage()` (C3; the maintainer orders it once
  the first build candidate exists). The screens between the first-run screen and the prompt are not needed for
  the product: closed.

## Part 12. What already exists, and what this adds

Read 2026-11-28 (READMEs and docs, not run): Tokdash (MIT) has the agent half with a page; claude-dashboard (MIT)
has the agent half under the terminal; Glances (LGPL-3.0) has the machine half with a page. None shows the machine
and the agent in one place; none lays out only what this machine answers; the machine monitors show command lines
and can end a process.

## Appendix A. Changing this plan

A change to a claim changes the plan first, with its version and date in the first line, and PROMISES.json in the
same commit when a lesson is the cause.
