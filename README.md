# AI Knowledge Assistant with RAG and Intelligent Inbox Agent

A Python-based AI application that combines Retrieval-Augmented Generation (RAG) for document question answering with an intelligent inbox workflow for email classification, contextual reply drafting, and human approval.

## Features

- **Document ingestion:** Upload PDF and TXT documents.
- **Text processing:** Normalize text and split documents into overlapping chunks.
- **Vector search:** Generate embeddings with OpenAI and store searchable chunks in ChromaDB.
- **Context-grounded answers:** Retrieve relevant document passages and generate answers with source references.
- **Email classification:** Categorize emails and identify their priority.
- **Reply drafting:** Generate contextual email replies using email content and relevant knowledge-base information.
- **Human-in-the-loop approval:** Approve or reject draft replies through API endpoints.
- **API authentication:** Protect application endpoints with API-key authentication.
- **Automated tests:** Test document processing, retrieval, inbox workflows, approval handling, and API security.

## Tech Stack

| Component | Technology |
|---|---|
| Backend API | FastAPI |
| Language | Python 3.11 |
| LLM and embeddings | OpenAI API |
| Vector database | ChromaDB |
| Approval persistence | SQLite |
| Validation and configuration | Pydantic, pydantic-settings |
| Testing | Pytest |

## Architecture

### 1. Knowledge Assistant (RAG)

1. Upload a PDF or TXT document.
2. Extract and normalize its text.
3. Split the text into overlapping chunks.
4. Generate embeddings for the chunks.
5. Store the chunks and metadata in ChromaDB.
6. Embed the user's question and retrieve relevant chunks.
7. Generate an answer using retrieved context and source references.

### 2. Intelligent Inbox Workflow

1. Receive email details through the API.
2. Classify the email and determine its priority.
3. Retrieve relevant knowledge-base context when needed.
4. Draft a reply based on the email and available context.
5. Save the draft for human review.
6. Record the approval or rejection decision.

**Safety:** Reply drafting and approval are implemented, but sending emails externally is not part of the current workflow. Approval does not mean an email has been sent.

## Project Structure

```text
ai-knowledge-inbox/
├── app/
│   ├── api/
│   │   └── routes/
│   ├── core/
│   ├── db/
│   ├── models/
│   ├── services/
│   └── workflows/
├── tests/
│   ├── api/
│   └── unit/
├── data/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.11
- Git
- An OpenAI API key

### 1. Clone the repository

```bash
git clone https://github.com/vamshi-8688/ai-knowledge-inbox.git
cd ai-knowledge-inbox
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file based on `.env.example`. Configure the OpenAI API key and the API authentication key using the variable names expected by `app/core/config.py`.

Never commit `.env` or share real API keys.

### 5. Run the application

```powershell
uvicorn app.main:app --reload
```

Open the interactive API documentation:

http://127.0.0.1:8000/docs

Protected API endpoints require the configured key in the `X-API-Key` request header. Check the health endpoint in the API documentation for application status.

## Running Tests

Run the complete test suite:

```powershell
python -m pytest -v
```

The project previously passed **64 tests** in the local development environment. Run the suite again after changes to confirm the current result.

## Security Notes

- Keep API keys in environment variables.
- Do not commit `.env`, virtual environments, uploaded documents, vector database files, or local databases.
- Validate uploaded file types and enforce file-size limits.
- Require API-key authentication for protected endpoints.
- Keep human approval in the reply workflow.
- Use HTTPS and appropriate secret management when deploying.

## Future Improvements

- Add a web interface for document search and inbox review.
- Evaluate RAG retrieval relevance and answer quality.
- Add structured logging and monitoring.
- Add continuous integration for automated tests.
- Deploy the API with production-grade configuration and secret management.

## Disclaimer

This project is intended for learning and demonstration. Review security, privacy, and data-handling requirements before using it with sensitive documents or real email accounts.