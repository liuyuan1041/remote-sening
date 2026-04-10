import datetime
from sqlalchemy import Column, BigInteger, Integer, Text, Float, DateTime, String
from sqlalchemy.orm import relationship
from sqlalchemy.orm import declarative_base
from config.database import engine, session_scope, add_data

# 创建 Base
Base = declarative_base()

# ORM
class BlueGreenAlgaePrediction(Base):
    __tablename__ = 'blue_green_algae_prediction'
    id: int = Column(Integer, primary_key=True, autoincrement=True)
    lon: float = Column(Float, nullable=False)
    lat: float = Column(Float, nullable=False)
    time: datetime.datetime = Column(DateTime, nullable=False)
    src_image: str = Column(Text, nullable=False)
    dst_image: str = Column(Text, nullable=False)
    state: int = Column(Integer, nullable=False)
    type: int = Column(Integer, nullable=False)
    job_id: str = Column(Text, nullable=False)
    area: float = Column(Float, nullable=False)
    confidence: float = Column(Float, nullable=False)


# ORM
class DayTask(Base):
    __tablename__ = 'air_drone_day_task'
    id: int = Column(Integer, primary_key=True, autoincrement=True)
    task_id: int = Column(Integer, nullable=False)
    time: datetime.datetime = Column(DateTime, nullable=False)


# ORM
class JobState(Base):
    __tablename__ = 'air_drone_job_state'
    id: int = Column(Integer, primary_key=True, autoincrement=True)
    job_id: str = Column(String, nullable=False, index=True)
    state: int = Column(Integer, nullable=False) # 1-下载图片中 2-模型处理中 3-处理完成
    begin_time: datetime.datetime = Column(DateTime, nullable=True)
    end_time: datetime.datetime = Column(DateTime, nullable=True)
    completed_time: datetime.datetime = Column(DateTime, nullable=True)
    


# 创建所有表结构（延迟执行）
def create_tables():
    """创建数据库表结构"""
    Base.metadata.create_all(engine)
