# INGINITRON
### Intelligent Engineering. Autonomous Innovation.

**An AI-powered software engineering platform designed to understand codebases, coordinate specialized AI agents, investigate engineering problems, and assist developers through controlled, verifiable code changes.**

<p align="center">
  **UNDERSTAND · ENGINEER · VALIDATE**
</p>

---

## Overview

INGINITRON is an AI-powered software engineering platform that aims to make software development more intelligent, context-aware, and efficient.

Instead of functioning as a conventional AI coding assistant, INGINITRON focuses on understanding the engineering context of a project, coordinating specialized agents, maintaining persistent project knowledge, and supporting developers throughout the software engineering lifecycle.

The platform combines multi-agent orchestration, repository intelligence, Retrieval-Augmented Generation (RAG), persistent engineering memory, Model Context Protocol (MCP) integration, and controlled code modification workflows.

Its central principle is simple:

**AI should assist engineering decisions while developers retain control over important changes.**

## Core Capabilities

### 1. Multi-Agent Orchestration
- Coordinates specialized AI agents to handle engineering tasks.
- Supports task delegation and agent collaboration.
- Provides structured execution and specialist routing.
- Includes fallback handling for agent execution failures.

### 2. Repository Intelligence
- Inspects Git repositories and project structures.
- Supports code search and repository exploration.
- Helps investigate dependencies and code relationships.
- Provides engineering context for development tasks.

### 3. Persistent Engineering Memory
- Maintains reusable engineering knowledge.
- Supports project-aware memory organization.
- Uses retrieval mechanisms to provide relevant historical context.
- Supports memory embeddings and metadata.

### 4. Context-Aware RAG
- Retrieves relevant project information.
- Improves responses using codebase-specific context.
- Supports source lookup and project-scoped retrieval.
- Helps reduce repeated explanations of existing project architecture.

### 5. MCP Integration
- Integrates Model Context Protocol capabilities.
- Provides a structured approach to connecting external tools.
- Supports tool discovery and execution workflows.

### 6. Controlled Code Modification
- Generates patch proposals instead of silently changing code.
- Supports explicit developer approval.
- Includes safe patch handling and rollback workflows.
- Keeps developers involved in important engineering decisions.

### 7. Sandboxed Execution and Validation
- Provides an isolated execution architecture.
- Supports controlled project execution and testing.
- Includes execution safety and resource-validation components.

### 8. User and Project Management
- Supports authenticated user workflows.
- Provides user-owned project organization.
- Separates project execution contexts.
- Supports persistent conversations and project associations.

---

## Architecture

INGINITRON follows a modular architecture designed around specialized engineering capabilities.

```text
                 INGINITRON PLATFORM
                         |
          +--------------+--------------+
          |              |              |
      UNDERSTAND      ENGINEER       VALIDATE
          |              |              |
     Repository      Multi-Agent     Sandboxed
     Intelligence    Orchestrator    Execution
          |              |              |
     Code Search     Specialist      Automated
     Dependency      Agents          Testing
     Analysis        MCP Tools       Verification
          |              |              |
          +--------------+--------------+
                         |
              Persistent Engineering
                     Memory
                         |
              Context-Aware RAG
                         |
                AI Model Providers
```

### Major Architectural Components

| Component | Responsibility |
|---|---|
| Agent Orchestrator | Coordinates specialized AI agents |
| RAG Engine | Retrieves relevant engineering context |
| Repository Intelligence | Analyzes project and Git information |
| Engineering Memory | Maintains reusable project knowledge |
| MCP Integration | Connects supported external tools |
| Patch Proposal Engine | Prepares controlled code changes |
| Sandbox Engine | Supports isolated execution |
| Authentication | Manages authenticated access |
| Project Management | Organizes user-owned projects |
| Desktop API | Provides backend API functionality |

---

## Technology Stack

The project uses a modular combination of technologies.

| Category | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Frontend | React, Vite |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| AI Architecture | Multi-Agent Systems |
| Knowledge Retrieval | RAG |
| Tool Integration | Model Context Protocol (MCP) |
| Version Control | Git, GitHub |
| Testing | Pytest |
| Execution Isolation | Docker-based sandbox architecture |

*The exact model provider and integrations depend on the configured environment.*

---

## Engineering Principles

INGINITRON is designed around the following principles:

