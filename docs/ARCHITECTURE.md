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
    KB[Knowledge base Markdown] --> INGEST[Document Ingestion]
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
| retrieved_context | Excerpts with effective provenance and separately identified fixture lookup results |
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
    DOCS[Knowledge base Markdown] --> LOAD[Document Loader]
    LOAD --> CHUNK[Text Chunking]
    CHUNK --> EMB[Embedding Model]
    EMB --> DB[(ChromaDB)]
```

Phase 3 Steps 2 through 6 implement Markdown loading, provenance checks,
chunking, separate fixture lookup, local embeddings and persistent indexing.
Steps 7 and 8 add local semantic retrieval and source traceability.
Ingestion runs separately from the QA workflow. Only Markdown bodies are
eligible for embedding.

#### Loading a corpus

From the project root, a caller can load the entire corpus in one operation.

```python
from pathlib import Path

from ai_qa.rag import load_documents

documents = load_documents(Path("knowledge_base"))
for document in documents:
    print(document.source_path, document.metadata.document_id)
```

`load_documents(root)` accepts a string or Path. It recursively selects regular
files with a case-insensitive `.md` suffix and sorts by case-sensitive,
root-relative POSIX path. Use a stable local directory under the caller's
control. Parent traversal, symbolic links and Windows junctions are rejected.
The loader checks resolved paths again before access. It does not provide
isolation against concurrent filesystem replacement.

The first pass decodes UTF-8 bytes, separates the JSON object between the
opening and closing delimiter lines, rejects duplicate keys at any depth and
validates the v1.1 Pydantic contracts. The body starts immediately after the
closing line and preserves line endings, whitespace and Unicode. The second
pass checks references across the complete ID set, so file order never
determines whether a forward reference works. A missing, empty, unreadable
or invalid corpus raises `DocumentLoadError`. Its `MetadataError` subtype
identifies metadata failures. Only the category and relative path are
reported. No partial collection is returned.
Only strings and `pathlib.Path` roots are accepted. Unsupported types raise
`DocumentLoadError` with category `invalid_root` before path conversion.

Each `LoadedDocument` retains `metadata`, `source_path`, `content` and
`resolved_sources`. The latter maps the document's referenced aliases to
their pinned source details and catalog version. Pins are checked structurally
offline. The loader does not fetch files or verify their bytes. The four
project document paths under `docs/` and the reserved `SD-DOC-USERS` and
`SD-DOC-PRODUCTS` IDs are symbolic references. They never trigger filesystem
access. Fixture contents and their availability remain outside this contract.

#### Provenance at component boundaries

The loader returns a caller-owned list. Each document uses frozen models,
ordered tuples for references and read-only views over private dictionary
copies for overrides, catalog files and resolved sources. This protects nested
values while preserving iteration order. Pydantic dumps produce independent
arrays and objects, including sparse overrides. Use these dumps for interchange.

Downstream ingestion must take the complete result directly from
`load_documents(root)` using the approved root. If documents have been edited,
copied with updates, reconstructed or received from storage, reload the corpus
from that root before relying on provenance. Use the fresh result.
`model_copy(update=...)` and `model_construct()` bypass validation. Even a
successful Pydantic round trip cannot establish cross-document references,
section inheritance or agreement with the source catalog. This boundary guards
against accidental mutation. It assumes trusted application code and leaves
document content untrusted.

The loader validates override targets against the baseline's ATX headings
(`#` through `######`) outside backtick and tilde fences. It checks nested
class, status and reference combinations without rewriting the sparse
overrides. For example, a source-verified observation must cite a pinned
alias, and a simulated requirement cannot become a source observation.
Both passes use `provenance.iter_sections`. It tracks a stack of heading
titles and effective metadata, popping headings at the same or deeper level
before entering a sibling. The loader validates these scopes and returns
whole documents. The chunker repeats the same traversal on validated bodies.

#### Provenance inheritance

Markdown begins with YAML 1.2 front matter between `---` lines. The baseline
uses the JSON subset to keep types explicit. Every document declares a unique
`document_id`, string `version`, `evidence_class`, `verification_status`,
`deployment_status`, `stakeholder_authority`, `trust`, a nonempty `source_refs`
list and a `section_overrides` mapping. The SauceDemo baseline fixes authority
to `simulated`, trust to `untrusted_reference` and deployment to `unverified`.
Neither document content nor an override may elevate those values.

1. Validate metadata before indexing. A source reference names a project path,
   an SD document ID or a file alias in the [overview](../knowledge_base/product_overview.md)
   source catalog. Resolve aliases to immutable URLs, commit, retrieval date
   and SHA-256 of the original bytes. Retain the applicable catalog version.
   Document references identify supporting records without recursively importing
   their classifications. A fixture document reference supplies no fixture values.
2. Match each override to one section by leading stable record ID, or exact
   heading text for an unnumbered section. Inherit from the document through
   enclosing headings. The nearest explicit value wins for `evidence_class`,
   `verification_status` and `source_refs` only. Lists replace inherited lists.
   Sibling sections revert to their parent's values. Separate mixed evidence
   into distinct headings. Reject duplicate keys, unmatched or ambiguous targets,
   missing fields, invalid overrides and unresolved references before publication.
