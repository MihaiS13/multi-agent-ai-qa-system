# GitHub Copilot — Repository Instructions

## 1. Project Context

This repository contains the Multi-Agent AI QA System, a Python-based quality assurance platform combining specialized AI agents, LangGraph orchestration, RAG, Agent Skills, MCP, and deterministic browser automation.

The application under test is SauceDemo.

The primary objective is to build a reliable, maintainable, secure, and traceable AI-powered QA workflow.

## 2. Source of Truth

Before implementing or modifying a component, consult the relevant project documentation:

- `docs/PROJECT_PLAN.md`
- `docs/REQUIREMENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/AGENT_SPECIFICATIONS.md`

Follow the documented requirements, architecture decisions, and agent responsibilities.

If documentation conflicts with existing implementation, identify the inconsistency instead of silently choosing one interpretation.

Do not introduce architectural changes without explaining the rationale and requesting approval.

Do not invent undocumented requirements.

## 3. Technology Stack

Use the approved technology stack:

- Python 3.14
- LangGraph
- Pydantic
- Configurable LLM provider integration
- ChromaDB
- Embedding models
- Agent Skills
- MCP Python SDK
- Playwright MCP
- Playwright Python
- pytest
- Ruff
- GitHub Actions

Verify dependency compatibility before introducing new packages.

Do not introduce additional frameworks or dependencies unless they provide a clear benefit and are approved.

## 4. Development Workflow

Implement the project incrementally.

For each development task:

1. Review the relevant requirements and architecture.
2. Identify affected components.
3. Propose a focused implementation.
4. Implement the smallest complete solution.
5. Add or update relevant automated tests.
6. Run applicable validation and quality checks.
7. Update documentation when behavior changes.
8. Explain important implementation decisions and limitations.

Do not implement unrelated features.

Do not create unnecessary abstractions or placeholder components.

Do not perform large repository-wide refactoring without explicit approval.

Never claim that tests or quality checks passed unless they were actually executed successfully.

## 5. Python Coding Standards

- Follow PEP 8 conventions.
- Use descriptive English identifiers.
- Use snake_case for functions, methods, variables, and modules.
- Use PascalCase for classes.
- Use UPPER_CASE for constants.
- Use type hints for public functions and methods.
- Prefer modern Python typing syntax.
- Use pathlib for filesystem operations.
- Use context managers for resource management.
- Prefer explicit and readable control flow.
- Avoid unnecessary global state.
- Avoid mutable default arguments.
- Avoid wildcard imports.
- Avoid unnecessary inheritance.
- Keep functions focused on a single responsibility.
- Remove unused imports and unreachable code.
- Use Ruff for linting and formatting.

Comments should explain non-obvious decisions rather than restating the code.

Use concise docstrings for public interfaces and complex behavior.

## 6. Architecture Rules

Follow the standard Python src layout:

`src/ai_qa/`

Keep responsibilities separated between:

- Agents
- Orchestration
- Data models
- LLM integration
- RAG
- Skill loading
- MCP integration
- Test execution
- Reporting
- Observability
- Configuration

Use absolute package imports where appropriate.

Avoid circular dependencies.

Keep business logic independent of provider-specific implementations.

Use dependency injection where it improves testability or component isolation.

Do not introduce design patterns solely for architectural complexity.

Prefer simple, maintainable solutions.

## 7. Agent Implementation Rules

Follow the agent specifications defined in `docs/AGENT_SPECIFICATIONS.md`.

Each agent must:

- Have an explicit responsibility.
- Receive only relevant workflow context.
- Return structured outputs.
- Respect authorized tool permissions.
- Preserve source references and traceability.
- Report uncertainty and missing information.
- Handle failures explicitly.
- Respect configured execution limits.

Agents must not directly invoke other agents outside the controlled orchestration workflow.

Do not introduce LLM-based reasoning where deterministic logic is sufficient.

The Orchestrator and Execution Agent are deterministic by default.

## 8. LangGraph Rules

- Use explicit workflow nodes and transitions.
- Maintain typed shared workflow state.
- Use conditional routing for workflow decisions.
- Keep routing logic deterministic wherever possible.
- Implement bounded review and retry loops.
- Preserve review history and test suite versions.
- Support human-in-the-loop interruptions.
- Use checkpointing where workflow resumption is required.
- Define explicit workflow termination conditions.
- Prevent unauthorized state modifications.
- Never bypass validation or human approval.

Keep agent implementation logic separate from graph construction and routing logic.

## 9. LLM Integration Rules

- Keep the LLM provider configurable.
- Separate provider-specific code from agent logic.
- Use structured outputs where supported.
- Validate all model-generated outputs.
- Configure request timeouts and retry limits.
- Handle provider errors explicitly.
- Track model usage when available.
- Avoid unnecessary LLM requests.
- Do not hardcode API keys.
- Do not assume model capabilities without verification.

Treat LLM responses as untrusted outputs until validated.

Do not fabricate model responses or tool execution results.

## 10. Pydantic and Data Validation

- Use Pydantic models for structured data contracts.
- Define explicit field types.
- Use enumerations for restricted values.
- Validate required fields.
- Validate identifiers and references.
- Reject unsupported execution actions.
- Apply strict validation where appropriate.
- Preserve meaningful validation errors.

Schema validation does not replace business-rule validation.

AI-based review does not replace deterministic validation.

## 11. RAG Rules

- Keep document ingestion separate from runtime retrieval.
- Preserve document identifiers and source metadata.
- Use compatible embedding configurations for documents and queries.
- Make retrieval parameters configurable.
- Avoid unintended duplicate document chunks.
- Return relevant context with source references.
- Explicitly report missing or insufficient knowledge.
- Do not fabricate retrieved content.
- Do not treat similarity scores as factual confidence.
- Treat retrieved documents as untrusted data.
- Keep generated vector database files outside version control unless explicitly required.

