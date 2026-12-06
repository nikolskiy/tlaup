# Modules and Java

How Java override modules are built and registered, which classes and folders a run puts on TLC's classpath, and how tlaup finds Java, checks its version and passes options to it. Code: `src/tlaup/modules/` and `src/tlaup/java/` (`classpath.py`, `locate.py`, `opts.py`). Starting Java and its signals are in the [runner](runner.md#the-launcher); which override classes a run passes and the check before it are there too.

## Modules

A module is a folder with any of `modules/` (TLA+ modules), `tlc2/overrides/` or `modules/tlc2/overrides/` (Java sources of override classes) and `lib/` (jars). `module add PATH` registers it under the folder's name in `<cache>/module/<name>/`.

- **Names are checked once, by one function**, used wherever a name becomes a path: a letter or digit, then letters, digits, `.`, `_` or `-`, at most 64 characters. That excludes separators, absolute paths, a leading dot and drive letters. As a second, independent check, the registry resolves the path and asserts its parent is the modules folder. A folder whose name does not pass is refused with a hint to rename it.
- **The build happens in a temporary folder** under `<cache>/module/.tmp/`: copy `lib/`, `modules/` and `tlc2/`, compile, find the override classes, write the service file and `module.json`, then swap it into place under the modules lock (the old one moved aside, the new one moved in, the old one deleted). Any failure removes the temporary folder and leaves the registered module untouched. Leftovers of a killed `module add` older than a day are removed by the next one.
- **The compile classpath is narrow**: the pinned build's `tla2tools.jar` and the module's own `lib/*.jar`, sorted by name; not the other registered modules, not `module_lib_path`. So a module compiles the same on every machine, whatever else is registered there. This is narrower than 0.8.
- **`javac -encoding UTF-8 --release 11`**, with the minimum Java version as the release, so the classes load on every Java tlaup supports; without it a class built by a newer JDK is refused by an older JVM. `javac` is found and version-checked on its own, since it can belong to another JDK than `java`. The compiler has a 300-second timeout.
- **Override classes are found in the compiled output, not the source.** A small class-file reader walks each `.class` header (constant pool, super class, interfaces) and takes the classes that implement `tlc2.overrides.ITLCOverrides`, directly or through a superclass in the same module; abstract classes and interfaces are skipped. They are written to the module's `META-INF/services/tlc2.overrides.ITLCOverrides`. The same reader serves the check before a run.
- **`module.json`** records when and from where the module was built, the `javac` version, the release, the build it was compiled against, and the override classes. Modules are listed and applied in name order (Python's string order), as 0.8 applied them.
- `module add` says whether it added or replaced the module, with no prompt, and runs the override check against the pinned build, printing the same warnings a run would.

## The classpath of a run

The order decides which class TLC loads, so it is kept from 0.8 and built in one place (`ClasspathResolver`). The layers, most specific first, are the command line, the project, the config (`module_path`, `module_lib_path`) and the registered modules in name order:

1. the project's `classes/`, ahead of the tools jar, so its classes win;
2. the folders of TLA+ modules: the project's `modules/`, the folder `module_path` names, then each registered module's `modules/`;
3. each registered module's `classes/`;
4. the build's `tla2tools.jar`;
5. the jars directly in the project's `lib/`, in the `module_lib_path` folder, and in each registered module's `lib/`, each folder's jars sorted by name.

An entry that appears twice keeps its first place. `-DTLA-Library` lists the folders of step 2 in the same order, and is left out when empty. A relative `module_path` or `module_lib_path` is read against the working folder. Which folder is the project is the runner's [project root](runner.md#the-spec-the-cfg-and-the-working-folder).

## Java

- **Finding Java**: `JAVA_HOME/bin/java` first, then `PATH`; the same for `javac`. `JAVA_HOME` is how users and CI images say which JDK they mean. A `JAVA_HOME` that holds no `java` gives a warning and falls back to `PATH`, rather than stopping a setup that works.
- **The JVM options of a run**, in order (later ones win in the JVM): the setting `java.opts` (default `-XX:+IgnoreUnrecognizedVMOptions -XX:+UseParallelGC`), then `TLAUP_JAVA_OPTS` split like a shell would, then each `--java-opt` as given. The environment adds to the setting instead of replacing it, so setting a heap size does not lose the garbage collector option. `JAVA_OPTS` is not read. The launcher puts its own options (the lifeline agent and the UTF-8 encodings) before all of these.
- **One Java start per run.** The TLC version is never asked of Java: before the run the build is shown as the store knows it, from the jar's manifest, and during the run the parser reads TLC's version line. The `java -version` check is remembered in `<cache>/java.json`, keyed by the executable's resolved path, size and modification time, so it runs again only after Java changes. A version manager's launcher (a script, a file not named `java`, the macOS `/usr/bin/java` stub) is never remembered, because it picks a JDK by folder. `javac -version` is remembered the same way.
- **Failures are told apart**: no `java` at all, or one without the execute bit (not set up, code 3); a `java` the system cannot start (failed, code 5, with the path and the system's message); a Java older than the minimum (not set up, naming the version found).

## Rules that always hold

- A module name never escapes the modules folder.
- A failed `module add` leaves the registered module as it was.
- The classpath order and `-DTLA-Library` follow the layers above, each entry once.
- Java is started once per run when its check is remembered; the TLC version is never asked of Java.

## Considered and rejected

- **Checking only that a module's resolved path stays inside the modules folder**: lets through names that are legal paths but awkward everywhere else (spaces, a leading dash, a trailing dot on Windows), and the name is also written into `module.json` and listings. **Quoting odd names**: nothing needs them.
- **Building in place with a backup copy**: two copies of every module on every add. **Compiling in the user's source folder**: writes into a folder tlaup does not own.
- **Compiling against the other registered modules and `module_lib_path`**, as 0.8 did: the same module would compile on one machine and fail on another. A wider classpath can be added later without breaking anything; a narrower one could not.
- **Finding override classes by reading the Java source**: a lexer is more code than the class-file reader and still a guess about what `javac` produces. **Asking Java by reflection**: one more JVM start and a class to ship.
- **Keeping `JAVA_OPTS`**: other Java programs read it too. **The environment replacing the setting**: loses the defaults. **One `--java-opts "..."` string**: needs a second layer of quoting.
- **`PATH` before `JAVA_HOME`**: the variable is how a user names a JDK, and Maven and Gradle read it first. **Failing when `JAVA_HOME` holds no `java`**: a stale variable would stop a working setup. **Searching well-known install folders**: guesses, different on every platform.
- **Checking the Java version on every run**: a JVM start for an answer that changes a few times a year. **Skipping the check**: TLC's message for an old Java is a class-version error with no hint. **Reading the JDK's `release` file**: not in every distribution.

## Tests that prove it

- `tests/unit/modules/test_registry.py`: names, the second path check, the order.
- `tests/unit/modules/test_build.py`, `test_classfile.py`: the build in a temporary folder with the fake `javac`, the narrow compile classpath, failures leaving the old module, and the class-file reader.
- `tests/features/modules.feature`: `module add`, `list`, `remove` and `dir`, the override warnings at add time.
- `tests/unit/java/test_classpath.py`: the classpath layers and order, and `-DTLA-Library`.
- `tests/unit/java/test_locate.py`, `test_opts.py`: finding `java` and `javac`, the remembered check and when it is not remembered, the version forms, the option layers.
- `tests/integration/test_modules.py`: modules built with a real `javac` and loaded by real TLC.
