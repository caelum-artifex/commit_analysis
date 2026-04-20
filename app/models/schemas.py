from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class PercentDailyValues(BaseModel):
    """% Daily Value figures for a 2,000 calorie diet (FDA-style)."""

    model_config = ConfigDict(extra="ignore")

    total_fat: Optional[int] = Field(None, ge=0, le=100, description="%DV total fat")
    saturated_fat: Optional[int] = Field(None, ge=0, le=100)
    cholesterol: Optional[int] = Field(None, ge=0, le=100)
    sodium: Optional[int] = Field(None, ge=0, le=100)
    total_carbohydrate: Optional[int] = Field(None, ge=0, le=100)
    dietary_fiber: Optional[int] = Field(None, ge=0, le=100)
    added_sugars: Optional[int] = Field(None, ge=0, le=100)
    vitamin_d: Optional[int] = Field(None, ge=0, le=100)
    calcium: Optional[int] = Field(None, ge=0, le=100)
    iron: Optional[int] = Field(None, ge=0, le=100)
    potassium: Optional[int] = Field(None, ge=0, le=100)
    protein: Optional[int] = Field(
        None,
        ge=0,
        le=100,
        description="Only when claim requires it; often omitted",
    )

    @model_validator(mode="before")
    @classmethod
    def coerce_percent_values(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for key, val in list(out.items()):
            if val is None:
                continue
            if isinstance(val, (int, float)):
                out[key] = max(0, min(100, int(round(float(val)))))
        return out


class NutritionFactsEstimate(BaseModel):
    """
    FDA Nutrition Facts-style estimate for one serving.
    Values are model estimates from the photo, not laboratory analysis.
    """

    model_config = ConfigDict(extra="ignore")

    food_name: str = Field(..., min_length=1, max_length=200)
    serving_size: str = Field(
        ...,
        description='e.g. "1 cup (240 mL)" or "2 pieces (56 g)"',
    )
    servings_per_container: Optional[float] = Field(
        None,
        ge=0,
        description="If the whole plate/package is one logical unit, use 1",
    )
    calories: int = Field(..., ge=0, le=20000)

    total_fat_g: float = Field(..., ge=0)
    saturated_fat_g: float = Field(..., ge=0)
    trans_fat_g: float = Field(default=0, ge=0)
    cholesterol_mg: float = Field(..., ge=0)
    sodium_mg: float = Field(..., ge=0)

    total_carbohydrate_g: float = Field(..., ge=0)
    dietary_fiber_g: float = Field(..., ge=0)
    total_sugars_g: float = Field(..., ge=0)
    added_sugars_g: float = Field(..., ge=0)

    protein_g: float = Field(..., ge=0)

    vitamin_d_mcg: float = Field(default=0, ge=0)
    calcium_mg: float = Field(default=0, ge=0)
    iron_mg: float = Field(default=0, ge=0)
    potassium_mg: float = Field(default=0, ge=0)

    percent_daily_value: PercentDailyValues = Field(
        default_factory=PercentDailyValues,
        description="%DV per serving (2,000 calorie reference)",
    )

    footnote: str = Field(
        default=(
            "* The % Daily Value tells you how much a nutrient in a serving of food "
            "contributes to a daily diet. 2,000 calories a day is used for general "
            "nutrition advice."
        ),
        max_length=500,
    )

    health_summary: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Short, practical summary for the user",
    )
    confidence_note: str = Field(
        ...,
        min_length=10,
        max_length=1000,
        description="How reliable this estimate is and what could change it",
    )


class NutritionFactsResponse(NutritionFactsEstimate):
    """Response wrapper (same fields as estimate; explicit alias for API docs)."""

    pass


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str = Field(..., min_length=1, max_length=8000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("content cannot be empty")
        return s


class FoodChatRequest(BaseModel):
    nutrition: NutritionFactsEstimate
    messages: list[ChatMessage] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Conversation history ending with the latest user message",
    )


class FoodChatResponse(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    finish_reason: str = Field(default="stop")
