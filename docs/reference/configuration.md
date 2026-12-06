# Configuration

tlaup's settings, where they come from, and what each one does. The commands that show and change them are under [`tlaup config`](cli.md#tlaup-config).

## Where settings come from

Each setting is taken from the first of these that sets it, highest first:

1. a command-line option, where the setting has one (for example `--workers` for `tlc.workers`);
2. an environment variable, `TLAUP_` and the setting's name in capitals with `.` as `_` (`tlc.workers` is `TLAUP_TLC_WORKERS`);
3. the user's config file, `config.yaml` in tlaup's config folder (`tlaup config path` prints it);
4. the defaults packaged with tlaup.

`tlaup config show` prints every setting in effect and the layer it came from. A list setting given in the environment is comma-separated (`TLAUP_TOOL_TOKEN_HOSTS=ghe.example.com,other.example.com`). `java.opts` has no variable of its own: `TLAUP_JAVA_OPTS` adds options at run time instead of replacing the setting (see `java.opts` below).

The config file is YAML, nested by section:

```yaml
tlc:
  workers: 4
  keep: true
```

`tlaup config set tlc.workers 4` writes it for you; it rewrites the file and does not keep comments, so use `tlaup config edit` to keep them. An unknown key is reported as a warning, with the known key it most likely meant when there is a close one, and the rest of the file is still used. A file that does not parse stops the commands that need settings with the file and the line; `config path` and `config edit` still work, so it can be fixed.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `tlc.workers` | `auto` | TLC's worker threads: a number, or `auto` for one per core. `--workers` on `tlc`. |
| `tlc.keep` | `false` | Keep a run's folder when the run stops before it finishes and has a complete checkpoint, so it can be resumed. `--keep` on `tlc`. |
| `tlc.plain` | `false` | Plain output on a terminal too: each line as it arrives, no live view. `--plain` on `tlc`. |
| `tlc.refresh_interval` | `1.0` | How often the live view is redrawn, in seconds. `--refresh-interval` on `tlc`. |
| `java.min_version` | `11` | The oldest Java tlaup accepts, for `java` and `javac`, and the `--release` modules are compiled for. |
| `java.opts` | `-XX:+IgnoreUnrecognizedVMOptions`, `-XX:+UseParallelGC` | JVM options for every Java tool tlaup starts. `TLAUP_JAVA_OPTS` (split as a shell would) and each `--java-opt` are added after them, so a later option wins; `JAVA_OPTS` is not read. |
| `module_path` | none | A folder of TLA+ modules added to every run's `-DTLA-Library` and classpath. A relative path is read against the folder tlaup runs in; an empty variable means unset. |
| `module_lib_path` | none | A folder whose jars are added to every run's classpath. As `module_path` for relative and empty values. |
| `tool.repository` | `https://api.github.com/repos/tlaplus/tlaplus` | The GitHub API address of the repository tools are installed from. Must be `https`, with no user name, password, query or fragment. |
| `tool.token_hosts` | none | Hosts besides `api.github.com` that may receive the GitHub token (`GH_TOKEN`, else `GITHUB_TOKEN`), for a GitHub Enterprise server named in `tool.repository`. The token is never sent anywhere else. |

## Folders

tlaup keeps its files in three folders, from the platform's user folders by default. They are set by environment variables only, not by settings:

| Variable | Moves |
| --- | --- |
| `TLAUP_HOME` | all three, to `config/`, `cache/` and `data/` under it |
| `TLAUP_CONFIG_DIR` | the config folder (where `config.yaml` is) |
| `TLAUP_CACHE_DIR` | the cache folder (installed builds, modules, run folders) |
| `TLAUP_DATA_DIR` | the data folder (nothing is kept there yet; `tlaup doctor` checks it) |

A folder variable wins over `TLAUP_HOME`. A relative path in any of them is refused.

## Other variables

| Variable | What it does |
| --- | --- |
| `TLAUP_AUTO_INSTALL` | `stable` or `rolling`: what the first run installs without asking, as `--auto-install`. |
| `GH_TOKEN`, `GITHUB_TOKEN` | A GitHub token, to raise the rate limit from 60 to 5,000 requests an hour. |
| `JAVA_HOME` | Where Java is looked for first, before `PATH`. |
| `NO_COLOR` | No colour in tlaup's output. |
