import base64
import json
import logging
from typing import Any

from openai import APIError, APITimeoutError, OpenAI, RateLimitError

from app.config import Settings
from app.models.schemas import ChatMessage, FoodChatResponse, NutritionFactsEstimate

logger = logging.getLogger(__name__)

ANALYSIS_SYSTEM = """You are a registered-dietitian assistant estimating FDA-style Nutrition Facts from a food photo.
Rules:
- Output ONE JSON object only, no markdown. Keys must match the required schema exactly.
- Estimate plausible values for ONE typical serving of what is shown. If multiple items, describe the whole meal as one serving or pick the dominant item and state that in serving_size.
- Use realistic ranges; round calories to whole numbers and nutrients to one decimal where needed.
- percent_daily_value: integers 0-100 for each nutrient that FDA lists %DV for (omit nulls where unknown). Calculate %DV using standard Daily Values for a 2,000 calorie diet.
- trans_fat: often 0 unless fried/processed foods suggest otherwise.
- health_summary: 2-4 sentences: balance of benefits/concerns, practical tips.
- confidence_note: explicitly state uncertainty (hidden oils, portion size, brand, cooking method) and what would improve accuracy.
"""


def _b64_data_url(content_type: str, raw: bytes) -> str:
    b64 = base64.standard_b64encode(raw).decode("ascii")
    return f"data:{content_type};base64,{b64}"


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return json.loads(text)


def analyze_food_image(
    settings: Settings,
    *,
    content_type: str,
    image_bytes: bytes,
) -> NutritionFactsEstimate:
    client = OpenAI(api_key=settings.openai_api_key, timeout=settings.request_timeout_seconds)
    data_url = _b64_data_url(content_type, image_bytes)

    user_text = (
        "Analyze this food image. Return a single JSON object with these keys "
        "(use numbers; percent_daily_value is an object of integer %DV 0-100):\n"
        "food_name, serving_size, servings_per_container (number or null), calories (int), "
        "total_fat_g, saturated_fat_g, trans_fat_g, cholesterol_mg, sodium_mg, "
        "total_carbohydrate_g, dietary_fiber_g, total_sugars_g, added_sugars_g, protein_g, "
        "vitamin_d_mcg, calcium_mg, iron_mg, potassium_mg, "
        "percent_daily_value { total_fat, saturated_fat, cholesterol, sodium, "
        "total_carbohydrate, dietary_fiber, added_sugars, vitamin_d, calcium, iron, potassium, "
        "protein (optional) }, footnote (string), health_summary (string), confidence_note (string)."
    )

    try:
        completion = client.chat.completions.create(
            model=settings.openai_vision_model,
            messages=[
                {"role": "system", "content": ANALYSIS_SYSTEM},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                    ],
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=4096,
        )
    except (RateLimitError, APITimeoutError, APIError) as e:
        logger.exception("OpenAI vision request failed")
        raise RuntimeError("Food analysis service is temporarily unavailable.") from e

    raw = completion.choices[0].message.content
    if not raw:
        raise ValueError("Empty model response for nutrition analysis.")

    try:
        data = _extract_json_object(raw)
    except json.JSONDecodeError as e:
        logger.error("Model returned non-JSON: %s", raw[:500])
        raise ValueError("Model returned invalid JSON for nutrition analysis.") from e

    try:
        return NutritionFactsEstimate.model_validate(data)
    except Exception as e:
        logger.error("Validation failed for nutrition JSON: %s", data)
        raise ValueError("Nutrition data did not match the expected format.") from e


CHAT_SYSTEM_TEMPLATE = """You are a warm, concise nutrition coach discussing the user's meal.
You MUST base every factual claim on the nutrition JSON below. Do not invent precise numbers not shown.
If the user asks something uncertain (exact allergens, restaurant recipe), say what you can infer and what you cannot know from a photo-based estimate.
Keep replies conversational (short paragraphs), encouraging, and practical. Mention uncertainty when portions or ingredients are ambiguous.

Current nutrition estimate (single serving):
{nutrition_json}
"""


def chat_about_food(
    settings: Settings,
    *,
    nutrition: NutritionFactsEstimate,
    messages: list[ChatMessage],
) -> FoodChatResponse:
    client = OpenAI(api_key=settings.openai_api_key, timeout=settings.request_timeout_seconds)
    nutrition_json = nutrition.model_dump_json(indent=2)
    system = CHAT_SYSTEM_TEMPLATE.format(nutrition_json=nutrition_json)

    openai_messages: list[dict[str, str]] = [{"role": "system", "content": system}]
    for m in messages:
        openai_messages.append({"role": m.role, "content": m.content})

    try:
        completion = client.chat.completions.create(
            model=settings.openai_chat_model,
            messages=openai_messages,
            temperature=0.7,
            max_tokens=1024,
        )
    except (RateLimitError, APITimeoutError, APIError) as e:
        logger.exception("OpenAI chat request failed")
        raise RuntimeError("Chat service is temporarily unavailable.") from e

    choice = completion.choices[0]
    text = choice.message.content or ""
    text = text.strip()
    if not text:
        raise ValueError("Empty assistant response.")

    return FoodChatResponse(
        message=text,
        finish_reason=choice.finish_reason or "stop",
    )
