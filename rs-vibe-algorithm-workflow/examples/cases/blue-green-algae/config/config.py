import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 从环境变量加载配置，如果没有则使用默认值
model_res_path = os.getenv('MODEL_RES_PATH', "/mnt/statics/model_result")
img_type_model_result = os.getenv('IMG_TYPE_MODEL_RESULT', 'model_result')
img_url_prefix = os.getenv('IMG_URL_PREFIX', "http://192.168.11.92:8007/drone-images")
fly_src_images_dir = os.getenv('FLY_SRC_IMAGES_DIR', '/mnt/dataset/fly_images/jobs')

