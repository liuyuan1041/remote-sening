#!/bin/bash
# 使用 conda-pack 导出 gf-preprocess 环境为离线包
# 在有网络的机器上运行，生成 gf-preprocess-offline.tar.gz

set -e
ENV_NAME="${1:-gf-preprocess}"
OUTPUT_FILE="${2:-gf-preprocess-offline.tar.gz}"

echo "[1/3] 检查环境 ${ENV_NAME} 是否存在..."
conda run -n "$ENV_NAME" python -c "import sys; print(sys.version)" || {
  echo "错误: 环境 $ENV_NAME 不存在，请先创建: conda env create -f environment.yml"
  exit 1
}

echo "[2/3] 安装 conda-pack（若未安装）..."
conda install -n base -c conda-forge conda-pack -y

echo "[3/3] 打包环境到 ${OUTPUT_FILE}..."
conda pack -n "$ENV_NAME" -o "$OUTPUT_FILE"

echo ""
echo "完成！将 ${OUTPUT_FILE} 拷贝到离线机器后执行："
echo "  mkdir -p gf-preprocess-offline && cd gf-preprocess-offline"
echo "  tar -xzf /path/to/${OUTPUT_FILE}"
echo "  source bin/activate"
echo "  conda-unpack"
