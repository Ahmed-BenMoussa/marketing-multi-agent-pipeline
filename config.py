"""
Central configuration. Loads secrets from environment variables (.env).

MOCK_MODE: when True (or when a required API key is missing), agents fall back
to realistic mock outputs instead of calling external APIs. This lets you run
and demo the full graph immediately, before any credentials are wired up --
which is exactly what you want early in an internship project.
"""

import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
GOOGLE_CALENDAR_API_KEY = os.getenv("GOOGLE_CALENDAR_API_KEY")
# Optional second PUBLIC Google Calendar the client curates themselves
# (campaign dates, "world days", editorial calendar entries) merged in
# alongside the standard Tunisia holidays calendar. Leave empty to skip.
# See integrations/google_calendar_client.py.
GOOGLE_CALENDAR_CUSTOM_ID = os.getenv("GOOGLE_CALENDAR_CUSTOM_ID", "")
SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY")
# Fallback only -- the real per-client Facebook Page Access Token lives in
# brand_profiles/<client>.yaml under social_accounts.facebook_page_access_token
# (see agents/agent7_publisher.py). This env var is just a dev convenience
# for single-client/local testing before that field is filled in.
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN")

# --- Email (Agent6) ---
# SENDER_EMAIL must be a verified sender/domain in your SendGrid account.
# DEFAULT_CLIENT_EMAIL is a stand-in until there's a real client-contact
# table -- swap this for a per-client lookup once that exists.
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "no-reply@example.com")
DEFAULT_CLIENT_EMAIL = os.getenv("DEFAULT_CLIENT_EMAIL", "client@example.com")

# Force mock mode explicitly via .env, or auto-fallback per-integration if a key is missing
MOCK_MODE = os.getenv("MOCK_MODE", "true").lower() == "true"

MODEL_NAME = os.getenv("MODEL_NAME", "claude-sonnet-4-5")

# SQLite file used by LangGraph's checkpointer to persist pipeline state
# This is what allows the pipeline to pause at Agent6 and resume later
# when the client replies -- without losing any state in between.
CHECKPOINT_DB_PATH = os.getenv("CHECKPOINT_DB_PATH", "pipeline_state.db")

# --- Agent6 (Ollama - local LLM) ---
# Agent6 runs entirely on a local Ollama server (no cloud API key needed):
# it writes the context-aware validation email, and reasons over rejection
# feedback to build the revision plan. Everything below is env-driven so
# swapping models -- or pointing at a different Ollama host -- never
# requires touching agents/agent6_client_validator.py or integrations/ollama_client.py.
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_REQUEST_TIMEOUT = int(os.getenv("OLLAMA_REQUEST_TIMEOUT", "60"))

# Primary model, and a lighter fallback tried automatically if the primary
# fails (not pulled, server busy, timeout, ...). Same model family by
# default so prompt behavior stays consistent between the two.
AGENT6_MODEL_NAME = os.getenv("AGENT6_MODEL_NAME", "mistral:7b-instruct")#llama3.2:3b
AGENT6_FALLBACK_MODEL_NAME = os.getenv("AGENT6_FALLBACK_MODEL_NAME", "llama3.2:1b")

# --- Agent4 (caption generation - Ollama local LLM) ---
# Same primary/fallback pattern as Agent6: Agent4 writes (and revises)
# captions entirely on the local Ollama server, no cloud API key needed.
AGENT4_MODEL_NAME = os.getenv("AGENT4_MODEL_NAME", "mistral:7b-instruct")
AGENT4_FALLBACK_MODEL_NAME = os.getenv("AGENT4_FALLBACK_MODEL_NAME", "llama3.2:1b")

# --- Agent1 (image labeling) ---
# Local dataset layout: one folder of raw images per client, one CSV of
# labels per client. See integrations/client_db.py for how images are
# listed from disk and integrations/label_store.py for the CSV schema
# and the incremental (only-label-what's-new) diffing logic.
IMAGES_DIR = os.getenv("IMAGES_DIR", "data/images")
LABELS_DIR = os.getenv("LABELS_DIR", "data/labels")

# Agent1's labeling backend is hybrid by design (see
# agents/agent1_image_labeling.py), all free/no-cost:
#   1. CLIP zero-shot (local, always runs) -> guaranteed baseline tags
#      (category, mood keywords, has_people) even if both APIs below
#      are unreachable. See integrations/clip_labeler.py.
#   2. Gemini free tier (cloud, best descriptive quality) -> tried first
#      for free-form tags. See integrations/gemini_client.py.
#   3. Ollama local vision model (free, offline) -> fallback if Gemini
#      fails (no key, network, rate limit, bad JSON).
CLIP_MODEL_NAME = os.getenv("CLIP_MODEL_NAME", "openai/clip-vit-base-patch32")
CLIP_SCORE_THRESHOLD = float(os.getenv("CLIP_SCORE_THRESHOLD", "0.20"))

