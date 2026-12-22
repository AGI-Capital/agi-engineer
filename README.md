<div align="center">

<h2 align="center">agi.engineer</h2>
<h4 align="center">Python package for AGI Engineer.</h4>
<h5 align="center">[v-2026.12.0]</h5>

<p align="center">

  <a href="https://github.com/AGI-Capital/agi-engineer/actions/workflows/ci.yml">
    <img src="https://github.com/AGI-Capital/agi-engineer/actions/workflows/ci.yml/badge.svg?branch=main" alt="Tests">
  </a>

  <a href="#overview">Overview</a> &bull;
  <a href="#installation">Installation</a> &bull;
  <a href="#documentation">Documentation</a> &bull;
  <a href="#development">Development</a>
</p>
</div>

# Overview

Python package for AGI Engineer.


# Installation

From the repository root, use Python 3.11 or newer.

```console
python -m pip install -e .
python -c "import agi.engineer; print(agi.engineer.__version__)"
python -m agi.engineer --help
```

The `agi-engineer` command runs the same CLI as `python -m agi.engineer`.

# Documentation

Documentation sources are in `docs`. Build the HTML documentation with:

```cmd
python -m pip install -e ".[docs]"
python -m sphinx -b html docs build/docs
```

Open `build/docs/index.html` to read the generated documentation.

# Project structure

```text
src/
    agi/engineer/                   # Importable package and CLI
    .info/                          # Authors and changelog
docs/                               # Sphinx documentation
tests/                              # Package tests
resources/
    configs/                        # Application configuration examples
    envs/                           # Conda environment
    images/                         # Logos and documentation images
    scripts/                        # Release tooling
.github/workflows/                  # CI, versioning, and releases
```

# Development

Install the project in editable mode with the development dependencies:

```cmd
> pip install -e .[dev]
```

Run the test suite directly with `pytest`:

```cmd
> pytest
```

Run linting and formatting with Ruff:

```cmd
> python -m ruff check --fix .
> python -m ruff format .
```

To include coverage:

```cmd
> pytest --cov --cov-report=term-missing
```

Check the package import rules with `lint-imports`.

Build a release wheel in an isolated staging directory with:

```cmd
python resources/scripts/deploy.py --src . --output-dir wheelhouse
```

The script verifies the wheel and copies it into `wheelhouse`.

# Publishing

The release workflow stays disabled until you set the GitHub repository variables
`PYPI_BUCKET`, `AWS_ENDPOINT_URL`, and `AWS_REGION`. Store the upload credentials
in the `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` repository secrets.
