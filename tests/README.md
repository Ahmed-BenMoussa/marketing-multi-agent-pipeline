# Agent tests

One file per agent (`test_agent1_...py` .. `test_agent7_...py`). Each file:

- **Owns its input.** It builds the exact `PipelineState` dict (or function
  arguments) the agent needs, right there in the test function -- no shared
  fixtures, no `conftest.py`. Read one file top to bottom and you see the
  whole test.
- **Is the only thing that sees the output.** It calls the agent's node
  function directly and asserts on the dict it returns -- nothing else
  inspects or depends on that output.
- **Never touches the network, a real LLM, or a real cloud API.** Every
  external call (Gemini, Ollama, Hugging Face, SendGrid, Google Calendar,
  Google Trends, the labels CSV, the trigger-store DB, disk image files)
  is stubbed with `monkeypatch` inside the test itself. Tests run instantly,
  offline, with no API keys and no Ollama server running.

## Setup

```bash
pip install pytest
```

(Only `pytest` is needed beyond what's already in `requirements.txt` --
`unittest.mock`/`monkeypatch` are pytest built-ins, no extra mocking
library required.)

## Running

From the repository root (so relative paths like `prompts/...` and
`brand_profiles/...` resolve correctly -- a couple of tests deliberately
read real, committed prompt/brand files rather than mocking pure
string-formatting):

```bash
# everything
python -m pytest tests/ -v

# just one agent
python -m pytest tests/test_agent1_image_labeling.py -v

# just one test in one file
python -m pytest tests/test_agent4_text_generator.py::test_raises_when_both_ollama_models_fail -v
```

## What each file covers

| File | Agent | Focus |
|---|---|---|
| `test_agent1_image_labeling.py` | Agent1 - Image labeling | MOCK_MODE incremental labeling; real-mode CLIP+Gemini merge; Gemini->Ollama vision fallback; both-fail degrade |
| `test_agent2_prompt_composer.py` | Agent2 - Prompt composition | human_brief always wins; today-only calendar/trend search + trigger_store dedup; `no_new_topic` sentinel |
| `test_agent3_context_selector.py` | Agent3 - Image selection | semantic+keyword ranking; semantic-model failure fallback; revision-pass exclusion of previously shown images |
| `test_agent4_text_generator.py` | Agent4 - Caption generation | MOCK_MODE; Ollama primary/fallback; raises (no silent fallback) when both models fail; revision instructions reach the prompt |
| `test_agent5_visual_composer.py` | Agent5 - Visual composition | 3-tier fallback chain: Gemini -> Hugging Face -> Pillow overlay; revision re-run when upstream changed |
| `test_agent6_client_validator.py` | Agent6 - Client validation | LLM email composition + static fallback; EmailSendError propagates; revision-plan sanitization against hallucinated targets |
| `test_agent7_publisher.py` | Agent7 - Publishing | Facebook + Instagram publish calls, correct arguments, combined `publish_results` |
