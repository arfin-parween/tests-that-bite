---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

claude wrote tests/test_pricing.py for pricing.py last week and they're all green, but we just shipped a bug where orders of exactly $50 got charged shipping. how good are these tests really? fix them so this doesnt happen again

Input files: pricing.py, tests/test_pricing.py
