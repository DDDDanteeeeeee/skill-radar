# GitHub Release Plan

## Repository Name

`skill-radar`

## Tagline

Stop installing random agent skills. Install the ones that fit your work.

## Description

Demand-first recommender for Codex, Claude, and agent skill stacks. Classifies skills, skillpacks, MCP servers, tools, templates, and role packs before recommending install, selective install, record, defer, pass, or reject.

## Suggested GitHub Topics

- `agent-skills`
- `codex`
- `claude-code`
- `skill-recommender`
- `ai-agents`
- `developer-tools`
- `mcp`
- `llm-tools`

## Released Baseline

Release tag: `v0.1.0`

Artifacts:

- `skill-radar.skill`
- `skill-radar-github-source.zip`

## Next Release

The next version number has not been selected. It must include the capability-distillation update and the optional SkillSpector security gate, with fresh artifacts and validation evidence. Do not move the `v0.1.0` tag or reuse its artifacts.

## README Positioning

Lead with:

> Stop collecting random agent skills. Install the ones that fit your real work.

Then show the seven recommendation states, the optional security gate, and one short example.

## Growth Loop

1. Publish repository.
2. Ask users to submit candidate repos through the issue template.
3. Turn good issues into eval cases.
4. Add more classification examples.
5. Use stars as the first adoption signal.

## Do Not Publish

- Internal pilot records.
- Private project paths.
- User memory files.
- Obsidian vault contents.
- Credentials, cookies, tokens, or account data.

## Launch Checklist

- [ ] Repository is public.
- [ ] README first screen explains the problem.
- [ ] `SKILL.md` frontmatter says `name: skill-radar`.
- [ ] Post-feature complexity contraction is complete: `ponytail-reviewed`, `manual-contraction-reviewed`, or `blocked: <reason>`.
- [ ] SkillSpector adapter tests and safe/malicious fixture pilots pass.
- [ ] The current Skill Radar source is scanned; every `review` finding is triaged, and raw scanner evidence is excluded from public artifacts.
- [ ] `python scripts/preflight_check.py .` returns `READY_FOR_GITHUB_RELEASE`.
- [ ] Next release includes newly built `.skill` and source zip artifacts.
- [ ] Issue template asks for candidate URL, installed overlap, desired workflow, and permission boundary.
