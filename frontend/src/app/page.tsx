
"use client";

import { useState, type FormEvent, type ChangeEvent } from "react";

type Citation = string | { [key: string]: unknown };

type ChatMessage = {
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
};

type EmailForm = {
  message_id: string;
  sender: string;
  subject: string;
  body: string;
};

type ApiData = Record<string, unknown>;

const sections = [
  { id: "knowledge", label: "Knowledge Brain", icon: "◈" },
  { id: "inbox", label: "Inbox Agent", icon: "✉" },
  { id: "scope", label: "Meeting to Scope", icon: "▤" },
  { id: "approvals", label: "Human Approvals", icon: "✓" },
];

function getAnswer(data: unknown): string {
  if (typeof data === "string") return data;

  if (data && typeof data === "object") {
    const result = data as ApiData;

    for (const key of ["answer", "response", "message", "result"]) {
      const value = result[key];

      if (typeof value === "string" && value.trim()) {
        return value;
      }
    }

    return JSON.stringify(data, null, 2);
  }

  return "The backend returned an empty response.";
}

function getCitations(data: unknown): Citation[] {
  if (!data || typeof data !== "object") return [];

  const result = data as ApiData;
  const value = result.citations ?? result.sources;

  return Array.isArray(value) ? (value as Citation[]) : [];
}

function formatCitation(citation: Citation): string {
  if (typeof citation === "string") return citation;

  const item = citation as ApiData;

  return String(
    item.filename ??
      item.source ??
      item.title ??
      item.url ??
      JSON.stringify(citation)
  );
}

async function readResponse(response: Response): Promise<ApiData> {
  const data: unknown = await response.json().catch(() => ({}));

  if (!response.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? String((data as ApiData).detail)
        : `Request failed (${response.status}).`;

    throw new Error(detail);
  }

  return data && typeof data === "object"
    ? (data as ApiData)
    : { result: data };
}

function getDraft(data: ApiData): string {
  const value = data.draft;

  if (typeof value === "string") return value;

  if (value && typeof value === "object") {
    const draft = value as ApiData;

    for (const key of ["body", "text", "content", "reply"]) {
      if (typeof draft[key] === "string") {
        return draft[key] as string;
      }
    }
  }

  return "";
}

