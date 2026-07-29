# Packaging Preflight

This checklist defines the GitHub release boundary for Skill Radar.

## Required Files

- `SKILL.md`
- `README.md`
- `LICENSE`
- `CHANGELOG.md`
- `evals/evals.json`
- `examples/public-demo-pack.md`
- `references/privacy-permission-model.md`
- `references/market-refresh-2026-06-15.md`
- `references/packaging-preflight.md`
- `scripts/preflight_check.py`

## Public Package Rules

- Include mock demo only.
- Do not include internal pilot records.
- Do not include private user history.
- Do not include Obsidian vault paths, local memory paths, credentials, cookies, tokens, or account data.
- Do not imply automatic install, account connection, or publishing.

## Release Criteria

- `SKILL.md` frontmatter name is `skill-radar`.
- README explains the problem in the first screen.
- Demo uses mock data.
- Evals use public/mock prompts.
- Complexity contraction gate is complete after feature validation and before artifact build.
- Preflight returns `READY_FOR_GITHUB_RELEASE`.
- `.skill` artifact builds successfully if the active environment supports package generation.

## Complexity Contraction Gate

Run this gate after the feature/demo/eval behavior is stable and before building release artifacts.

- Use `ponytail-review` on the current diff when Ponytail is installed.
- Use `ponytail-audit` on the package directory before a public release candidate when the change is broad.
- If Ponytail is not installed, manually apply the same review: cut unneeded abstractions, duplicate wrappers, unused config, speculative scaffolding, and replaceable dependencies.
- Do not cut privacy controls, H0-H3 permission boundaries, evidence ledger fields, public demo safeguards, evals, preflight checks, security notes, or user-confirmed behavior.
- Rerun validation after every accepted contraction.

Record the result in the release notes or checklist as one of:

- `ponytail-reviewed`
- `manual-contraction-reviewed`
- `blocked: <reason>`

## Check Command

```bash
python scripts/preflight_check.py .
```

Expected:

```text
READY_FOR_GITHUB_RELEASE
```
