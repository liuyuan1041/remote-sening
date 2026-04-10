import datetime
from pydantic import BaseModel, Field
from typing import Optional

"""
view model schema
"""

class BlueGreenAlgaePredictionSchema(BaseModel):
    id: int
    lon: float
    lat: float
    time: datetime.datetime 
    src_image: str = Field(alias='srcImage')
    dst_image: str = Field(alias='dstImage')

    class Config:
        populate_by_name = True  # 允许通过别名填充模型


class BlueGreenAlgaePointSchema(BaseModel):
    id: int
    lon: float
    lat: float
    name: str
    img_url: Optional[str] = Field(alias='imgUrl')
    type: Optional[int]
    confidence: Optional[float]
    area: Optional[float]

    class Config:
        populate_by_name = True  # 允许通过别名填充模型

    


class ModelAlertingSchema(BaseModel):
    id: Optional[int]
    time: Optional[str] 
    info: Optional[str]
    img_url: Optional[str] = Field(..., alias='imgUrl')

    class Config:
        populate_by_name = True  # 允许通过别名填充模型


# ORM
class DayTaskSchema(BaseModel):
    id: int 
    time: str

    class Config:
        populate_by_name = True  # 允许通过别名填充模型

# ORM
class JobSchema(BaseModel):
    id: int 
    time: str
    date: str
    class Config:
        populate_by_name = True  # 允许通过别名填充模型


