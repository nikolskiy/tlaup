"""No module under src/tlaup imports click or a private Typer module, so a Typer upgrade cannot break it unseen.

Typer carries its own copy of Click as `typer._click`; `click` is not installed. The one exception is
`tlaup/cmd/completion.py`, which speaks Typer's completion protocol.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "tlaup"
EXCEPTIONS: frozenset[str] = frozenset({"tlaup/cmd/completion.py"})  # the one module of the completion protocol


def _forbidden(module: str) -> bool:
    parts = module.split(".")
    if parts[0] == "click":
        return True
    return parts[0] == "typer" and any(part.startswith("_") for part in parts[1:])


def _imports(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.append((node.lineno, node.module))
            found.extend((node.lineno, f"{node.module}.{alias.name}") for alias in node.names)
    return found


def test_the_check_itself() -> None:
    assert _forbidden("click")
    assert _forbidden("click.core")
    assert _forbidden("typer._click")
    assert _forbidden("typer._completion_shared")
    assert not _forbidden("typer")
    assert not _forbidden("typer.core")
    assert not _forbidden("typer.core.TyperGroup")
    tree = ast.parse("from typer import _click\nimport click\nfrom typer.core import TyperGroup\n")
    assert [name for _, name in _imports(tree) if _forbidden(name)] == ["typer._click", "click"]


def test_no_private_imports() -> None:
    modules = sorted(SRC.rglob("*.py"))
    assert modules, f"no modules found under {SRC}"
    offending = []
    for path in modules:
        relative = path.relative_to(SRC.parent).as_posix()
        if relative in EXCEPTIONS:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        offending.extend(f"{relative}:{line}: {name}" for line, name in _imports(tree) if _forbidden(name))
    assert offending == [], "imports of click or private Typer modules:\n" + "\n".join(offending)


def test_the_exception_is_the_one_module_that_imports_typers_completion() -> None:
    """Every private Typer import is in `tlaup/cmd/completion.py`, and `cli.py` reaches completion through it only."""
    private = {
        path.relative_to(SRC.parent).as_posix()
        for path in SRC.rglob("*.py")
        if any(_forbidden(name) for _, name in _imports(ast.parse(path.read_text(encoding="utf-8"))))
    }
    assert private == EXCEPTIONS, f"modules that import a private Typer module: {sorted(private)}"
    cli = ast.parse((SRC / "cli.py").read_text(encoding="utf-8"))
    completion = [name for _, name in _imports(cli) if "completion" in name]
    assert completion
    assert all(name.startswith("tlaup.cmd.completion") for name in completion), f"cli.py imports {completion}"
