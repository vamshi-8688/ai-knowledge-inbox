
import sqlite3
from pathlib import Path

from app.models.inbox import ApprovalDecision, ReplyApproval


class ApprovalService:
    def __init__(self, db_path="data/inbox.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_db()

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _initialize_db(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS reply_approvals (
                    message_id TEXT PRIMARY KEY,
                    draft TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewer TEXT,
                    review_comment TEXT,
                    sent INTEGER NOT NULL DEFAULT 0
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS approval_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    comment TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def create_pending(self, reply: ReplyApproval) -> ReplyApproval:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reply_approvals
                (message_id, draft, status, reviewer, review_comment, sent)
                VALUES (?, ?, 'pending', NULL, NULL, 0)
                """,
                (reply.message_id, reply.draft),
            )
        return reply

    def get_reply(self, message_id: str) -> ReplyApproval | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT message_id, draft, status, reviewer,
                       review_comment, sent
                FROM reply_approvals
                WHERE message_id = ?
                """,
                (message_id,),
            ).fetchone()

        if row is None:
            return None

        return ReplyApproval(
            message_id=row[0],
            draft=row[1],
            status=row[2],
            reviewer=row[3],
            review_comment=row[4],
            sent=bool(row[5]),
        )

    def review(
        self,
        message_id: str,
        decision: ApprovalDecision,
    ) -> ReplyApproval:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT status FROM reply_approvals
                WHERE message_id = ?
                """,
                (message_id,),
            ).fetchone()

            if row is None:
                raise ValueError("Reply not found.")

            if row[0] != "pending":
                raise ValueError("Only pending replies can be reviewed.")

            new_status = (
                "approved" if decision.decision == "approve" else "rejected"
            )

            connection.execute(
                """
                UPDATE reply_approvals
                SET status = ?, reviewer = ?, review_comment = ?
                WHERE message_id = ? AND status = 'pending'
                """,
                (
                    new_status,
                    decision.reviewer,
                    decision.comment,
                    message_id,
                ),
            )

            connection.execute(
                """
                INSERT INTO approval_audit
                (message_id, decision, reviewer, comment)
                VALUES (?, ?, ?, ?)
                """,
                (
                    message_id,
                    decision.decision,
                    decision.reviewer,
                    decision.comment,
                ),
            )

        result = self.get_reply(message_id)
        if result is None:
            raise RuntimeError("Could not retrieve the reviewed reply.")

        return result
