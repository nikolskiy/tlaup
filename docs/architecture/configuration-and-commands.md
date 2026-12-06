# Configuration and commands

The command tree, how commands are written, how settings are loaded and changed, and the command-line parts that are not one command's: completion, help and the version flag. The settings themselves, their layers and variables are listed for users in the [configuration reference](../reference/configuration.md); every command's arguments are in the [command-line reference](../reference/cli.md). How the root group maps errors to exit codes is in the [overview](overview.md#the-shared-pieces). Code: `src/tlaup/cli.py`, `src/tlaup/cmd/`, `src/tlaup/config/`, `src/tlaup/doctor.py`.

## The command tree

```text
tlaup [-V|--version] [--debug] [--help]

Run          tlc SPEC | sany SPEC | pcal SPEC | repl
Manage       tool     list | install | upgrade | uninstall | pin | current | path | dir
             module   add | list | remove | dir
             config   path | show | get | set | edit
             cache    dir | list | clean
Maintenance  doctor | completion bash|zsh|fish
```

- Group names are singular (`tool`, `module`), and so are the config sections and cache folders named after them.
- Every command that takes a version parses it with one function and looks it up through the store or the release list, so the accepted forms cannot differ between commands.
- `tlaup` alone, or a group alone, prints that level's help on stdout and exits 2: no command was given.
- The help groups commands into the three panels above; `docs/reference/cli.md` is generated from the help strings (`uv run poe docs-cli`) and a test fails when it drifts.
- `--version` prints the package version, with `+<short commit>` for an editable install (only then is `git` started, with a timeout).

## How a command is written

- **A command is thin.** It reads the context, calls domain code, and prints through `ui`. Domain code takes paths and settings as arguments and never sees the context ([overview](overview.md#layers-inside-tlaup)).
- **Imports are lazy.** A command module imports only Typer, the errors and the context at the top; everything else is imported inside the command function, so `tlaup --help` and light commands load no HTTP client, YAML or settings schema. Ruff's rule against imports outside the top level is switched off for `cmd/` for this reason. The completion module is the one exception: `cli.py` and the commands that name a completer import it at the top, which costs nothing Typer has not already loaded, because its completers import what they need inside their own bodies.
- **What the user typed is checked before any setting is read.** A mistake on the command line is reported even when the config file is broken.
- **Messages** go through `ui.py`, which owns the two consoles: one line each, prefixed `error:`, `warning:` or `hint:` in lower case with no symbols (a note of what was done has no prefix), coloured only on a terminal with `NO_COLOR` unset, details indented below. Results go to stdout; progress, notes and errors to stderr. A successful action says what it did, with no prompt asking first.

## Settings

- **Layers, lowest first**: the packaged defaults (`resources/default_config.yaml`, read through `importlib.resources`), the user's `config.yaml`, the environment (`TLAUP_<SECTION>_<KEY>`), and a command's own options. Merged key by key, a list replaced whole, then validated once by a Pydantic schema. Each value remembers which layer it came from, which `config show` prints. The loader takes a list of layers, so a project file can be one more; each key is marked as settable from a project or not, and the repository address and token hosts are not, so a project cannot redirect where the token goes.
- **Loaded on first use**, not at start (see the [overview](overview.md#the-shared-pieces)), so commands that read no setting work with a broken file.
- **A broken file** (YAML that does not parse, or a value of the wrong type) is one error naming the file and the line, or the key, with the hint `tlaup config edit`, code 3. `config path` never reads the file and `config edit` opens it, so it can be fixed; `show`, `get` and `set` stop with the error and write nothing. The file is read with YAML's safe loader, so it cannot make tlaup run code.
- **Unknown and removed keys are warnings**, not errors, so an old file keeps loading; a key within edit distance two of a known one gets "did you mean".
- **No file is written until the user changes a setting.** `config set` reads the file as data, sets one key, validates, and writes the whole file again through a temporary file and a rename; comments are not kept, and the command's help says so. The value is read as YAML, so `4`, `auto`, `true` and `'["a", "b"]'` all work.
- **`config edit`** opens `$VISUAL` or `$EDITOR` (split as a shell would), then reads the file back and reports any error, so a broken edit is seen at once.

## Completion

`tlaup completion bash|zsh|fish` prints Typer's own completion script for that shell, with the program name `tlaup` and the variable `_TLAUP_COMPLETE`. Typer's completion is switched on only when that variable is set, so an ordinary start has no shells registered. Typer's `--install-completion` and `--show-completion` stay off: they add two options to every help, and the first writes into the user's shell files. The completers read only the store, the registry, the schema or a cached release list, never the network or the settings, and a completer that fails returns nothing rather than printing into the user's prompt. This uses two private Typer modules, imported in `cmd/completion.py` and nowhere else; the Typer contract tests and the newest-dependencies CI job guard them.

## Doctor

`tlaup doctor` prints one line per check (Java and its version, `javac`, the pinned build, the config file, the folders) as ok, warning or error, and exits 3 when a check is an error. It re-runs the Java checks instead of trusting the remembered answer, makes no request, and writes nothing but that remembered answer.

## Rules that always hold

- Every command is registered in `cli.py` and listed in the tree above; the test of the tree is written by hand, so a command cannot appear or vanish unnoticed.
- No command loads settings it does not need, and reading settings never writes a file.
- Only `ui.py` and the reporters create consoles; a pre-commit hook rejects `typer.echo` and `Console(` elsewhere.
- No module but `cmd/completion.py` imports a private part of Typer.

## Considered and rejected

- **pydantic-settings for the layers**: does not do packaged YAML as the lowest layer or say which layer a value came from, and is another dependency.
- **Erroring on unknown keys**: every existing file would break when a setting is removed. **Writing a commented default file on first run**: the copy goes stale.
- **A round-trip YAML library so `config set` keeps comments**: a new runtime dependency for one command. **Patching the one line in the file**: nested keys, absent keys and flow style make it a second YAML parser. **A `config unset` command**: not asked for; `config edit` removes a key.
- **`config show` printing defaults with a warning when the file is broken**: exit 0 with output that ignores the user's file. **`config set` repairing a broken file**: it would rewrite a file it could only partly read.
- **The `logging` module for user messages**: levels and handlers for a dozen calls. **Symbols with an ASCII fallback**: two renderings for no information.
- **A `run` command with `tlc` as its alias**, **`check-java` beside `doctor`**: aliases for old names, and tlaup makes clean breaks instead. **`cache prune` beside `clean`**: one command with options is enough.
- **Typer's `--show-completion`**: detects the shell from the parent process, cannot print another shell's script, and brings `--install-completion`. **Hand-written shell scripts**: must match the installed Typer's protocol, which its own templates do. **A `completion install` command**: writes into shell start-up files.

## Tests that prove it

- `tests/unit/test_command_tree.py`: the registered commands, arguments and long options are exactly the tree written out by hand.
- `tests/unit/test_cli_reference.py`: `docs/reference/cli.md` matches the help, and every command has a description.
- `tests/unit/test_typer_contract.py`: the Typer names tlaup relies on, public and private, so an upgrade that changes one says which.
- `tests/unit/config/`: the layers, the merge, the warnings, validation messages, `config set` writing, the editor.
- `tests/features/config.feature`: the config commands, with a good and a broken file.
- `tests/features/errors.feature`: one scenario per kind of error, the command line checked before settings, and what each message must carry.
- `tests/unit/cmd/test_completion.py`, `test_completion_process.py`, `tests/features/completion.feature`, `tests/integration/test_completion.py`: the completers, the protocol of each shell as a real process, and the scripts in real shells.
- `tests/unit/test_doctor.py`, `tests/features/doctor.feature`: each check and its level.
- `tests/unit/cmd/`, `tests/unit/test_tool_commands.py`: what the commands do that a feature scenario cannot reach.
