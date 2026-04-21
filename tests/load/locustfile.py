"""
Locust load test scenarios for StudyForesight.

Weights:
  GET /health         — 30 %
  GET /ready          — 10 %
  POST /study/query   — 60 %

Set LOCUST_AUTH_TOKEN in the environment to authenticate study/query requests.
"""

import os

from locust import HttpUser, between, task

SAMPLE_QUESTIONS = [
    "What is the main topic of the uploaded document?",
    "Summarize the key concepts I should remember.",
    "What are the most important points to study?",
    "Can you explain the relationship between these ideas?",
    "What questions might appear on an exam about this material?",
]


class StudyForesightUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self._auth_token = os.environ.get("LOCUST_AUTH_TOKEN", "")
        self._question_index = 0

    def _auth_headers(self):
        if self._auth_token:
            return {"Authorization": f"Bearer {self._auth_token}"}
        return {}

    @task(30)
    def health_check(self):
        self.client.get("/health", name="GET /health")

    @task(10)
    def ready_check(self):
        self.client.get("/ready", name="GET /ready")

    @task(60)
    def study_query(self):
        question = SAMPLE_QUESTIONS[self._question_index % len(SAMPLE_QUESTIONS)]
        self._question_index += 1

        payload = {
            "question": question,
            "document_ids": [],
            "conversation_history": [],
        }

        self.client.post(
            "/study/query",
            json=payload,
            headers=self._auth_headers(),
            name="POST /study/query",
        )
