# Security Policy

Skill Radar is a recommendation skill. It should not directly install packages, configure credentials, connect accounts, publish content, or mutate production systems.

Skill Radar may invoke an explicitly configured SkillSpector CLI as a read-only analysis step. The scanner is optional, external, and must not be treated as proof that a candidate is harmless.

Security-gate rules:

- High/Critical findings and `DO_NOT_INSTALL` verdicts block installation recommendations.
- Failed execution, fatal scan exceptions, invalid reports, and entirely uninspected files are `unverified`, not clean.
- Nonfatal file-coverage gaps require review. Static mode may still satisfy requested-scope completeness when only LLM analyzers are intentionally disabled and all files are covered.
- Normalized reports omit matched text and code snippets by default because scanner evidence can itself contain prompt injection or secrets.
- LLM scanning of private content requires an explicit data-transfer decision.
- Static scanning may query OSV.dev for dependency vulnerability data; use a controlled environment when that network call is not acceptable.

## Report A Concern

Open a GitHub issue if you find:

- Instructions that encourage reading private files without authorization.
- Prompts that copy raw private history into public output.
- Dangerous install or credential-handling behavior.
- Repository evaluation logic that ignores permission or data-transfer risk.

## Design Boundary

The skill may recommend an install state. It must not execute installation unless the user explicitly authorizes that exact action in their own environment.

Sensitive context is H3 and requires explicit approval:

- Browser profiles.
- Credentials, cookies, tokens, or API keys.
- Account data.
- Private messages.
- Raw customer data.
- Payment or legal records.