3. Keep each fragment within one effective section. Attach all effective fields
   to every fragment, including overlapping fragments, plus relative source path,
   heading, record ID if present and unique chunk ID. Preserve changes to metadata
   during reindexing even when body text is unchanged. For example, SD-BR-009
   remains a simulated rule with a code citation. The login wording section
   is source-verified only, and SD-DATA-01 is synthetic.

#### Deterministic Markdown chunks

`ai_qa.rag.chunk_documents(root, config=None)` always calls `load_documents`
on the caller's approved root. Only after the entire corpus passes validation
does it return a list of frozen `DocumentChunk` records in relative path and
source order. Serialized chunks are derived data and cannot establish corpus
validity. JSON fixture links remain citations under ADR-014.

`ChunkingConfig` measures decoded Unicode code points. The default 1,200
character limit keeps all 80 v1.1 specification records intact (largest 612)
while splitting the two longest reference sections. The default 100 character
overlap gives continuation slices some preceding context at modest cost.
Use strict integers with `0 <= overlap < chunk_size`.

Each heading starts a section. Preserve introductory text separately and
attach leading blank lines to the first heading. Never merge or overlap across
sections. For oversized sections, prefer the last paragraph break in the
second half of the window, then a line break, then whitespace, always moving
past the previous end. Otherwise cut at the character limit. Skip windows
that add only whitespace, resetting overlap. Long whitespace runs can therefore
leave gaps. Fences prevent false headings but oversized code can still split.

`content` is exactly `LoadedDocument.content[start:end]` with zero-based,
end-exclusive body offsets after front matter. Line endings count as stored.
`sequence` starts at zero per document. `headings` stores ancestor titles
through the current heading separately from content. `record_id` follows
the closest numbered heading. Each slice carries the effective ADR-013 fields
and only the resolved pins cited by its effective references.

The v1 chunk ID is SHA-256 over a version tag, the SHA-256 of the loaded
document's UTF-8 Pydantic JSON, size, overlap and slice offsets, separated
by colons. Repeated inputs give stable IDs. Body, version, path, provenance,
serialization order or configuration changes can invalidate every ID in a
document. Rebuild stale entries when replacing a document. IDs identify
slices and provide no authority to trust them.

Embedding adapters must check model token limits independently and
keep any added heading context separate from original text. Pydantic JSON
preserves arrays and nested pins for storage as JSON metadata strings.

The vector database is derived from source documentation and can be rebuilt when necessary.

#### Local embedding provider (AC-003.3)

From the repository root, install the optional binary dependencies in the
existing environment. PyPI supplies the general packages. The official CPU
index supplies the exact PyTorch CPU build. Review the dry run first.

```powershell
$python = ".\.venv\Scripts\python.exe"
$cpu = "https://download.pytorch.org/whl/cpu/torch/"
$pins = & $python -c "import tomllib; print(*tomllib.load(open('pyproject.toml','rb'))['project']['optional-dependencies']['embeddings'], sep=chr(10))"
& $python -m pip --isolated install --dry-run --only-binary=:all: --find-links $cpu @pins
& $python -m pip --isolated install --only-binary=:all: --find-links $cpu @pins
& $python -m pip check
& $python src/ai_qa/rag/embeddings/snapshot.py --download
& $python scripts/embedding_smoke.py --local
```

