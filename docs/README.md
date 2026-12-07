# Documentation

Start here, then open only what the task needs. Each folder has its own index that says, per document, when to read it.

| Where | What it holds | Read it when |
| --- | --- | --- |
| [contributing/](contributing/README.md) | Development setup, commands, the code map, conventions (commits, comments, pull requests, documentation), releasing. | You run, test, commit or release. |
| [architecture/](architecture/README.md) | Floor plans of what is built, one per area: the shape that is hard to see in the code, the rules that always hold, what was rejected and why, and the tests that prove it. | Before working in the code, and when you change an area. |
| [why.md](why.md) | Questions and answers on why tlaup works the way it does, for the questions that cut across areas: exit codes, stdout and stderr, naming builds, supported builds and systems, clean breaks, prompts, options. | You wonder why tlaup behaves as it does, or change something every command shares. |
| [research.md](research.md) | What was researched before the rewrite: each question, why it was asked, and the gist of the answer. | You need to know what was measured about TLC, upstream or a library before relying on it. |
| [reference/](reference/cli.md) | The command-line reference, generated from the code by `uv run poe docs-cli`; do not edit it by hand. And [the configuration reference](reference/configuration.md): every setting, its default, its variable, and the folder variables. And [the JSON Schema](reference/json-result.schema.json) of what `--json` prints, generated from the code. | You need a command's exact arguments and options, a setting, or the fields of a JSON document. |
| [examples/](examples/) | Example specs, some with custom Java modules. | You need a spec to run, or work on the examples. |
| [../specs/](../specs/README.md) | The TLA+ specs of the parts where processes race (run folders, the tools store, the launcher's signals): what TLC checked, with which bounds, and what it found. Not part of the product. | You change or review the run folders, the store's mutations or the signal handling, or their stateful tests in `tests/stateful/`. |
