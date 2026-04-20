import logging

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.api.deps import SettingsDep
from app.models.schemas import FoodChatRequest, FoodChatResponse, NutritionFactsResponse
from app.services.nutrition_ai import analyze_food_image, chat_about_food

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["food"])


@router.post(
    "/analyze-food",
    response_model=NutritionFactsResponse,
    summary="Estimate nutrition facts from a food photo",
)
async def analyze_food(
    settings: SettingsDep,
    file: UploadFile = File(..., description="Food image (JPEG, PNG, WebP, or GIF)"),
) -> NutritionFactsResponse:
    if not settings.openai_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OPENAI_API_KEY is not configured on the server.",
        )
    if not file.content_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Content-Type for uploaded file.",
        )
    if file.content_type not in settings.allowed_image_content_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported image type: {file.content_type}. "
            f"Allowed: {', '.join(sorted(settings.allowed_image_content_types))}",
        )

    raw = await file.read()
    if len(raw) > settings.max_image_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image too large. Maximum size is {settings.max_image_bytes} bytes.",
        )
    if len(raw) < 256:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image file is too small or empty.",
        )

    try:
        result = analyze_food_image(
            settings,
            content_type=file.content_type,
            image_bytes=raw,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e),
        ) from e
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from e

    return NutritionFactsResponse.model_validate(result.model_dump())


@router.post(
    "/food-chat",
    response_model=FoodChatResponse,
    summary="Chat about the food using the nutrition estimate",
)
async def food_chat(
    settings: SettingsDep,
    body: FoodChatRequest,
) -> FoodChatResponse:
    if not settings.openai_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OPENAI_API_KEY is not configured on the server.",
        )
    last = body.messages[-1]
    if last.role != "user":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The last message in `messages` must be from the user.",
        )

    try:
        return chat_about_food(
            settings,
            nutrition=body.nutrition,
            messages=body.messages,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e),
        ) from e
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from e