export default function Home() {
  const [active, setActive] = useState("knowledge");

  // Knowledge Brain
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");

  // Inbox Agent
  const [email, setEmail] = useState<EmailForm>({
    message_id: "test-email-001",
    sender: "customer@example.com",
    subject: "Question about the service",
    body: "Hello, could you please explain what services your company provides? Thank you.",
  });
  const [draft, setDraft] = useState("");
  const [inboxLoading, setInboxLoading] = useState(false);
  const [inboxError, setInboxError] = useState("");
  const [inboxMessage, setInboxMessage] = useState("");
  const [classification, setClassification] = useState("");

  // Human Approvals
  const [approvalId, setApprovalId] = useState("test-email-001");
  const [approvalData, setApprovalData] = useState<ApiData | null>(null);
  const [reviewer, setReviewer] = useState("Human reviewer");
  const [reviewLoading, setReviewLoading] = useState(false);
  const [approvalMessage, setApprovalMessage] = useState("");
  const [approvalError, setApprovalError] = useState("");

  // Meeting to Scope
  const [transcript, setTranscript] = useState("");

  const current = sections.find((item) => item.id === active);

  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const text = question.trim();
    if (!text || loading) return;

    setQuestion("");
    setError("");
    setMessages((previous) => [...previous, { role: "user", text }]);
    setLoading(true);

    try {
      const response = await fetch("/api/answers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text, top_k: 4 }),
      });

      const data = await readResponse(response);

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          text: getAnswer(data),
          citations: getCitations(data),
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not answer the question.");
    } finally {
      setLoading(false);
    }
  }

  async function uploadDocument(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;

    const extension = file.name.split(".").pop()?.toLowerCase();

    if (!["pdf", "txt"].includes(extension ?? "")) {
      setUploadMessage("Only PDF and TXT files are supported.");
      event.target.value = "";
      return;
    }

    setUploading(true);
    setUploadMessage("");

    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await fetch("/api/documents/upload", {
        method: "POST",
        body: formData,
      });

      await readResponse(response);
      setUploadMessage(
        `${file.name} uploaded and indexed successfully. You can now ask questions about it.`
      );
    } catch (err) {
      setUploadMessage(
        err instanceof Error ? err.message : "Could not upload the document."
      );
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  async function processEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setInboxLoading(true);
    setInboxError("");
    setInboxMessage("");
    setDraft("");
    setClassification("");

    try {
      const response = await fetch("/api/inbox/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message_id: email.message_id.trim(),
          sender: email.sender.trim(),
          subject: email.subject.trim(),
          body: email.body.trim(),
        }),
      });

      const data = await readResponse(response);
      const generatedDraft = getDraft(data);

      setClassification(
        typeof data.classification === "string"
          ? data.classification
          : data.classification
            ? JSON.stringify(data.classification, null, 2)
            : ""
      );

      setDraft(generatedDraft);
      setApprovalId(email.message_id.trim());

      if (generatedDraft) {
        setInboxMessage(
          "Draft generated. Review and edit it before submitting for approval."
        );
      } else {
        setInboxMessage(
          "Email processed. Check the response below; the draft format may differ from the expected format."
        );
        setDraft(JSON.stringify(data, null, 2));
      }
    } catch (err) {
      setInboxError(
        err instanceof Error ? err.message : "Could not process the email."
      );
    } finally {
      setInboxLoading(false);
    }
  }

  async function submitForApproval() {
  if (!draft.trim()) {
    setInboxError("Generate a draft before submitting it.");
    return;
  }

  setInboxError("");
  setInboxMessage("");

  try {
    const response = await fetch("/api/approvals", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        message_id: email.message_id,
        draft: draft.trim(),
      }),
    });

    const data = await readResponse(response);

    setApprovalId(email.message_id);
    setApprovalData(data);
    setApprovalMessage("Draft submitted for human approval.");
    setInboxMessage("Approval record created successfully.");
    setActive("approvals");
  } catch (err) {
    setInboxError(
      err instanceof Error
        ? err.message
        : "Could not submit the draft for approval."
    );
  }
}

  async function loadApproval(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const id = approvalId.trim();
    if (!id) return;

    setReviewLoading(true);
    setApprovalError("");
    setApprovalMessage("");
    setApprovalData(null);

    try {
      const response = await fetch(
        `/api/approvals/${encodeURIComponent(id)}`,
        { method: "GET" }
      );

      const data = await readResponse(response);
      setApprovalData(data);
      setApprovalMessage("Approval record loaded.");
    } catch (err) {
      setApprovalError(
        err instanceof Error
          ? err.message
          : "Could not load the approval record."
      );
    } finally {
      setReviewLoading(false);
    }
  }

  async function reviewApproval(decision: "approve" | "reject") {
    if (!approvalId.trim()) {
      setApprovalError("Enter a message ID first.");
      return;
    }

    if (!reviewer.trim()) {
      setApprovalError("Enter the reviewer name.");
      return;
    }

    const confirmed = window.confirm(
      `Are you sure you want to ${decision} this item?`
    );

    if (!confirmed) return;

    setReviewLoading(true);
    setApprovalError("");
    setApprovalMessage("");

    try {
      const response = await fetch(
        `/api/approvals/${encodeURIComponent(approvalId.trim())}/review`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            decision,
            reviewer: reviewer.trim(),
          }),
        }
      );

      const data = await readResponse(response);
      setApprovalData(data);
      setApprovalMessage(
        `Review submitted: ${decision}. Check the returned status below.`
      );
    } catch (err) {
      setApprovalError(
        err instanceof Error
          ? err.message
          : "Could not submit the review. The backend may use different field names."
      );
    } finally {
      setReviewLoading(false);
    }
  }

  return (
    <main className="dashboard">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">K</div>
          <div>
            <h2>KnowledgeOS</h2>
            <p>AI Tech Consultant</p>
          </div>
        </div>

        <p className="nav-heading">WORKSPACE</p>

        <nav className="navigation">
          {sections.map((section) => (
            <button
              key={section.id}
              onClick={() => setActive(section.id)}
              className={`nav-item ${active === section.id ? "active" : ""}`}
            >
              <span className="nav-icon">{section.icon}</span>
              {section.label}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <span className="status-dot" />
          <span>Workspace ready</span>
          <p>Knowledge · Inbox · Scope</p>
        </div>
      </aside>

      <section className="main-panel">
        <header className="topbar">
          <div>
            <p className="eyebrow">YOUR WORKSPACE</p>
            <h1>{current?.label}</h1>
          </div>
          <div className="profile">
            <span className="status-dot" />
            Human review enabled
          </div>
        </header>

        <div className="content">
          {active === "knowledge" && (
            <>
              <section className="welcome-card">
                <div>
                  <span className="pill">KNOWLEDGE ASSISTANT</span>
                  <h2>Answers grounded in your knowledge.</h2>
                  <p>Ask questions and get answers from your indexed documents.</p>
                </div>
                <div className="welcome-symbol">✳</div>
              </section>

              <div className="section-title">
                <div>
                  <h3>Knowledge Chat</h3>
                  <p>Ask your knowledge base anything.</p>
                </div>
                <span className="pill muted">RAG WORKFLOW</span>
              </div>

              <section className="chat-card">
                <div className="chat-history">
                  {messages.length === 0 && (
                    <div className="empty-state">
                      <div className="empty-icon">⌕</div>
                      <h3>What would you like to know?</h3>
                      <p>Upload a document or ask a question about your knowledge base.</p>
                    </div>
                  )}

                  {messages.map((message, index) => (
                    <div className="message" key={index}>
                      <span className="message-role">
                        {message.role === "user" ? "YOU" : "ASSISTANT"}
                      </span>
                      <p style={{ whiteSpace: "pre-wrap" }}>{message.text}</p>

                      {message.citations && message.citations.length > 0 && (
                        <div>
                          <strong>Sources</strong>
                          <ul>
                            {message.citations.map((citation, i) => (
                              <li key={i}>{formatCitation(citation)}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  ))}

                  {loading && <p role="status">Searching your knowledge base...</p>}
                  {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}
                </div>

                <form className="chat-form" onSubmit={submitQuestion}>
                  <input
                    value={question}
                    onChange={(event) => setQuestion(event.target.value)}
                    placeholder="Ask about your documents..."
                    aria-label="Ask a question"
                    maxLength={1000}
                    disabled={loading}
                  />
                  <button
                    type="submit"
                    className="primary-button"
                    disabled={loading || !question.trim()}
                  >
                    {loading ? "Asking..." : "Ask ↗"}
                  </button>
                </form>

                <div style={{ padding: "12px 20px" }}>
                  <label htmlFor="document-upload">
                    <strong>Upload a knowledge document</strong>
                  </label>
                  <p>PDF or TXT files only.</p>
                  <input
                    id="document-upload"
                    type="file"
                    accept=".pdf,.txt"
                    onChange={uploadDocument}
                    disabled={uploading}
                  />
                  {uploading && <p role="status">Uploading and indexing...</p>}
                  {uploadMessage && <p role="status">{uploadMessage}</p>}
                </div>
              </section>
            </>
          )}

          {active === "inbox" && (
            <section className="feature-card">
              <span className="pill">TASK 2</span>
              <h2>Inbox Agent</h2>
              <p>
                Classify a customer email, generate a reply, edit the draft, and
                send it for human review.
              </p>

              <form onSubmit={processEmail}>
                <label className="field-label" htmlFor="message-id">Message ID</label>
                <input
                  id="message-id"
                  required
                  value={email.message_id}
                  onChange={(e) => setEmail({ ...email, message_id: e.target.value })}
                />

                <label className="field-label" htmlFor="sender">Sender email</label>
                <input
                  id="sender"
                  required
                  type="email"
                  value={email.sender}
                  onChange={(e) => setEmail({ ...email, sender: e.target.value })}
                />

                <label className="field-label" htmlFor="subject">Subject</label>
                <input
                  id="subject"
                  required
                  value={email.subject}
                  onChange={(e) => setEmail({ ...email, subject: e.target.value })}
                />

                <label className="field-label" htmlFor="email-body">Email body</label>
                <textarea
                  id="email-body"
                  required
                  rows={5}
                  value={email.body}
                  onChange={(e) => setEmail({ ...email, body: e.target.value })}
                />

                <button type="submit" className="primary-button" disabled={inboxLoading}>
                  {inboxLoading ? "Processing..." : "Generate reply ↗"}
                </button>
              </form>

              {inboxError && <p role="alert" style={{ color: "crimson" }}>{inboxError}</p>}
              {inboxMessage && <p role="status">{inboxMessage}</p>}

              {classification && (
                <div className="message">
                  <strong>Email classification</strong>
                  <p style={{ whiteSpace: "pre-wrap" }}>{classification}</p>
                </div>
              )}

              {draft && (
                <div style={{ marginTop: 20 }}>
                  <label className="field-label" htmlFor="reply-draft">
                    AI-generated reply (editable)
                  </label>
                  <textarea
                    id="reply-draft"
                    rows={8}
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                  />

                  <button
                    type="button"
                    className="primary-button"
                    onClick={submitForApproval}
                  >
                    Continue to human review ↗
                  </button>
                  <p>Nothing is emailed automatically by this button.</p>
                </div>
              )}
            </section>
          )}

          {active === "scope" && (
            <section className="feature-card">
              <span className="pill">TASK 3</span>
              <h2>Meeting to Scope of Work</h2>
              <p>
                Paste a meeting transcript here. The scope-generation backend
                still needs to be connected.
              </p>

              <label className="field-label" htmlFor="transcript">
                Meeting transcript
              </label>
              <textarea
                id="transcript"
                value={transcript}
                onChange={(event) => setTranscript(event.target.value)}
                placeholder="Paste your meeting transcript here..."
                rows={8}
              />

              <button
                className="primary-button"
                disabled={!transcript.trim()}
                onClick={() => window.alert("The scope-generation API is not connected yet.")}
              >
                Prepare scope ↗
              </button>
            </section>
          )}

          {active === "approvals" && (
            <section className="feature-card">
              <span className="pill">HUMAN IN THE LOOP</span>
              <h2>Human Approvals</h2>
              <p>
                Load an existing approval record and review it. The backend
                determines whether the record is pending or already reviewed.
              </p>

              <form onSubmit={loadApproval}>
                <label className="field-label" htmlFor="approval-id">Message ID</label>
                <input
                  id="approval-id"
                  required
                  value={approvalId}
                  onChange={(e) => setApprovalId(e.target.value)}
                />

                <button type="submit" className="primary-button" disabled={reviewLoading}>
                  {reviewLoading ? "Loading..." : "Load approval"}
                </button>
              </form>

              <label className="field-label" htmlFor="reviewer">Reviewer name</label>
              <input
                id="reviewer"
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
                required
              />

              {approvalError && (
                <p role="alert" style={{ color: "crimson" }}>{approvalError}</p>
              )}
              {approvalMessage && <p role="status">{approvalMessage}</p>}

              {approvalData && (
                <div className="message">
                  <strong>Approval record</strong>
                  <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                    {JSON.stringify(approvalData, null, 2)}
                  </pre>
                </div>
              )}

              <div style={{ display: "flex", gap: 12, marginTop: 16, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="primary-button"
                  disabled={reviewLoading || !approvalData}
                  onClick={() => reviewApproval("approve")}
                >
                  Approve
                </button>

                <button
                  type="button"
                  disabled={reviewLoading || !approvalData}
                  onClick={() => reviewApproval("reject")}
                >
                  Reject
                </button>
              </div>

              <p style={{ marginTop: 12 }}>
                Approval decisions are recorded through your backend. This UI does
                not connect to an email provider or send emails.
              </p>
            </section>
          )}
        </div>
      </section>
    </main>
  );
}
