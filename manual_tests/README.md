# Manual tests ("run it for real and show me")

Different purpose from `tests/`. `tests/` proves each agent's LOGIC is
correct with every external call mocked -- fast, offline, no API keys.
This directory does the opposite: each script makes the REAL call (real
Gemini/Hugging Face/Ollama/Google Trends/Google Calendar/SendGrid/Meta,
whichever it's testing) and prints or saves what actually comes back, so
you can look at it yourself.

One file per capability, self-contained, no shared setup file. Every
script:
  - loads your real `.env` (via `config.py`, same as the app does),
  - tells you up top which env vars / running services it needs,
  - degrades informatively instead of crashing if something isn't
    configured (e.g. missing API key) -- it prints WHY the real call
    can't be made rather than a raw traceback,
  - never mocks anything -- if it can't reach the real service, the
    script reports that honestly instead of faking a result.

## Running

```bash
python manual_tests/try_gemini_image_generation.py
python manual_tests/try_huggingface_image_generation.py
python manual_tests/try_trending_topics.py
python manual_tests/try_calendar_events.py
python manual_tests/try_image_labeling.py
python manual_tests/try_context_building.py
python manual_tests/try_image_selection.py
python manual_tests/try_caption_generation.py
python manual_tests/try_visual_composition.py
python manual_tests/try_revision_plan.py
python manual_tests/try_validation_email.py
python manual_tests/try_publish.py
```

Run from the repository root (so `prompts/...`, `brand_profiles/...`,
`data/...` resolve correctly).

Generated images are saved under `manual_tests/output/` with a
timestamped filename so you can open and look at them; nothing here
touches your real `data/images/` library.

## Two scripts that can affect the outside world

- `try_validation_email.py` only PRINTS the composed email by default --
  it does not call SendGrid unless you pass `--send you@example.com`.
- `try_publish.py` only PRINTS what it would post by default -- it does
  not call the Meta Graph API (i.e. does not actually publish to
  Facebook/Instagram) unless you pass `--live`.

Everything else (image generation, trend/calendar fetching, labeling,
selection, caption generation, revision planning) is read-only /
generate-only against the real service, safe to run anytime.
