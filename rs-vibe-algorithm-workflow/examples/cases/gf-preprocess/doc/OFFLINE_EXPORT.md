# 离线导出配置指南

在有网络的机器上导出环境或配置，以便在离线机器上使用。

---

## 方式一：导出 environment.yml（仅配置，体积小）

只导出**依赖列表**，离线机需能访问 conda 包缓存或已提前下载好的包。

### 1. 导出当前环境的精确配置（可选）

```bash
conda activate gf-preprocess
conda env export > environment_export.yml          # 含完整版本号、build，严格复现
conda env export --no-builds > environment_nobuild.yml  # 不含 build，跨平台更友好
```

项目里已有 `environment.yml`，一般**无需再导**；若希望和当前环境完全一致，可导出 `environment_export.yml` 备份。

### 2. 在离线机上用 yml 创建环境

```bash
# 若离线机已有 conda 且已有包缓存或本地 channel
conda env create -f environment.yml
# 或
conda env create -f environment_export.yml --offline
```

---

## 方式二：conda-pack 打包整个环境（推荐，真正离线）

把当前环境**连同 Python、所有库和 6S 可执行文件**打成一个 tar.gz，离线机解压即用，无需 conda。

### 在有网络的机器上

```bash
# 1. 确保 gf-preprocess 环境已装好
conda activate gf-preprocess

# 2. 安装 conda-pack
conda install -c conda-forge conda-pack -y

# 3. 打包（环境名、输出文件名可按需改）
conda pack -n gf-preprocess -o gf-preprocess-offline.tar.gz
```

生成 `gf-preprocess-offline.tar.gz`（约 1～2GB），拷贝到离线机。

### 在离线机上

```bash
# 1. 解压
mkdir -p gf-preprocess-offline
cd gf-preprocess-offline
tar -xzf /path/to/gf-preprocess-offline.tar.gz

# 2. 激活
source bin/activate

# 3. 解包（必须执行一次，修复路径）
conda-unpack

# 4. 验证
python -c "from Py6S import SixS; from osgeo import gdal; print('OK')"
```

**注意**：打包环境与目标机需**同系统**（如都是 Linux 或都是 Windows）。

---

## 方式三：导出环境 + 下载包（供离线 conda 安装）

适合离线机已装 conda，希望用 `conda install` 从本地包安装。

### 在有网络的机器上

```bash
conda activate gf-preprocess

# 1. 导出环境
conda env export > environment_export.yml

# 2. 在空目录下载所有包（不安装）
mkdir -p conda-pkgs-offline
conda list -n gf-preprocess --export > requirements.txt
conda create -n gf-preprocess --download-only -c conda-forge --prefix ./conda-pkgs-offline python=3.11 gdal rasterio py6s numpy scipy pandas opencv psutil tqdm openpyxl -y
# 若上面失败，可先 conda env export --from-history，再按导出的包逐批 download
```

将 `environment_export.yml` 和 `conda-pkgs-offline/` 拷贝到离线机，在离线机上配置本地 channel 后用 `conda env create -f environment_export.yml --offline`（具体路径需按 conda 文档配置）。

---

## 快速对照

| 方式           | 产物               | 体积   | 离线机要求           |
|----------------|--------------------|--------|----------------------|
| 仅 yml         | environment.yml    | 很小   | conda + 可用包源/缓存 |
| conda-pack     | .tar.gz            | 1～2GB | 仅需 tar + 同系统     |
| 导出 + 下载包  | yml + 包目录       | 较大   | conda + 本地 channel  |

**推荐**：离线机不能联网且无 conda 时，用 **方式二（conda-pack）** 最省事。
