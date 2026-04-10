import os
from urllib.parse import quote_plus
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

# 加载 .env 文件
load_dotenv()

# 数据库配置
DATABASE_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': os.getenv('DB_PORT', '5432'),
    'username': os.getenv('DB_USERNAME', 'postgres'),
    'password': os.getenv('DB_PASSWORD', 'password'),
    'database': os.getenv('DB_NAME', 'blue_algae_db'),
}

# 对密码进行 URL 编码以处理特殊字符
encoded_password = quote_plus(DATABASE_CONFIG['password'])
encoded_username = quote_plus(DATABASE_CONFIG['username'])

# 构建数据库连接URL
DATABASE_URL = f"postgresql://{encoded_username}:{encoded_password}@{DATABASE_CONFIG['host']}:{DATABASE_CONFIG['port']}/{DATABASE_CONFIG['database']}"

# 创建数据库引擎（延迟连接）
engine = create_engine(DATABASE_URL, echo=True, pool_pre_ping=True)

# 创建会话工厂
Session = sessionmaker(bind=engine)

# 定义一个上下文管理器，用于管理会话
@contextmanager
def session_scope():
    """Provide a transactional scope around a series of operations."""
    session = Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

def add_data(session, data):
    session.add(data)
