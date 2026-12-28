# Multi-Agent AI QA System — Project Plan

## 1. Project Overview

The Multi-Agent AI QA System is an AI-powered quality assurance platform designed to automate and improve the software testing lifecycle through collaboration between specialized AI agents.

The system combines agentic AI, Retrieval-Augmented Generation (RAG), Model Context Protocol (MCP), structured outputs, and deterministic test automation to create a reliable and traceable QA workflow.

## 2. Project Objectives

- Automate software requirement analysis.
- Retrieve relevant project documentation using RAG.
- Explore web applications dynamically using Playwright MCP.
- Generate structured and traceable test cases.
- Improve test quality through agent-to-agent review and feedback.
- Support human approval before test execution.
- Execute approved tests using Playwright and pytest.
- Analyze test results and collect execution evidence.
- Generate comprehensive QA reports.
- Evaluate the effectiveness of multi-agent collaboration.

## 3. Application Under Test

**Application:** SauceDemo (Swag Labs)

**URL:** https://www.saucedemo.com/

SauceDemo is a demonstration e-commerce web application used as the target application for the QA system.

### Functional Areas

- Authentication
- Product inventory
- Product sorting
- Product details
- Shopping cart
- Checkout
- Input validation
- Error handling

## 4. Project Scope

### 4.1 MVP — In Scope

- Multi-agent orchestration
- Requirement analysis
- RAG-based knowledge retrieval
- Agent Skills
- Browser exploration through MCP
- AI-powered test case generation
- Automated test case review
- Iterative agent feedback
- Human-in-the-loop approval
- Deterministic UI test execution
- Test result analysis
- Evidence collection
- QA reporting
- Logging and error handling
- System evaluation
- GitHub Actions CI/CD

### 4.2 Future Extensions

- API testing against a documented API
- Additional applications under test
- Web-based user interface
- Docker containerization
- Advanced observability dashboards
- Integration with test management platforms
- Integration with defect tracking systems
- GitHub Agentic Workflows

## 5. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.14 | Primary programming language |
| LangGraph | Multi-agent orchestration and state management |
| LLM API | Agent reasoning and decision-making |
| Pydantic | Structured outputs and data validation |
| ChromaDB | Vector database |
| Embedding model | Semantic document representation |
| RAG | Knowledge retrieval and grounding |
| Agent Skills | Specialized agent instructions and procedures |
| MCP Python SDK | MCP client integration |
| Playwright MCP | Dynamic browser exploration |
| Playwright Python | Deterministic browser automation |
| pytest | Test execution and framework validation |
| Ruff | Code quality and formatting |
| Git | Version control |
| GitHub | Source code hosting |
| GitHub Actions | Continuous integration and automated testing |
| GitHub Agentic Workflows | AI-powered repository automation |
| GitHub Copilot | AI-assisted development |
| OpenAI Codex | AI-assisted development |

The LLM provider will remain configurable to support different models without requiring major architectural changes.

Python dependency compatibility will be verified during implementation.

## 6. Agent Architecture

The system consists of eight logical roles.

| Agent | Responsibility |
|---|---|
| Orchestrator | Workflow coordination and state management |
| Requirement Analyst | Requirement analysis and ambiguity detection |
| Knowledge Agent | RAG-based document retrieval |
| Browser Explorer | Dynamic application exploration through MCP |
| Test Designer | Structured test case generation |
| QA Reviewer | Test quality assessment and feedback |
| Execution Agent | Approved test execution |
| Result Analyst | Result interpretation and QA reporting |

Agents may share the same underlying language model while maintaining separate responsibilities, instructions, tools, and output contracts.

## 7. High-Level Workflow

1. Receive software requirements.
2. Analyze requirements and identify missing information.
3. Retrieve relevant knowledge from the documentation.
4. Explore the application through Playwright MCP.
5. Generate structured test cases.
6. Review test quality and requirement coverage.
7. Revise rejected test cases when necessary.
8. Request human approval.
9. Execute approved test cases.
10. Collect execution results and evidence.
11. Analyze failures and generate the final QA report.

The workflow must support conditional routing, bounded review loops, clarification requests, and controlled error handling.

## 8. Knowledge Base

The project will maintain a dedicated knowledge base containing:

- Product overview
- Product requirements
- Functional specifications
- Acceptance criteria
- Business rules
- UI workflows
- Testing guidelines
- Known issues
- Test data

The documentation will be authored specifically for this project and will not be presented as official SauceDemo documentation.

Agents must distinguish documented expected behavior from observed application behavior.

## 9. Development Roadmap

