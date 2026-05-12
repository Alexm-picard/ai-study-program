<wizard-report>
# PostHog post-wizard report

The wizard has completed a deep integration of your project. PostHog is now instrumented across all critical user flows in StudyForesight — from user registration and document uploads through AI study queries, flashcard reviews, chat sessions, and subscription lifecycle events.

**Key changes made:**

- **`services/analytics.py`** — Upgraded the PostHog client from module-level config to the `Posthog()` class constructor with `enable_exception_autocapture=True` and `atexit.register(client.shutdown)`. Added 7 new tracker functions and a `_identify()` helper for person property tracking.
- **`api/main.py`** — Added a PostHog `client.shutdown()` call in the lifespan shutdown to flush all buffered events before the process exits.
- **`api/webhooks.py`** — Added `track_user_signed_up()` call in the Clerk `user.created` handler. This is the top-of-funnel event that also identifies the user in PostHog.
- **`api/study/chat.py`** — Added `track_chat_session_created()` and `track_chat_message_sent()` events.
- **`api/study/flashcards.py`** — Added `track_flashcard_created()` and `track_flashcards_exported()` events.
- **`api/stripe_webhook.py`** — Wired `track_subscription_changed()` (already existed but was never called) into `_set_tier()`, and added `track_payment_failed()` to `_handle_payment_failed()`.
- **`.env`** — Updated `POSTHOG_API_KEY` and `POSTHOG_HOST` (`https://us.i.posthog.com`).

| Event | Description | File |
|-------|-------------|------|
| `user_signed_up` | New user registered via Clerk webhook | `api/webhooks.py` |
| `document_uploaded` | User uploaded a document | `api/documents/upload.py` |
| `query_made` | User submitted a RAG query | `api/study/query.py` |
| `flashcard_reviewed` | User submitted a flashcard review (SM-2) | `api/study/flashcards.py` |
| `chat_session_created` | User started a new AI chat session | `api/study/chat.py` |
| `chat_message_sent` | User sent a message in a chat session | `api/study/chat.py` |
| `flashcard_created` | User manually created a flashcard | `api/study/flashcards.py` |
| `flashcards_exported` | User exported flashcards (FSRS or Anki) | `api/study/flashcards.py` |
| `subscription_changed` | Subscription tier changed via Stripe | `api/stripe_webhook.py` |
| `payment_failed` | Stripe invoice payment failed | `api/stripe_webhook.py` |

## Next steps

We've built some insights and a dashboard for you to keep an eye on user behavior, based on the events we just instrumented:

- [Analytics basics dashboard](https://us.posthog.com/project/347828/dashboard/1564172)
- [New Signups (Daily)](https://us.posthog.com/project/347828/insights/rvX09mPD) — unique daily signups trend
- [User Activation Funnel](https://us.posthog.com/project/347828/insights/3DSGOeiL) — signup → upload → query conversion
- [Core Study Engagement](https://us.posthog.com/project/347828/insights/HOa8KQsm) — RAG queries and flashcard reviews volume
- [Chat Session Engagement](https://us.posthog.com/project/347828/insights/cXjoBnzy) — chat sessions and messages per day
- [Subscription Changes & Payment Failures](https://us.posthog.com/project/347828/insights/JwlTvL0l) — revenue health signals

### Agent skill

We've left an agent skill folder in your project. You can use this context for further agent development when using Claude Code. This will help ensure the model provides the most up-to-date approaches for integrating PostHog.

</wizard-report>
