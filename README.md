# Marketing Multi-Agent Pipeline

An AI pipeline that automates social media content creation for small
businesses — from picking a relevant product photo, to writing a caption,
generating a brand-new marketing visual, getting the client's approval by
email, and publishing to Facebook — while keeping a human in the loop at
every step that matters.

## Why this exists

A small business can't sustain a daily social media presence — sourcing a
good photo, writing a caption, and staying on-brand every single day is a
real time cost. This project automates the *production* of that content
without removing the client from the *decision*: nothing goes out the door
without an explicit approval.

## How it works, in one paragraph

A [LangGraph](https://github.com/langchain-ai/langgraph) state machine runs
seven agents in sequence: label the image library, build a marketing
context, pick the best matching image, write a caption, compose a new
visual, email the client for approval, and — once approved — publish to
Facebook. If the client rejects a draft, an LLM decides exactly which
agents need to redo their work and why, and the pipeline loops back. Every
step of state is checkpointed to SQLite, so a run can pause for hours or
days waiting on a human and resume exactly where it left off.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Desktop App (Electron + React)                          │
│  Posts · Image Library · Post Now · Calendar              │
└───────────────────────────┬───────────────────────────────┘
                             │ HTTP (only the API — never the
                             │ pipeline or the databases directly)
┌───────────────────────────▼───────────────────────────────┐
│  API Backend (FastAPI)                                     │
│  routes/  ·  services/  ·  APScheduler (auto-trigger)       │
└───────────────────────────┬───────────────────────────────┘
                             │
┌───────────────────────────▼───────────────────────────────┐
│  Pipeline (LangGraph StateGraph, SQLite checkpointer)       │
│  Agent1 → Agent2 → Agent3 → Agent4 → Agent5 → Agent6 → Agent7│
└───────────────────────────┬───────────────────────────────┘
                             │
┌───────────────────────────▼───────────────────────────────┐
│  External services & models                                 │
│  Ollama · Gemini · Hugging Face · CLIP · Google Calendar /   │
│  Google Trends · SendGrid · Meta Graph API                   │
└─────────────────────────────────────────────────────────┘
```

Every external integration follows the same principle: **degrade instead
of crash**. If a cloud API is unreachable, rate-limited, or missing a key,
the affected agent falls back to a secondary model, and only raises a hard
error when a result truly cannot be produced (e.g. no caption at all,
rather than publishing without one). A global `MOCK_MODE` flag lets the
entire pipeline run end-to-end with zero API keys and zero external
services, for demos and fast local testing.

## The 7 agents

| # | Agent | Role | Key models / services |
|---|-------|------|------------------------|
| 1 | Image Labeling | Incrementally labels each client's local image library (CSV diff — only new images get processed) | CLIP zero-shot (mandatory floor) → Gemini (`gemini-2.5-flash`) → Ollama vision (`moondream` / `llava`) fallback; pixel-based color extraction |
| 2 | Prompt Composer | Merges the human brief, client calendar, public calendar, trends, and brand identity into one `context_brief` with a single prioritized `content_plan` | `calendar_store` (SQLite), Google Calendar API, Google Trends (`pytrends`), `brand_profiles/*.yaml` |
| 3 | Context Selector | Ranks labeled images by relevance to the chosen angle, returns top-N with real softmax probabilities | Sentence-Transformers (`all-MiniLM-L6-v2`) semantic similarity + keyword overlap |
| 4 | Text Generator | Writes an original, on-brand caption | Ollama (`mistral:7b-instruct`, fallback `llama3.2:1b`) — fully local, no cloud key |
| 5 | Visual Composer | Generates a brand-new marketing photo (not a text overlay) | Gemini image ("Nano Banana") → Hugging Face `FLUX.1-schnell` → Pillow text-overlay last resort |
| 6 | Client Validator | Human-in-the-loop: emails the client for approval, pauses the graph on a real checkpoint, and (on rejection) plans which agents must redo their work | Ollama (email + revision reasoning), SendGrid (email delivery), LangGraph `interrupt_after` |
| 7 | Publisher | Publishes (or schedules) the approved post | Meta Graph API — real Facebook publishing (direct file upload, native `scheduled_publish_time` scheduling); Instagram still mocked (needs public image hosting) |

Each agent's own docstring is the authoritative source of truth for its
behavior — read `agents/agentN_*.py` for the full reasoning behind its
design choices.

## Orchestration details

- **State machine**: `graph/pipeline_graph.py` builds the `StateGraph` and
  wires the conditional edges (`route_after_prompt_composition`,
  `route_after_validation`).
- **Checkpointing**: a `SqliteSaver` persists the full `PipelineState` at
  every step. `thread_id` = `post_id`, so a paused run can be resumed later
  from the API with `graph.update_state(...)` + `graph.invoke(None, config)`.
- **Revision loop**: on rejection, the graph always re-enters at Agent2;
  each of Agent2–Agent5 independently checks `utils/revision.py`'s
  `revision_plan` to decide whether it needs to redo its own work.
- **Auto-trigger**: `api/services/auto_trigger_service.py` (APScheduler)
  starts a pipeline run per client on a timer with an empty brief; Agent2
  itself decides whether there's anything new to post about, and the run
  is discarded quietly if not.

## Project structure

```
agents/              One file per agent (agent1_...py .. agent7_...py)
graph/               LangGraph StateGraph definition
integrations/        Thin clients for every external API/model
api/                 FastAPI app: routes, schemas, services
desktop_app/         Electron + React (Vite) client application
brand_profiles/      Per-client brand identity + social account config (YAML)
calendar_store/      Client-specific calendar events (SQLite)
posts_store/         Post history / validation status (SQLite)
trigger_store/       Dedup state for the auto-trigger scheduler (SQLite)
prompts/             LLM prompt templates (Markdown)
data/                Local image library (`images/`) and label cache (`labels/`)
tests/               Unit tests, one file per agent — fully mocked, no network
manual_tests/        Scripts that make REAL calls, for manual inspection
utils/               Shared helpers (brand profile loading, revision logic, logging)
state.py             The shared `PipelineState` TypedDict
config.py            All environment-driven configuration
main.py              CLI entry point / usage example
```

## Getting started

### Prerequisites

- Python 3.11+
- [Ollama](https://ollama.com) running locally (for Agents 4 and 6) with
  the models pulled: `ollama pull mistral:7b-instruct && ollama pull llama3.2:1b`
- Node.js (for the desktop app)

### Install

```bash
git clone <repo-url>
cd marketing-multi-agent-pipeline
pip install -r requirements.txt
cp .env.example .env
```

By default `MOCK_MODE=true` in `.env.example` — the pipeline runs fully
offline, with randomly-generated placeholder content, so you can try it
immediately with **no API keys and no Ollama server**.

### Run a demo pipeline

```bash
python main.py
```

This simulates a full run: Agent1 through Agent6, then a simulated client
approval, then Agent7. See `main.py` for how a real email-webhook handler
would call `resume_after_client_response(...)` instead.

### Run the API + desktop app

```bash
# Terminal 1 — backend
uvicorn api.main:app --reload --port 8000

# Terminal 2 — desktop app (dev mode)
cd desktop_app
npm install
npm run dev      # Vite dev server
npm run electron # Electron shell
```

### Going beyond MOCK_MODE

Set `MOCK_MODE=false` and fill in whichever real services you want active.
Every section of `.env.example` documents exactly which keys it needs and
where to get them for free:

| Capability | What you need |
|---|---|
| Image labeling (descriptive layer) | `GEMINI_API_KEY` (free tier, [aistudio.google.com](https://aistudio.google.com/apikey)) — falls back to local Ollama vision |
| Text generation / validation reasoning | A running local Ollama server (`OLLAMA_BASE_URL`) |
| Visual composition | `GEMINI_API_KEY` (image model) → `HF_API_TOKEN` fallback ([huggingface.co/settings/tokens](https://huggingface.co/settings/tokens), free) |
| Calendar context | `GOOGLE_CALENDAR_API_KEY` (public calendars only, no OAuth) |
| Client validation email | `SENDGRID_API_KEY`, `SENDER_EMAIL`, `DEFAULT_CLIENT_EMAIL` |
| Facebook publishing | Per-client `facebook_page_id` + `facebook_page_access_token` in `brand_profiles/<client>.yaml` (falls back to global `META_ACCESS_TOKEN` for quick single-client testing) |

Facebook posting also respects `FACEBOOK_POST_TIME` / `FACEBOOK_POST_TIMEZONE`
— it schedules the post for that daily slot via Meta's native
`scheduled_publish_time`, or publishes immediately if that slot has
already passed.

## Testing

```bash
# Unit tests — one file per agent, everything mocked, no network, no API keys
python -m pytest tests/ -v

# Manual tests — make REAL calls to whatever service they cover, print the result
python manual_tests/try_caption_generation.py
python manual_tests/try_publish.py          # add --live to actually call the Meta Graph API
```

See `tests/README.md` and `manual_tests/README.md` for the full breakdown
of what each file covers.

## Tech stack

| Category | Technology |
|---|---|
| Orchestration | LangGraph, SQLite checkpointer |
| Backend | FastAPI, APScheduler |
| Client | Electron, React, Vite |
| Computer vision | CLIP, Gemini Vision, Ollama (`moondream` / `llava`) |
| Text generation | Ollama (Mistral 7B, Llama 3.2) |
| Image generation | Gemini image, Hugging Face `FLUX.1-schnell`, Pillow |
| Semantic similarity | Sentence-Transformers (`all-MiniLM-L6-v2`) |
| Marketing context | Google Calendar API, Google Trends (`pytrends`) |
| Communication | SendGrid (email), Meta Graph API (Facebook / Instagram) |
| Storage | SQLite, CSV |

## Roadmap

- **Real Instagram publishing** — needs public image hosting (S3/CDN);
  Instagram's Graph API only accepts a hosted `image_url`, unlike
  Facebook's direct file upload.
- **Performance tracking** — fetch post-level engagement stats after
  publishing (Agent 7).
- **Retries / backoff** on external API calls beyond the current
  fail-fast-and-fallback pattern.
- **End-to-end graph tests**, not just per-agent unit tests.
- **Desktop app packaging** for delivery to the client.
- **Access-token hardening** — rotation and encrypted storage for Meta /
  Gemini / SendGrid credentials.