### Phase 0 — Project Planning

- Define project objectives and scope.
- Define system requirements.
- Design the architecture.
- Define agent responsibilities.

### Phase 1 — Development Environment

- Configure Python and virtual environment.
- Configure Git and GitHub.
- Configure development tools.
- Establish coding standards.

### Phase 2 — LLM Integration

- Implement configurable LLM integration.
- Implement prompt management.
- Implement structured outputs.
- Validate responses using Pydantic.

### Phase 3 — RAG

**Complete. Quality gate verdict: APPROVED WITH DEFERRED ITEMS.**

- Create the knowledge base.
- Implement document loading and chunking.
- Generate embeddings.
- Configure ChromaDB.
- Implement semantic retrieval and source tracking.
- Validate deterministic fixture lookup, retrieval provenance and candidate limits.
- Complete development evaluation and one frozen held-out measurement.

Production uses BGE-base-en-v1.5 semantic search at 0.53 with 16 candidates
and four results. AG-003 owns compound-query handling, per-part evidence
checks and evaluation of optional hybrid fallback. See [technical debt](TECHNICAL_DEBT.md).

### Phase 4 — Agent Skills

**Complete.** Seven repository-controlled procedures and the offline loader
cover FR-005. Agent dispatch, permission enforcement and recording skill
fingerprints in workflow state remain integration work for later phases.

- Define specialized agent skills.
- Implement skill discovery and loading.
- Associate skills with agent responsibilities.

### Phase 5 — MCP Integration

**Complete for authorized SauceDemo exploration.** The pinned stdio client
and full smoke cover sign-in through checkout, logout and session checks.
See architecture section 10 for provisioning and DG-009 for live evidence.
Browser Explorer reasoning and workflow state remain Phase 6 responsibilities.

- Configure Playwright MCP.
- Implement the Python MCP client.
- Discover and register available tools.
- Implement tool permissions and error handling.

### Phase 6 — Multi-Agent Orchestration

- Define shared workflow state.
- Implement specialized agents.
- Configure LangGraph nodes and edges.
- Implement conditional routing.
- Implement agent review and revision loops.

### Phase 7 — Test Automation

- Configure Playwright Python and pytest.
- Implement deterministic browser actions.
- Map structured test cases to supported actions.
- Collect screenshots, logs, and execution evidence.

### Phase 8 — Reliability and Security

- Implement human approval.
- Implement deterministic validation.
- Implement error handling.
- Implement tool access restrictions.
- Protect credentials and sensitive configuration.

### Phase 9 — Observability

- Implement structured logging.
- Track agent execution.
- Track model usage and execution duration.
- Monitor workflow failures.

### Phase 10 — Evaluation

- Create an evaluation dataset.
- Evaluate RAG retrieval quality.
- Evaluate test coverage and correctness.
- Evaluate reviewer effectiveness.
- Compare workflows with and without selected AI components.

### Phase 11 — GitHub Actions

- Configure continuous integration.
- Automate linting and testing.
- Publish test execution artifacts.

### Phase 12 — GitHub Agentic Workflows

- Implement AI-assisted pull request review.
- Implement CI failure investigation.
- Configure permissions and approval controls.
- Verify platform availability and usage costs.

### Phase 13 — Documentation and Portfolio

- Finalize project documentation.
- Create architecture diagrams.
- Document installation and usage.
- Present evaluation results.
- Prepare demonstration scenarios.

## 10. Success Criteria

The project is considered successful when:

- Agents collaborate through a controlled workflow.
- Relevant documentation is retrieved with source references.
- Missing or ambiguous requirements are identified.
- Generated test cases are structured and traceable.
- The reviewer can identify and request corrections to deficient test cases.
- Only validated and approved test cases are executed.
- UI tests produce reproducible execution results.
- QA reports include supporting evidence.
- System effectiveness is evaluated using measurable criteria.
- The repository contains sufficient documentation for independent setup and execution.

## 11. Security and Reliability Principles

- Never commit API keys or secrets.
- Use environment variables for sensitive configuration.
- Restrict agent access to authorized tools.
- Treat external content and retrieved documents as untrusted input.
- Validate AI-generated outputs before execution.
- Never execute arbitrary AI-generated code.
- Require human approval before test execution.
- Limit automated review and retry loops.
- Maintain traceability between requirements, test cases, and results.
- Clearly communicate uncertainty and missing information.

## 12. Project Status

**Status:** In Development

**Current Phase:** Phase 5 integration complete. Phase 6 awaits approval.

**Target:** Deliver a functional, documented, and evaluated MVP by the end of December 2026.
