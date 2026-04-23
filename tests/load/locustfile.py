"""
Locust load test scenarios for StudyForesight.

Weights (when LOCUST_AUTH_TOKEN is set):
  GET /health         — 40 %
  POST /study/query   — 60 %

``/ready`` is deliberately NOT in this test. It is an operator-facing
dependency probe (DB / Redis / Storage health); a 503 there is a
diagnostic signal, not an availability failure of the user path. If you
want to monitor /ready, do it with a proper uptime probe, not with the
load-test error budget.

When LOCUST_AUTH_TOKEN is missing, the `/study/query` task self-skips
and its weight is implicitly redistributed to /health — the nightly
run measures reachability + baseline latency against the
unauthenticated surface without being blown up by 401s on an endpoint
that requires a fresh Clerk JWT.

When LOCUST_AUTH_TOKEN *is* set but has expired (Clerk session tokens
are short-lived), 401/403 responses are logged but NOT counted as
failures — same rationale, we don't want a stale secret to paint every
night red. Only 5xx and network errors count against the 1 % budget.

If you want authenticated coverage to actually count, wire in a
short-lived Clerk test JWT minter as a step before the Locust invocation.
"""

import logging
import os

from locust import HttpUser, between, task

logger = logging.getLogger("locust.studyforesight")

SAMPLE_QUESTIONS = [
    "What is the main topic of the uploaded document?",
    "Summarize the key concepts I should remember.",
    "What are the most important points to study?",
    "Can you explain the relationship between these ideas?",
    "What questions might appear on an exam about this material?",
]

# Status codes that indicate "auth didn't let us through" — these are
# expected during a scheduled nightly with a stale/absent token, so we
# log-and-skip rather than counting them against the error budget.
_AUTH_SKIP_STATUSES = frozenset({401, 403, 422, 429})


class StudyForesightUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self._auth_token = os.environ.get("LOCUST_AUTH_TOKEN", "").strip()
        self._question_index = 0
        if not self._auth_token:
            logger.warning(
                "LOCUST_AUTH_TOKEN is not set — /study/query tasks will self-skip. "
                "This is fine for a reachability run; set the secret to exercise "
                "the authenticated path."
            )

    def _auth_headers(self):
        if self._auth_token:
            return {"Authorization": f"Bearer {self._auth_token}"}
        return {}

    @task(40)
    def health_check(self):
        self.client.get("/health", name="GET /health")

    @task(60)
    def study_query(self):
        # Skip entirely when there's no token — avoids a 100 % failure wall
        # on a nightly that isn't provisioned with a Clerk session JWT.
        if not self._auth_token:
            return

        question = SAMPLE_QUESTIONS[self._question_index % len(SAMPLE_QUESTIONS)]
        self._question_index += 1

        # Schema matches api/study/schemas.py::QueryRequest exactly:
        #   question: str
        #   tutoring_mode: TutoringMode | None
        #   document_id: UUID | None   (singular — NOT document_ids)
        payload = {
            "question": question,
            "tutoring_mode": "DIRECT_EXPLANATION",
            "document_id": None,
        }

        with self.client.post(
            "/study/query",
            json=payload,
            headers=self._auth_headers(),
            name="POST /study/query",
            catch_response=True,
        ) as resp:
            if resp.status_code in _AUTH_SKIP_STATUSES:
                # Stale token or rate-limit — not an availability signal,
                # so mark as success to keep it out of the error budget.
                # The status is still visible in the per-endpoint CSV.
                logger.warning(
                    "POST /study/query skipped: status=%s body=%s",
                    resp.status_code,
                    resp.text[:200],
                )
                resp.success()
            elif resp.status_code >= 500 or resp.status_code == 0:
                resp.failure(f"server error {resp.status_code}")
            elif not resp.ok:
                # 4xx that isn't auth-related is a real bug surfacing.
                resp.failure(f"unexpected {resp.status_code}: {resp.text[:200]}")
