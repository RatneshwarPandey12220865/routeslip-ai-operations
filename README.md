# Routeslip

Back-office workflow automation. AI agents read documents, look up records and draft messages.
People decide on anything that books money, changes a record or sends an email.

![The in-tray, where runs wait for a decision](docs/in-tray.png)

Six workflows are included: invoice processing, leave requests, employee onboarding, customer
support, document verification and quote follow-up. Each is a JSON definition that an admin can
edit in the browser.

## Run it

With Docker:

```bash
docker compose up --build
```

Open http://localhost:3000 and choose a demo account. Start a run as **Neha** (operator), then sign
in as **Vikram** (approver) to decide on it.

Without Docker you need [uv](https://docs.astral.sh/uv/) and Node 22. This uses SQLite and runs
workflows inside the API process:

```bash
cd backend
uv sync
uv run python -m app.prestart    # migrate
uv run python -m app.seed        # demo data
uv run uvicorn app.main:app --port 8000

cd ../frontend                   # in a second terminal
npm install
npm run dev
```

### Choosing the model

With no credential, Routeslip uses a **rule-based offline model** that handles labelled documents
and keyword matches. It needs no account and gives the same answer every time, which is what the
tests use. Its token counts and costs are estimates and are shown as estimates.

To use DeepSeek, create a key at [platform.deepseek.com](https://platform.deepseek.com/api_keys),
copy `.env.example` to `.env` and put the key in `DEEPSEEK_API_KEY`. Docker Compose and a local start
both read that file, and it is ignored by Git. The model is `deepseek-flash`; set
`ROUTESLIP_DEEPSEEK_MODEL=deepseek-v4-pro` for the larger one.

Claude Opus 5.6 is the alternative: leave the DeepSeek key empty and set `ANTHROPIC_API_KEY` in the
environment. It needs 30-day data retention on the account, and a request that a safety classifier
declines is retried on a fallback model.

Costs are counted at DeepSeek's peak prices, so the real bill is the same or lower. Both paths are covered by tests that replace the server. Neither has been run against the live API in this repository.

## How it works

```mermaid
flowchart LR
    web[Next.js] --> api[FastAPI]
    hook[Signed webhook] --> api
    api -- run ID --> redis[(Redis)]
    redis --> worker[Celery worker]
    worker --> graph[LangGraph<br/>one graph per workflow]
    graph --> doc[Document agent]
    graph --> mail[Email agent]
    graph --> data[Database agent]
    graph --> rules[Rules]
    graph -- interrupt --> person[Approval]
    person -- decision --> api
    api & worker --> pg[(PostgreSQL)]
```

A workflow definition is compiled to a LangGraph graph with one node per step. When a run reaches an
approval, the graph is interrupted and checkpointed and the worker moves on to other work. A decision
hours later resumes it from that point.

The design decisions worth reading about are in [docs/architecture.md](docs/architecture.md):

- **Tenant isolation is enforced in the database session**, not in each query.
- **A step never takes effect twice**, even if the worker dies between the write and the checkpoint.
- **A workflow cannot be saved** if it writes data or sends email without an approval first, unless
  the step says so explicitly.
- **The audit log is hash-chained**, so an edited or deleted entry is detected.

## Tests and quality checks

```bash
cd backend
uv run pytest                    # engine, isolation, roles, API and all six workflows
uv run python -m app.evals.run   # scores the document agent on labelled cases
```

The offline model reads 18 of 21 fields and sorts 5 of 6 messages correctly. It misses the cases
that need language understanding, such as an invoice written as a sentence. The same command scores
DeepSeek or Claude when a key is set.

CI runs the backend tests on SQLite and PostgreSQL, checks that migrations match the models, builds
the frontend, then starts the whole stack in Docker and takes one run from start to approval to
email. Pushing a `v*` tag publishes images to the GitHub container registry.

## Limits

- Documents are pasted as text. There is no file upload or OCR.
- The sign-in throttle is kept in memory, so with several API processes each has its own count.
- Workflows run from top to bottom with conditional steps. There are no parallel branches or loops.
- Email is sent over SMTP. Until a server is configured, messages stay in the outbox.
