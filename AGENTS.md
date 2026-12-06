# Development instructions

Use Documentation-Driven Development (DDD) and the simplest sufficient solution
(KISS/YAGNI). Keep the project maintainable without speculative features,
parallel implementations or unnecessary dependencies.

## Start here

1. Read the local [RepoContext skill](.agents/skills/repocontext/SKILL.md) and its
   [CORE](.agents/skills/repocontext/references/CORE.md).
1. Load [INDEX](docs/repocontext/INDEX.md) and
   [CONTEXT](docs/repocontext/CONTEXT.md), then the relevant component contracts.
1. Check [COVERAGE](docs/repocontext/COVERAGE.md), the relevant entries in
   [MANIFEST](docs/repocontext/MANIFEST.json), and actual source/dependencies.
   Load only the context necessary for the task; expand when correctness needs it.

## Changes

- Treat accepted documentation as intended behavior, source as implementation,
  and actual checks as evidence. Resolve or report conflicts; do not silently
  promote observed behavior to a requirement.
- Document significant contract changes and acceptance criteria before changing
  code. For minor behavior-preserving fixes, use the existing contract.
- Keep `config.json`, schema, generators, runtime templates and validators
  consistent. Change sources, not generated per-node files. Preserve user
  customizations, keys and unrelated work. Never publish secrets.
- Preserve the network and deployment invariants in CONTEXT and the affected
  owners. Do not expand the task into unrelated runtime or architecture changes.
- Verify positive, negative and cross-component cases as applicable. Run
  `./tools/check_config_coverage.py` for configuration coverage; use
  `python3 -m tools.validate` after generation for generated artifact checks.
  Report unavailable tools, skipped checks and unverified target behavior.
- Synchronize affected contracts and evidence with the local SYNC workflow.
  Do not mark unrelated partial reviews complete or refresh unverified baselines.

## Style and documentation

- Python: black and ruff; shell: POSIX sh/BusyBox ash, shfmt and ShellCheck.
  Python and shell lines at most 100 characters; shell indentation four spaces.
  Use underscores in Python filenames and hyphens in shell filenames.
- Follow the applicable project formatter; do not introduce new suppressions
  or reformat unrelated files. Prefer ASCII in technical contracts and scripts.
- Keep README human-facing: English introduction, equivalent Russian summary,
  Russian technical explanations, diagrams, configuration and usage examples.
  Use ASCII punctuation and Cyrillic. Update public commands and descriptions
  when behavior changes; keep internal development contracts in RepoContext.
- No separate regression files unless explicitly requested; retain operational
  validators and configuration coverage checks.

The local skill is usable by reading these files, even when the external
RepoContext plugin is not installed. Do not assume automatic skill registration.
