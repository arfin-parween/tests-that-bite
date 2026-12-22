# tests-that-bite

**Day 1 of [30 Days of Claude Skills](https://github.com/arfin-parween/30-days-of-claude-skills)**

![Before and after: the original 7 tests caught 1 of 8 planted bugs; after the skill, the tests catch 8 of 8](assets/before-after.png)

Your AI wrote 7 tests. They're all green. They caught **1 of 8** real bugs.

`tests-that-bite` makes Claude prove its tests work: it plants small, realistic bugs in your code, runs your suite, and keeps strengthening the tests until every bug gets caught.

```
BEFORE  (typical AI-written tests)          AFTER  (tests-that-bite)
  M1  SURVIVED  free shipping off by one      M1  KILLED
  M2  SURVIVED  intl orders ship free         M2  KILLED
  M3  SURVIVED  coupons case-sensitive        M3  KILLED
  M4  SURVIVED  wrong SAVE25 rate             M4  KILLED
  M5  SURVIVED  wrong shipping price          M5  KILLED
  M6  SURVIVED  quantity ignored              M6  KILLED
  M7  SURVIVED  discount/shipping order       M7  KILLED
  M8  KILLED    bad coupon ignored            M8  KILLED

Mutation score: 1/8 (12%)                   Mutation score: 8/8 (100%)
```

That's real output from [`examples/pricing`](examples/pricing): same code, same 9 planted bugs (one is provably harmless and not scored). Run it yourself:

```bash
git clone https://github.com/arfin-parween/tests-that-bite
cd tests-that-bite/examples/pricing
python ../../scripts/mutate.py --mutants mutants.json --cmd "python -m pytest -q -x tests_before"
python ../../scripts/mutate.py --mutants mutants.json --cmd "python -m pytest -q -x tests_after"
```

## Why another mutation-testing thing?

Mutation tools exist (mutmut, Stryker, PIT), but they flip operators mechanically. Modern models already catch most of those crude mutants, so the score looks great and tells you little.

This skill plants the bugs that actually ship:

- **Bugs from your git history.** Past fixes get re-introduced as mutants. If it broke once, your tests should guard it.
- **Bugs from your spec.** Every rule in a docstring or ticket ("free shipping at 50 *or more*") becomes a boundary mutant.
- **Subtle patterns.** Off-by-one, wrong rule order, swallowed errors, case sensitivity, units. See the [mutant catalog](references/mutant-catalog.md).

Then it fixes the gaps with tests that assert concrete values, not `is not None`.

## What Claude does with this skill

1. Runs your tests to get a green baseline.
2. Spots weak patterns: assert-on-mock, `> 0`, `raises(Exception)`, no boundaries.
3. Designs 6–12 realistic mutants (git history → spec → catalog).
4. Runs them with [`scripts/mutate.py`](scripts/mutate.py), which always restores your files.
5. Writes or fixes a test for every survivor; marks provably harmless mutants as equivalent.
6. Reports the before/after score with a table.

It triggers when you write or review tests, or say things like *"are these tests any good?"*, *"tests pass but the bug shipped"* or *"harden the tests"*.

## Install

**Claude Code** (personal, all projects):

```bash
git clone https://github.com/arfin-parween/tests-that-bite ~/.claude/skills/tests-that-bite
```

That's it. For one project only, clone it into `.claude/skills/tests-that-bite` inside that project instead.

To update later: `git -C ~/.claude/skills/tests-that-bite pull`

**Claude.ai**: download the repo as a ZIP (Code → Download ZIP) and upload it under Settings → Capabilities → Skills.

## Works with

Any language and test runner. The script only needs Python 3 and a test command that exits non-zero when tests fail: `pytest`, `jest`, `vitest`, `go test`, `cargo test`, `mvn test`, `rspec`…

## Safety

The script backs up each file before mutating it and restores it after every run, including on Ctrl-C. If something kills it mid-run, `python mutate.py --restore --cwd <project>` puts everything back. It refuses to start if a previous run left a backup behind.

## Contributing

Contributions are welcome, including your first one. Pick a [`good first issue`](https://github.com/arfin-parween/tests-that-bite/issues?q=is%3Aopen+label%3A%22good+first+issue%22) and see [CONTRIBUTING.md](CONTRIBUTING.md) to get started.
