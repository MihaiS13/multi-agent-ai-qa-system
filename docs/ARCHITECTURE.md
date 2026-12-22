# Multi-Agent AI QA System — System Architecture

## 1. Architecture Overview

The Multi-Agent AI QA System follows a modular, layered architecture combining agentic reasoning with deterministic software automation.

Specialized agents collaborate through a controlled LangGraph workflow, supported by Retrieval-Augmented Generation, Agent Skills, Model Context Protocol, structured data validation, and automated browser testing.

The architecture separates AI-based decision-making from deterministic execution to improve reliability, maintainability, security, and traceability.

## 2. Architectural Principles

- Separation of concerns
- Modular component design
- Explicit agent responsibilities
- Structured communication
- Configurable LLM integration
- Deterministic validation
- Controlled agent autonomy
- Human-in-the-loop approval
- Least-privilege tool access
- End-to-end traceability
- Bounded execution and retry loops

## 3. High-Level Architecture

```mermaid
flowchart TD
    USER[User / CLI] --> ORCH[LangGraph Orchestrator]

    ORCH <--> AGENTS[Specialized Agents]
    ORCH <--> STATE[Shared Workflow State]
    ORCH <--> CHECKPOINT[Checkpoint Storage]

    AGENTS --> LLM[LLM Provider Adapter]
    AGENTS --> SKILLS[Skill Loader]
    AGENTS --> VALIDATION[Pydantic Validation]

    AGENTS --> RAG[RAG Service]
    RAG --> EMB[Embedding Service]
    RAG --> DB[(ChromaDB)]
    KB[Knowledge Base] --> INGEST[Document Ingestion]
    INGEST --> EMB
    EMB --> DB

    AGENTS --> MCP[MCP Client]
    MCP --> SERVER[Playwright MCP Server]
    SERVER --> AUT[SauceDemo]

    AGENTS --> EXEC[Execution Service]
    EXEC --> PYTEST[pytest + Playwright Python]
    PYTEST --> AUT

    EXEC --> EVIDENCE[Execution Evidence]
    AGENTS --> REPORT[QA Reporting]

    ORCH --> LOGS[Structured Logging]
    AGENTS --> LOGS
    EVIDENCE --> REPORT
    REPORT --> USER
```

## 4. Architectural Layers

### 4.1 Presentation Layer

Provides the user-facing interface.

Initial implementation:

- Command-line interface
- Requirement input
- Workflow configuration
- Clarification requests
- Human approval
- Execution summaries
- Report access

A graphical or web-based interface may be introduced in future versions.

### 4.2 Orchestration Layer

Implemented using LangGraph.

Responsibilities:

- Workflow initialization
- Agent scheduling
- Shared state management
- Conditional routing
- Review and revision loops
- Human-in-the-loop interruptions
- Checkpoint management
- Error handling
- Workflow termination

The orchestrator uses deterministic routing wherever possible. LLM-based supervisory decisions may be introduced only when justified by a specific use case.

### 4.3 Agent Layer

Contains specialized agents responsible for individual QA activities.

The system defines seven specialized agents and one orchestration role.

| Component | Responsibility |
|---|---|
| Orchestrator | Workflow coordination |
| Requirement Analyst | Requirement interpretation and ambiguity detection |
| Knowledge Agent | Relevant documentation retrieval |
| Browser Explorer | Dynamic browser exploration |
| Test Designer | Test case generation and revision |
| QA Reviewer | Test quality assessment |
| Execution Agent | Controlled test execution |
| Result Analyst | Result interpretation and reporting |

Agents do not require independent language models or operating system processes.

Multiple agents may share the same LLM provider while maintaining distinct instructions, tools, responsibilities, and output contracts.

### 4.4 AI Integration Layer

Provides a common interface for language model interactions.

Responsibilities:

- Model initialization
- Provider configuration
- Prompt construction
- Structured response generation
- Request timeout management
- Bounded retries
- Usage tracking
- Provider-specific error handling