- **Context Awareness:** Understand the project before proposing engineering changes.
- **Modularity:** Separate engineering responsibilities into specialized components.
- **Developer Control:** Require approval for sensitive code modifications.
- **Project Isolation:** Keep user and project contexts appropriately separated.
- **Reliability:** Validate operations and handle execution failures.
- **Security:** Apply authentication, authorization, controlled execution, and secure configuration.
- **Traceability:** Support evidence-based engineering decisions and rollback workflows.

---

## Testing and Quality

Testing is an important part of the INGINITRON development process.

The current development milestone achieved:

- 207 passing automated tests.
- Multi-agent orchestration test coverage.
- MCP integration and failure-handling tests.
- Repository intelligence tests.
- Patch proposal and rollback tests.
- RAG and engineering memory tests.
- Project ownership and isolation tests.
- Sandbox execution tests.

**Latest recorded test result:** `207 passed`.

---

## Project Structure

The repository is organized into modular application components.

```text
INGINITRON/
│
├── app/
│   ├── agents/
│   ├── auth/
│   ├── memory/
│   ├── projects/
│   ├── quality_intelligence/
│   ├── repo_intelligence/
│   ├── sandbox/
│   ├── conversations.py
│   ├── desktop_api.py
│   ├── devpilot.py
│   ├── git_intelligence.py
│   ├── patch_proposals.py
│   └── rag.py
│
├── apps/
│   └── desktop/
│
├── migrations/
│   └── versions/
│
├── scripts/
├── tests/
├── docker/
├── sample_project/
├── requirements.txt
├── alembic.ini
└── README.md
```

---

## Getting Started

### Prerequisites

Ensure the following are available:

- Python 3.11 or later.
- Node.js and npm.
- PostgreSQL.
- Git.
- An appropriately configured AI model provider.

### 1. Clone the repository

```bash
git clone https://github.com/KalagaraSekhar/Inginitron.git
cd Inginitron
```

### 2. Create a Python virtual environment

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell**

```powershell
.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
source .venv/bin/activate
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Use the provided environment example files as a reference.

Create your local `.env` configuration and supply the required database connection, authentication settings, and AI provider credentials.

Never commit API keys, passwords, database credentials, or other secrets.

### 5. Configure database migrations

After configuring the database connection:

```bash
python -m alembic upgrade head
```

### 6. Install frontend dependencies

```bash
cd apps/desktop
npm install
```

Use the frontend scripts defined in `apps/desktop/package.json` to start the development application.

### 7. Run automated tests

From the project root:

```bash
python -m pytest -q
```

---

## Project Status

**Development milestone: V7 — Multi-Agent Orchestration**

INGINITRON is under active development. Its architecture and capabilities are evolving as additional engineering workflows, integrations, and validation mechanisms are developed.

The current implementation includes multi-agent orchestration, MCP integration, repository intelligence, persistent engineering memory, controlled patch proposals, and sandbox-related components.

---

## Roadmap

Potential future development directions include:

- More advanced autonomous engineering workflows.
- Expanded specialist agent capabilities.
- Deeper repository dependency and impact analysis.
- Improved engineering memory and retrieval.
- Expanded MCP tool integrations.
- Stronger sandbox isolation and execution controls.
- Enhanced code quality and security intelligence.
- Improved developer experience and collaboration.

---

## Contributing

Contributions, suggestions, bug reports, and engineering discussions are welcome.

If you would like to contribute:

1. Fork the repository.
2. Create a feature branch.
3. Implement your changes.
4. Add or update automated tests.
5. Submit a pull request with a clear description.

Please avoid including secrets, private credentials, or sensitive project data in contributions.

---

## Security

Security is an important design consideration.

Please do not report vulnerabilities publicly with exploitable details. Use a private reporting channel when one is configured for the project.

Never commit credentials, API keys, private keys, or production database connection strings.

---

## License

A license has not yet been specified. All rights are reserved by default until a license is added to this repository.

---

## Project Information

**Project:** INGINITRON  
**Tagline:** Intelligent Engineering. Autonomous Innovation.  
**Focus:** AI-Powered Software Engineering  
**Architecture:** Multi-Agent Engineering Platform  
**Current Milestone:** V7 — Multi-Agent Orchestration  
**Repository:** https://github.com/KalagaraSekhar/Inginitron

---

<p align="center">
  **UNDERSTAND · ENGINEER · VALIDATE**
  
  *Building a more intelligent way to engineer software.*
</p>
