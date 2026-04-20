# Food webapp — nutrition chat

A lightweight FastAPI service that estimates **FDA-style Nutrition Facts** from a food photo (via OpenAI vision) and supports a **natural back-and-forth chat** grounded in that same estimate.

Reference: [FDA — How to Understand and Use the Nutrition Facts Label](https://www.fda.gov/food/nutrition-facts-label/how-understand-and-use-nutrition-facts-labell).

## Features

- **POST `/api/analyze-food`** — multipart image upload; returns structured nutrition JSON plus `health_summary` and `confidence_note`.
- **POST `/api/food-chat`** — accepts the nutrition object and chat history; returns a conversational assistant reply that stays consistent with the estimate and flags uncertainty when appropriate.
- **GET `/health`** — liveness check.
- **Web UI** — served from `static/` at `/` (upload, label, chat).
- **Streamlit UI** — `streamlit run streamlit_app.py` (calls the FastAPI backend over HTTP).

## Setup

1. **Python 3.11+** recommended.

2. Create a virtual environment and install dependencies:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate   # Windows
   # source .venv/bin/activate  # macOS/Linux
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and set your OpenAI key:

   ```bash
   cp .env.example .env
   ```

4. Run the API:

   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. Open **http://127.0.0.1:8000/** for the static UI, or **http://127.0.0.1:8000/docs** for OpenAPI.

6. **Optional — Streamlit:** in a second terminal, with the API still running:

   ```bash
   streamlit run streamlit_app.py
   ```

   Set **`FOOD_API_BASE`** (e.g. `http://127.0.0.1:8000`) if your API is not on the default URL, or change it in the app sidebar.

## Configuration

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | Required for analyze/chat (optional only for `/health` + static UI). |
| `OPENAI_VISION_MODEL` | Vision model (default `gpt-4o-mini`). |
| `OPENAI_CHAT_MODEL` | Chat model (default `gpt-4o-mini`). |
| `MAX_IMAGE_BYTES` | Max upload size (default ~15 MB). |
| `FOOD_API_BASE` | Base URL for the Streamlit app to call (default `http://127.0.0.1:8000`). |

Environment variables are loaded from `.env` via `pydantic-settings`.

## Project layout

```
app/
  main.py           # FastAPI app, CORS, static mount, /health
  config.py         # Settings from environment
  models/schemas.py # Pydantic models (nutrition + chat)
  api/
    deps.py         # Shared dependencies
    routes_food.py  # /api/analyze-food, /api/food-chat
  services/
    nutrition_ai.py # OpenAI vision + chat integration
static/
  index.html        # Static frontend
streamlit_app.py    # Streamlit frontend (HTTP client to FastAPI)
requirements.txt
```

## Notes

- Nutrition values are **model estimates** from a photo, not laboratory analysis. The API always returns a `confidence_note` explaining limitations (portion, hidden fats, brand, etc.).
- No database is used; conversation state is held in the browser and sent with each chat request.
