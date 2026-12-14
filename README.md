# ContextGate

**Ask questions about your company's documents. Each person gets answers only from what they are allowed to read.**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?logo=redis&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-server-000000)
![License](https://img.shields.io/badge/License-MIT-green)

![ContextGate login page](assets/login.png)

## Why ContextGate?

Many "chat with your documents" apps let everyone see everything. Real companies cannot work that way.

Picture a hospital. A doctor should read patient care guides. A billing clerk should not. ContextGate checks **who is asking** before it searches, so both can ask the same question and get different, safe results.

| Who asks                                   | What they get                   |
| ------------------------------------------ | ------------------------------- |
| Doctor                                     | A short answer with its sources |
| Billing clerk (no access to that document) | Nothing from that document      |

## What it can do

- **Answers with sources.** Every answer points to the document it came from.
- **Permission-aware search.** Share a document with yourself only, a person, a role or the whole organization.
- **Many organizations, kept apart.** The database itself blocks one organization from seeing another's data.
- **Smart search.** It searches by meaning and by keywords, then combines both.
- **Works with AI apps.** AI tools that support MCP (Model Context Protocol) can use your documents directly.
- **Simple web page.** Log in, ask questions, upload files and invite teammates.
- **Invite-only accounts.** There is no open sign-up.
- **Common file types.** PDF, DOCX, TXT and Markdown, up to 20 MB.

## How it works

```mermaid
flowchart LR
    A[Upload a document] --> B[Split into small parts]
    B --> C[(Database)]
    Q[Ask a question] --> P{What may this<br>person read?}
    P --> C
    C --> S[Find the best parts]
    S --> R[AI writes an answer<br>with sources]
```

## Safety built in

| Protection                | What it means                                                                 |
| ------------------------- | ----------------------------------------------------------------------------- |
| Database-level separation | PostgreSQL Row-Level Security keeps each organization's data apart            |
| Secure login              | Passwords are hashed with Argon2 and logins expire                            |
| Hidden instructions       | Common "ignore your rules" tricks inside documents are filtered out           |
| Leak check                | Answers are checked for secret marker codes from documents that were not used |
| Request limit             | 30 searches or questions per person per minute                                |
| Activity record           | Searches and questions are logged, including refused ones                     |

## Built with

| Part                   | Tool                                 |
| ---------------------- | ------------------------------------ |
| Backend                | Python, FastAPI, SQLAlchemy, Alembic |
| Database               | PostgreSQL with pgvector             |
| Background jobs        | Celery and Redis                     |
| Text search by meaning | Jina AI embeddings                   |
| Answers                | Groq (default) or Anthropic Claude   |
| AI app connection      | MCP server                           |

## Get started

### You need

- [Python 3.12+](https://www.python.org/downloads/) and [uv](https://docs.astral.sh/uv/)
- [Docker](https://www.docker.com/)
- A [Jina AI](https://jina.ai/embeddings/) API key
- A [Groq](https://console.groq.com/keys) API key

The commands below work in Git Bash, Linux and macOS.

### 1. Download and install

```bash
git clone https://github.com/kushbharti/contextgate.git
cd contextgate
uv sync
cp .env.example .env
```

### 2. Add your settings

Open `.env`, replace every `change_me` password with your own, and add these two lines:

```env
JINA_API_KEY=your_jina_key
GROQ_API_KEY=your_groq_key
```

To use Claude for answers instead, add `ANSWER_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=your_key`.

### 3. Prepare the database and security keys

```bash
docker compose up -d
uv run alembic upgrade head
uv run python -m contextgate.cli generate-keys
```

### 4. Create demo organizations and users

The passwords here are for local testing only.

```bash
cli() { uv run python -m contextgate.cli "$@"; }

cli create-tenant --name "Acme Hospital" --slug acme-hospital
cli create-tenant --name "Beta Clinic" --slug beta-clinic

ALL=documents:read,documents:write,documents:delete,search:query,answer:ask,users:read,users:manage,roles:manage,audit:read
cli create-role --tenant-slug acme-hospital --name admin --scopes $ALL
cli create-role --tenant-slug beta-clinic --name admin --scopes $ALL
cli create-role --tenant-slug acme-hospital --name doctor --scopes documents:read,search:query,answer:ask
cli create-role --tenant-slug acme-hospital --name billing_clerk --scopes documents:read,search:query

add_user() {  # organization, email, name, password
  cli create-user --tenant-slug "$1" --email "$2" --full-name "$3" --password "$4"
}
add_user acme-hospital admin@acme.test "Acme Admin" 'Admin-Acme-2026!'
add_user acme-hospital doctor@acme.test "Demo Doctor" 'Doctor-Acme-2026!'
add_user acme-hospital clerk@acme.test "Demo Clerk" 'Clerk-Acme-2026!'
add_user acme-hospital nobody@acme.test "No Role User" 'Nobody-Acme-2026!'
add_user beta-clinic admin@beta.test "Beta Admin" 'Admin-Beta-2026!'

cli assign-role --tenant-slug acme-hospital --email admin@acme.test --role admin
cli assign-role --tenant-slug acme-hospital --email doctor@acme.test --role doctor
cli assign-role --tenant-slug acme-hospital --email clerk@acme.test --role billing_clerk
cli assign-role --tenant-slug beta-clinic --email admin@beta.test --role admin
```

### 5. Start the app

Open two terminals in the project folder.

**Terminal 1: web app**

```bash
uv run uvicorn contextgate.api.main:app --port 8001
```

**Terminal 2: background worker**

```bash
uv run celery -A contextgate.worker.celery_app worker -I contextgate.indexing.tasks --loglevel=info
```

On Windows, add `--pool=solo` to the end of the worker command.

### 6. Load the sample documents

In a third terminal:

```bash
CORPUS_API_URL=http://127.0.0.1:8001 uv run python -m contextgate.corpus.seed
```

Enter the two admin passwords when asked.

### 7. Try it

Open **http://127.0.0.1:8001/app/** and log in.

| Organization    | Email              | Password            |
| --------------- | ------------------ | ------------------- |
| `acme-hospital` | `doctor@acme.test` | `Doctor-Acme-2026!` |
| `acme-hospital` | `admin@acme.test`  | `Admin-Acme-2026!`  |

Ask: _"How soon must an ECG be done for a patient with chest pain?"_

API documentation is at **http://127.0.0.1:8001/docs**.

## Connect an AI app (MCP)

Start the MCP server:

```bash
uv run python -m contextgate.mcp_server.server
```

Get a login token (it lasts 15 minutes):

```bash
uv run python -m contextgate.mcp_server.make_token acme-hospital doctor@acme.test
```

Connect your app. This example uses Claude Code:

```bash
claude mcp add --transport http contextgate http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

| Tool               | What it does                                  |
| ------------------ | --------------------------------------------- |
| `search_documents` | Finds matching text in documents you may read |
| `ask_question`     | Answers a question and lists its sources      |
| `list_documents`   | Lists the documents you may read              |

## Testing and quality

With the app set up and the sample documents loaded:

```bash
uv run pytest
uv run python -m contextgate.evaluation.run_eval
```

The evaluation asks a set of questions with known answers. It checks that the right document is found, answers are correct and restricted text does not leak.

## Project layout

```text
src/contextgate/
├── api/          Web routes
├── auth/         Login, passwords, tokens
├── db/           Database models and migrations
├── ingestion/    Reading uploaded files
├── chunking/     Splitting text into parts
├── retrieval/    Search
├── generation/   Writing answers
├── security/     Limits, checks, activity record
├── mcp_server/   AI app connection
├── web/          Web page
└── corpus/       Sample documents and questions
```

## Good to know

- All sample names, numbers and documents are made up.
- Document text and questions are sent to the AI services you choose. Do not upload real private data while testing.

## Author

**Kush Kumar Bharti**, backend developer (Python, Django, FastAPI)

[GitHub](https://github.com/kushbharti) · [LinkedIn](https://linkedin.com/in/kushbharti) · [Email](mailto:try.kushbharti@gmail.com)

If you find this project useful, please give it a ⭐

## License

Released under the [MIT License](LICENCE).
