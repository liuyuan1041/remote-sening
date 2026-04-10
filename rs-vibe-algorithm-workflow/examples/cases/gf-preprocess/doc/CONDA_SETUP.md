# Conda 环境配置指南

## 依赖分析

### 从 `20260202-影像预处理.py` 提取的依赖：
- **标准库**：os, re, glob, random, shutil, tempfile, math, gc, xml.etree.ElementTree, datetime
- **numpy** - 数值计算
- **opencv-python (cv2)** - 图像处理
- **rasterio** - 地理空间栅格数据处理
- **psutil** - 系统进程和系统利用率
- **gdal (osgeo)** - 地理空间数据抽象库
- **loguru** - 日志记录
- **scipy** - 科学计算（ndimage）

### 从 `atmosphere_corrector.py` 提取的依赖：
- **标准库**：os, glob, xml.dom.minidom, traceback, math
- **numpy** - 数值计算
- **pandas** - 数据分析
- **gdal (osgeo)** - 地理空间数据抽象库
- **Py6S** - 6S 大气校正模型（需要可执行文件）
- **tqdm** - 进度条
- **scipy** - 科学计算（interp1d）

## 安装方法

### 方法1：使用 environment.yml（推荐）

```bash
# 创建环境
conda env create -f environment.yml

# 激活环境
conda activate gf-preprocess

# 验证安装
python -c "from Py6S import SixS; print('✓ Py6S 安装成功')"
python -c "from osgeo import gdal; print('✓ GDAL 安装成功')"
python -c "import rasterio; print('✓ Rasterio 安装成功')"
python -c "import cv2; print('✓ OpenCV 安装成功')"
```

### 方法2：手动安装

```bash
# 创建环境
conda create -n gf-preprocess python=3.10 -y

# 激活环境
conda activate gf-preprocess

# 安装必须用 conda 安装的包（包含可执行文件）
conda install -c conda-forge \
    gdal \
    rasterio \
    py6s \
    -y

# 安装其他科学计算库
conda install -c conda-forge \
    numpy \
    scipy \
    pandas \
    opencv \
    psutil \
    tqdm \
    loguru \
    -y
```

### 方法3：使用 pip（不推荐，但可行）

```bash
# 注意：Py6S 和 GDAL 最好用 conda 安装
# 如果必须用 pip，需要单独处理 6S 可执行文件

# 先安装 conda 包
conda install -c conda-forge gdal py6s -y

# 再用 pip 安装其他依赖
pip install -r requirements.txt
```

## 重要说明

### 必须用 conda 安装的包：

1. **gdal** - 包含 C/C++ 库和可执行文件
2. **py6s** - 包含 6S 可执行文件（必须！）
3. **rasterio** - 依赖 GDAL，最好用 conda 安装

### 可以用 pip 安装的包：

- numpy, scipy, pandas
- opencv-python
- psutil, tqdm, loguru

## 验证安装

运行以下脚本验证所有依赖：

```python
import sys

dependencies = {
    'numpy': 'np',
    'pandas': 'pd',
    'scipy': 'scipy',
    'cv2': 'cv2',
    'rasterio': 'rasterio',
    'osgeo.gdal': 'gdal',
    'Py6S': 'Py6S',
    'psutil': 'psutil',
    'tqdm': 'tqdm',
    'loguru': 'logger',
}

print("检查依赖安装状态：")
print("=" * 50)

all_ok = True
for module_name, import_name in dependencies.items():
    try:
        if module_name == 'osgeo.gdal':
            from osgeo import gdal
            print(f"✓ {module_name:20s} - 版本: {gdal.__version__}")
        elif module_name == 'Py6S':
            from Py6S import SixS
            s = SixS()
            print(f"✓ {module_name:20s} - 已安装（包含 6S 可执行文件）")
        elif module_name == 'loguru':
            import loguru
            print(f"✓ {module_name:20s} - 已安装")
        else:
            mod = __import__(import_name)
            version = getattr(mod, '__version__', '未知')
            print(f"✓ {module_name:20s} - 版本: {version}")
    except ImportError as e:
        print(f"✗ {module_name:20s} - 未安装: {e}")
        all_ok = False

print("=" * 50)
if all_ok:
    print("✓ 所有依赖已正确安装！")
else:
    print("✗ 部分依赖未安装，请检查上述错误")
    sys.exit(1)
```

## 离线安装

如果需要离线安装，参考 `OFFLINE_INSTALL.md` 文件。
