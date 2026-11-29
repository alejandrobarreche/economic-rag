"""Modelo base de todos los contratos."""

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    """Base de los contratos: rechaza campos desconocidos."""

    model_config = ConfigDict(extra="forbid")
