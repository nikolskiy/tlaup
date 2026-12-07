# Parser

How `tlaup_parse` turns the output of TLC, SANY and the PlusCal translator into events and a result. Why it is a package of its own, and what it may not do, is in the [overview](overview.md#two-packages-in-one-wheel).

## The shape

```text
lines (str, one per call)
  -> Framer               lines -> Unframed text and TlcMessage trees (messages nest)
  -> TlcParser            interprets each top-level message; keeps one RunResult for the parser's life
       SanyParser          owned by TlcParser; given the unframed text between 2220 and 2219 only
  -> events               returned from feed() and close(), for a reporter
  -> RunResult            the whole run so far; the verdict is decided at close()
```

`SanyParser` and `PcalParser` are also used on their own, for `tlaup sany` and `tlaup pcal` ([other tools](other-tools.md)). Every parser takes one line per call, with or without its line ending, and does nothing else: no file, clock, environment or subprocess. The runner decodes the bytes and feeds the lines.

**Framing** is separate from meaning. TLC's `-tool` mode wraps each message in a start marker (`@!@!@STARTMSG <code>:<severity> @!@!@`) and an end marker. A start marker counts only at the end of a line, and an end marker only at the start of a line and only when its code matches an open message; anything else that looks like a marker is plain text. Messages nest, the inner start marker after `: ` on a line of its parent, and a nested message sits in its parent's `body` among the parent's own lines, in the order they arrived. Text before a start marker or after an end marker on the same line is kept as the message's `before` and `after`. An end marker for an outer message closes the inner ones as truncated, and the end of input closes every open one as truncated.

**Interpretation** goes severity first, then code. The severity in the marker decides the class: 1 or 2 is an error, 3 a warning, 4 a trace state, 0 information. A nested message of error or warning severity makes its top-level message one too. The code then gives the typed meaning (version, mode, phase, progress, states, statistics, coverage, checkpoints, finish, override loading). A code in the table with no typed meaning is kept as information; a code not in the table is kept as an unknown message and shown as printed. The code table (`codes.py`) holds the upstream names and, for codes that open an error, the kind; it cannot turn an error into silence.

**Traces.** A state message belongs to the error opened most recently. Its header gives the action and location (kept as printed, with arguments on rolling builds); its body is split into variables at `/\ name = `, or at `name = ` when there is only one variable. Loop-back (2122) and stuttering (2218) end the trace. With `-difftrace` TLC leaves out unchanged variables; the parser carries them forward from the state before, marked as not printed, so a trace reads the same with and without the option. Continuation messages (2103, 2121, 2264) extend the open error instead of opening a new one. A 1000 that holds exactly one nested message with a kind of its own takes that kind, so the same mistake has the same kind on both builds.

**SANY** output is read by a line-by-line state machine that gives every line a class (banner, progress, structure, position, message, blank, other) and returns a diagnostic only when it is complete. Inside TLC the SANY window opens at 2220 and shuts for good at 2219; later unframed text is the spec's own output. A diagnostic equal to one already returned is dropped, which is how rolling's repeated abort block is handled. Every diagnostic under "Semantic errors" or in an abort block is an error, including "Non-unique fields in constructor" and the two stuttering lints, because TLC refuses a spec that has them; only the warning blocks (in practice, a PlusCal translation that is out of date) are warnings.

**The verdict** is what the run found, read from the messages, apart from TLC's exit code: errors (a finding about the model), not checked (an error that stopped the check, or a SANY error), incomplete (no finish message), no error within a bound (simulation, `-generate`, depth-first), or no error. TLC can exit 0 with errors found (`-continue`), and exits 0 when `-dfid` stops before an error that exists, so the exit code alone does not say this. What each exit code means is a fixed table in `exit_status.py`, with a stable word for machines and a sentence for people.

**The mode line** (2187, 2188, 2271) gives the mode, the workers, the random seed (kept as printed, since it is 64-bit) and the fingerprint index, which a simulation does not print. **`one_line`** folds a value TLC wrapped across lines onto one, for the JSON result; it changes nothing inside a string literal.

**The result model** (`model.py`) is plain frozen dataclasses with `to_dict()` and `from_dict()`. The dictionary is what the expected files hold and what a machine-readable output will publish, so its field names follow the tlaplus Examples manifest where it has one (`totalStates`, `distinctStates`, `stateDepth`, the two mode words). Events hold the live error or trace object of the result, not a copy; the result keeps the spec's own output up to `max_output_lines`, counting what it dropped.

## Rules that always hold

- No output is lost. Rendering every item the framer returned gives back the input lines exactly. Every unframed line no parser used becomes one `OutputLine`; every top-level message reaches the reporter in at least one event that carries it.
- The severity in the marker decides error, warning or information; the code table never overrides it.
- A parser never raises on input. A malformed marker is text, a value that does not parse is kept raw (the whole value, never a partial tree), a state header that matches nothing makes the message an unknown message shown as printed.
- No branching on the TLC version. Every difference between the two release lines is a message or line one prints and the other does not, and the parser accepts each whenever it appears. The version is read from message 2262, without a second Java start.
- Reporters never parse TLC text; everything they show is in the events and the result.

## Considered and rejected

- **Recognising markers anywhere in a line**: a spec that prints marker text inside quotes would open a message that never ends and swallow the rest of the run. **Requiring markers alone on a line**: breaks the real nested case `: @!@!@STARTMSG ...` and the real `@!@!@ENDMSG 2154 @!@!@,`.
- **Keeping a message's lines and its nested messages in two lists**: loses where a nested message stood, so the input could not be rebuilt exactly.
- **Generating the code table from upstream's `EC.java`**: needs the upstream source at build time for a table that changes a few times a year. A test lists every code the golden files frame instead and fails on one with no entry.
- **Reading traces from `-dumpTrace json`**: v1.7.4 does not have it, and on rolling the JSON loses types (sets, sequences and functions are all arrays; strings and model values are both strings), says nothing about which error it belongs to, and writes nothing for `-continue` or a killed run. The text is the one source; a user who passes `-dumpTrace` after `--` still gets its line as output.
- **Starting `java ... -version` to learn the version**: a second JVM start per run, and `-version` is not a TLC option.
- **A table of SANY texts known to be warnings**: TLC refuses specs whose only messages are those texts, so `tlaup sany` would pass a spec `tlaup tlc` refuses.
- **One regular expression over a whole SANY block**: the output arrives line by line during a run, and the reporter shows each diagnostic as it completes.
- **The parser as a sub-package of `tlaup`**: "imports nothing from tlaup" would be a convention, not a boundary, and a later split would rename every import.

## Tests that prove it

- `tests/parse/golden/`: real output of TLC, SANY and the translator, filed by tool and build (`v1.7.4` and a rolling build), each folder with `cases.toml` (the command, the exit code, where it was captured) and `build.toml` (the jar); `synthetic/` holds hand-made framing cases, each with a `.why` file. `tests/parse/test_golden_files.py` keeps the files and their tables in agreement.
- `tests/parse/facts.py` and `test_facts.py`: exact facts about each TLC capture, written from reading the captures before the parser existed, on every build of the release lines they hold for; the integration tests run the same facts against live TLC.
- `tests/parse/test_golden.py`: every TLC and synthetic file keeps the two "nothing lost" counts, and every parsed case equals its expected `<case>.json`.
- `tests/parse/test_framing.py`, `test_framing_props.py`: the exact rebuild over every file and over generated line sequences, with any line ending.
- `tests/parse/test_tlc.py`: the synthetic cases, unknown codes by severity, trace cases no capture shows, the SANY window.
- `tests/parse/test_sany.py`, `test_pcal.py`: the SANY and PlusCal parsers on their own captures.
- `tests/parse/test_one_line.py`: folding a wrapped value, string literals untouched.
- `tests/parse/test_values.py`, `test_values_props.py`: every value form, wrapped values, and the properties round trip, white space, total and never partial.
- `tests/parse/test_codes.py`, `test_exit_status.py`, `test_model.py`: the code table, the exit code table, and the dictionary form of the model.
- `tests/parse/test_import_isolation.py`: the package imports with `tlaup` and the heavy libraries refused; `lint-imports` checks the same rule over the source.