# Get a free key (no credit card) from Google AI Studio: https://aistudio.google.com/apikey
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "gemini-2.5-flash")
GEMINI_REQUEST_TIMEOUT = int(os.getenv("GEMINI_REQUEST_TIMEOUT", "30"))

# --- Agent5 (visual composition - Gemini image generation) ---
GEMINI_API_KEY_IMAGE = os.getenv("GEMINI_API_KEY_IMAGE")
# "gemini-2.5-flash-image" ("Nano Banana") is the free-tier-friendly
# option -- generous free quota, good enough quality for social posts.
# The newer "gemini-3.1-flash-image" ("Nano Banana 2") is better at
# blending multiple reference images but has a stingier free allowance;
# swap via env if/when that matters more than cost. Same GEMINI_API_KEY
# as above -- one Google AI Studio key covers every Gemini model.
GEMINI_IMAGE_MODEL_NAME = os.getenv("GEMINI_IMAGE_MODEL_NAME", "gemini-2.5-flash-image")
# How many of Agent3's ranked_images to send as reference images. Kept
# small on purpose: each reference image adds request size/cost, and
# more than 2 stopped being about "helping the model" for a single
# social post.
AGENT5_NUM_REFERENCE_IMAGES = int(os.getenv("AGENT5_NUM_REFERENCE_IMAGES", "0"))

# --- Agent5 fallback #2 (Gemini has effectively no free image-gen quota
# as of Aug 2026 -- see integrations/gemini_client.py's GeminiError
# messages). Hugging Face's Inference Providers has a real free monthly
# credit allotment (no billing/card needed) for FLUX.1-schnell, an
# actively maintained, Apache-2.0, open text-to-image model. Routed via
# provider="auto" (see integrations/huggingface_client.py) so HF picks
# whichever third-party provider currently serves the model -- providers
# come and go, this avoids hardcoding one that later drops it. Only used
# if Gemini fails; if THIS also fails, Agent5 falls back further to a
# Pillow overlay -- see agents/agent5_visual_composer.py.
HF_API_TOKEN = os.getenv("HF_API_TOKEN")
HF_IMAGE_MODEL_NAME = os.getenv("HF_IMAGE_MODEL_NAME", "black-forest-labs/FLUX.1-schnell")

# Vision-capable Ollama models -- pull with e.g. `ollama pull moondream`.
# Same primary/fallback pattern as Agent6.
AGENT1_VISION_MODEL_NAME = os.getenv("AGENT1_VISION_MODEL_NAME", "moondream")
AGENT1_VISION_FALLBACK_MODEL_NAME = os.getenv("AGENT1_VISION_FALLBACK_MODEL_NAME", "llava")

# --- Auto-trigger scheduler (Agent2's "always running" input) ---
# Clients checked each tick. In this skeleton there's a single demo
# client; extend to a real client registry once there's more than one.
ACTIVE_CLIENT_IDS = os.getenv("ACTIVE_CLIENT_IDS", "client_x").split(",")
AUTO_TRIGGER_INTERVAL_MINUTES = int(os.getenv("AUTO_TRIGGER_INTERVAL_MINUTES", "30"))

# --- Agent3 (image ranking) ---
# Combines a semantic-similarity score (context vs. each image's tags,
# via integrations/semantic_ranker.py) with the existing deterministic
# keyword-overlap score, then turns the blend into real probabilities via
# softmax across every candidate image. See agents/agent3_context_selector.py.
AGENT3_SEMANTIC_WEIGHT = float(os.getenv("AGENT3_SEMANTIC_WEIGHT", "0.7"))
AGENT3_KEYWORD_WEIGHT = float(os.getenv("AGENT3_KEYWORD_WEIGHT", "0.3"))
# Lower = more peaked distribution (winner takes most of the probability
# mass), higher = flatter/more evenly spread across the top 5.
AGENT3_SOFTMAX_TEMPERATURE = float(os.getenv("AGENT3_SOFTMAX_TEMPERATURE", "0.5"))
AGENT3_TOP_N = int(os.getenv("AGENT3_TOP_N", "3"))

# --- Agent7 (Facebook publishing + scheduling) ---
# Agent7 doesn't run its own scheduler/cron -- it leans on the Meta Graph
# API's native scheduled_publish_time so Meta's own infrastructure holds
# and fires the post. This is just the daily target time it aims for; see
# integrations/meta_api_client.compute_schedule_time() for the actual
# "today if reachable, else publish now instead of waiting a full day"
# logic.
FACEBOOK_POST_TIME = os.getenv("FACEBOOK_POST_TIME", "10:00")
FACEBOOK_POST_TIMEZONE = os.getenv("FACEBOOK_POST_TIMEZONE", "Africa/Tunis")