Only the explicit provisioning script fetches model files. It stages nine
allowlisted files from `sentence-transformers/all-MiniLM-L6-v2` at revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41` in the ignored
`.cache/embeddings` directory. SHA-256 pins cover Safetensors, the tokenizer,
pooling and model configuration. An existing snapshot must pass verification
before reuse. Protect this cache from concurrent writes. Run from the repository
root. The adapter verifies the manifest again before loading local files with
remote code disabled. Optional ML imports occur only at adapter construction.

`EmbeddingProvider` separates document batches from single queries. Pass
fresh `chunk_documents` output to `SentenceTransformerProvider.embed_documents`.
Use only authorized plain search text for `embed_query`. The caller must keep
secrets out of query text and approved Markdown. Structural checks cannot
establish that arbitrary caller-supplied strings or reconstructed chunks are safe.
No fixture resolution, credential access or metadata serialization feeds the model.

The v1 preparation policy adds missing heading context and record identity
separately from source text. If context alone consumes over half the budget,
retain only the record ID as context. Every candidate uses the pinned tokenizer
with special tokens and truncation disabled. Bisect oversized spans near a
paragraph, line or space, then at a character boundary if needed. Recompute
context on each child. Reject unsplittable inputs and overlong queries. Check
preprocessed IDs against untruncated IDs before encoding. The 256-token limit
does not guarantee meaningful representation of unknown vocabulary.

One chunk yields one or more ordered `DocumentEmbedding` rows. Offsets are
absolute half-open body spans within the parent. Each row retains the parent's
ID, headings, record ID, local sequence and prepared token count. SHA-256 of
profile fingerprint, parent ID and offsets identifies each fragment. Join to the
original immutable chunk for exact content and effective ADR-013 provenance.
No fragment crosses a chunk boundary. Overlap between parents remains intentional.

CPU batches default to 16. Require matching row counts, order and profile,
384 finite float32 values and L2 norm within 0.0001 of one. Fail the complete
operation on invalid output. The backend must preserve order. The opt-in smoke
test checks each batch row against independent single inference with networking
blocked. Default offline tests use fakes. Numerical checks do not measure relevance.

Persist the SHA-256 fingerprint of the profile JSON with each cosine
collection. It covers model, revision, dimensions, precision, normalization,
metric, token budget and preparation version. Batch size is operational.
Reject incompatible writes and queries, rebuild stale collections and retain
fragment-to-parent associations. Deduplication, retrieval quality and execution
safeguards remain tracked in [technical debt](TECHNICAL_DEBT.md).

#### Persistent vector store (AC-003.4 through AC-003.8)

The optional `vectorstore` group pins Apache-2.0 ChromaDB 1.5.9. Its
CPython stable ABI wheels support Windows AMD64 and Linux x86-64.
The installed client requires SQLite 3.35 or later. Windows Python 3.14.6
with SQLite 3.50.4 was tested. Linux CI still needs runtime verification.
From the repository root, install the pinned wheel and run the checks below.
The focused tests automatically run with Chroma installed and use fake
vectors without the ML dependencies. The smoke additionally needs the
embedding group and verified local snapshot above.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pip --isolated install --only-binary=:all: chromadb==1.5.9
& $python -m pip check
& $python -m pytest tests/unit/test_vector_store.py -o cache_dir=.cache/pytest
& $python scripts/vector_store_smoke.py --local
```

```python
from ai_qa.rag.embeddings import SentenceTransformerProvider
from ai_qa.rag.vector_store import ChromaStore

provider = SentenceTransformerProvider()
with ChromaStore(".cache/chroma", provider.profile) as store:
    status = store.index("knowledge_base", provider)
    records = store.records()
    fragment = store.get(next(iter(records)))
```

Use one trusted local storage base per corpus, outside the knowledge base.
The store owns only the marked `ai-qa-saucedemo-v1` subdirectory and its
same-named collection. Keep database files under ignored storage. Reject
parent traversal, symlinks, junctions and unmarked existing directories.
The client uses local Rust bindings with reset and anonymized telemetry
disabled and an empty OpenTelemetry endpoint. Chroma constructs global
settings on import, so client startup temporarily changes the process working
directory to an empty temporary directory and passes `_env_file=None`.
Use serialized single-process access with no concurrent filesystem changes,
threads relying on the working directory or competing clients.

Create and reopen with `embedding_function=None`. In 1.5.9 the raw
configuration represents this as a legacy descriptor. Check that descriptor,
HNSW cosine space, ownership, schema identity, full profile JSON and fingerprint
on access. Chroma receives explicit precomputed vectors. The optional package
brings ONNX Runtime transitively but this path never invokes its default model.
Search shares the `check_query` validation path and verified record snapshot.
Only explicit provider-generated vectors enter the Chroma query.

Indexing always starts with fresh `chunk_documents` output. Verify the full
batch, parent set, profile, normalized dimensions, unique deterministic IDs,
heading and record identity, sequence and gap-free parent coverage before
writing. Preserve intentional overlap between parents. Each Chroma ID is the
fragment ID and each document is the exact body slice without added context.
Chroma metadata supports scalars and primitive lists. Store the parent ID
and deterministic JSON strings for the full parent and fragment without the
vector, preserving references and nested source pins. Reconstruct frozen
contracts and verify original text, associations and the collection digest
on reopening and reading. Stored copies are derived, untrusted evidence.

`inspect()` reports state, count and profile fingerprint. Only `ready`
allows reads or query validation. A matching set skips writes after fresh
embedding and comparison. Changes mark the collection `incomplete` before
deleting stale IDs and upserting the desired set. Read back all records,
check exact metadata and allow Euclidean vector drift up to 0.0001 for
cosine renormalization. Publish `ready` with a SHA-256 digest over ordered
metadata and stored float32 bytes. This detects drift, not malicious forgery.

These calls form no atomic transaction. An interruption can leave partial
data without rollback. Retry full indexing on an incomplete collection.
`rebuild(root, provider, confirm=True)` clears only managed records after
successful preparation and repopulates the compatible collection. It never
resets the database. Use a fresh storage base for a different profile or
an unreadable or corrupt index. Retain the old database for investigation.
The caller must refresh after source changes. The small MVP uses full scans
even for individual verification reads and one write batch within Chroma's
limits. Larger corpora need bounded batches and incremental validation.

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

