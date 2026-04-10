# 蓝绿藻预测系统

## 环境配置

### 1. 安装系统依赖

```bash
# Ubuntu/Debian 系统
sudo apt-get update
sudo apt-get install -y libgl1-mesa-glx libglib2.0-0 libsm6 libxext6 libxrender-dev libgomp1

# CentOS/RHEL 系统
sudo yum install -y mesa-libGL glib2 libSM libXext libXrender libgomp
```

### 2. 安装 Python 依赖

```bash
uv sync
```

### 3. 配置环境变量

复制 `env.example` 文件为 `.env` 并修改配置：

```bash
cp env.example .env
```

编辑 `.env` 文件，设置您的数据库配置：

```env
# 数据库配置
DB_HOST=localhost
DB_PORT=5432
DB_USERNAME=postgres
DB_PASSWORD=your_password_here
DB_NAME=blue_algae_db

# 图片存储目录配置
FLY_SRC_IMAGES_DIR=./images/src

# 图片URL前缀配置
IMG_URL_PREFIX=http://localhost:8000/images

# 图片类型模型结果配置
IMG_TYPE_MODEL_RESULT=model_result
```

**注意**：如果密码包含特殊字符（如 `@`、`#`、`$`、`:` 等），系统会自动进行 URL 编码处理，您无需手动编码。

### 4. 初始化数据库

```bash
uv run python init_database.py
```

### 5. 运行应用

```bash
# 开发环境 - 运行 API 服务（支持热重载）
uv run python run_api.py

# 生产环境 - 运行 API 服务（多进程）
uv run python run_api_prod.py

# 运行图片任务处理（定时任务）
uv run python run_image_task.py

# 手动执行一次图片任务
uv run python run_image_task_once.py

# 执行历史图片任务处理
uv run python run_history_image_task.py --start-date 2024-01-01 --end-date 2024-01-31
# 或者指定处理天数
uv run python run_history_image_task.py --start-date 2024-01-01 --days 30

# 测试图片任务功能
uv run python test_image_task.py
```

**注意**：
- 开发环境使用 `run_api.py`，支持代码热重载
- 生产环境使用 `run_api_prod.py`，使用多进程提高性能
- API 服务启动后可通过 http://localhost:8000/docs 访问 API 文档
- 历史图片任务用于处理指定日期范围内的历史数据，支持两种参数方式：
  - `--start-date` 和 `--end-date`：指定开始和结束日期
  - `--start-date` 和 `--days`：指定开始日期和处理天数

## 项目结构

- `config/` - 配置文件
  - `database.py` - 数据库配置
  - `config.py` - 应用配置
- `data_model/` - 数据模型
  - `model_entity.py` - 数据库实体
  - `model_vo.py` - 视图对象
  - `model_dto.py` - 数据传输对象
- `api/` - API 接口
- `image_task/` - 图片处理任务
- `prediction/` - 预测模型
- `util/` - 工具类

## 环境变量说明

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `DB_HOST` | 数据库主机 | localhost |
| `DB_PORT` | 数据库端口 | 5432 |
| `DB_USERNAME` | 数据库用户名 | postgres |
| `DB_PASSWORD` | 数据库密码 | password |
| `DB_NAME` | 数据库名称 | blue_algae_db |
| `FLY_SRC_IMAGES_DIR` | 图片存储目录 | ./images/src |
| `IMG_URL_PREFIX` | 图片URL前缀 | http://localhost:8000/images |
| `IMG_TYPE_MODEL_RESULT` | 模型结果类型 | model_result |
