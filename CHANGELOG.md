# Changelog

## Unreleased

- Added an optional SkillSpector v2.5.0 CLI adapter with a minimized, fail-closed security evidence contract.
- Added non-compensating `allow`, `review`, `block`, and `unverified` security gates before third-party installation.
- Added tests for High/Critical blocking, incomplete coverage, failed execution, unavailable scanner, and invalid reports.
- Release gate: `manual-contraction-reviewed` on 2026-08-04; kept the adapter stdlib-only and SkillSpector optional.
- Added separate package-adoption and capability-distillation decisions.
- Added `distill-selective` for repositories that should not be installed but contain reusable logic.
- Added licensing and independent-implementation boundaries for distilled capabilities.
- Added an evaluation case for extracting Skills from a non-Skill engineering repository.
- Added a post-feature complexity contraction gate for release and packaging readiness.

## 0.1.0 - 2026-06-15

First GitHub-ready release candidate.

- Renamed the public skill to `skill-radar`.
- Added demand-first skill recommendation workflow.
- Added candidate classification for skills, skillpacks, plugin marketplaces, MCP servers, libraries, templates, workflow ideas, and role packs.
- Added H0-H3 privacy and permission model.
- Added public demo pack with mock data only.
- Added eval prompts and local preflight script.
- Excluded private/internal pilot records from the public package.