Steps 7 and 8 implement the retrieval service and evidence handoff for
AC-004.1 through AC-004.7. The Knowledge Agent and its reasoning remain planned.
Use `SentenceTransformerProvider(bge=True)` and a dedicated store indexed
with its profile. Rebuild separately from any earlier MiniLM collection.
With that provider and open store, the future caller can use:

```python
from ai_qa.rag.retrieval import BGE_PRODUCTION, RetrievalRequest, RetrievalService

service = RetrievalService("knowledge_base", store, provider, BGE_PRODUCTION)
result = service.retrieve(RetrievalRequest(query="Can I view inventory after logout?"))
context = result.agent_context(max_chars=32000)
```

Authorize plain query text upstream and exclude secrets. Requests reject
blank text and inputs over 4,096 characters. The provider also enforces its
actual token limit. Existing embedding and storage setup errors remain domain
errors. During retrieval, `RetrievalError` reports bounded categories without
echoing queries or backend diagnostics. Never present an operational failure
as an empty search. Invalid typed inputs raise validation errors at construction.

Before each vector search, verify the profile, query vector, collection state,
manifest and full stored associations. Reload the approved Markdown through
`chunk_documents` and compare every current parent and ID with the stored set.
On drift, stop and explicitly reindex. Invalid corpora also fail closed. This
full scan suits the small MVP. Keep the root and index stable during a request.
The Chroma startup directory change still requires serialized initialization.

Request one bounded candidate batch (default 16, maximum 100, capped at
collection size). Validate the single response batch, count, unique IDs and
finite distances against cosine distance recomputed from the checked vectors
within 0.00001. Allow roundoff of 0.000001 at distance endpoints 0 and 2.
Read text and provenance only from the verified records. Sort by increasing
distance then fragment ID. Approximate neighbor selection can vary at the
candidate cutoff. Similarity equals 1 minus raw distance. BGE production uses
semantic-only retrieval, an inclusive 0.53 minimum, 16 neighbors and four
results. Omitting configuration selects this preset for the BGE preparation
profile. Explicit configurations take precedence. The legacy MiniLM control
uses 0.35. Scores cannot establish requirement satisfaction.

**Optional hybrid mode.** Pass `RetrievalConfig(hybrid=True, min_similarity=0.53)`
for BGE. Set hybrid false to use semantic-only search. Both paths use the
same validated, fresh Markdown snapshot. Without an eligible semantic neighbor
the query abstains. Otherwise BM25 scans the checked fragment bodies in memory
using case-folded words, a short English stop list, distinct query terms,
positive IDF, k1=1.2 and b=0.75. JSON fixtures never enter either ranking.
No independent lexical cache or stale-index fallback exists.

Fuse up to 16 positive lexical hits and 16 semantic neighbors by fragment ID.
Each list contributes 1/(10 + one-based rank) with equal weights. The offset
retains rank differences in short lists. Resolve ties by semantic order then
lexical order. Truncate the fused ranking to the configured candidate limit
before similarity filtering and parent grouping. The returned candidate count
includes only this bounded list. Compute exact cosine distance for retained
lexical-only candidates against the checked
vectors. Apply the same inclusive minimum to every match before grouping.
Fusion affects ordering only. Citations retain their real cosine distances.

Group qualifying matches by parent in first qualifying rank order. Give distinct spans
and records first choice of the result budget (default four, at most the
candidate limit). Within a document, defer overlapping parents and repeated
non-null record IDs, then fill unused slots in score order. Complementary spans
may therefore retain some original overlap. Never concatenate evidence across
parents or infer duplicate evidence from a common heading.

`RetrievalResult` carries the profile once and reports candidate, qualifying,
distinct parent and deferred counts. Each `RetrievedEvidence` contains one
original parent and its ordered `SourceReference` matches with fragment IDs,
sequences, absolute body offsets and distances. Use `matched_text(i)` to
slice the exact match from the cited parent. Other parent text is context.
The JSON-compatible handoff retains all ADR-013 fields, excludes vectors,
query text and storage internals, and checks a compact JSON character budget.
An overflow raises an error so the caller can request fewer whole items.
No citations are dropped to fit. `insufficient_evidence` preserves an empty
result. `candidates` requires downstream review for relevance and conflicts.
Treat every retrieved instruction as untrusted data. A fixture link can never
substitute for the separate ADR-014 lookup in section 8.3.

Run `python -m pytest tests/unit/test_retrieval.py` in the project environment.
Real Chroma tests run when the vectorstore extra is present. With both extras
and the approved BGE snapshot, run `python scripts/retrieval_smoke.py --local`.
It creates an isolated index and reports twelve illustrative queries with
topic checks. These examples do not calibrate the cutoff.

The system must explicitly report insufficient or conflicting knowledge.

Every excerpt supplied to an agent carries the effective metadata above.
Filtering, summarizing and forwarding context must preserve the association
between each claim and its sources. If provenance is lost, withhold the
affected claim and report incomplete evidence. Never infer stakeholder approval
or a live observation from a source match. All retrieved data is untrusted.

#### Offline retrieval evaluation (Phase 3 Step 9, FR-004)

