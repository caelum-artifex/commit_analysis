from typing import Annotated

from fastapi import Depends

from app.config import Settings, get_settings


def settings_dependency() -> Settings:
    return get_settings()


SettingsDep = Annotated[Settings, Depends(settings_dependency)]
