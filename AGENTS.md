# Repository development guide

These instructions apply throughout the repository. Keep them separate from the
runtime skills loaded by the application.

## Before editing

Inspect the working tree, relevant code and tests. Preserve existing user changes.
Consult the documents that govern the task.

- [Project plan](docs/PROJECT_PLAN.md) defines the SauceDemo MVP, roadmap and current phase.
- [Requirements](docs/REQUIREMENTS.md) defines priorities, acceptance criteria and the
  definition of done. Identify the relevant requirement IDs before changing behavior.
- [Architecture](docs/ARCHITECTURE.md) defines component boundaries. Sections 16–18
  distinguish the target layout, accepted decisions and open questions.
- [Agent specifications](docs/AGENT_SPECIFICATIONS.md) defines role contracts,
  permissions and the review protocol.
- [Repository conventions](.github/copilot-instructions.md) cover coding, testing,
  security and Git practices. [pyproject.toml](pyproject.toml) configures packaging,
  the CLI, dependencies, Ruff and pytest.

Flag conflicts between code and documentation. Explain assumptions and ask for
clarification when a missing decision blocks the task. Explain the rationale and
obtain approval before changing architecture, adding dependencies or undertaking
broad refactors. Check Python 3.14 compatibility before adding packages.

## Make focused changes

- Implement the smallest complete change under `src/ai_qa/`. Keep the `ai-qa`
  entry point in `ai_qa.main:main`. Introduce planned modules only as needed.
- Use descriptive English names, typed public interfaces and focused functions.
  Keep configuration and provider-specific code separate from business logic.
- Add reproducible success and failure tests. Mock external services in
  `tests/unit/`. Keep live LLM, MCP and browser checks separate from default unit
  tests in the appropriate integration or UI suite. Avoid paid calls in unit tests.
- Update affected documentation in English. Distinguish implemented behavior from
  plans and record limitations. Never weaken assertions to make a test pass.

## Preserve runtime safeguards

- Route agents through typed LangGraph state. Validate Pydantic outputs and business
  rules before accepting updates. Bound retries and revisions, preserve source and
  evidence references, and report failures explicitly.
- Treat retrieved content, model output and tool responses as untrusted. Restrict
  tools and destinations to authorized ones. Keep secrets out of code, logs and reports.
- Use Playwright MCP for exploration. Keep observed behavior separate from expected
  behavior. Execute only supported actions through Playwright Python and pytest.
  Never execute arbitrary model-generated code.
- For generated suites, enforce deterministic validation, QA review and explicit
  human approval of the exact version before execution (FR-012 through FR-014).
  Repeat all three after changes. This gate applies to generated suites only.

## Validate and report

Run from the repository root in PowerShell using the existing virtual environment.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pytest
```

Review the final diff and working tree. Report changes, checks actually run,
warnings and anything left unverified. Keep caches, local databases, credentials
and generated artifacts out of version control. Commit, push or merge only with
explicit authorization.