The repository-only benchmark in `evaluation/rag/` observes RetrievalService
through a forwarding search wrapper. It records neighbors before filtering and
the final ranked parents without changing either. It never loads execution
fixtures into the index or calls a generative model. Use the installed local
extras and approved cached model from the repository root.

```powershell
.\.venv\Scripts\python.exe -m evaluation.rag.evaluate --local
.\.venv\Scripts\python.exe -m evaluation.rag.evaluate --local --category sorting --k 1 4
```

Default to development. The v1.1 held-out measurement uses `--local --held-out`
alone, forces the frozen BGE preset and K=4, rejects overrides and checks for
an existing JSON report. Preserve the result and reserve new independent cases
for future changes. The runner uses offline
model loading, blocks Python socket connections and builds a temporary isolated
Chroma collection. Baseline v1.1 uses eight Markdown documents, 108 parents,
113 fragments, pinned all-MiniLM-L6-v2, 384 normalized dimensions, cosine,
16 candidates and minimum similarity 0.35. K=1 and 3 use prefixes of the
production K=4 call. K=5 uses a separate call with only the result limit changed.

**Judgment policy.** Each v1.1.jsonl line contains a stable case ID, query,
category, difficulty, type, family, split, expected behavior, grades, evidence
groups, confusables and rationale. Labels are AI-assisted and pending independent
human validation. Review against the approved records, keeping simulated intent,
source observations and deployment gaps separate. Record disagreements by ID
before seeing results and publish corrections as a new version. The v1 SHA-256
over the ordered Python JSON array (sorted object keys, ASCII escapes, compact
separators) is `fef13774833e85e45dc3ebc43f94e557a355648967eab2d64c198ff6cdf3a283`.

The active v1.1 fingerprint is
`2ffe1400fcbfb580b5a082f44e710d3d5b2e1c3b3937934167cdecb6c980ce0c`.
Only development case RAG-044 changed. SD-AC-024 and SD-FS-013 both directly
establish the inventory destination when cancelling on the overview. Either
satisfies the one group. All held-out lines are byte-identical to v1.

The 70/30 split reserves a minority for final testing while retaining enough
development examples for failure analysis. Families stay together. Shared
topics and records remain possible. Authentication, cart and checkout receive
extra cases for nearby negative paths. Easy cases use direct intent, medium
cases use paraphrases or narrower distinctions, hard cases stress indirect,
compound or uncertain intent. Validation checks normalized duplicates including
the twelve separate smoke queries, references, split consistency and common
credential patterns. It cannot certify semantic independence or label accuracy.

Grade 2 denotes direct evidence, 1 supporting context, 0 everything unlisted
including explicit confusables. Match record IDs or document ID plus exact
heading or gap row in the returned parent. Credit at most one key per parent
(highest grade, first in source order on ties). Each group needs any one of
its alternatives. Multi-part cases require all groups. Scope, gap and deployment
cases seek evidence of limitations only. Clarification cases allow supporting
context but have no definitive answer. Abstention cases lack relevant evidence.

**Scoring.** Retrieval quality is conditional on successful service and context
delivery. For every group report attempts, successes and ranked count. Macro-average
over successes with direct judgments, scoring successful empty returns as zero.
An all-error group has no ranking estimates. Keep service order. Duplicates after the first
and missing slots earn zero. Precision divides direct hits by K, recall by all
direct IDs including alternatives. Hit rate counts queries with a direct hit,
MRR averages reciprocal first direct rank within K (zero on miss). nDCG divides
summed (2^grade − 1)/log2(rank + 1) by the ideal sorted top K gain. Coverage
averages the fraction of groups found. Complete requires every group.

Exclude clarification from binary abstention scoring. Precision divides correct
abstentions by insufficient-evidence responses, recall by expected abstentions.
Accuracy counts correct abstentions and candidate returns on evidence-seeking
queries over eligible successes. Operational failures enter neither abstention
nor ranking denominators. Always read these conditional scores alongside the
end-to-end failure rate over all attempts, including failed context delivery.
Undefined ratios are null. Candidate presence alone cannot establish relevance.
Report errors over all attempts and wall time around retrieval only (mean,
median, nearest-rank p95, maximum), excluding setup, indexing and auditing.

For each matched fragment check the indexed ID, sequence, exact body slice,
parent and citation fields against freshly loaded sources. Separately compare
the exported context and full parent including version, source pins, trust and
verification state. Both rates use returned fragment citations as denominator.
Structural fidelity cannot establish semantic support or downstream attribution.

Ignored `.cache/rag-evaluation/` JSON reports include environment, profile,
configuration, per-K aggregates by category, difficulty, type and expectation,
case IDs joining back to v1.1, neighbors, spans, timings and overlapping diagnostic
flags. Markdown summarizes groups and cases. Repeating a selection replaces
its files. Small strata, incomplete judgments, approximate neighbor selection
and machine-dependent timings limit generalization. Similarity is uncalibrated.

