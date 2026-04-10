#!/bin/bash
# 方法2：导出环境文件 + 下载包到本地目录

# 步骤1：在有网络的机器上创建并导出环境
echo "步骤1：创建环境..."
conda create -n gf-preprocess -c conda-forge py6s gdal numpy pandas scipy tqdm -y

echo "步骤2：导出环境文件..."
conda env export -n gf-preprocess > environment.yml

# 步骤3：创建本地包目录
echo "步骤3：创建本地包目录..."
mkdir -p conda-packages

# 步骤4：下载所有包到本地（但不安装）
echo "步骤4：下载包到本地..."
conda create -n gf-preprocess-download -c conda-forge --download-only \
    --prefix ./conda-packages py6s gdal numpy pandas scipy tqdm -y

# 或者使用 conda install --download-only
# conda install -c conda-forge --download-only --prefix ./conda-packages py6s gdal

echo "完成！"
echo "1. 将 environment.yml 和 conda-packages/ 目录复制到离线机器"
echo "2. 在离线机器上："
echo "   conda env create -f environment.yml --offline --channel file://$(pwd)/conda-packages"
