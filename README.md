
# AI Tech Consultant

An integrated Python application containing three AI workflows: a Knowledge Brain using Retrieval-Augmented Generation (RAG), an intelligent Inbox Agent, and a Meeting-to-Scope-of-Work (SOW) workflow.

## 1. Features

### Knowledge Brain
- Crawls the Brilliant Directories support knowledge base.
- Extracts and chunks article content.
- Uses a vision model to analyze supported article screenshots.
- Generates embeddings and stores searchable content in ChromaDB.
- Uses hybrid semantic and keyword retrieval.
- Generates grounded answers with source citations.
- Supports abstention when reliable information is unavailable.
- Tracks sitemap changes through ingestion manifests.

### Inbox Agent
- Classifies emails by category and priority.
- Retrieves relevant Knowledge Brain context.
- Drafts replies using verified information.
- Requires human review before approval.
- Records approval decisions and reviewer feedback.
- Tracks category-specific approval streaks and autonomy eligibility.

Note: External email-provider integration and actual automatic sending are not implemented. The sent-event endpoint records a simulated confirmed-send event for testing the approval-streak logic.

### Meeting-to-Scope-of-Work
- Analyzes client meeting transcripts.
- Identifies missing information and clarification questions.
- Generates project scope, deliverables, milestones, and exclusions.
- Estimates tasks, roles, and hours.
- Checks requested product settings against the Knowledge Brain.
- Generates proposal drafts requiring human approval.
- Detects added, changed, removed, and out-of-scope follow-up requirements.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.11, FastAPI |
| LLM | OpenAI API |
| Embeddings | OpenAI embeddings |
| Vector database | ChromaDB |
| Retrieval | Semantic search, BM25, hybrid ranking |
| Persistence | SQLite |
| Validation | Pydantic |
| Testing | Pytest |
| Frontend | Next.js, React, TypeScript |

## 3. Project Structure

```text
ai-knowledge-inbox/
â”œâ”€â”€ app/
â”‚   â”œâ”€â”€ api/routes/
â”‚   â”œâ”€â”€ core/
â”‚   â”œâ”€â”€ db/
â”‚   â”œâ”€â”€ models/
â”‚   â””â”€â”€ services/
â”‚       â”œâ”€â”€ knowledge/
â”‚       â”œâ”€â”€ inbox/
â”‚       â””â”€â”€ sow/
â”œâ”€â”€ data/
â”œâ”€â”€ evals/
â”‚   â”œâ”€â”€ rag_test_cases.json
â”‚   â”œâ”€â”€ inbox_test_cases.json
â”‚   â””â”€â”€ results/
â”œâ”€â”€ frontend/
â”œâ”€â”€ scripts/
â”œâ”€â”€ tests/
â”‚   â”œâ”€â”€ api/
â”‚   â”œâ”€â”€ unit/
â”‚   â””â”€â”€ fixtures/
â”œâ”€â”€ AI_LOG.md
â”œâ”€â”€ DESIGN.md
â”œâ”€â”€ EVALS.md
â”œâ”€â”€ README.md
â””â”€â”€ requirements.txt