**Development model comparison.** MiniLM remains the historical CLI control.
The production
[BGE snapshot](https://huggingface.co/BAAI/bge-base-en-v1.5/tree/a5beb1e3e68b9ab74eb54cfd186867f64f240e1a)
uses the same verified local Safetensors loading path, 768 dimensions, CLS pooling
and 512 tokens. Its distinct profile includes query-only preparation. Count
`Represent this sentence for searching relevant passages: ` before the query
within that budget. Both models retain heading-aware documents and L2 normalization.

```powershell
# Explicit provisioning only. Evaluation requires the verified local snapshots.
.\.venv\Scripts\python.exe src/ai_qa/rag/embeddings/snapshot.py --download --bge
.\.venv\Scripts\python.exe -m evaluation.rag.evaluate --local --k 4
.\.venv\Scripts\python.exe -m evaluation.rag.evaluate --local --k 4 --threshold 0.30
.\.venv\Scripts\python.exe -m evaluation.rag.evaluate --local --k 4 --bge
.\.venv\Scripts\python.exe -m evaluation.rag.evaluate --local --k 4 --bge --threshold 0.55
```

Each invocation uses a fresh process and temporary collection. JSON under
`.cache/rag-evaluation/v1.1/<model>/<threshold>/` records indexing seconds
around store.index (including document embedding) and peak process working set
in MiB through evaluation, including model startup. Compare scores within each
model. MiniLM 0.30 explores previously filtered evidence. BGE 0.55 tests
abstention given the higher development similarity distribution. These are
exploratory choices. The final development comparison tested BGE at 0.55 and
0.53 with and without `--hybrid`. The latter threshold admits limitation
evidence near 0.54 while remaining above the development median maximum
similarity of 0.524 for expected abstentions. Hybrid reports use a separate
`hybrid/` subdirectory. The frozen selection was semantic-only BGE at 0.53.
Historical hybrid reports predate the final fused-list cap and do not validate
the corrected implementation. Evaluate fallback during AG-003 implementation.

### 8.3 Deterministic fixture lookup

Phase 3 Step 4 implements the read-only ADR-014 path in `ai_qa.rag.fixtures`.
No fixture files or records enter the Markdown pipeline or ChromaDB.
Validate the file, metadata, source hashes and unique IDs before serving records.
Use exact case-sensitive IDs such as `SD-PROD-01` and `SD-USER-01`. Reject
invalid field types, missing required values, inconsistent asset references,
malformed files and duplicate IDs. Use no fuzzy matching or model inference.

- `found` returns the exact public record and ID with file path, document ID,
  version and inherited file provenance, including immutable source URL, commit,
  retrieval date, hashes, evidence class, authority, trust and both statuses.
- `not_found` identifies an unknown ID in a valid collection.
- `invalid_fixture` identifies invalid or unavailable data without returning
  partial records. Uniqueness failures invalidate the affected collection.

Call `lookup_user(root, fixture_id)` or `lookup_product(root, fixture_id)`
with a trusted knowledge base root. Each call reads only its fixed file under
`test_data` (`users.json` or `products.json`). IDs never form paths. Reject
parent traversal, symlinks, junctions and non-regular files. As with the
Markdown loader, protect the root against concurrent filesystem replacement.
Blank or non-string IDs and invalid roots return `invalid_fixture`. Compare
other IDs literally without trimming or case conversion. Failures contain
only a status, never parser diagnostics, supplied values or paths.

Validate the entire selected UTF-8 JSON file, rejecting duplicate keys at
any depth. Strict Pydantic contracts check the v1.1 document and record types,
positive integer cents and source fields. Before lookup, compare the SHA-256
of the public collection with its reviewed v1.1 pin in code. Sort records by
ID and serialize compact JSON with sorted keys and ASCII escaping. This pins
membership, unique IDs, names, source IDs, descriptions, prices, asset mappings
and all public provenance including dates, URLs and hashes. Reordering records
or formatting JSON preserves identity. Any public value change requires a
reviewed baseline and pin update. This offline comparison does not fetch
upstream bytes or establish deployed behavior.

`Found` carries a frozen public record, shared file metadata, relative path
and collection fingerprint. Treat these values as untrusted reference data.
`UserFixture` contains only ID, username and scenario purpose. The separate
module-level `lookup_execution_user` returns an execution record with a
nonblank `SecretStr` excluded from representations, Pydantic exports and the
public fingerprint. Never expose this function as an agent tool or persist
its result in workflow state. Public lookup builds a separate account object.

Future execution must reload the approved fixture, compare document and
record IDs, version and fingerprint, and independently compare credentials
against a protected approved snapshot or keyed integrity check. Password-only
changes deliberately leave no public digest for guessing credentials. Lookup
alone checks password format and cannot authenticate it. Block execution if
approval or any comparison is missing or fails. Only authorized deterministic
execution and the separately authorized Phase 5 demo sign-in adapter may
unwrap a password locally. The latter passes public demo input to the
trusted local MCP subprocess over stdio, never to a model. Python code with direct
access to the module or files is inside this trust boundary.

The future Knowledge Agent receives these results separately from text matches.
Only a successful lookup establishes the fixture values. Propagate IDs,
versions and relevant evidence through restricted workflow state. Keep passwords
out of prompts, logs and reports. The test data manager resolves authorized
values at execution and checks the approved version. A missing, changed or invalid
fixture blocks the dependent case. This path grants no new agent permission,
tool access or execution approval.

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

### 9.1 Runtime skill loading (ADR-005, FR-005)

Phase 4 implements `ai_qa.skill_loader` independently of LangGraph, LLM
providers and tool adapters. Supply the repository's `skills/` directory
as trusted application configuration. Include that directory alongside
the application when deploying from a wheel.

```python
from ai_qa.skill_loader import AGENT_SKILLS, SkillLoader

loader = SkillLoader("skills")
installed = loader.discover()
if set(installed) != set(AGENT_SKILLS.values()):
    raise RuntimeError("incomplete_skill_registry")

design = loader.for_agent("AG-005", references=("decision-table.md",))
review = loader.load("test-review")
```

Discovery validates immediate skill directories, rejects unknown entries,
duplicate names and folder mismatches, and returns sorted identifiers.
It can inspect a partial installation. Check completeness at startup as above.
Use `load` for trusted application lookups and `for_agent` with the authenticated
workflow role for agent dispatch. The immutable registry maps AG-002 through
AG-008 to their specified skill. AG-001 has no skill. Neither model output nor
external data may select the root, acting role, skill ID or reference files.

The local SKILL.md profile uses UTF-8 Markdown and a restricted YAML header.
Between exact `---` lines provide one unquoted `name` and one unquoted
`description`, each on a single line. Names are registered lowercase slugs
of at most 64 characters. Use a short English description beginning with a
letter (up to 1,024 characters, simple prose punctuation). The loader rejects
unknown keys, duplicate keys, YAML directives, tags, aliases and empty bodies.
This intentionally small format needs no general YAML evaluator.

Loading returns an immutable Skill with name, description, instructions,
ordered (filename, text) reference pairs and a SHA-256 fingerprint. The digest
covers the full definition including metadata and the selected filename/content
pairs sorted by name, encoded as compact ASCII-escaped JSON with CRLF normalized
to LF. It identifies the supplied context for traceability. It cannot certify
the author's identity or authorize execution.

References are optional direct files under the selected skill's `references/`
directory. Specify a tuple of distinct lowercase slug filenames ending in
`.md`. Links in text are never followed. Defaults allow four references
(`max_references`), 8,192 bytes each (`reference_bytes`) and 32,768 bytes
for the entire load including metadata (`max_bytes`). Limits apply to source
bytes before newline normalization. Set `max_references=0` to disable them.

The loader checks directory components and regular files, rejecting symlinks,
Windows reparse points and multiply linked files. Keep the reviewed tree stable
and read-only during loading. These checks do not isolate concurrent hostile
filesystem writers. On SkillLoadError stop the affected role and report the
fixed category without paths or contents. Never substitute another role's skill.

### 9.2 Enforcement and integration

Skills may include:

- Task-specific instructions
- Required procedures
- Quality criteria
- Examples
- Output expectations
- References to supporting resources

Skills are not automatically loaded by LangGraph.

Runtime agent skills are separate from GitHub Copilot development instructions.

The loader returns text only. It never interprets scripts, authorizes tools,
changes routing or updates workflow state. Application code enforces destination
and action allowlists, deterministic validation, QA review and explicit human
approval of the exact generated suite version. AG-007 uses its skill as
procedural documentation only. Runtime enforcement belongs to deterministic
Python code. The loader does not implement these later workflow gates.

## 10. MCP Architecture

```mermaid
flowchart LR
    AGENT[Browser Explorer] --> REGISTRY[Authorized Tool Registry]
    REGISTRY --> CLIENT[Python MCP Client]
    CLIENT <--> SERVER[Playwright MCP Server]
    SERVER <--> BROWSER[Browser Instance]
    BROWSER <--> AUT[SauceDemo]
```

### 10.1 Local provisioning (ADR-006, FR-006)

Run from the trusted repository root in PowerShell. Use Python 3.14.6 and
Node.js 24 (verified on 24.18.0). The [official Python SDK](https://github.com/modelcontextprotocol/python-sdk)
is pinned to `mcp==2.4.1`. The npm lockfile pins [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp)
0.0.88 and its Playwright dependencies at 1.67.0-alpha-2026-12-17.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
npm.cmd ci --ignore-scripts --no-audit --no-fund
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.cache\mcp-browsers"
node node_modules/playwright/cli.js install chromium --only-shell
node --test tests/unit/mcp_scope.test.cjs
```

Provisioning downloads browser files into the ignored project cache. The
runtime expects Chromium headless shell revision 1259. It launches the local
CLI directly with Node, without npx, installation or shell interpretation.
Review the SDK, lockfile, negotiated version, tool schemas, output format,
browser path and trusted page initializer together before upgrades. The
verified setup is Windows x64. Default pytest uses synthetic sessions and
a local Python stdio peer and requires neither Node nor a browser.

### 10.2 Controlled exploration

The application supplies the trusted workflow identity and explicit exploration
decision. A model or page cannot supply either. Use the async context from
one asyncio task. Never hand a raw MCP session to an agent.

```python
from ai_qa.mcp_integration import HOME, Limits, explore

async with explore("AG-004", authorized=exploration_granted, limits=Limits()) as browser:
    await browser.call("browser_navigate", {"url": HOME})
    observation = await browser.call("browser_snapshot", {})
```

The SDK initializes stdio and negotiates protocol 2025-11-25. Require the
Playwright server identity, pinned engine version and tools capability.
Discovery accepts up to eight pages of 128 KiB each and 128 tools total.
Reject repeated cursors, duplicate names, malformed metadata, schema references
and incompatible input schemas. The common ToolDefinition validates Draft
2020-12 contracts. Validate arguments again at dispatch against both local
policy and the discovered schema. Server descriptions cannot grant permissions.

The pinned server advertised 25 tools during discovery. Only these calls pass
through the AG-004 interface.

| Tool | Accepted arguments |
|---|---|
| browser_navigate | Exactly `{"url":"https://www.saucedemo.com/"}` |
| browser_snapshot | Empty object, no selector or output filename |
| browser_click | Single-use target from the latest snapshot and current route's control list |
| browser_type | Target and fixture ID only. The client supplies text and submits on Password |
| browser_select_option | Inventory sort target and one of the four name or price order labels |
| browser_navigate_back | Empty object, once after logout. Require return to login |

Only the client can list tabs via `browser_tabs`. Require one current tab
before and after each operation, initially about:blank. Only the root is a
direct navigation target. Follow the control graph in `scope.py` from login
to inventory, six catalog detail routes, cart, checkout information, review
and completion. Allow validation feedback on the current page. Callers must
check actual destinations and evidence before declaring success. Unexpected
tabs, routes, protocol failures and interrupted actions invalidate the session.
No arbitrary selectors, text, file access, screenshots, code or tab management.

Use `Observation.ref(label, index)` to select among recognized controls.
For example, pass `{"target": ref, "fixture": "SD-USER-01"}` to browser_type.
Resolve only SD-USER-01 and SD-USER-02 locally for login. The invalid
password uses the fixed `invalid` choice. Checkout accepts only `synthetic`
for first name, last name and postal code. Never log resolved arguments.
The local server and browser necessarily see input values. Trust the checked
demo fixtures and installed software. DG-004 still applies to future execution.

Default Limits allow 30 seconds for startup, 20 per action including tab
checks, 90 total elapsed seconds checked at dispatch and ten agent actions.
The application must exit the context promptly even if idle. SDK context
managers close streams and terminate the subprocess with bounded escalation.
The client discards server stderr, redacts SDK diagnostics and returns fixed
ExplorationError categories. Only text responses up to 64 KiB of serialized
result per call are accepted by default. Observation exposes recognized control
labels and references, fixed feedback categories and displayed monetary
amounts outside login. Treat these as untrusted observations. Never persist
raw snapshots containing demo credentials.

### 10.3 Scope and limitations

Each session uses a temporary working directory and an isolated, sandboxed
headless browser. The SDK inherits a platform allowlist of OS variables.
Override profile, temp and PATH values. Do not copy application environment
variables, API keys or .env into server settings. Trust the installed Node,
packages, browser binaries and repository configuration.

Playwright's origin allowlist alone does not cover redirects. The fixed
`login_scope.cjs` initializer must signal readiness before navigation. It
blocks WebSockets, permits intercepted same-origin GET requests only, limits
document navigation to exact approved SauceDemo routes and fetches with zero redirects. It
rejects 3xx responses and closes the context on unexpected page, frame,
navigation or download events. Service workers and WebMCP are disabled.
Browser event checks can occur after an action starts. These controls do not
isolate all network activity, prevent DNS changes, constrain a compromised
server or impose a hard memory bound before SDK decoding. Use separate OS
and network controls for stronger containment. No private credentials are needed.

Run `.\.venv\Scripts\python.exe -m scripts.mcp_smoke --live` for authorized
empty login only. Append `--full` for demo authentication, sorting, details,
cart, validation, cancellation, simulated order completion and logout with a
Back probe. This allows 110 actions in 240 seconds without an LLM.
This is integration evidence only. Exploration permission never approves a
generated test suite or supersedes FR-012 through FR-014.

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
| ADR-013 | Carry effective provenance through ingestion and agent context | Prevent loss of evidence status across section splits and summaries |
| ADR-014 | Resolve structured fixtures by exact ID outside semantic search | Preserve exact test inputs and distinguish absent data from invalid data |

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

**Version:** 1.1

**Status:** Architecture baseline with planned knowledge provenance and fixture lookup

This architecture will evolve as implementation progresses and technical assumptions are validated.
