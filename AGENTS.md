# Development entry point

Use Documentation-Driven Development (DDD). The simplest sufficient solution
is the project rule: preserve correctness and necessary complexity; avoid
speculative abstractions, dependencies and duplicate implementations.
Apply CORE's operational contract and two-sided review/stop policy. Retrieve
accepted operating constraints from CONTEXT and local owners before adding
or removing error handling.

Only the current implementation is supported across the repository. Do not
add automatic migrations, old-format readers or historical cleanup branches
in normal operation. The explicit v1-to-v2 migration script is the sole exception.
Regenerate disposable artifacts; reject unsupported installations before
mutation. Preserve current-format keys, user customization, unrelated host
resources and normal recovery of current managed state.

## Load the contract

1. Follow this file and the local [RepoContext skill](.agents/skills/repocontext/SKILL.md).
   The skill is a copy of the shared RepoContext 0.7.0; project-specific rules
   live here, and the copy is refreshed from the shared source rather than
   edited by hand.
1. Read [CORE](.agents/skills/repocontext/references/CORE.md) once per session;
   do not reread unchanged references on every task.
1. Start with [INDEX](docs/repocontext/INDEX.md) and
   [CONTEXT](docs/repocontext/CONTEXT.md). Select relevant component owners.
1. Query [COVERAGE](docs/repocontext/COVERAGE.md) and
   [MANIFEST](docs/repocontext/MANIFEST.json) for the relevant owner or entry
   instead of reading them in full. Inspect source at point of use; matching
   hashes alone do not prove semantic correctness.
1. `README.md` is human-facing: consult it only for human-facing docs, commands
   and verified usage examples, not as task-context input.

## Change the source

- Accepted contracts define intent; implementation is observed behavior; actual
  tests are evidence. Report conflicts instead of silently redefining intent.
- Describe significant contract changes and acceptance criteria before coding.
  Minor behavior-preserving fixes need no new design artifact.
- Maintain JSON schema, typed model, generators, runtime templates and validators
  together. Do not edit generated node files as the source of truth.
- Preserve key identity, customization and unrelated host resources. Never
  publish secret material or expand a scoped task into unrelated refactoring.
- Verify positive, negative and cross-component cases. Use
  `./tools/check_config_coverage.py` for schema and scenario examples and
  `python3 -m tools.validate` for generated artifacts. Target execution is
  separate evidence. Report failed, skipped or unavailable checks.
- When a contract names an external artifact's identity or interface (package
  name/version, protocol, generated artifact), verify its actual metadata or
  interface at the generation or build boundary; repository prose alone is not
  evidence.
- Use the local SYNC workflow to update affected contracts and evidence. Keep
  untouched review baselines unchanged and make unresolved gaps explicit.

## Repository conventions

Python: black/ruff, relative imports in tools, underscore filenames.
Shell: POSIX sh/BusyBox ash, shfmt/ShellCheck, four spaces, hyphen filenames.
Python and shell lines at most 100 characters. Follow the project formatter,
without suppressions or unrelated formatting churn. No separate regression
files unless requested; retain operational validators and coverage checks.

README is for people: short English introduction, equivalent Russian summary,
Russian engineering explanations, diagrams and verified usage examples. ASCII
punctuation and Cyrillic. RepoContext contracts use technical English ASCII.
Update human-facing commands and behavior when public interfaces change.

The local skill can be read without an installed plugin. Automatic skill
registration depends on the agent host; do not assume it.
