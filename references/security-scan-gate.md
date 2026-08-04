# Security Scan Gate

This reference defines how Skill Radar consumes security evidence from an external scanner without turning the recommendation skill into a scanner implementation.

## Architecture

```text
Skill Radar demand and overlap assessment
  -> optional SkillSpector CLI
  -> scripts/skillspector_adapter.py
  -> normalized security evidence
  -> Skill Radar gate decision
  -> user confirmation before installation
```

Skill Radar owns policy and the final recommendation. SkillSpector owns vulnerability detection. The adapter owns process execution, schema validation, evidence minimization, and fail-closed mapping.

The integration was developed against NVIDIA SkillSpector `v2.5.0`. SkillSpector is an Apache-2.0 project; this repository invokes its public CLI and independently normalizes its JSON contract. It does not vendor the scanner or its detection rules.

## Optional Runtime

SkillSpector is deliberately not a required dependency of the Skill Radar package. Install it in an isolated Python 3.12+ environment and pin the version used for evidence.

Example:

```bash
uv tool install "git+https://github.com/NVIDIA/skillspector.git@v2.5.0"
skillspector --help
```

Default Skill Radar invocation:

```bash
python scripts/skillspector_adapter.py ./candidate-skill \
  --source-ref <commit-or-tag> \
  --output security-evidence.json \
  --raw-report skillspector-raw.json
```

Use `--skillspector <path>` when the executable is not on `PATH`. Use `--use-llm` only after confirming credentials, cost, and whether the scanned content may be sent to the configured provider.

The configured scanner executable is trusted code and will be launched locally. Pin it to a reviewed SkillSpector installation; do not point `--skillspector` or `SKILLSPECTOR_COMMAND` at an executable supplied by the candidate being scanned.

Static mode does not call an LLM. SkillSpector may still query OSV.dev for dependency vulnerability information and falls back to its offline list when OSV is unavailable. Scanning a Git URL also requires network retrieval. Scan a fixed local clone when an immutable commit and tighter network boundary are required.

MCP mode is outside this integration. The CLI is easier to pin, inspect, test, and fail closed, and it does not add a persistent server to the user's agent runtime.

## Normalized Contract

The adapter emits `skill-radar-security-v1` JSON with:

- requested target, resolved source, and optional commit/tag
- scanner name, version, process exit code, and effective static/LLM mode
- execution success, upstream completeness, requested-scope completeness, coverage, uninspected counts, and minimized ledger exceptions
- aggregate score, severity, and recommendation
- finding counts plus rule ID, category, severity, confidence, file, and line
- final `allow | review | block | unverified` gate with reason codes

The adapter requires the upstream `execution_successful` and `analysis_completeness.is_complete` fields. Missing or invalid contract fields fail closed as `unverified`.

SkillSpector `v2.5.0` reports global `is_complete: false` in `--no-llm` mode because semantic analyzers are deliberately disabled. Skill Radar therefore also computes `requested_scope_complete`. Static scope is complete only when coverage is 100%, no file is partially or entirely uninspected, and no ledger exception exists. This exception does not hide real coverage gaps; any such gap still becomes `review` or `unverified`.

Raw matched text, code snippets, remediation text, and scanner stderr are excluded from normalized output. They may contain prompt injection, secrets, or private implementation details. Preserve a raw report only in a controlled artifact location when deeper triage is required.

## Policy Mapping

Order matters:

1. A High/Critical issue or `DO_NOT_INSTALL` verdict returns `block`, even if aggregate scoring is unexpectedly low.
2. Without an observed blocking finding, SkillSpector process code `2`, failed execution, fatal ledger exceptions, or an entirely uninspected file returns `unverified`.
3. Nonfatal file-coverage exceptions, Medium/Caution findings, or an LLM request that fell back to static analysis returns `review`.
4. Only a successful requested-scope-complete scan with no review or blocking signal returns `allow`.

`allow` means the scan produced no policy-blocking evidence. It is not a guarantee of safety, usefulness, license compatibility, runtime correctness, or user fit.

## Exit Codes

The adapter uses codes that do not collide with SkillSpector's own `0/1/2` contract:

| Code | Gate |
| --- | --- |
| `0` | `allow` |
| `10` | `review` |
| `20` | `block` |
| `30` | `unverified` |

Consumers should read the normalized JSON instead of relying only on the exit code.

## AgentShield Boundary

SkillSpector is the preferred install-candidate scanner when available. AgentShield remains useful as a second opinion for high-risk hooks, MCP/tool permissions, secret exposure, or when SkillSpector output is disputed. Running both scanners on every candidate adds latency and duplicate findings without improving the demand/overlap decision.

## Verification

Run:

```bash
python -m unittest discover -s tests -v
python scripts/preflight_check.py .
```

Before release, also run the adapter against:

1. a known-safe fixture
2. a known-malicious fixture
3. the current Skill Radar source

Record scanner version, source ref, normalized gate, raw report path, and any false-positive triage. Never convert an incomplete or failed run into a clean result.
