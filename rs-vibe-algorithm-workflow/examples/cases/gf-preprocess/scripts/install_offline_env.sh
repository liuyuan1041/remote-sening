#!/bin/bash
# 在离线机器上安装环境的脚本

# 方法1：使用 conda-pack 打包的环境
# ============================================
if [ -f "gf-preprocess-offline.tar.gz" ]; then
    echo "使用方法1：解压 conda-pack 打包的环境..."
    mkdir -p gf-preprocess-offline
    cd gf-preprocess-offline
    tar -xzf ../gf-preprocess-offline.tar.gz
    source bin/activate
    conda-unpack
    echo "环境已激活！使用 'source bin/activate' 激活环境"
    exit 0
fi

# 方法2：使用本地包目录
# ============================================
if [ -d "conda-packages" ] && [ -f "environment.yml" ]; then
    echo "使用方法2：从本地包安装..."
    # 注意：需要将 conda-packages 目录转换为 conda 可识别的格式
    # 这通常需要手动配置 channel
    echo "警告：此方法可能需要额外配置"
    echo "建议使用 conda-pack 方法（方法1）"
    exit 1
fi

echo "错误：未找到离线安装文件"
echo "请先在有网络的机器上运行 create_offline_env.sh"
