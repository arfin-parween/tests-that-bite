# Contributing

Thanks for helping out! First-time contributors are welcome.

## Pick something to work on

- Look for issues labelled [`good first issue`](https://github.com/arfin-parween/tests-that-bite/issues?q=is%3Aopen+label%3A%22good+first+issue%22) or [`help wanted`](https://github.com/arfin-parween/tests-that-bite/issues?q=is%3Aopen+label%3A%22help+wanted%22).
- Comment on the issue before you start, so two people don't do the same work.
- Have a new idea or found a bug? Open an issue first so we can discuss it.

## Set up

You need Python 3 and pytest. Fork the repo on GitHub, then:

```bash
git clone https://github.com/<your-username>/tests-that-bite
cd tests-that-bite
python -m pip install pytest
git switch -c my-change
```

## Check your change

Run the pricing example:

```bash
cd examples/pricing
python ../../scripts/mutate.py --mutants mutants.json --cmd "python -m pytest -q -x tests_before"
python ../../scripts/mutate.py --mutants mutants.json --cmd "python -m pytest -q -x tests_after"
```

The scores should be **1/8** for `tests_before` and **8/8** for `tests_after`. Then run `git status` to confirm that only the files you meant to change have changed.

## Open a pull request

- Keep each PR to one fix or feature.
- Write `Fixes #<issue number>` in the description if it closes an issue.
- Say what you changed and how you tested it.

## Guidelines

- `scripts/mutate.py` uses only the Python standard library. Please don't add dependencies to it.
- It edits people's source files, so every change must still restore them exactly, even when a run is interrupted.
- It should work on Windows, macOS and Linux.

## Where things are

| Path | What it is |
|---|---|
| `SKILL.md` | The instructions Claude follows |
| `scripts/mutate.py` | Plants the bugs, runs the tests, restores the files |
| `references/mutant-catalog.md` | Patterns for realistic bugs |
| `examples/pricing` | The demo from the README |
| `evals/` | Test cases for the skill itself |
