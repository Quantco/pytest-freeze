# Development

`pytest-freeze` uses [pixi](https://pixi.sh) to manage its development environments. After cloning the repository,
install the default environment, which includes the package itself, and the pre-commit hooks:

```bash
pixi install
pixi run pre-commit-install
```

All commands run in a pixi environment, so prefix them with `pixi run` (e.g. `pixi run pytest`).

## Running Tests

```bash
pixi run test
```

The default environment includes the optional dependencies (`polars`, `dataframely`, `diffly`, `pydantic`). The
`minimal-*` environments do not, and verify that `pytest-freeze` works with only its core dependencies. Run their tests
with:

```bash
pixi run -e minimal-py311 test-minimal
```

## Linting

The pre-commit hooks format and lint all changed files on commit. To run them on all files:

```bash
pixi run lint
```

## Documentation

The documentation is built with [zensical](https://zensical.org) and
[mkdocstrings](https://mkdocstrings.github.io/python/). Serve it locally with live reloading:

```bash
pixi run docs
```

To build the documentation the same way as CI, which fails on any warning (e.g. a broken cross-reference):

```bash
pixi run docs-build
```

The CLI reference (`docs/reference/cli.md`) is generated from the typer app by `pixi run docs-cli`. A pre-commit
hook regenerates it whenever the CLI changes. API reference pages under `docs/reference/api/` are generated from docstrings. Docstrings use the Google style.
Reference other documented objects with mkdocstrings cross-references, e.g.
``[`FreezeContext`][pytest_freeze.FreezeContext]``.

## Lockfile

After any change to `pixi.toml`, update the lockfile with `pixi lock`.
