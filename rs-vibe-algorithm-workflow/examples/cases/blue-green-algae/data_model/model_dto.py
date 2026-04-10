from typing import List
from pydantic import BaseModel

class PointMarkDto(BaseModel):
    id: int
    type: int