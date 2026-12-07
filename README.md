# Email Triage Agent

An AI agent that reads a customer email, decides which tools to call (order lookup, stock check,
knowledge-base search), drafts a grounded reply, and **escalates to a human** whenever it cannot
back its answer with evidence. Built with LangGraph, FastAPI and Pydantic.

The data is an invented industrial-supplies shop. Nothing is connected to a real mailbox or ERP yet.

## How the agent works

```
classify -> decide -> (act -> decide)* -> draft -> guard -> END
```

| Node | What it does |
|---|---|
| `classify` | Model returns a validated category plus any order id or SKU found |
| `decide` | Model picks the next step as structured output: a tool call or `finish` |
| `act` | Runs the tool from a registry. Unknown tools and bad arguments become error observations, not crashes |
| `draft` | Model writes the reply from tool observations only, and lists the sources it used |
| `guard` | Plain code, not the model: checks citations, tool errors, loop cap and confidence |

## Guardrails (all in `app/agent.py`, all tested)

- Every model response is validated with Pydantic and retried up to 3 times (`call_validated`).
- The loop is capped at 4 tool calls, so a confused model cannot run forever.
- A draft may cite only ids that a tool actually returned. Anything else is flagged, even at 99% model confidence.
- Tool errors, an `other` category, a reply grounded in nothing, or confidence below 50% all route to a human.
- Every run is stored with its full trace in an append-only table for audit.

## Run it

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                          # 21 tests
uvicorn app.main:app --reload      # http://127.0.0.1:8000/docs
```

Try it: `POST /api/emails/1/run` (order status), `/7/run` (angry customer, escalates), `/8/run` (no order number, escalates).
Then `GET /api/emails/1/runs` to see the stored trace.

By default the LLM is a deterministic **mock**, so no API key is needed. For a real model:
`LLM_PROVIDER=openai OPENAI_API_KEY=... uvicorn app.main:app` (any OpenAI-compatible endpoint via `OPENAI_BASE_URL`).

## Roadmap

- [ ] Phase 2: replace TF-IDF retrieval with embeddings and a vector database (Chroma)
- [ ] Phase 3: Gmail API with OAuth2 instead of the seeded inbox
- [ ] Phase 4: React dashboard showing the agent trace and a human review screen
- [ ] Phase 5: second LLM provider, evaluation set, AWS deployment

## Limitations

- The mock model is rule-based; real-model quality is untested.
- Retrieval is keyword based (TF-IDF), not semantic.
- No authentication and no real mailbox integration yet.
