
# AI_LOG.md — AI Assistance and Development Record

## 1. Use of AI Assistance

AI tools were used during development as coding and problem-solving assistants.

Assistance included:
- Designing the overall architecture and service boundaries.
- Developing and debugging Python and FastAPI components.
- Implementing sitemap crawling, retries, URL validation, and ingestion manifests.
- Improving text extraction, chunking, embeddings, and ChromaDB storage.
- Developing hybrid retrieval using semantic search, BM25, and reciprocal-rank fusion.
- Developing screenshot analysis using a vision model.
- Improving email classification, reply drafting, and approval workflows.
- Designing the coordinated Meeting-to-Scope-of-Work agent workflow.
- Writing unit tests, API tests, and evaluation scripts.
- Debugging failed tests and refining prompts based on evaluation results.
- Preparing project documentation.

AI-generated suggestions and code were reviewed, modified, integrated, and tested during development.

## 2. Implementation and Validation

### Knowledge Brain
- Implemented sitemap crawling and resumable ingestion.
- Processed 1,699 support article files without reported ingestion failures in the recorded run.
- Implemented text chunking, embeddings, ChromaDB storage, and hybrid retrieval.
- Integrated screenshot analysis into the knowledge ingestion workflow.
- Verified screenshot-derived information through retrieval and cited answers.
- Ran a 20-case RAG evaluation: 20/20 passed.
- Recorded average Precision@5 of 0.340 and Recall@5 proxy of 1.000.

### Inbox Agent
- Implemented email classification and priority prediction.
- Implemented Knowledge Brain context retrieval and contextual reply drafting.
- Implemented SQLite-based approval and feedback persistence.
- Added category-specific approval streak tracking and autonomy eligibility logic.
- Created a 50-case classifier evaluation dataset.
- Latest measured results: 100% category accuracy, 96% priority accuracy, and 100% human-review compliance.

### Meeting-to-Scope-of-Work
- Implemented coordinated agent roles for transcript analysis, clarification, scope generation, estimation, settings verification, proposal generation, and change detection.
- Implemented proposal persistence and human approval.
- Implemented follow-up transcript processing and scope-change review.
- Evaluated three initial project scenarios and one follow-up scenario.
- Recorded 31/31 deterministic evaluation checks passed.

## 3. Regression Testing

The latest complete automated test run reported:

112 passed in 22.79s

## 4. Development Decisions

- Used Python across backend workflows to reduce integration complexity.
- Used FastAPI for API services, ChromaDB for vector storage, BM25 for keyword retrieval, and SQLite for workflow persistence.
- Kept human approval for customer-facing proposals and replies.
- Used source-backed answers and explicit unverified statuses to reduce unsupported claims.

## 5. Known Limitations

- No external email provider is integrated; confirmed-send events are simulated.
- Inbox feedback is persisted but not automatically used in future drafting.
- No controlled two-model quality, latency, and cost comparison has been completed.
- RAG precision and evaluation coverage need improvement.
- Daily crawler scheduling requires external configuration.
- Human expert escalation and automatic incorporation of expert answers need further work.
- Production deployment requires additional validation.

## 6. Developer Responsibility

AI assistance was used for implementation and debugging. The developer is responsible for reviewing the code, understanding the architecture, validating behavior, and explaining design decisions during evaluation.

