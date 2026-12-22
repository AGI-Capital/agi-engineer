========
Overview
========
agi.engineer [v-2026.12.0]


.. start-badges


|docs|

.. |docs| image:: https://readthedocs.org/projects/agi-engineer/badge/?style=flat
    :target: https://agi-engineer.readthedocs.io/
    :alt: Documentation Status

.. |commits-since| image:: https://img.shields.io/github/commits-since/AGI-Capital/agi-engineer/v2026.12.0.svg
    :alt: Commits since latest release
    :target: https://github.com/AGI-Capital/agi-engineer/compare/v2026.12.0...main


.. end-badges

Python package for AGI Engineer.

Installation
============

::

    python -m pip install -e .

You can also install the in-development version with::

    pip install https://github.com/AGI-Capital/agi-engineer/archive/main.zip


Documentation
=============

https://agi-engineer.readthedocs.io/

Documentation sources are in ``docs``. Build the HTML documentation with::

    pip install -e ".[docs]"
    python -m sphinx -b html docs build/docs

Development
===========

Install the project in editable mode with the development dependencies::

    pip install -e .[dev]

Run the test suite directly with::

    pytest

Run linting and formatting with::

    python -m ruff check --fix .
    python -m ruff format .

To include coverage use::

    pytest --cov --cov-report=term-missing

Check package import rules with::

    lint-imports

Build a release wheel with::

    python resources/scripts/deploy.py --src . --output-dir wheelhouse
