import sqlite3
from pathlib import Path

from app.models.inbox import ApprovalDecision, ReplyApproval


class ApprovalService:
    def __init__(self, db_path="data/inbox.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_db()

    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_db(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS reply_approvals (
                    message_id TEXT PRIMARY KEY,
                    draft TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewer TEXT,
                    review_comment TEXT,
                    sent INTEGER NOT NULL DEFAULT 0,
                    category TEXT NOT NULL DEFAULT 'other',
                    final_reply TEXT,
                    was_edited INTEGER NOT NULL DEFAULT 0
                )
            """)

            # Migrate databases created by the earlier version.
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(reply_approvals)"
                ).fetchall()
            }
            migrations = {
                "category": "ALTER TABLE reply_approvals ADD COLUMN category TEXT NOT NULL DEFAULT 'other'",
                "final_reply": "ALTER TABLE reply_approvals ADD COLUMN final_reply TEXT",
                "was_edited": "ALTER TABLE reply_approvals ADD COLUMN was_edited INTEGER NOT NULL DEFAULT 0",
            }
            for column, statement in migrations.items():
                if column not in columns:
                    connection.execute(statement)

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

            connection.execute("""
                CREATE TABLE IF NOT EXISTS reply_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    original_draft TEXT NOT NULL,
                    final_reply TEXT,
                    was_edited INTEGER NOT NULL,
                    decision TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    comment TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS category_autonomy (
                    category TEXT PRIMARY KEY,
                    consecutive_unchanged_sent INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    revoked_reason TEXT,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def create_pending(self, reply: ReplyApproval) -> ReplyApproval:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reply_approvals
                (message_id, draft, status, reviewer, review_comment, sent,
                 category, final_reply, was_edited)
                VALUES (?, ?, 'pending', NULL, NULL, 0, ?, NULL, 0)
                """,
                (reply.message_id, reply.draft, reply.category),
            )
        return reply

    def get_reply(self, message_id: str) -> ReplyApproval | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT message_id, draft, status, reviewer, review_comment,
                       sent, category, final_reply, was_edited
                FROM reply_approvals WHERE message_id = ?
                """,
                (message_id,),
            ).fetchone()

        if row is None:
            return None

        return ReplyApproval(
            message_id=row["message_id"],
            draft=row["draft"],
            status=row["status"],
            reviewer=row["reviewer"],
            review_comment=row["review_comment"],
            sent=bool(row["sent"]),
            category=row["category"],
            final_reply=row["final_reply"],
            was_edited=bool(row["was_edited"]),
        )

    def _reset_category_streak(self, connection, category: str, reason: str):
        connection.execute(
            """
            INSERT INTO category_autonomy
                (category, consecutive_unchanged_sent, enabled, revoked_reason)
            VALUES (?, 0, 0, ?)
            ON CONFLICT(category) DO UPDATE SET
                consecutive_unchanged_sent = 0,
                enabled = 0,
                revoked_reason = excluded.revoked_reason,
                updated_at = CURRENT_TIMESTAMP
            """,
            (category, reason),
        )

    def review(
        self,
        message_id: str,
        decision: ApprovalDecision,
    ) -> ReplyApproval:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT draft, status, category
                FROM reply_approvals WHERE message_id = ?
                """,
                (message_id,),
            ).fetchone()

            if row is None:
                raise ValueError("Reply not found.")
            if row["status"] != "pending":
                raise ValueError("Only pending replies can be reviewed.")

            draft = row["draft"]
            category = row["category"]
            final_reply = decision.edited_reply or draft
            was_edited = final_reply != draft
            new_status = (
                "approved" if decision.decision == "approve" else "rejected"
            )

            connection.execute(
                """
                UPDATE reply_approvals
                SET status = ?, reviewer = ?, review_comment = ?,
                    final_reply = ?, was_edited = ?
                WHERE message_id = ? AND status = 'pending'
                """,
                (
                    new_status,
                    decision.reviewer,
                    decision.comment,
                    final_reply if new_status == "approved" else None,
                    int(was_edited) if new_status == "approved" else 0,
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

            connection.execute(
                """
                INSERT INTO reply_feedback
                (message_id, category, original_draft, final_reply,
                 was_edited, decision, reviewer, comment)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    category,
                    draft,
                    final_reply if new_status == "approved" else None,
                    int(was_edited),
                    decision.decision,
                    decision.reviewer,
                    decision.comment,
                ),
            )

            # An edit or rejection is a quality signal: revoke eligibility.
            if new_status == "rejected" or was_edited:
                reason = (
                    "Reply rejected by reviewer."
                    if new_status == "rejected"
                    else "Human reviewer edited the draft."
                )
                self._reset_category_streak(connection, category, reason)

        result = self.get_reply(message_id)
        if result is None:
            raise RuntimeError("Could not retrieve the reviewed reply.")
        return result

    def mark_sent(self, message_id: str) -> ReplyApproval:
        """Record a confirmed send; this method does not send an email."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT draft, final_reply, status, sent, category, was_edited
                FROM reply_approvals WHERE message_id = ?
                """,
                (message_id,),
            ).fetchone()

            if row is None:
                raise ValueError("Reply not found.")
            if row["status"] != "approved":
                raise ValueError("Only approved replies can be marked as sent.")
            if row["sent"]:
                raise ValueError("Reply has already been marked as sent.")

            unchanged = (
                not bool(row["was_edited"])
                and row["final_reply"] == row["draft"]
            )

            connection.execute(
                "UPDATE reply_approvals SET sent = 1 WHERE message_id = ?",
                (message_id,),
            )

            category = row["category"]

            if unchanged:
                connection.execute(
                    """
                    INSERT INTO category_autonomy
                        (category, consecutive_unchanged_sent, enabled)
                    VALUES (?, 1, 0)
                    ON CONFLICT(category) DO UPDATE SET
                        consecutive_unchanged_sent =
                            category_autonomy.consecutive_unchanged_sent + 1,
                        enabled = CASE
                            WHEN category_autonomy.consecutive_unchanged_sent + 1 >= 20
                            THEN 1 ELSE 0 END,
                        revoked_reason = NULL,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (category,),
                )
            else:
                self._reset_category_streak(
                    connection, category, "Sent reply differed from original draft."
                )

        result = self.get_reply(message_id)
        if result is None:
            raise RuntimeError("Could not retrieve the sent reply.")
        return result

    def get_autonomy(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT category, consecutive_unchanged_sent, enabled,
                       revoked_reason, updated_at
                FROM category_autonomy ORDER BY category
                """
            ).fetchall()

        results = [dict(row) for row in rows]
        for item in results:
            item["enabled"] = bool(item["enabled"])
        return results