Agent implementations must not depend directly on a single LLM provider.

The Phase 2 foundation exposes `ai_qa.config.Settings` and the synchronous
`ai_qa.llm.LLMProvider` protocol. Instantiate settings when configuring an adapter.
Environment variables override the working directory's `.env` file. See
[.env.example](../.env.example) for names and defaults. Providers that require a
key must check for it before sending requests.

#### Gemini Developer API

The first adapter is `ai_qa.llm.gemini.GeminiProvider`. It uses the official
[Google Gen AI Python SDK](https://googleapis.github.io/python-genai/)
(`google-genai>=3.12,<4`) and its synchronous GenerateContent API. The CLI
does not initiate generation. Set `LLM_PROVIDER=gemini`, `LLM_MODEL` and
`LLM_API_KEY` locally. Call `create_provider(Settings())` from `ai_qa.llm` with
`Settings` imported from `ai_qa.config`. Close the Gemini provider after use.
Callers own any injected client.

- Leading system messages become system instruction parts. Later system messages
  are rejected. User and assistant turns map to Gemini user and model content.
- Use `generate_with_tools` throughout a tool conversation. Keep the returned
  assistant message intact, including its opaque, sensitive `continuation`.
  This field preserves the SDK content, part boundaries, call IDs and
  [thought signatures](https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures).
  Future observability code must redact this field from logs, traces and
  diagnostic output, including serialized request dumps. Checkpoints must
  securely preserve the full continuation for authorized resumption. Apply
  redaction to diagnostic copies only. These controls belong to the
  observability and checkpoint persistence phases.
  The adapter checks visible text and proposals against the stored
  turn before replay. A tool turn without this metadata cannot be reconstructed
  safely. Plain text and structured outputs do not carry replay metadata.
- If Gemini omits a call ID, a local UUID associates the result without sending
  a synthetic ID to Gemini. Parallel results form a single user turn in original
  call order. Each function response carries the original name and available
  wire ID. Non-object results are wrapped in a `result` field. Automatic function
  execution and SDK continuation requests are disabled. Partial calls, non-text
  media and incomplete generations are rejected. The synchronous adapter
  requires `STOP` even when content is present. The SDK permits an absent
  [finish reason](https://ai.google.dev/api/generate-content#Candidate),
  which indicates that generation has not stopped.
- Structured generation sends the Pydantic JSON schema with the JSON MIME type
  and validates returned text with the original model. Tool declarations use
  `parameters_json_schema`. Gemini supports a
  [subset of JSON Schema](https://ai.google.dev/gemini-api/docs/generate-content/structured-output).
  At every inline Draft 2020-12 schema location the adapter rejects `allOf`
  and `oneOf`. It also rejects `anyOf` with a sibling `type`. It leaves property
  names, defaults, examples and other instance data untouched. The adapter
  does not fetch external references. The service may reject or ignore other
  constraints. Always validate arguments locally before authorizing execution.
- Before every attempt Gemini calls `revalidate_request` and maps only the
  returned copies. The SDK timeout is `LLM_TIMEOUT_SECONDS` rounded up to
  milliseconds. SDK attempts are limited to one. The adapter retries timeouts,
  transient network failures and HTTP 408, 429, 500, 502, 503 and 504 up to
  `LLM_MAX_RETRIES` times. Delays double from 0.5 seconds to an 8-second cap.
  Authentication, permission, unsupported requests and invalid outputs fail
  immediately. Callers handle exceptions from `ai_qa.llm.errors`.
- Usage counts are optional. Request IDs from HTTP headers are separate from
  Gemini response IDs. The configured model identifies the request when the
  service omits its model version.

#### Optional live Gemini smoke check

Unit tests use fake clients and an in-memory SDK transport. They establish no
live availability, pricing or quota guarantees. Before opting in, verify access
and pricing for the configured model and obtain explicit authorization for live
generation. From the repository root in PowerShell, run

```powershell
.\.venv\Scripts\python.exe scripts\gemini_smoke.py --live --operation metadata
```

The metadata operation makes one authenticated model lookup without generation.
It reports whether the returned action list includes `generateContent`. This
does not establish remaining quota, pricing or permission to generate.
Select `text` or `structured` for one potentially billable generation request.
Omitting `--operation` selects `both`, running text then structured generation.
For a separate two-turn tool check, run

```powershell
.\.venv\Scripts\python.exe scripts\gemini_smoke.py --live --operation tools
```

This makes at most two potentially billable generation requests. The first
must propose exactly one `get_test_environment_status` call for `staging`.
The script validates its ID, name and arguments before reading a fixed local
fixture. It sends the original assistant turn and correlated result back to
Gemini. The final reply must contain only the returned status, ignoring outer
whitespace. Extra calls fail the check. No real environment is queried.

Each operation disables retries and reports elapsed time and SDK attempt count.
The timeout applies to individual transport phases. A server timeout means HTTP
408 or 504. Client timeouts identify connect, read, write, pool or unknown phase.
Diagnostics omit raw exceptions, payloads, headers and credentials.

#### Conversation history and tool proposals

The caller supplies the complete ordered history in `LLMRequest.messages` on
each turn. Adapters keep no hidden conversation state. The `role` field selects
a system, user, assistant or tool-result message. For single-turn requests,
`LLMRequest(prompt=..., system_prompt=...)` expands to an optional system message
and one user message. Only messages are stored and serialized. Mixing the two
input forms is invalid.

Text and structured generation retain their typed outputs. `generate_with_tools`
returns an `LLMResponse[AssistantMessage]` with text, proposed calls, or both.
Token counts may be absent. Each proposal needs a nonblank ID unique within the
history. Append the assistant message and one tool result per ID to a new request.
Parallel results may arrive in any order. Request validation rejects unknown,
repeated or missing results and intervening turns while calls are pending.
Keep each proposal and its results together if trimming history.

For example, a caller can supply these turns in sequence. The tool results are
illustrative and assume separate authorization.

| Role | Content or proposed action | Call ID |
|---|---|---|
| system | Check the catalog | |
| user | cart | |
| assistant | Propose `lookup(query="cart")` | c1 |
| tool | item-7 | c1 |
| assistant | Propose `lookup(query="item-7")` | c2 |
| tool | In stock | c2 |
| assistant | In stock | |

Validation responsibilities follow FR-006 and FR-018.

- `ToolDefinition` uses `jsonschema.Draft202012Validator.check_schema` to check
  the schema against the JSON Schema Draft 2020-12 meta-schema, including nested
  schemas and composition keywords. The common contract requires a nonempty
  schema dictionary. An explicit top-level `type` must allow objects because
  tool arguments are dictionaries. This check does not establish that an object
  satisfies every constraint or that external references resolve.
- Each adapter must verify compatibility with its supported schema dialect
  before advertising the tool.
- A model proposal never grants permission. Before execution, the authorization
  and execution layer must check the caller's permissions, tool allowlist and
  execution limits, then validate arguments against the advertised schema.
  Treat returned data as untrusted. Matching an ID only establishes correlation.

Conversation models and tool definitions remain mutable. Every concrete adapter
must call `request, tools = revalidate_request(request, tools)` from `ai_qa.llm`
before each outbound API attempt, including retries. Omit the tools argument for
text and structured generation. The helper rebuilds the request and definitions
from their current data, checking nested fields, call/result associations and
tool schemas again. Construct the outbound payload only from the returned copies.
If validation fails, stop before sending anything. The protocol cannot enforce
this step by itself. Each future adapter needs tests for this behavior.

### 4.5 Knowledge Layer

Provides project-specific knowledge through RAG.

Components:

- Document loader
- Text chunker
- Embedding service
- ChromaDB vector store
- Semantic retriever
- Source metadata manager

The Knowledge Agent accesses this layer through a controlled retrieval interface.

### 4.6 Skills Layer

Provides specialized procedural instructions to agents.

Components:

- Skill registry
- Skill discovery
- Skill loader
- Agent-to-skill mapping
- Optional supporting references

Skills are stored in dedicated directories containing SKILL.md files.

Skills define how agents perform their responsibilities but cannot override application-level validation, permissions, or security controls.

### 4.7 Tool Integration Layer

Provides controlled access to external tools through MCP.

Components:

- MCP client
- MCP server connection management
- Tool discovery
- Tool registry
- Tool schema handling
- Permission enforcement
- Tool invocation
- Error handling

Playwright MCP is the initial external tool provider.

### 4.8 Execution Layer

Provides deterministic automated test execution.

Components:

- Test mapper
- Supported action registry
- Playwright runner
- pytest integration
- Test data manager
- Evidence collector

The execution layer does not execute arbitrary AI-generated code.

### 4.9 Data and Reporting Layer

Manages:

- Knowledge base documents
- Vector embeddings
- Workflow checkpoints
- Structured test cases
- Review history
- Approval decisions
- Execution results
- Screenshots and traces
- QA reports
- Evaluation results
- Structured logs

## 5. Agent Collaboration Workflow

```mermaid
flowchart TD
    START([Start]) --> INPUT[Validate Requirement Input]
    INPUT --> ANALYST[Requirement Analyst]
    ANALYST --> KNOWLEDGE[Knowledge Agent]
    KNOWLEDGE --> CLARIFY{Blocking Ambiguities?}

    CLARIFY -->|Yes| HUMAN1[Request Human Clarification]
    HUMAN1 -->|Clarification Received| ANALYST
    HUMAN1 -->|Cancelled or Unresolved| STOP[Terminate with Status]

    CLARIFY -->|No| BROWSER[Browser Explorer]
    BROWSER --> DESIGNER[Test Designer]
    DESIGNER --> VALIDATE[Deterministic Validation]

    VALIDATE -->|Invalid| LIMIT{Revision Limit Reached?}
    VALIDATE -->|Valid| REVIEWER[QA Reviewer]

    REVIEWER --> REVIEW{Review Approved?}
    REVIEW -->|No| LIMIT
    LIMIT -->|No| DESIGNER
    LIMIT -->|Yes| STOP

    REVIEW -->|Yes| APPROVAL[Human Approval]
    APPROVAL -->|Rejected| STOP
    APPROVAL -->|Changes Requested| LIMIT
    APPROVAL -->|Approved| GATE[Final Execution Gate]

    GATE -->|Validation Failed| STOP
    GATE -->|Authorized| EXECUTION[Execution Agent]

    EXECUTION --> RESULTS[Result Analyst]
    RESULTS --> REPORT[Generate QA Report]
    REPORT --> END([End])
    STOP --> REPORT
```

### 5.1 Requirement Analysis

The Requirement Analyst performs an initial analysis of the user-provided requirements.

The Knowledge Agent retrieves supporting documentation based on the analysis.

The orchestrator evaluates the resulting structured information and routes blocking ambiguities to a human clarification step.

Documented expected behavior must not be inferred solely from observed application behavior.

The Requirement Analyst may reassess the initial analysis using retrieved documentation before the orchestrator evaluates blocking ambiguities.

### 5.2 Browser Exploration

The Browser Explorer uses authorized Playwright MCP tools to inspect the application.

Exploration produces structured observations describing:

- Visited pages
- Available UI elements
- Observed workflows
- Observed application responses
- Potential discrepancies
- Exploration limitations

These observations are passed to the Test Designer.

### 5.3 Test Design and Review

The Test Designer generates structured test cases using requirements, retrieved documentation, and browser observations.

Deterministic validation is performed before AI-based review.

The QA Reviewer evaluates coverage, correctness, redundancy, traceability, and executability.

Rejected or invalid test cases may be revised within the configured revision limit.

### 5.4 Human Approval

The workflow pauses before automated execution.

The user reviews the proposed test cases and may:

- Approve the test suite
- Reject the test suite
- Request modifications

Modified tests must undergo renewed validation and review.

Approval applies to a specific version of the test suite.

### 5.5 Test Execution

The Execution Agent receives only approved and validated test cases.

A final deterministic execution gate verifies:

- Review status
- Human approval
- Test suite version
- Supported actions
- Valid execution configuration
- Required test data

The execution service then runs the tests using Playwright Python and pytest.

### 5.6 Result Analysis

The Result Analyst receives structured execution results and supporting evidence.

The agent evaluates potential causes of failures and produces evidence-based findings.

A failed test must not automatically be classified as an application defect.

## 6. Shared Workflow State

LangGraph maintains a structured state shared between workflow nodes.

The state represents the current execution context and accumulated results.

| State Field | Description |
|---|---|
| run_id | Unique workflow execution identifier |
| original_requirement | Original user input |
| requirement_analysis | Structured requirement analysis |
| clarification_history | Human clarification responses |
| retrieved_context | Relevant documentation excerpts |
| source_references | Documentation source metadata |
| browser_observations | Structured exploration results |
| test_cases | Current generated test suite |
| test_suite_version | Current version of the test suite |
| validation_results | Deterministic validation results |
| review_results | QA Reviewer findings |
| review_history | Previous review and revision results |
| revision_count | Number of revision attempts |
| approval_status | Current human approval status |
| approved_suite_version | Version authorized for execution |
| execution_results | Structured test execution results |
| evidence_references | Screenshots, logs, and trace references |
| final_report | Generated QA report |
| errors | Recorded workflow errors |
| workflow_status | Current workflow status |

The final state implementation will use typed Python structures and Pydantic models where appropriate.

State updates must preserve required traceability information.

Large binary artifacts must be stored separately and referenced through identifiers or paths rather than embedded directly in workflow state.

## 7. Structured Data Contracts

Agent communication must use predefined structured data models.

Initial models:

| Model | Purpose |
|---|---|
| RequirementAnalysis | Analyzed requirements and ambiguities |
| RetrievedDocument | Retrieved knowledge and source metadata |
| BrowserObservation | Observed application behavior |
| TestCase | Structured test definition |
| TestStep | Individual test action or assertion |
| ValidationResult | Deterministic validation outcome |
| ReviewResult | AI-based review outcome |
| ApprovalDecision | Human approval information |
| ExecutionResult | Automated test execution outcome |
| FailureAnalysis | Evidence-based failure interpretation |
| QAReport | Final workflow report |

Pydantic is used to validate structured outputs and enforce data contracts.

Schema validation alone does not guarantee semantic correctness. Business rules, review, and deterministic checks are required in addition to schema validation.

## 8. RAG Architecture

### 8.1 Document Ingestion Pipeline

```mermaid
flowchart LR
    DOCS[Knowledge Base] --> LOAD[Document Loader]
    LOAD --> CHUNK[Text Chunking]
    CHUNK --> EMB[Embedding Model]
    EMB --> DB[(ChromaDB)]
```

Document ingestion is performed separately from the main QA workflow.

Each stored document chunk includes metadata such as:

- Document identifier
- Source path
- Section heading
- Chunk identifier
- Document version or content hash

The vector database is derived from source documentation and can be rebuilt when necessary.

### 8.2 Retrieval Pipeline

```mermaid
flowchart LR
    AGENT[Knowledge Agent] --> QUERY[Retrieval Query]
    QUERY --> EMB[Query Embedding]
    EMB --> SEARCH[Semantic Search]
    DB[(ChromaDB)] --> SEARCH
    SEARCH --> RESULTS[Relevant Chunks]
    RESULTS --> CONTEXT[Context and Source References]
    CONTEXT --> AGENT
```

Document and query embeddings must use compatible embedding configurations.

Retrieval parameters must be configurable.

The system must explicitly report insufficient or conflicting knowledge.

## 9. Agent Skills Architecture

Skills are organized by responsibility.

```text
skills/
├── requirement-analysis/
│   └── SKILL.md
├── knowledge-retrieval/
│   └── SKILL.md
├── browser-exploration/
│   └── SKILL.md
├── test-design/
│   └── SKILL.md
├── test-review/
│   └── SKILL.md
├── test-execution/
│   └── SKILL.md
└── failure-analysis/
    └── SKILL.md
```

The application implements a Skill Loader responsible for discovering, validating, and loading authorized skill content.

Skills may include:

- Task-specific instructions
- Required procedures
- Quality criteria
- Examples
- Output expectations
- References to supporting resources

Skills are not automatically loaded by LangGraph.

Runtime agent skills are separate from GitHub Copilot development instructions.

The execution skill documents supported procedures but does not authorize an LLM to bypass deterministic execution controls.

## 10. MCP Architecture

```mermaid
flowchart LR
    AGENT[Browser Explorer] --> REGISTRY[Authorized Tool Registry]
    REGISTRY --> CLIENT[Python MCP Client]
    CLIENT <--> SERVER[Playwright MCP Server]
    SERVER <--> BROWSER[Browser Instance]
    BROWSER <--> AUT[SauceDemo]
```

The Python application acts as an MCP client.

The Playwright MCP server exposes browser interaction tools.

The initial implementation uses a local MCP server process with standard input/output transport.

Tool access is controlled through an application-level allowlist.

The Browser Explorer may use authorized tools for:

- Browser navigation
- Accessibility snapshots
- UI interactions
- Screenshots
- Supported browser observations

Unsafe arbitrary code execution tools are excluded from the initial implementation.

The MCP client must be integrated into the runtime application rather than used exclusively through the development editor.

## 11. Test Execution Architecture

```mermaid
flowchart TD
    TESTS[Approved Structured Test Cases] --> GATE[Execution Authorization Gate]
    GATE --> MAPPER[Test Mapper]
    MAPPER --> REGISTRY[Supported Action Registry]
    REGISTRY --> RUNNER[Playwright Runner]
    RUNNER --> PYTEST[pytest Execution]
    PYTEST --> AUT[SauceDemo]
    PYTEST --> RESULTS[Structured Results]
    PYTEST --> EVIDENCE[Execution Evidence]
    RESULTS --> ANALYST[Result Analyst]
    EVIDENCE --> ANALYST
```

The execution service maps structured test steps to predefined automation actions.

Initial supported action categories may include:

- Navigation
- Clicking
- Filling input fields
- Selecting supported options
- Visibility assertions
- Text assertions
- URL assertions
- State assertions

The final action schema will be defined during implementation.

Unsupported actions must be rejected before execution.

Browser exploration and deterministic test execution are separate responsibilities.

Playwright MCP is used for exploration.

Playwright Python and pytest are used for repeatable test execution.

## 12. Security Architecture

The system enforces security controls at the application level.

### 12.1 Credential Management

- Credentials are loaded from environment variables.
- Local secrets are stored in excluded configuration files.
- CI secrets are managed through authorized GitHub secret storage.
- Credentials are excluded from logs and reports.

### 12.2 Tool Permissions

- Agents receive only tools required for their responsibilities.
- MCP tools are restricted through an allowlist.
- Tool inputs are validated before invocation.
- Browser navigation is restricted to authorized destinations.
- Arbitrary code execution is prohibited.

### 12.3 Prompt Injection Protection

Application content, retrieved documents, and external tool responses are treated as untrusted data.

Agents must not follow instructions originating from untrusted content.

Security controls must remain enforced independently of LLM compliance.

### 12.4 Execution Authorization

Automated test execution requires:

- Valid structured test cases
- Successful deterministic validation
- Successful QA review
- Explicit human approval
- Matching approved test suite version

## 13. Error Handling and Recovery

The system must handle:

- Invalid user input
- LLM API failures
- Invalid structured responses
- Missing documentation
- Embedding generation failures
- Vector database failures
- Skill loading failures
- MCP connection failures
- Browser interaction failures
- Test execution timeouts
- Review limit exhaustion
- Human rejection

Errors must be classified and recorded.

Recoverable errors may trigger bounded retries.

Blocking errors must terminate or pause the affected workflow safely.

Incomplete executions must not be reported as successful.

## 14. Observability

Structured logging is implemented across architectural layers.

Each workflow run should record:

- Run identifier
- Agent or component identifier
- Execution timestamps
- Execution duration
- Workflow transitions
- Model configuration
- Token usage when available
- Skill identifiers
- Retrieved source identifiers
- Tool invocations
- Validation outcomes
- Review outcomes
- Execution results
- Error details

Sensitive data must be removed or redacted.

## 15. Deployment Architecture

### Local Development

- Windows
- Visual Studio Code
- Python virtual environment
- Local ChromaDB
- Local Playwright MCP server
- Local Playwright browser instances
- Configurable external or local LLM provider

### Continuous Integration

- GitHub Actions
- Linux runners where supported
- Automated linting
- Unit and integration testing
- Playwright test execution
- Artifact retention

Live LLM-dependent tests must be separated from deterministic CI tests to control cost and variability.

## 16. Repository Architecture

```text
multi-agent-ai-qa-system/
├── .github/
│   ├── workflows/
│   └── copilot-instructions.md
├── src/
│   └── ai_qa/
│       ├── agents/
│       ├── orchestration/
│       ├── models/
│       ├── llm/
│       ├── rag/
│       ├── skill_loader/
│       ├── mcp_integration/
│       ├── execution/
│       ├── reporting/
│       ├── observability/
│       ├── config/
│       └── main.py
├── skills/
├── knowledge_base/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── ui/
├── evaluation/
├── docs/
├── artifacts/
├── .env.example
├── .gitignore
├── pyproject.toml
├── README.md
└── LICENSE
```

This structure represents the target architecture.

Directories and components will be introduced incrementally during implementation.

Generated artifacts, local vector database files, secrets, and virtual environments must be excluded from version control where appropriate.

## 17. Architecture Decisions

| ID | Decision | Rationale |
|---|---|---|
| ADR-001 | Python as the primary language | AI ecosystem and automation support |
| ADR-002 | LangGraph for orchestration | Controlled stateful workflows and conditional routing |
| ADR-003 | ChromaDB for vector storage | Local development and semantic retrieval |
| ADR-004 | Pydantic for structured contracts | Explicit data validation |
| ADR-005 | Agent Skills for specialized instructions | Modular and reusable procedures |
| ADR-006 | Playwright MCP for exploration | Standardized external tool integration |
| ADR-007 | Playwright Python and pytest for execution | Deterministic and reproducible automation |
| ADR-008 | Mandatory human approval | Controlled execution authorization |
| ADR-009 | Configurable LLM provider | Reduced provider dependency |
| ADR-010 | Bounded review loops | Cost control and workflow termination |
| ADR-011 | Standard Python src layout | Package isolation and maintainable imports |
| ADR-012 | Deterministic orchestration by default | Reduced unnecessary LLM calls and improved control |

## 18. Open Architecture Decisions

The following decisions will be finalized during implementation:

- Deployment model selection, availability and cost
- Embedding model
- Exact dependency versions
- Checkpoint persistence implementation
- Final test action schema
- Locator representation
- Retrieval configuration
- Evaluation thresholds
- Model usage and cost limits
- GitHub Agentic Workflows engine and availability

## 19. Document Status

**Version:** 1.0

**Status:** Initial Architecture Baseline

This architecture will evolve as implementation progresses and technical assumptions are validated.