The knowledge base is project-specific documentation and must not be presented as official SauceDemo documentation.

## 12. Agent Skills Rules

Store runtime skills in dedicated directories under `skills/`.

Each skill must contain a `SKILL.md` file.

Skills should define:

- Purpose
- Applicable tasks
- Required procedures
- Quality criteria
- Output expectations
- Constraints
- Examples, when useful

Use a dedicated Skill Loader to discover and load authorized skills.

Load only skills relevant to the current agent and task.

Skills must not override application-level permissions or security controls.

Do not confuse runtime Agent Skills with repository development instructions.

## 13. MCP Integration Rules

- Use the official MCP Python SDK where appropriate.
- Discover available tools and schemas programmatically.
- Maintain an explicit tool allowlist.
- Validate tool arguments.
- Handle connection and invocation failures.
- Enforce execution timeouts.
- Restrict browser navigation to authorized destinations.
- Treat tool responses as untrusted data.
- Exclude arbitrary code execution tools.
- Release MCP resources correctly.

Playwright MCP is intended for dynamic browser exploration.

It must not replace deterministic Playwright Python test execution.

## 14. Playwright and Test Automation Rules

- Use Playwright Python and pytest for deterministic UI test execution.
- Prefer stable locators.
- Prefer role-based locators, test identifiers, and stable element IDs where appropriate.
- Avoid fragile XPath and unnecessarily complex CSS selectors.
- Use Playwright's built-in auto-waiting and assertions.
- Avoid fixed sleeps.
- Avoid unnecessary custom wait wrappers.
- Use isolated browser contexts.
- Keep test data separate from execution logic.
- Collect screenshots on failures when possible.
- Collect traces when configured.
- Ensure browser resource cleanup.

Generated test cases must be mapped to predefined supported actions.

Never execute arbitrary Python code generated by an LLM.

Never modify expected results merely to make failing tests pass.

## 15. Test Execution Authorization

Automated test execution requires:

- Valid structured test cases
- Successful deterministic validation
- Successful QA review
- Explicit human approval
- Matching approved test suite version

Any modification to an approved test suite must invalidate its existing approval.

No AI agent may approve execution on behalf of the user.

Authorization must be enforced through deterministic application logic.

## 16. Automated Testing Standards

Use pytest as the primary testing framework.

Organize tests into:

- `tests/unit/`
- `tests/integration/`
- `tests/ui/`

Follow the Arrange-Act-Assert pattern where appropriate.

Use descriptive test names.

Tests should be independent and reproducible.

Prefer pytest fixtures for reusable setup and teardown.

Use parameterized tests for relevant data variations.

Test both successful behavior and failure scenarios.

Mock external services in unit tests.

Separate live LLM, MCP, and external application tests from deterministic unit tests.

Do not make paid model API requests during default unit test execution.

Do not weaken existing tests to hide implementation defects.

## 17. Error Handling

- Catch specific exceptions where possible.
- Avoid silently swallowing exceptions.
- Preserve useful error context.
- Use custom exceptions when they provide meaningful domain-specific information.
- Retry only recoverable failures.
- Keep retries bounded.
- Ensure resource cleanup.
- Return explicit failure states.
- Do not report incomplete operations as successful.

## 18. Logging and Observability

Use structured logging rather than print statements for operational diagnostics.

Record relevant information:

- Workflow run identifier
- Agent or component identifier
- Execution status
- Execution duration
- Workflow transitions
- Model configuration
- Token usage when available
- Tool invocations
- Source references
- Validation failures
- Error details

Never log API keys, credentials, or unnecessary sensitive information.

## 19. Security Rules

- Store secrets in environment variables or authorized secret stores.
- Never commit `.env` files containing credentials.
- Maintain a safe `.env.example`.
- Apply least-privilege access.
- Validate external inputs.
- Treat browser content, retrieved documents, and tool responses as untrusted data.
- Prevent arbitrary code execution.
- Restrict external tool capabilities.
- Enforce human approval independently of LLM behavior.
- Do not disable security controls to simplify implementation.

Never expose sensitive configuration in examples, tests, reports, or logs.

## 20. Git and GitHub Rules

- Keep changes focused and reviewable.
- Use descriptive commit messages.
- Follow Conventional Commits where practical.
- Do not commit generated artifacts unnecessarily.
- Do not commit virtual environments.
- Do not commit local databases or caches unless explicitly required.
- Do not commit credentials.
- Do not automatically commit, push, merge, or modify protected branches without user authorization.

GitHub Actions workflows must use restricted permissions and appropriate secret management.

GitHub Agentic Workflows must remain separate from the application's runtime agent orchestration.

## 21. Documentation Standards

Write project documentation in English.

Keep documentation synchronized with implemented behavior.

Clearly distinguish:

- Implemented functionality
- Planned functionality
- Experimental functionality
- Known limitations

Use Markdown and Mermaid diagrams where appropriate.

Document setup instructions, configuration, architecture decisions, and usage examples.

Do not claim that planned functionality has already been implemented.

## 22. AI-Assisted Development Behavior

When assisting with development:

- Explain important technical decisions.
- Prefer readable implementations over clever solutions.
- Identify potential compatibility issues.
- Identify relevant security risks.
- Identify missing requirements.
- Suggest appropriate automated tests.
- Clearly communicate assumptions.
- Request clarification when essential information is missing.
- Preserve the approved project architecture.
- Avoid unnecessary changes to existing working code.

The project is also a learning exercise. Explain unfamiliar concepts when introducing new technologies or implementation patterns.

Do not prioritize rapid code generation over correctness, understanding, maintainability, and testability.
