import glob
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


def gdal_mosaic(input_paths, output_path):
    with _temp_tif_path(suffix='.vrt') as vrt_path:
        cmd = f'{env} gdalbuildvrt {vrt_path} {" ".join(input_paths)}'
        shell_cmd(cmd)

        cmd = f'{env}  gdalwarp -overwrite {vrt_path} {output_path}'
        shell_cmd(cmd)


if __name__ == '__main__':
    input_paths = glob.glob('/home/dataset/shanghai/pre-process-set/lf/output/20260227_2/*_color_balanced.tif')
    output_path = 'mosaic.tif'
    gdal_mosaic(input_paths, output_path)
    print(f'mosaic done: {output_path}')