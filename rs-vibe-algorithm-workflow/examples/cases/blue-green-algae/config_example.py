# 环境变量配置示例
# 请根据您的实际环境设置以下环境变量

import os

# 数据库配置
os.environ['DB_HOST'] = 'localhost'
os.environ['DB_PORT'] = '5432'
os.environ['DB_USERNAME'] = 'postgres'
os.environ['DB_PASSWORD'] = 'your_password_here'
os.environ['DB_NAME'] = 'blue_algae_db'

# 图片存储目录配置
os.environ['FLY_SRC_IMAGES_DIR'] = './images/src'

# 图片URL前缀配置
os.environ['IMG_URL_PREFIX'] = 'http://localhost:8000/images'

# 图片类型模型结果配置
os.environ['IMG_TYPE_MODEL_RESULT'] = 'model_result'
