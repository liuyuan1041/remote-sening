import subprocess
import json
import logging
import os
import tempfile
import contextlib
import numpy as np
from osgeo import gdal
from env_activate import CONDA_GDENV

env = CONDA_GDENV

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

@contextlib.contextmanager
def _temp_tif_path(suffix='.tif'):
    """创建临时 TIF 路径，退出 with 时自动删除文件。"""
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    try:
        yield path
    finally:
        if os.path.exists(path):
            os.remove(path)

def shell_cmd(cmd, capture_output=True):
    logger.info(f'exec {cmd}')
    process = subprocess.run(['/bin/bash', '-c', cmd], capture_output=capture_output, text=True)
    return process

def calculate_std_scale(mean, std):
    std = std * 2
    return round(mean - std, 3), round(mean + std, 3)


def std_color_balance(src_file, dst_file):
    # 标准差拉伸
    cmd = f'{env} gdalinfo -approx_stats -json {src_file}'
    process = shell_cmd(cmd)
    stats = json.loads(process.stdout)
    bands_stats = stats['bands']

    stats = list()
    for i in range(0, 3):
        band_stat = bands_stats[i]
        src_min, src_max, mean, std = band_stat['minimum'], band_stat['maximum'], band_stat['mean'], band_stat['stdDev']
        dst_min, dst_max =  calculate_std_scale(mean, std)
        logger.info(f'statistic info of band {i+1} src_min:{src_min}, src_max:{src_max}, mean:{mean}, std:{std}, dst_min:{dst_min}, dst_max:{dst_max}')
        stats.append({
            'dst_min': dst_min,
            'dst_max': dst_max
        })
    cmd = f"{env} gdal_translate -ot Byte -scale_1 {stats[0]['dst_min']} {stats[0]['dst_max']} -scale_2 {stats[1]['dst_min']} {stats[1]['dst_max']} -scale_3 {stats[2]['dst_min']} {stats[2]['dst_max']} {src_file} {dst_file}"
    process = shell_cmd(cmd)
    return process.returncode == 0


def percentile_stats(tif_path, p=2):
    ds = gdal.Open(tif_path)
    if ds is None:
        logger.error('Failed to open downsampled file')
        return False
    stats = []
    for i in range(1, 4):  # bands 1, 2, 3
        band = ds.GetRasterBand(i)
        arr = band.ReadAsArray()
        nodata = band.GetNoDataValue()
        valid = np.isfinite(arr)
        if nodata is not None:
            valid &= (arr != nodata)
        if np.any(valid):
            p2, p98 = np.percentile(arr[valid], [p, 100-p])
        else:
            p2, p98 = 0.0, 255.0
        logger.info(f'statistic info of band {i} percentile {p}%:{p2}, {100-p}%:{p98}')
        stats.append({'dst_min': round(float(p2), 3), 'dst_max': round(float(p98), 3)})
    ds = None
    return stats

def percent_color_balance(src_file, dst_file):
   
    with _temp_tif_path() as tmp_downsampled:
         # 1. 使用 gdal_translate 进行 10% 的下采样
        cmd = f'{env} gdal_translate -outsize 10% 10% {src_file} {tmp_downsampled}'
        process = shell_cmd(cmd)
        if process.returncode != 0:
            return False

        # 2. 使用 numpy 的 percentile 进行 2% 和 98% 的统计
        stats = percentile_stats(tmp_downsampled, p=0.5)

        # 3. 使用统计结果对原图进行拉伸
        cmd = f"{env} gdal_translate -ot Byte -scale_1 {stats[0]['dst_min']} {stats[0]['dst_max']} -scale_2 {stats[1]['dst_min']} {stats[1]['dst_max']} -scale_3 {stats[2]['dst_min']} {stats[2]['dst_max']} {src_file} {dst_file}"
        process = shell_cmd(cmd)
        return process.returncode == 0


def color_balance(src_file, dst_file, method='std'):
    with _temp_tif_path() as tmp_rgba_tif:
        cmd = f'{env} gdalwarp {src_file} {tmp_rgba_tif} -dstalpha'
        shell_cmd(cmd)
        if method == 'std':
            return std_color_balance(tmp_rgba_tif, dst_file)
        elif method == 'percent':
            return percent_color_balance(tmp_rgba_tif, dst_file)
        else:
            raise ValueError(f'Invalid method: {method}')

if __name__=='__main__':
    color_balance('registered.tif', 'test.tif', method='percent')