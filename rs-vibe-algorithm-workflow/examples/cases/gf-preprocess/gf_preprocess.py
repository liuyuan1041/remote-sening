# -*- coding: utf-8 -*-
import os
import glob
import random
import shutil
import math
import numpy as np
import cv2
import rasterio
import psutil
import gc
from rasterio.enums import Resampling
from rasterio.warp import (
    reproject,
    Resampling as WarpResampling
)
from rasterio.windows import Window
from rasterio.transform import from_gcps, from_bounds
from rasterio.control import GroundControlPoint
from rasterio.merge import merge
from osgeo import gdal
import logging
import xml.etree.ElementTree as ET
from datetime import datetime
import pandas as pd
from Py6S import AeroProfile, AtmosProfile, SixS, AtmosCorr, Wavelength, Geometry
from scipy.interpolate import interp1d
import traceback
import xml.dom.minidom
import subprocess
import sys
from numba import njit, prange
from affine import Affine
from color_balance import color_balance
from env_activate import REFRENCE_BASE_DIR
from mosaic import gdal_mosaic

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger(__name__)

def shell_command(command):
    logger.info(f'exec {command}')
    result = subprocess.run(command, shell=True, capture_output=True, text=True)
    return result.returncode == 0


# GDAL 配置
gdal.UseExceptions()
gdal.SetConfigOption("CPL_DEBUG", "OFF")
gdal.PushErrorHandler("CPLQuietErrorHandler")

# NumPy 配置
np.seterr(divide="ignore", invalid="ignore")


# ==================== 辐射定标参数配置 (硬编码) ====================
# 数据来源: 中国资源卫星应用中心 (https://www.cresda.com/)
# 格式: [PAN, Band1(Blue), Band2(Green), Band3(Red), Band4(NIR)]

GF1_PMS1_CALIBRATION = {
    2025: {
        "gains": [0.1302, 0.1496, 0.1257, 0.1262, 0.1207],
        "offsets": [0.0, 0.0, 0.0, 0.0, 0.0],
    },
}

GF1_PMS2_CALIBRATION = {
    2025: {
        "gains": [0.1432, 0.1521, 0.1355, 0.1308, 0.1298],
        "offsets": [0.0, 0.0, 0.0, 0.0, 0.0],
    },
}

GF1B_PMS_CALIBRATION = {
    2025: {
        "gains": [0.0645, 0.0692, 0.0540, 0.0526, 0.0478],
        "offsets": [0.0, 0.0, 0.0, 0.0, 0.0],
    },
}

GF1C_PMS_CALIBRATION = {
    2025: {
        "gains": [0.0659, 0.0734, 0.0590, 0.0554, 0.0509],
        "offsets": [0.0, 0.0, 0.0, 0.0, 0.0],
    },
}

GF1D_PMS_CALIBRATION = {
    2025: {
        "gains": [0.0651, 0.0695, 0.0556, 0.0531, 0.0494],
        "offsets": [0.0, 0.0, 0.0, 0.0, 0.0],
    },
}

GF6_PMS_CALIBRATION = {
    2025: {
        "gains": [0.0496, 0.0790, 0.0599, 0.0471, 0.0301],
        "offsets": [0.0, 0.0, 0.0, 0.0, 0.0],
    },
}

CALIBRATION_PARAMS = {
    "GF1_PMS1": GF1_PMS1_CALIBRATION,
    "GF1_PMS2": GF1_PMS2_CALIBRATION,
    "GF1B_PMS": GF1B_PMS_CALIBRATION,
    "GF1C_PMS": GF1C_PMS_CALIBRATION,
    "GF1D_PMS": GF1D_PMS_CALIBRATION,
    "GF6_PMS": GF6_PMS_CALIBRATION,
}

SOLAR_IRRADIANCE = {
    "GF1_PMS1": {"PAN": 1361.73, "MSS": [1944.68, 1854.10, 1536.67, 1071.89]},
    "GF1_PMS2": {"PAN": 1366.32, "MSS": [1945.03, 1853.83, 1537.69, 1073.09]},
    "GF1B_PMS": {"PAN": 1361.73, "MSS": [1944.68, 1854.10, 1536.67, 1071.89]},
    "GF1C_PMS": {"PAN": 1373.44, "MSS": [1931.27, 1848.81, 1528.32, 1053.66]},
    "GF1D_PMS": {"PAN": 1384.91, "MSS": [1935.13, 1850.02, 1549.58, 1066.63]},
    "GF6_PMS": {"PAN": 1489.95, "MSS": [1945.34, 1831.29, 1551.86, 1082.02]},
}

# ==================== 6S大气校正配置 ====================
"""
该路径必须自己配置调整
"""
SRF_DEFAULT_DIR = os.path.join(REFRENCE_BASE_DIR, '光谱响应函数')

# AOD预设
AOD_PRESETS = {'CLEAR': 0.1, 'MODERATE': 0.25, 'TURBID': 0.8}
DEFAULT_AOD = AOD_PRESETS['MODERATE']
AERO_PROFILE = AeroProfile.PredefinedType(AeroProfile.Continental)

# 深蓝算法参数
ANGSTROM_ALPHA = 1.0  # 大陆型气溶胶Angstrom指数（0.8-1.2可调），用于AOD波长转换
ANGSTROM_BETA = 0.01  # Angstrom公式β值，气溶胶光学厚度计算参数
DARK_TARGET_NDVI_THRESH = 0.3   # 植被暗像元NDVI阈值（放宽至0.3），用于识别植被暗像元
DARK_TARGET_BLUE_REF_THRESH = 0.1  # 暗像元蓝波段反射率阈值，用于暗像元提取
DARK_TARGET_RED_REF_THRESH = 0.1  # 暗像元红波段反射率阈值
DARK_TARGET_NDWI_THRESH = -0.1  # 水体暗像元NDWI阈值，用于识别水体暗像元
MIN_VALID_DARK_PIXELS = 50  # 最小有效暗像元数量，低于此值则AOD反演失败
GLOBAL_DARK_PIXEL_PERCENT = 8  # 全局暗像元百分比阈值（取蓝波段最低8%的像素）
GLOBAL_DARK_BLUE_LOWER = 0.005  # 全局暗像元蓝波段最低反射率
REFLECTANCE_CLIP_MAX = 1.0  # 反射率最大裁剪值，防止异常高值
AOD_MIN_THRESH = 1e-3  # AOD最小阈值，反演低于此值时使用默认值
AEROSOL_SIGNAL_OFFSET = 0.002  # 气溶胶信号偏移量，用于气溶胶贡献计算

BAND_WAVELENGTH_MAP = {1: 0.48, 2: 0.56, 3: 0.65, 4: 0.83}
SRF_FILE_MAP = {
    'GF1_PMS1': 'GF-1PMScameraA.xlsx', 'GF1_PMS2': 'GF-1PMScameraB.xlsx',
    'GF1B_PMS': 'GF-1B.xlsx', 'GF1C_PMS': 'GF-1C.xlsx',
    'GF1D_PMS': 'GF-1D.xlsx', 'GF6_PMS':  'GF-6PMS.xlsx'
}
BAND_COL_MAP = {1: 'B1', 2: 'B2', 3: 'B3', 4: 'B4'}

# 6S ESUN (保持与辐射定标一致, 用于6S内部计算)
CALIBRATION_DB = {
    'GF1_PMS1': { 'esun': [1361.73, 1944.68, 1854.10, 1536.67, 1071.89] },
    'GF1_PMS2': { 'esun': [1366.32, 1945.03, 1853.83, 1537.69, 1073.09] },
    'GF1B_PMS': { 'esun': [1361.73, 1944.68, 1854.10, 1536.67, 1071.89] },
    'GF1C_PMS': { 'esun': [1373.44, 1931.27, 1848.81, 1528.32, 1053.66] },
    'GF1D_PMS': { 'esun': [1384.91, 1935.13, 1850.02, 1549.58, 1066.63] },
    'GF6_PMS':  { 'esun': [1489.95, 1945.34, 1831.29, 1551.86, 1082.02] }
}


# ==================== 内存检查相关 ====================


def check_memory_available(required_gb=1.0, warning_threshold=0.8):
    """
    检查系统可用内存是否足够

    Parameters:
    -----------
    required_gb: float
        需要的最小内存（GB）
    warning_threshold: float
        内存使用率警告阈值（0-1）

    Returns:
    --------
    tuple: (is_sufficient, available_gb, usage_percent, message)
    """
    try:
        mem = psutil.virtual_memory()
        available_gb = mem.available / (1024**3)
        usage_percent = mem.percent / 100.0

        if available_gb < required_gb:
            return (
                False,
                available_gb,
                usage_percent,
                f"内存不足: 可用 {available_gb:.2f}GB, 需要至少 {required_gb:.2f}GB",
            )

        if usage_percent > warning_threshold:
            logger.warning(
                f"内存使用率较高: {usage_percent*100:.1f}%, 可用: {available_gb:.2f}GB"
            )

        return (True, available_gb, usage_percent, "内存充足")
    except Exception as e:
        logger.warning(f"无法检查内存状态: {e}")
        return (True, -1, -1, "无法检查内存状态")


class MemoryError(Exception):
    """内存不足异常"""

    pass


# ==================== 辐射定标相关函数 ====================


def get_sensor_key(satellite_id, sensor_id):
    """根据卫星ID和传感器ID生成查找键"""
    if satellite_id is None:
        return None

    sat_id = satellite_id.upper().replace("-", "").replace(" ", "")

    if sat_id == "GF1":
        if sensor_id:
            sen_id = sensor_id.upper()
            if "PMS1" in sen_id or sen_id == "PMS1":
                return "GF1_PMS1"
            elif "PMS2" in sen_id or sen_id == "PMS2":
                return "GF1_PMS2"
        return "GF1_PMS1"
    elif sat_id in ["GF1B", "GF1C", "GF1D", "GF6"]:
        return f"{sat_id}_PMS"

    logger.warning(f"未知的卫星/传感器组合: {satellite_id}/{sensor_id}")
    return None


def get_calibration_params_by_year(sensor_key, year):
    """根据传感器类型和年份获取定标参数"""
    if sensor_key not in CALIBRATION_PARAMS:
        logger.warning(f"未找到传感器 {sensor_key} 的定标参数配置")
        return None

    calib_data = CALIBRATION_PARAMS[sensor_key]

    if year in calib_data:
        logger.info(f"使用 {sensor_key} {year}年 的定标参数")
        return calib_data[year]

    available_years = sorted(calib_data.keys())
    if not available_years:
        return None

    closest_year = min(available_years, key=lambda y: (abs(y - year), -y))
    logger.warning(
        f"未找到 {sensor_key} {year}年 的定标参数，使用最近年份 {closest_year}年 的参数"
    )
    return calib_data[closest_year]


def get_solar_irradiance(satellite_id, sensor_id, is_pan=False):
    """获取对应卫星和传感器的太阳辐照度"""
    key = get_sensor_key(satellite_id, sensor_id)

    if key and key in SOLAR_IRRADIANCE:
        irradiance_data = SOLAR_IRRADIANCE[key]
        if is_pan:
            return irradiance_data["PAN"]
        else:
            return irradiance_data["MSS"]
    else:
        logger.warning(f"未找到太阳辐照度配置: {satellite_id}/{sensor_id}, 使用默认值")
        if is_pan:
            return 1370.0
        else:
            return [1940.0, 1850.0, 1540.0, 1070.0]


def find_xml_file(tiff_path):
    """查找与TIFF文件对应的XML元数据文件"""
    base_path = os.path.splitext(tiff_path)[0]

    possible_xml_paths = [f"{base_path}.xml", f"{base_path}.XML"]

    for xml_path in possible_xml_paths:
        if os.path.exists(xml_path):
            logger.info(f"找到XML元数据文件: {os.path.basename(xml_path)}")
            return xml_path

    logger.warning(f"未找到 {os.path.basename(tiff_path)} 对应的XML元数据文件")
    return None


def is_valid_calibration_value(value):
    """检查定标值是否有效"""
    if value is None:
        return False

    if isinstance(value, str):
        value = value.strip().upper()
        if value in ["", "NULL", "NONE", "NA", "N/A", "NAN"]:
            return False
        try:
            float(value)
            return True
        except ValueError:
            return False

    if isinstance(value, (int, float)):
        return not (math.isnan(value) if isinstance(value, float) else False)

    return False


def parse_calibration_values(text):
    """解析逗号分隔的定标值字符串，处理可能的空值"""
    if not text or not text.strip():
        return None, None

    parts = text.split(",")
    values = []
    valid_flags = []

    for part in parts:
        part = part.strip()
        if is_valid_calibration_value(part):
            values.append(float(part))
            valid_flags.append(True)
        else:
            values.append(None)
            valid_flags.append(False)

    return values, valid_flags


def parse_calibration_xml(xml_path):
    """
    解析XML元数据文件，获取辐射定标参数
    优先使用XML中的值，缺失时使用硬编码的备用参数
    """
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()

        satellite_id_elem = root.find("SatelliteID")
        satellite_id = (
            satellite_id_elem.text.strip()
            if satellite_id_elem is not None and satellite_id_elem.text
            else None
        )

        sensor_id_elem = root.find("SensorID")
        sensor_id = (
            sensor_id_elem.text.strip()
            if sensor_id_elem is not None and sensor_id_elem.text
            else None
        )

        solar_zenith_elem = root.find("SolarZenith")
        solar_zenith = None
        if solar_zenith_elem is not None and solar_zenith_elem.text:
            try:
                solar_zenith = float(solar_zenith_elem.text)
            except ValueError:
                pass

        solar_azimuth_elem = root.find("SolarAzimuth")
        solar_azimuth = None
        if solar_azimuth_elem is not None and solar_azimuth_elem.text:
            try:
                solar_azimuth = float(solar_azimuth_elem.text)
            except ValueError:
                pass

        center_time_elem = root.find("CenterTime")
        image_date = None
        image_year = None
        if center_time_elem is not None and center_time_elem.text:
            image_date = center_time_elem.text.split()[0]
            try:
                image_year = int(image_date.split("-")[0])
            except (ValueError, IndexError):
                image_year = datetime.now().year
        else:
            image_year = datetime.now().year

        logger.info(
            f"卫星: {satellite_id}, 传感器: {sensor_id}, 成像年份: {image_year}"
        )

        sensor_key = get_sensor_key(satellite_id, sensor_id)

        gain = None
        offset = None
        gain_valid_flags = None
        offset_valid_flags = None
        calibration_type = None

        again_elem = root.find("AGain")
        aoffset_elem = root.find("AOffset")

        if again_elem is not None and again_elem.text:
            gain, gain_valid_flags = parse_calibration_values(again_elem.text)
            if aoffset_elem is not None and aoffset_elem.text:
                offset, offset_valid_flags = parse_calibration_values(aoffset_elem.text)
            calibration_type = "AGain/AOffset"

        if gain is None:
            absceof_elem = root.find("AbsCeof")
            if absceof_elem is not None and absceof_elem.text:
                gain, gain_valid_flags = parse_calibration_values(absceof_elem.text)
                calibration_type = "AbsCeof"

        need_backup = False
        backup_params = None

        if gain is None:
            need_backup = True
            logger.warning("XML中未找到定标参数")
        elif gain_valid_flags is not None and not all(gain_valid_flags):
            need_backup = True
            invalid_bands = [
                i + 1 for i, valid in enumerate(gain_valid_flags) if not valid
            ]
            logger.warning(f"XML中定标参数存在无效值，波段: {invalid_bands}")

        if need_backup and sensor_key:
            backup_params = get_calibration_params_by_year(sensor_key, image_year)

        if gain is not None and gain_valid_flags is not None:
            has_invalid = not all(gain_valid_flags)

            if has_invalid:
                if backup_params:
                    logger.info("使用备用参数填补无效值")
                    backup_gains = backup_params["gains"]

                    for i in range(len(gain)):
                        if not gain_valid_flags[i]:
                            if i < len(backup_gains):
                                gain[i] = backup_gains[i]
                                logger.info(f"  波段{i+1} Gain 使用备用值: {gain[i]}")
                            else:
                                gain[i] = backup_gains[-1]
                                logger.info(
                                    f"  波段{i+1} Gain 使用备用值(扩展): {gain[i]}"
                                )
                else:
                    logger.error("XML中存在无效的定标参数值，且无法获取备用参数")
                    gain = [g for g, valid in zip(gain, gain_valid_flags) if valid]
                    if not gain:
                        return None

        if offset is None and gain is not None:
            offset = [0.0] * len(gain)
        elif offset is not None and offset_valid_flags is not None:
            has_invalid_offset = not all(offset_valid_flags)
            if has_invalid_offset:
                if backup_params:
                    backup_offsets = backup_params["offsets"]
                    for i in range(len(offset)):
                        if not offset_valid_flags[i]:
                            if i < len(backup_offsets):
                                offset[i] = backup_offsets[i]
                            else:
                                offset[i] = 0.0
                else:
                    for i in range(len(offset)):
                        if not offset_valid_flags[i]:
                            offset[i] = 0.0

        if gain is None:
            if backup_params:
                logger.info("完全使用备用定标参数")
                gain = backup_params["gains"]
                offset = backup_params["offsets"]
                calibration_type = "Backup"
            else:
                logger.error(f"无法获取定标参数: {xml_path}")
                return None

        result = {
            "satellite_id": satellite_id,
            "sensor_id": sensor_id,
            "sensor_key": sensor_key,
            "gain": gain,
            "offset": offset,
            "solar_zenith": solar_zenith,
            "solar_azimuth": solar_azimuth,
            "image_date": image_date,
            "image_year": image_year,
            "calibration_type": calibration_type,
            "xml_path": xml_path,
        }

        logger.info(f"定标类型: {calibration_type}")
        logger.info(f"增益(Gain): {gain}")
        logger.info(f"偏移(Offset): {offset}")
        if solar_zenith:
            logger.info(f"太阳天顶角: {solar_zenith}°")

        return result

    except Exception as e:
        logger.error(f"解析XML文件失败: {xml_path}, 错误: {e}")
        import traceback

        logger.error(traceback.format_exc())
        return None


def calculate_day_of_year(date_str):
    """计算日序数 (Day of Year)"""
    try:
        date = datetime.strptime(date_str, "%Y-%m-%d")
        return date.timetuple().tm_yday
    except:
        logger.warning(f"无法解析日期: {date_str}, 使用默认值180")
        return 180


def calculate_earth_sun_distance(day_of_year):
    """计算日地距离 (天文单位)"""
    d = 1 - 0.01672 * math.cos(math.radians(0.9856 * (day_of_year - 4)))
    return d


def radiometric_calibration(
    input_path,
    output_path,
    calibration_params,
    is_pan=False,
    output_type="reflectance",
    block_size=4096,
    build_overviews=True,
):
    """执行辐射定标 - 将DN值转换为辐亮度或反射率"""
    logger.info("=" * 60)
    logger.info(f"开始辐射定标处理")
    logger.info(f"输入: {os.path.basename(input_path)}")
    logger.info(f"输出类型: {output_type}")
    logger.info(f"影像类型: {'全色(PAN)' if is_pan else '多光谱(MSS)'}")
    logger.info("=" * 60)

    gain = calibration_params["gain"]
    offset = calibration_params["offset"]
    solar_zenith = calibration_params.get("solar_zenith")
    image_date = calibration_params.get("image_date")
    satellite_id = calibration_params.get("satellite_id")
    sensor_id = calibration_params.get("sensor_id")

    if is_pan:
        gain = [gain[0]] if gain else [0.1]
        offset = [offset[0]] if offset else [0.0]
    else:
        if len(gain) > 1:
            gain = gain[1:] if len(gain) > 4 else gain
        if len(offset) > 1:
            offset = offset[1:] if len(offset) > 4 else offset

    esun = get_solar_irradiance(satellite_id, sensor_id, is_pan)
    if is_pan:
        esun = [esun]
    logger.info(f"太阳辐照度 (ESUN): {esun}")
    logger.info(f"使用的Gain: {gain}")
    logger.info(f"使用的Offset: {offset}")

    if image_date:
        day_of_year = calculate_day_of_year(image_date)
    else:
        day_of_year = 180

    d = calculate_earth_sun_distance(day_of_year)
    d_squared = d * d
    logger.info(f"日序数: {day_of_year}, 日地距离: {d:.6f} AU")

    if solar_zenith is not None:
        cos_theta = math.cos(math.radians(solar_zenith))
    else:
        cos_theta = 1.0
        logger.warning("未找到太阳天顶角，使用默认值 cos(θ)=1.0")
    logger.info(f"太阳天顶角: {solar_zenith}°, cos(θ): {cos_theta:.6f}")

    try:
        with rasterio.open(input_path) as src:
            src_width = src.width
            src_height = src.height
            band_count = src.count
            src_nodata = src.nodata if src.nodata is not None else 0
            src_dtype = src.dtypes[0]
            src_profile = src.profile.copy()

            logger.info(f"影像尺寸: {src_width}x{src_height}, 波段数: {band_count}")
            logger.info(f"输入NoData值: {src_nodata}")
            logger.info(f"输入数据类型: {src_dtype}")

            while len(gain) < band_count:
                gain.append(gain[-1])
            while len(offset) < band_count:
                offset.append(offset[-1])
            while len(esun) < band_count:
                esun.append(esun[-1])

            # 智能选择输出NoData
            if output_type == "reflectance_scaled":
                out_dtype = "uint16"
                # 如果输入是uint16且NoData是65535，继承它
                if src_dtype in ["uint16", "uint32"] and src_nodata in [
                    65535,
                    4294967295,
                ]:
                    out_nodata = src_nodata
                    logger.info(f"输出继承输入NoData: {out_nodata}")
                else:
                    # 否则使用65535（uint16的最大值）
                    out_nodata = 65535
                    logger.info(f"输出使用uint16最大值作为NoData: {out_nodata}")
            else:
                # float32类型，使用负数作为NoData
                out_dtype = "float32"
                out_nodata = -9999.0
                logger.info(f"输出使用float32 NoData: {out_nodata}")

            src_profile.update(
                {
                    "driver": "GTiff",
                    "dtype": out_dtype,
                    "nodata": out_nodata,
                    "compress": "lzw",
                    "predictor": 2 if out_dtype == "uint16" else 3,
                    "tiled": True,
                    "blockxsize": 512,
                    "blockysize": 512,
                    "bigtiff": "IF_SAFER",
                }
            )

            n_blocks_x = (src_width + block_size - 1) // block_size
            n_blocks_y = (src_height + block_size - 1) // block_size
            total_blocks = n_blocks_x * n_blocks_y

            logger.info(f"分块处理: {n_blocks_x}x{n_blocks_y} = {total_blocks} 块")

            # ========== 预计算常量（优化：避免在循环内重复计算）==========
            # 将gain、offset、esun转换为numpy数组，并扩展维度用于广播
            # shape: (band_count, 1, 1) 用于与 (band_count, height, width) 广播
            gain_array = np.array(gain, dtype=np.float32)[:, np.newaxis, np.newaxis]
            offset_array = np.array(offset, dtype=np.float32)[:, np.newaxis, np.newaxis]
            esun_array = np.array(esun, dtype=np.float32)[:, np.newaxis, np.newaxis]
            
            # 预计算常量
            pi_d_squared = math.pi * d_squared
            esun_cos_theta = esun_array * cos_theta
            
            # 根据输出类型预计算缩放因子
            if output_type == "reflectance_scaled":
                scale_factor = 10000.0
                # 预计算clip范围
                if out_nodata == 65535:
                    clip_min, clip_max = 0, 65534
                elif out_nodata == 0:
                    clip_min, clip_max = 1, 65535
                else:
                    clip_min, clip_max = 0, 65535

            with rasterio.open(output_path, "w", **src_profile) as dst:
                block_count = 0

                for by in range(n_blocks_y):
                    for bx in range(n_blocks_x):
                        block_count += 1

                        if block_count % 20 == 1 or block_count == total_blocks:
                            logger.info(f"处理块 {block_count}/{total_blocks}...")

                        col_off = bx * block_size
                        row_off = by * block_size
                        win_width = min(block_size, src_width - col_off)
                        win_height = min(block_size, src_height - row_off)

                        window = Window(col_off, row_off, win_width, win_height)
                        # 读取块数据，shape: (band_count, height, width)
                        data = src.read(window=window).astype(np.float32)

                        # ========== 向量化处理所有波段（优化：一次性处理）==========
                        # 创建有效像素掩码，shape: (band_count, height, width)
                        valid_mask = (data != src_nodata) & (data > 0)
                        
                        # 检查是否有有效像素
                        if not valid_mask.any():
                            # 如果整个块都无效，创建全NoData的输出
                            if output_type == "reflectance_scaled":
                                out_data = np.full_like(data, out_nodata, dtype=np.uint16)
                            else:
                                out_data = np.full_like(data, out_nodata, dtype=np.float32)
                            dst.write(out_data, window=window)
                            continue

                        # 批量计算辐射亮度：radiance = gain * data + offset
                        # 使用广播机制一次性计算所有波段
                        radiance = gain_array * data + offset_array

                        if output_type == "radiance":
                            # 直接使用radiance，根据掩码填充NoData
                            out_data = np.where(valid_mask, radiance, out_nodata).astype(np.float32)
                        else:
                            # 批量计算反射率：reflectance = (π * radiance * d²) / (esun * cos_theta)
                            reflectance = (pi_d_squared * radiance) / esun_cos_theta
                            
                            if output_type == "reflectance_scaled":
                                # 缩放并裁剪
                                scaled = reflectance * scale_factor
                                scaled = np.clip(scaled, clip_min, clip_max)
                                # 使用np.where一次性处理有效值和NoData
                                out_data = np.where(valid_mask, scaled, out_nodata).astype(np.uint16)
                            else:
                                # reflectance类型，裁剪到[0, 1]
                                reflectance = np.clip(reflectance, 0, 1)
                                out_data = np.where(valid_mask, reflectance, out_nodata).astype(np.float32)

                        dst.write(out_data, window=window)

                if build_overviews:
                    logger.info("构建影像金字塔...")
                    dst.build_overviews([2, 4, 8, 16, 32, 64, 128], Resampling.average)
                    dst.update_tags(ns="rio_overview", resampling="average")

        logger.info(f"辐射定标完成: {output_path}")
        logger.info("=" * 60)
        return True

    except Exception as e:
        logger.error(f"辐射定标失败: {e}")
        import traceback

        logger.error(traceback.format_exc())
        return False


# ==================== 粗校正相关函数 ====================


def get_utm_srs(srcfile):
    """根据原始rpc文件进行粗校正,并赋予影像正确的投影信息"""
    try:
        basename = os.path.basename(srcfile)
        parts = basename.split("_")

        lon = 0.0
        lat_char = "N"

        for part in parts:
            if part.startswith("E"):
                lon = float(part[1:])
            elif part.startswith("W"):
                lon = -float(part[1:])
            elif part.startswith("N"):
                lat_char = "N"
            elif part.startswith("S"):
                lat_char = "S"

        zone = int(lon / 6) + 31
        base_epsg = "326" if lat_char == "N" else "327"
        epsg_code = f"{base_epsg}{zone}"

        logger.info(f"自动计算投影: UTM Zone {zone}{lat_char} (EPSG:{epsg_code})")
        return f"EPSG:{epsg_code}"

    except Exception as e:
        logger.warning(f"无法从文件名计算UTM, 回退到WGS84: {e}")
        return "EPSG:4326"


def find_rpb_file(tiff_path):
    """查找与TIFF文件对应的RPB文件"""
    base_path = os.path.splitext(tiff_path)[0]

    possible_rpb_paths = [
        f"{base_path}.rpb",
        f"{base_path}.RPB",
        f"{base_path}_rpc.txt",
        f"{base_path}_RPC.txt",
        f"{base_path}.rpc",
        f"{base_path}.RPC",
    ]

    for rpb_path in possible_rpb_paths:
        if os.path.exists(rpb_path):
            return rpb_path

    return None


def scan_single_folder(folder_path):
    """扫描单个文件夹,查找PAN和MSS、TIFF文件及其对应的RPB文件和XML文件"""
    tiff_extensions = ["*.tiff", "*.tif"]

    tiff_files = []
    for ext in tiff_extensions:
        tiff_files.extend(glob.glob(os.path.join(folder_path, ext)))

    tiff_files = list(set(tiff_files))

    scene_data = {"PAN": None, "MSS": None}

    for tiff_path in tiff_files:
        basename = os.path.basename(tiff_path)
        basename_upper = basename.upper()

        if "PAN" in basename_upper:
            image_type = "PAN"
        elif "MSS" in basename_upper or "MUX" in basename_upper:
            image_type = "MSS"
        else:
            continue

        rpb_path = find_rpb_file(tiff_path)

        if not rpb_path:
            logger.warning(f"未找到 {tiff_path} 对应的RPB文件,跳过")
            continue

        xml_path = find_xml_file(tiff_path)

        scene_data[image_type] = {
            "tiff": tiff_path,
            "rpb": rpb_path,
            "xml": xml_path,
        }

        logger.info(f"找到 {image_type}: {basename}")
        logger.info(f"对应RPB: {os.path.basename(rpb_path)}")
        if xml_path:
            logger.info(f"对应XML: {os.path.basename(xml_path)}")

    return scene_data


def scan_input_directory(input_dir):
    """扫描输入目录,查找所有包含PAN和MSS的子文件夹"""
    scenes = {}

    subdirs = [
        d for d in os.listdir(input_dir) if os.path.isdir(os.path.join(input_dir, d))
    ]

    if not subdirs:
        logger.info("未找到子文件夹,尝试扫描当前目录...")
        scene_data = scan_single_folder(input_dir)
        if scene_data.get("PAN") and scene_data.get("MSS"):
            scene_id = os.path.basename(input_dir)
            scenes[scene_id] = scene_data
    else:
        for subdir in subdirs:
            subdir_path = os.path.join(input_dir, subdir)
            logger.info(f"扫描子文件夹: {subdir}")

            scene_data = scan_single_folder(subdir_path)

            if scene_data.get("PAN") and scene_data.get("MSS"):
                scenes[subdir] = scene_data
                logger.info(f"找到完整场景: {subdir}")
            else:
                missing = []
                if not scene_data.get("PAN"):
                    missing.append("PAN")
                if not scene_data.get("MSS"):
                    missing.append("MSS")
                logger.warning(f"场景不完整,缺少: {', '.join(missing)}")

    return scenes


def get_source_nodata(srcfile):
    """获取源文件的NoData值，检测数据类型，智能判断NoData"""
    ds = gdal.Open(srcfile, gdal.GA_ReadOnly)
    if ds is None:
        logger.error(f"无法打开文件: {srcfile}")
        return 0

    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()

    # 获取数据类型
    dtype = band.DataType
    dtype_name = gdal.GetDataTypeName(dtype)

    width = ds.RasterXSize
    height = ds.RasterYSize
    band_count = ds.RasterCount

    logger.info(f"源文件信息: {os.path.basename(srcfile)}")
    logger.info(
        f"  尺寸: {width}x{height}, 波段数: {band_count}, 数据类型: {dtype_name}"
    )

    # 如果已有NoData设置，直接使用
    if nodata is not None:
        logger.info(f"  NoData值: {nodata} (来自文件元数据)")
        ds = None
        return nodata

    logger.warning(f"  文件未设置NoData值，进行智能检测...")

    # 智能检测边缘0值
    try:
        top_edge = band.ReadAsArray(0, 0, width, 1)
        bottom_edge = band.ReadAsArray(0, height - 1, width, 1)
        left_edge = band.ReadAsArray(0, 0, 1, height)
        right_edge = band.ReadAsArray(width - 1, 0, 1, height)

        edges = np.concatenate(
            [
                top_edge.flatten(),
                bottom_edge.flatten(),
                left_edge.flatten(),
                right_edge.flatten(),
            ]
        )

        zero_ratio = np.sum(edges == 0) / len(edges)
        logger.info(f"  边缘0值占比: {zero_ratio*100:.2f}%")

        # 根据数据类型选择合适的NoData值
        if zero_ratio > 0.3:
            # 边缘有大量0值，需要设置NoData
            if dtype == gdal.GDT_Byte:
                # Byte类型(0-255): 使用255作为NoData
                default_nodata = 255
                logger.info(f"  检测到边缘大量0值，数据类型为Byte，使用NoData=255")
            elif dtype == gdal.GDT_UInt16:
                # UInt16: 使用最大值65535作为NoData
                default_nodata = 65535
                logger.info(f"  检测到边缘大量0值，数据类型为UInt16，使用NoData=65535")
            elif dtype == gdal.GDT_UInt32:
                # UInt32: 使用最大值作为NoData
                default_nodata = 4294967295
                logger.info(
                    f"  检测到边缘大量0值，数据类型为UInt32，使用NoData=4294967295"
                )
            elif dtype in [gdal.GDT_Int16, gdal.GDT_Int32]:
                # 有符号整数: 使用-9999
                default_nodata = -9999
                logger.info(f"  检测到边缘大量0值，数据类型为Int，使用NoData=-9999")
            elif dtype in [gdal.GDT_Float32, gdal.GDT_Float64]:
                # 浮点数: 使用-9999.0
                default_nodata = -9999.0
                logger.info(f"  检测到边缘大量0值，数据类型为Float，使用NoData=-9999.0")
            else:
                # 其他类型: 默认使用0（兼容旧逻辑）
                default_nodata = 0
                logger.warning(f"  未知数据类型，使用NoData=0（可能导致冲突）")

            ds = None
            return default_nodata

    except Exception as e:
        logger.warning(f"  边缘检测失败: {e}")

    # 没有检测到边缘0值，根据数据类型选择默认值
    if dtype == gdal.GDT_Byte:
        default_nodata = 0
    elif dtype in [gdal.GDT_UInt16, gdal.GDT_UInt32]:
        # 无符号整数默认不设置NoData
        default_nodata = None
        logger.info(f"  未检测到边缘0值，数据类型为无符号整数，不设置NoData")
    elif dtype in [gdal.GDT_Int16, gdal.GDT_Int32]:
        default_nodata = -9999
    else:
        default_nodata = -9999.0

    if default_nodata is not None:
        logger.info(f"  根据数据类型({dtype_name})，使用NoData={default_nodata}")

    ds = None
    return default_nodata


def rpc_ortho_auto(srcfile, dem_path, dstfile, pixel_size=None, use_utm=False):
    """RPC正射校正"""
    if use_utm:
        target_coords = get_utm_srs(srcfile)
    else:
        target_coords = "EPSG:4326"

    # 获取NoData值（get_source_nodata已包含智能检测）
    src_nodata = get_source_nodata(srcfile)

    # 处理None的情况
    if src_nodata is None:
        # 不设置NoData
        warp_options = gdal.WarpOptions(
            format="GTiff",
            dstSRS=target_coords,
            rpc=True,
            transformerOptions=[f"RPC_DEM={dem_path}", "RPC_DEM_MISSING_VALUE=0"],
            xRes=pixel_size,
            yRes=pixel_size,
            resampleAlg=gdal.GRA_Cubic,
            creationOptions=[
                "COMPRESS=LZW",
                "PREDICTOR=2",
                "BIGTIFF=IF_SAFER",
                "TILED=YES",
                "NUM_THREADS=ALL_CPUS",
            ],
            multithread=True,
            warpOptions=["NUM_THREADS=ALL_CPUS"],
        )
        logger.info(f"开始校正: {os.path.basename(srcfile)}")
        logger.info(f"目标投影: {target_coords}")
        logger.info(f"使用DEM: {os.path.basename(dem_path)}")
        logger.info(f"NoData值: 未设置")
    else:
        # 设置NoData
        warp_options = gdal.WarpOptions(
            format="GTiff",
            dstSRS=target_coords,
            rpc=True,
            transformerOptions=[f"RPC_DEM={dem_path}", "RPC_DEM_MISSING_VALUE=0"],
            xRes=pixel_size,
            yRes=pixel_size,
            resampleAlg=gdal.GRA_Cubic,
            creationOptions=[
                "COMPRESS=LZW",
                "PREDICTOR=2",
                "BIGTIFF=IF_SAFER",
                "TILED=YES",
                "NUM_THREADS=ALL_CPUS",
            ],
            srcNodata=src_nodata,
            dstNodata=src_nodata,
            multithread=True,
            warpOptions=["NUM_THREADS=ALL_CPUS", "INIT_DEST=NO_DATA"],
        )
        logger.info(f"开始校正: {os.path.basename(srcfile)}")
        logger.info(f"目标投影: {target_coords}")
        logger.info(f"使用DEM: {os.path.basename(dem_path)}")
        logger.info(f"NoData值: {src_nodata}")

    try:
        dst_ds = gdal.Warp(dstfile, srcfile, options=warp_options)

        if dst_ds is not None:
            # 只有设置了NoData才写入
            if src_nodata is not None:
                for i in range(1, dst_ds.RasterCount + 1):
                    band = dst_ds.GetRasterBand(i)
                    band.SetNoDataValue(src_nodata)

            dst_ds.FlushCache()
            dst_ds = None

            logger.info(f"校正成功: {dstfile}")
            return True
        else:
            logger.error("校正失败")
            return False

    except Exception as e:
        logger.error(f"校正发生错误: {e}")
        return False


# ==================== 融合相关函数 ====================


# ======================== NNDiffuse Numba 加速核心 ========================


@njit(cache=True)
def _calc_spectral_angle_cosine(vec1, vec2):
    """计算两个光谱向量的余弦相似度"""
    dot_val = 0.0
    mag1 = 0.0
    mag2 = 0.0
    for i in range(vec1.shape[0]):
        dot_val += vec1[i] * vec2[i]
        mag1 += vec1[i] * vec1[i]
        mag2 += vec2[i] * vec2[i]
    mag1 = math.sqrt(mag1)
    mag2 = math.sqrt(mag2)
    if mag1 == 0.0 or mag2 == 0.0:
        return 0.0
    return dot_val / (mag1 * mag2)


@njit(cache=True)
def _calc_tvector(PAN, msi, gsd):
    """
    计算 T 向量 (PAN 与 MSI 之间的回归系数)
    降采样 PAN 到 MSI 分辨率，用最小二乘法求解
    仅使用有效像素 (排除 <=0 的无效值)
    """
    nr, nc, nb = msi.shape[0], msi.shape[1], msi.shape[2]
    gsd2 = gsd * gsd

    # 先统计有效像素数
    valid_count = 0
    for r in range(nr):
        for c in range(nc):
            all_valid = True
            for b in range(nb):
                if msi[r, c, b] <= 0.0:
                    all_valid = False
                    break
            if not all_valid:
                continue
            pan_val = 0.0
            for ii in range(gsd):
                for jj in range(gsd):
                    pan_val += PAN[r * gsd + ii, c * gsd + jj, 0]
            pan_val /= gsd2
            if pan_val <= 0.0:
                continue
            valid_count += 1

    if valid_count == 0:
        return np.ones(nb, dtype=np.float64) / nb

    # 构造矩阵
    X = np.empty((valid_count, nb), dtype=np.float64)
    y = np.empty(valid_count, dtype=np.float64)
    idx = 0
    for r in range(nr):
        for c in range(nc):
            all_valid = True
            for b in range(nb):
                if msi[r, c, b] <= 0.0:
                    all_valid = False
                    break
            if not all_valid:
                continue
            pan_val = 0.0
            for ii in range(gsd):
                for jj in range(gsd):
                    pan_val += PAN[r * gsd + ii, c * gsd + jj, 0]
            pan_val /= gsd2
            if pan_val <= 0.0:
                continue
            for b in range(nb):
                X[idx, b] = msi[r, c, b]
            y[idx] = pan_val
            idx += 1

    XtX = np.dot(X.T, X)
    Xty = np.dot(X.T, y)
    w = np.linalg.solve(XtX, Xty)
    return w


@njit(cache=True)
def _upsample_block(msi_lr_block, gsd):
    """
    局部最近邻上采样: (h, w, nb) -> (h*gsd, w*gsd, nb)
    替代全图 np.kron，避免爆内存
    """
    h, w, nb = msi_lr_block.shape
    H = h * gsd
    W = w * gsd
    result = np.empty((H, W, nb), dtype=msi_lr_block.dtype)
    for r in range(H):
        lr_r = r // gsd
        for c in range(W):
            lr_c = c // gsd
            for b in range(nb):
                result[r, c, b] = msi_lr_block[lr_r, lr_c, b]
    return result


@njit(parallel=True, cache=True)
def _nndiffuse_core(
    PAN_block,
    MSI_US_block,
    Tvector,
    nb,
    gsd,
    sigma_spatial,
    sigma_inten2_floor,
    block_row_start,
    block_col_start,
    full_NR,
    full_NC,
):
    pad = gsd
    pH = PAN_block.shape[0]
    pW = PAN_block.shape[1]
    valid_H = pH - 2 * pad
    valid_W = pW - 2 * pad

    result = np.zeros((valid_H, valid_W, nb), dtype=np.float64)
    sigma_spatial2 = sigma_spatial * sigma_spatial

    dy_offsets = np.array([-1, 0, 1, -1, 0, 1, -1, 0, 1], dtype=np.int64)
    dx_offsets = np.array([-1, -1, -1, 0, 0, 0, 1, 1, 1], dtype=np.int64)

    for y_local in prange(valid_H):
        for x_local in range(valid_W):
            y = y_local + pad
            x = x_local + pad

            y_global = block_row_start + y_local
            x_global = block_col_start + x_local

            mody = y_global % gsd
            modx = x_global % gsd

            Pyx = PAN_block[y, x, 0]

            if Pyx <= 0.0:
                continue

            sp_r0 = y - mody
            sp_c0 = x - modx

            M = np.zeros((9, nb), dtype=np.float64)
            N = np.zeros(9, dtype=np.float64)
            exp_spat = np.ones(9, dtype=np.float64)
            region_valid = np.zeros(9, dtype=np.int64)

            for region in range(9):
                dy_off = dy_offsets[region]
                dx_off = dx_offsets[region]

                maj_r0 = sp_r0 + dy_off * gsd
                maj_c0 = sp_c0 + dx_off * gsd
                maj_r1 = maj_r0 + gsd
                maj_c1 = maj_c0 + gsd

                if region == 4:
                    min_r0 = sp_r0
                    min_c0 = sp_c0
                    min_r1 = sp_r0 + gsd
                    min_c1 = sp_c0 + gsd

                    if min_r0 < 0 or min_r1 > pH or min_c0 < 0 or min_c1 > pW:
                        continue

                    has_nodata = False
                    for rr in range(min_r0, min_r1):
                        for cc in range(min_c0, min_c1):
                            if MSI_US_block[rr, cc, 0] <= 0.0:
                                has_nodata = True
                                break
                        if has_nodata:
                            break
                    if has_nodata:
                        continue

                    n_val = 0.0
                    count = 0
                    for rr in range(min_r0, min_r1):
                        for cc in range(min_c0, min_c1):
                            n_val += abs(Pyx - PAN_block[rr, cc, 0])
                            count += 1
                    N[region] = n_val

                    for b in range(nb):
                        s = 0.0
                        for rr in range(min_r0, min_r1):
                            for cc in range(min_c0, min_c1):
                                s += MSI_US_block[rr, cc, b]
                        M[region, b] = s / count

                    yuv = 0.5 * (min_r0 + min_r1)
                    xuv = 0.5 * (min_c0 + min_c1)
                    dist2 = (y - yuv) * (y - yuv) + (x - xuv) * (x - xuv)
                    exp_spat[region] = math.exp(-dist2 / sigma_spatial2)
                    region_valid[region] = 1

                else:
                    if maj_r0 < 0 or maj_r1 > pH or maj_c0 < 0 or maj_c1 > pW:
                        continue

                    has_nodata = False
                    for rr in range(maj_r0, maj_r1):
                        for cc in range(maj_c0, maj_c1):
                            if MSI_US_block[rr, cc, 0] <= 0.0:
                                has_nodata = True
                                break
                        if has_nodata:
                            break
                    if has_nodata:
                        continue

                    if dy_off < 0:
                        min_r0 = sp_r0
                        min_r1 = y + 1
                    elif dy_off == 0:
                        min_r0 = sp_r0
                        min_r1 = sp_r0 + gsd
                    else:
                        min_r0 = y
                        min_r1 = sp_r0 + gsd

                    if dx_off < 0:
                        min_c0 = sp_c0
                        min_c1 = x + 1
                    elif dx_off == 0:
                        min_c0 = sp_c0
                        min_c1 = sp_c0 + gsd
                    else:
                        min_c0 = x
                        min_c1 = sp_c0 + gsd

                    n_val = 0.0
                    for rr in range(maj_r0, maj_r1):
                        for cc in range(maj_c0, maj_c1):
                            n_val += abs(Pyx - PAN_block[rr, cc, 0])
                    for rr in range(min_r0, min_r1):
                        for cc in range(min_c0, min_c1):
                            n_val += abs(Pyx - PAN_block[rr, cc, 0])
                    N[region] = n_val

                    count_maj = gsd * gsd
                    for b in range(nb):
                        s = 0.0
                        for rr in range(maj_r0, maj_r1):
                            for cc in range(maj_c0, maj_c1):
                                s += MSI_US_block[rr, cc, b]
                        M[region, b] = s / count_maj

                    yuv = 0.5 * (maj_r0 + maj_r1)
                    xuv = 0.5 * (maj_c0 + maj_c1)
                    dist2 = (y - yuv) * (y - yuv) + (x - xuv) * (x - xuv)
                    exp_spat[region] = math.exp(-dist2 / sigma_spatial2)
                    region_valid[region] = 1

            if region_valid[4] == 0:
                continue

            n_valid = 0
            for i in range(9):
                n_valid += region_valid[i]
            if n_valid == 0:
                continue

            # 自适应强度参数
            N_min = 1e30
            for i in range(9):
                if region_valid[i] == 1 and N[i] < N_min:
                    N_min = N[i]
            if N_min > 1e29:
                N_min = sigma_inten2_floor
            sigma_inten2 = max(N_min, sigma_inten2_floor)

            # 光谱角权重
            sacos = np.zeros(9, dtype=np.float64)
            for i in range(9):
                if region_valid[i] == 0:
                    sacos[i] = 0.0
                elif i == 4:
                    sacos[i] = 1.0
                else:
                    sacos[i] = _calc_spectral_angle_cosine(M[4], M[i])

            max_sacos = 0.0
            for i in range(9):
                if i != 4 and region_valid[i] == 1 and sacos[i] > max_sacos:
                    max_sacos = sacos[i]
            if max_sacos == 0.0:
                max_sacos = 1.0
            sigma_sacos2 = max_sacos * max_sacos

            # 三类高斯权重
            exp_inten = np.zeros(9, dtype=np.float64)
            exp_spang = np.zeros(9, dtype=np.float64)
            for i in range(9):
                if region_valid[i] == 1:
                    exp_inten[i] = math.exp(-N[i] / sigma_inten2)
                    exp_spang[i] = math.exp(-sacos[i] * sacos[i] / sigma_sacos2)

            # MT 值
            MT = np.zeros(9, dtype=np.float64)
            for i in range(9):
                if region_valid[i] == 1:
                    for b in range(nb):
                        MT[i] += M[i, b] * Tvector[b]

            # 归一化因子 k_xy
            k_sum = 0.0
            for i in range(9):
                if region_valid[i] == 1:
                    k_sum += exp_inten[i] * exp_spat[i] * exp_spang[i] * MT[i]

            k_xy = k_sum / Pyx
            if abs(k_xy) < 1e-10:
                k_xy = 1e-10

            # 融合光谱
            inv_k = 1.0 / k_xy
            for b in range(nb):
                val = 0.0
                for i in range(9):
                    if region_valid[i] == 1:
                        val += exp_inten[i] * exp_spat[i] * exp_spang[i] * M[i, b]
                result[y_local, x_local, b] = inv_k * val

    return result


# ======================== NNDiffuse 分块处理框架 ========================


def nndiffuse_pansharpen_tiled(
    PAN, msi_lr, gsd, sigma_spatial=2.5, sigma_inten2_floor=0.1, tile_size=256
):
    NR, NC = PAN.shape[0], PAN.shape[1]
    nr, nc, nb = msi_lr.shape

    if NR != gsd * nr or NC != gsd * nc:
        raise ValueError(f"PAN ({NR}x{NC}) 和 MSI ({nr}x{nc}) x GSD({gsd}) 不匹配")
    if gsd <= 1:
        raise ValueError(f"GSD 比率必须大于 1, 当前为 {gsd}")

    logger.info(f"GSD 比率: {gsd}, PAN: {NR}x{NC}, MSI: {nr}x{nc}x{nb}")

    # 计算 T 向量
    logger.info("计算 T 向量...")
    Tvector = _calc_tvector(PAN, msi_lr, gsd)
    logger.info(f"T 向量: {Tvector}")

    # 输出数组 — float32 节省内存
    HRMSI = np.zeros((NR, NC, nb), dtype=np.float32)

    # 分块参数
    pad = gsd
    tile_size = max(tile_size, gsd * 4)
    tile_size = (tile_size // gsd) * gsd

    n_tiles_r = int(np.ceil(NR / tile_size))
    n_tiles_c = int(np.ceil(NC / tile_size))
    total_tiles = n_tiles_r * n_tiles_c

    logger.info(
        f"分块大小: {tile_size}x{tile_size}, "
        f"总块数: {n_tiles_r}x{n_tiles_c} = {total_tiles}"
    )

    # 预编译 Numba 内核
    logger.info("预编译 Numba 内核 (首次运行较慢, 后续有缓存)...")
    _small_pan = np.zeros((gsd * 3, gsd * 3, 1), dtype=np.float64)
    _small_msi = np.zeros((gsd * 3, gsd * 3, nb), dtype=np.float64)
    _nndiffuse_core(
        _small_pan, _small_msi, Tvector, nb, gsd,
        sigma_spatial, sigma_inten2_floor, gsd, gsd, NR, NC,
    )
    logger.info("Numba 编译完成")

    tile_count = 0
    for tr in range(n_tiles_r):
        for tc in range(n_tiles_c):
            tile_count += 1

            r0 = tr * tile_size
            c0 = tc * tile_size
            r1 = min(r0 + tile_size, NR)
            c1 = min(c0 + tile_size, NC)

            pr0 = max(r0 - pad, 0)
            pc0 = max(c0 - pad, 0)
            pr1 = min(r1 + pad, NR)
            pc1 = min(c1 + pad, NC)

            pad_top = r0 - pr0
            pad_left = c0 - pc0
            pad_bottom = pr1 - r1
            pad_right = pc1 - c1

            pan_block = PAN[pr0:pr1, pc0:pc1, :].copy()

            # ---- 局部上采样 MSI ----
            lr_r0 = pr0 // gsd
            lr_c0 = pc0 // gsd
            lr_r1 = int(np.ceil(pr1 / gsd))
            lr_c1 = int(np.ceil(pc1 / gsd))
            lr_r1 = min(lr_r1, nr)
            lr_c1 = min(lr_c1, nc)

            msi_sub = msi_lr[lr_r0:lr_r1, lr_c0:lr_c1, :].copy()
            msi_us_block = _upsample_block(msi_sub, gsd)

            us_offset_r = pr0 - lr_r0 * gsd
            us_offset_c = pc0 - lr_c0 * gsd
            block_h = pr1 - pr0
            block_w = pc1 - pc0
            msi_us_block = msi_us_block[
                us_offset_r : us_offset_r + block_h,
                us_offset_c : us_offset_c + block_w,
                :,
            ].copy()

            if pad_top < pad or pad_left < pad or pad_bottom < pad or pad_right < pad:
                need_top = pad - pad_top
                need_left = pad - pad_left
                need_bottom = pad - pad_bottom
                need_right = pad - pad_right

                pan_block = np.pad(
                    pan_block,
                    ((need_top, need_bottom), (need_left, need_right), (0, 0)),
                    mode="edge",
                )
                msi_us_block = np.pad(
                    msi_us_block,
                    ((need_top, need_bottom), (need_left, need_right), (0, 0)),
                    mode="edge",
                )

            pan_block = np.ascontiguousarray(pan_block, dtype=np.float64)
            msi_us_block = np.ascontiguousarray(msi_us_block, dtype=np.float64)

            result_block = _nndiffuse_core(
                pan_block, msi_us_block, Tvector, nb, gsd,
                sigma_spatial, sigma_inten2_floor, r0, c0, NR, NC,
            )

            valid_h = r1 - r0
            valid_w = c1 - c0
            HRMSI[r0:r1, c0:c1, :] = result_block[:valid_h, :valid_w, :]

            if tile_count % max(1, total_tiles // 20) == 0 or tile_count == total_tiles:
                pct = 100.0 * tile_count / total_tiles
                logger.info(f"进度: {tile_count}/{total_tiles} ({pct:.1f}%)")

    return HRMSI


# ======================== NNDiffuse 主函数 ========================


def nndiffuse_fusion(pan_path, ms_path, output_path, tile_size=256, nodata=-9999, build_overviews=False):
    """
    NNDiffuse 融合主函数
    """
    logger.info("=" * 60)
    logger.info(f"开始 NNDiffuse 融合: {os.path.basename(ms_path)}")

    # -------- 读取全色影像 --------
    with rasterio.open(pan_path) as pan_src:
        pan = pan_src.read(1).astype("float32")
        pan_meta = pan_src.meta.copy()
        dst_transform = pan_src.transform
        dst_crs = pan_src.crs
        dst_height = pan_src.height
        dst_width = pan_src.width
        pan_nodata = pan_src.nodata

    # 处理 PAN 的 NoData
    if pan_nodata is not None:
        pan[pan == pan_nodata] = nodata
    pan[pan < 0] = nodata

    # -------- 推断 GSD 比率 --------
    with rasterio.open(ms_path) as ms_src:
        with rasterio.open(pan_path) as pan_src:
            ms_res = abs(ms_src.res[0])
            pan_res = abs(pan_src.res[0])
            gsd = int(np.round(ms_res / pan_res))
            logger.info(f"GSD 比率: {gsd} (PAN: {pan_res:.6f}, MSI: {ms_res:.6f})")

    if gsd < 2:
        logger.warning(f"GSD 比率 ({gsd}) 小于2, 强制设为4")
        gsd = 4

    NR, NC = dst_height, dst_width

    # -------- 裁剪到 GSD 整数倍 --------
    nr = NR // gsd
    nc = NC // gsd
    NR_crop = nr * gsd
    NC_crop = nc * gsd

    if NR_crop != NR or NC_crop != NC:
        logger.info(f"裁剪到 GSD 整数倍: ({NR}, {NC}) -> ({NR_crop}, {NC_crop})")

    # -------- 重投影多光谱到低分辨率网格 --------
    dst_transform_lr = dst_transform * Affine.scale(gsd, gsd)
    with rasterio.open(ms_path) as ms_src:
        ms_count = ms_src.count
        ms_nodata = ms_src.nodata
        msi_lr = np.zeros((nr, nc, ms_count), dtype=np.float64)

        for i in range(ms_count):
            reproject(
                source=rasterio.band(ms_src, i + 1),
                destination=msi_lr[:, :, i],
                src_transform=ms_src.transform,
                src_crs=ms_src.crs,
                dst_transform=dst_transform_lr,
                dst_crs=dst_crs,
                resampling=WarpResampling.bilinear,
            )

    # 处理 MSI 的 NoData
    if ms_nodata is not None:
        msi_lr[msi_lr == ms_nodata] = nodata
    msi_lr[msi_lr < 0] = nodata

    nb = ms_count

    logger.info(f"PAN: {NR_crop}x{NC_crop}, MSI LR: {nr}x{nc}x{nb}")
    if np.any(pan > 0):
        logger.info(f"PAN 范围: [{pan[pan>0].min():.2f}, {pan[pan>0].max():.2f}]")
    if np.any(msi_lr > 0):
        logger.info(f"MSI 范围: [{msi_lr[msi_lr>0].min():.2f}, {msi_lr[msi_lr>0].max():.2f}]")

    PAN_3d = pan[:NR_crop, :NC_crop, np.newaxis].astype(np.float64)

    # -------- NNDiffuse 融合 --------
    logger.info("执行 NNDiffuse 融合计算...")
    fused_hwb = nndiffuse_pansharpen_tiled(
        PAN_3d, msi_lr, gsd,
        sigma_spatial=2.5,
        sigma_inten2_floor=0.1,
        tile_size=tile_size,
    )

    # (H, W, bands) -> (bands, H, W)
    fused = np.transpose(fused_hwb, (2, 0, 1)).astype(np.float32)

    # NNDiffuse 内核对无效像元会直接跳过，导致输出默认是 0。
    # 这里显式把 PAN/MSI 的无效区域写成 nodata，保证像元值与元数据一致。
    nodata_f = float(nodata)
    pan_crop = pan[:NR_crop, :NC_crop]
    pan_invalid = (pan_crop <= 0.0) | (~np.isfinite(pan_crop))
    msi_lr_valid = np.all(msi_lr > 0.0, axis=2) & np.all(np.isfinite(msi_lr), axis=2)
    msi_hr_valid = np.repeat(np.repeat(msi_lr_valid, gsd, axis=0), gsd, axis=1)
    invalid_mask = pan_invalid | (~msi_hr_valid)
    if np.any(invalid_mask):
        fused[:, invalid_mask] = nodata_f

    # 释放大数组
    del fused_hwb, PAN_3d, msi_lr
    gc.collect()

    # -------- 保存: Float32 BigTIFF --------
    # 预估文件大小，决定是否需要 BigTIFF
    estimated_size_gb = (NR_crop * NC_crop * nb * 4) / (1024**3)
    use_bigtiff = estimated_size_gb > 3.5  # 留点余量，3.5GB 以上就用 BigTIFF
    logger.info(f"预估未压缩大小: {estimated_size_gb:.1f} GB, "
                f"BigTIFF: {'YES' if use_bigtiff else 'NO'}")

    output_profile = pan_meta.copy()
    output_profile.update(
        {
            "driver": "GTiff",
            "dtype": "float32",
            "count": nb,
            "height": NR_crop,
            "width": NC_crop,
            "nodata": float(nodata),
            "compress": "lzw",
            "predictor": 2,
            "tiled": True,
            "BIGTIFF": "YES",
        }
    )
    if use_bigtiff:
        output_profile["BIGTIFF"] = "YES"

    with rasterio.open(output_path, "w", **output_profile) as dst:
        for b in range(nb):
            dst.write(fused[b], b + 1)
        if build_overviews:
            logger.info("构建概览图...")
            dst.build_overviews([2, 4, 8, 16, 32, 64, 128], Resampling.average)
            dst.update_tags(ns="rio_overview", resampling="average")

    file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
    logger.info(f"融合完成: {output_path}")
    logger.info(f"输出: Float32, {nb}波段, {NR_crop}x{NC_crop}, {file_size_mb:.1f} MB")
    return True


# ======================== Brovey 融合 ========================


def brovey_fusion_minmax(pan_path, ms_path, output_path, block_size=4096, build_overviews=True):
    """
    Brovey融合 - 4波段输出，分块处理，支持大影像融合
    输出Float32，保留原始融合值，不做拉伸
    NoData值: -9999
    """
    logger.info("=" * 60)
    logger.info("开始Brovey融合(保留原始值) - 分块处理")
    logger.info(f"PAN: {os.path.basename(pan_path)}")
    logger.info(f"MSS: {os.path.basename(ms_path)}")

    try:
        with rasterio.open(pan_path) as pan_src:
            pan_meta = pan_src.meta.copy()
            pan_nodata = pan_src.nodata if pan_src.nodata is not None else 0
            dst_transform = pan_src.transform
            dst_crs = pan_src.crs
            dst_height = pan_src.height
            dst_width = pan_src.width

        with rasterio.open(ms_path) as ms_src:
            ms_count = ms_src.count
            ms_nodata = ms_src.nodata

        logger.info(f"PAN尺寸: {dst_width}x{dst_height}")
        logger.info(f"MSS波段数: {ms_count}")
        logger.info(f"输入PAN NoData: {pan_nodata}")
        logger.info(f"输入MSS NoData: {ms_nodata}")
        logger.info(f"使用分块处理，块大小: {block_size}x{block_size}")

        n_blocks_x = (dst_width + block_size - 1) // block_size
        n_blocks_y = (dst_height + block_size - 1) // block_size
        total_blocks = n_blocks_x * n_blocks_y

        output_profile = pan_meta.copy()
        output_profile.update(
            {
                "driver": "GTiff",
                "dtype": "float32",
                "count": ms_count,
                "compress": "lzw",
                "predictor": 3,
                "tiled": True,
                "blockxsize": 512,
                "blockysize": 512,
                "nodata": -9999,
                "bigtiff": "IF_SAFER",
            }
        )

        with rasterio.open(output_path, "w", **output_profile) as dst:
            with rasterio.open(pan_path) as pan_src, rasterio.open(ms_path) as ms_src:
                block_count = 0

                for by in range(n_blocks_y):
                    for bx in range(n_blocks_x):
                        block_count += 1

                        if block_count % 20 == 1 or block_count == total_blocks:
                            logger.info(f"处理块 {block_count}/{total_blocks}...")

                        col_off = bx * block_size
                        row_off = by * block_size
                        win_width = min(block_size, dst_width - col_off)
                        win_height = min(block_size, dst_height - row_off)

                        window = Window(col_off, row_off, win_width, win_height)

                        # 读取PAN块
                        pan_block = pan_src.read(1, window=window).astype(np.float32)

                        # 创建nodata掩膜
                        if pan_nodata is not None:
                            nodata_mask = (pan_block == pan_nodata) | np.isnan(
                                pan_block
                            )
                        else:
                            nodata_mask = (pan_block == 0) | np.isnan(pan_block)

                        # 重采样MSS到PAN分辨率
                        resampled_ms = np.zeros(
                            (ms_count, win_height, win_width), dtype=np.float32
                        )
                        for i in range(ms_count):
                            reproject(
                                source=rasterio.band(ms_src, i + 1),
                                destination=resampled_ms[i],
                                src_transform=ms_src.transform,
                                src_crs=ms_src.crs,
                                dst_transform=rasterio.windows.transform(
                                    window, dst_transform
                                ),
                                dst_crs=dst_crs,
                                resampling=WarpResampling.bilinear,
                            )

                        # 检查MSS的nodata
                        ms_sum_check = resampled_ms.sum(axis=0)
                        if ms_nodata is not None:
                            ms_nodata_mask = (ms_sum_check == 0) | (
                                ms_sum_check == ms_nodata * ms_count
                            )
                        else:
                            ms_nodata_mask = ms_sum_check == 0

                        combined_nodata_mask = nodata_mask | ms_nodata_mask
                        valid_mask = ~combined_nodata_mask

                        # ========== 向量化Brovey变换（保留原始值）==========
                        ms_sum = resampled_ms.sum(axis=0)
                        ms_sum[ms_sum == 0] = 1e-6
                        
                        # 向量化计算所有波段的融合结果
                        fused_all = (resampled_ms / ms_sum[np.newaxis, :, :]) * pan_block[np.newaxis, :, :]
                        fused_all = np.nan_to_num(fused_all, nan=-9999.0)
                        
                        # 无效像素设为NoData
                        for band in range(ms_count):
                            fused_all[band][~valid_mask] = -9999.0

                        dst.write(fused_all.astype(np.float32), window=window)

            # 构建金字塔
            if build_overviews:
                logger.info("构建影像金字塔...")
                try:
                    dst.build_overviews([2, 4, 8, 16, 32, 64, 128], Resampling.average)
                    dst.update_tags(ns="rio_overview", resampling="average")
                except Exception as e:
                    logger.warning(f"金字塔构建警告: {e}")

        logger.info(f"融合成功: {output_path}")
        logger.info(f"输出波段数: {ms_count}")
        logger.info(f"输出类型: Float32, NoData: -9999")
        logger.info("波段顺序: B, G, R, NIR")
        logger.info("=" * 60)
        return True

    except Exception as e:
        logger.error(f"Brovey融合失败: {e}")
        import traceback

        logger.error(traceback.format_exc())
        return False


# ==================== 精校正相关函数 ====================


def imwrite_chinese(filename, image):
    """精校正图片保存"""
    try:
        cv2.imencode(os.path.splitext(filename)[1], image)[1].tofile(filename)
        return True
    except Exception as e:
        logger.error(f"保存图片失败: {e}")
        return False


def normalize_to_uint8(data):
    """鲁棒归一化"""
    valid_mask = np.isfinite(data) & (data != 0)
    if not valid_mask.any():
        return np.zeros(data.shape, dtype=np.uint8)
    p2, p98 = np.percentile(data[valid_mask], (2, 98))
    return ((np.clip(data, p2, p98) - p2) / (p98 - p2 + 1e-6) * 255).astype(np.uint8)


def get_valid_mask(data, nodata_val):
    """获取有效像素掩膜"""
    if nodata_val is None:
        return data != 0
    if isinstance(nodata_val, float) and np.isnan(nodata_val):
        return ~np.isnan(data)
    return data != nodata_val


def enhance_edges(image):
    """Canny边缘增强"""
    if image is None:
        return None
    blurred = cv2.GaussianBlur(image, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    return cv2.addWeighted(image, 0.7, edges, 0.3, 0)


def get_corresponding_window(
    target_window, target_transform, base_transform, base_width, base_height, padding=50
):
    """核心函数: 根据Target的像素窗口,计算Base上对应的像素窗口"""
    t_col_min = target_window.col_off
    t_row_min = target_window.row_off
    t_col_max = t_col_min + target_window.width
    t_row_max = t_row_min + target_window.height

    geo_ul = target_transform * (t_col_min, t_row_min)
    geo_br = target_transform * (t_col_max, t_row_max)

    inv_base = ~base_transform
    b_col_ul, b_row_ul = inv_base * geo_ul
    b_col_br, b_row_br = inv_base * geo_br

    b_col_min = min(b_col_ul, b_col_br)
    b_col_max = max(b_col_ul, b_col_br)
    b_row_min = min(b_row_ul, b_row_br)
    b_row_max = max(b_row_ul, b_row_br)

    b_col_min = int(b_col_min - padding)
    b_row_min = int(b_row_min - padding)
    b_col_max = int(b_col_max + padding)
    b_row_max = int(b_row_max + padding)

    b_col_min = max(0, b_col_min)
    b_row_min = max(0, b_row_min)
    b_col_max = min(base_width, b_col_max)
    b_row_max = min(base_height, b_row_max)

    w = b_col_max - b_col_min
    h = b_row_max - b_row_min

    if w <= 0 or h <= 0:
        return None

    return Window(b_col_min, b_row_min, w, h)


def find_overlapping_base_images(target_path, base_folder, min_overlap_percent=5.0):
    """
    查找所有与目标影像有重叠的参考底图
    """
    base_images = []
    for ext in ["*.tif", "*.TIF",]:
        base_images.extend(glob.glob(os.path.join(base_folder, ext)))
    base_images = list(set(base_images))  # 避免重复，win跟linux系统做区分

    if not base_images:
        logger.warning(f"底图文件夹中未找到tif文件: {base_folder}")
        return []

    logger.info(f"扫描到 {len(base_images)} 个候选参考底图")

    with rasterio.open(target_path) as target_src:
        target_bounds = target_src.bounds
        target_area = (target_bounds.right - target_bounds.left) * (
            target_bounds.top - target_bounds.bottom
        )

    overlapping_bases = []

    for base_path in base_images:
        try:
            with rasterio.open(base_path) as base_src:
                base_bounds = base_src.bounds

                overlap_left = max(target_bounds.left, base_bounds.left)
                overlap_right = min(target_bounds.right, base_bounds.right)
                overlap_bottom = max(target_bounds.bottom, base_bounds.bottom)
                overlap_top = min(target_bounds.top, base_bounds.top)

                if overlap_left < overlap_right and overlap_bottom < overlap_top:
                    overlap_area = (overlap_right - overlap_left) * (
                        overlap_top - overlap_bottom
                    )
                    overlap_percent = (
                        (overlap_area / target_area) * 100 if target_area > 0 else 0
                    )

                    if overlap_percent >= min_overlap_percent:
                        overlapping_bases.append(
                            {
                                "path": base_path,
                                "overlap_area": overlap_area,
                                "overlap_percent": overlap_percent,
                                "bounds": base_bounds,
                            }
                        )
                        logger.info(
                            f"  ✓ {os.path.basename(base_path)}: 重叠 {overlap_percent:.1f}%"
                        )
                    else:
                        logger.debug(
                            f"  ✗ {os.path.basename(base_path)}: 重叠 {overlap_percent:.1f}% (低于阈值)"
                        )

        except Exception as e:
            logger.warning(f"读取底图失败 {base_path}: {e}")
            continue

    overlapping_bases.sort(key=lambda x: x["overlap_area"], reverse=True)

    if overlapping_bases:
        logger.info(f"找到 {len(overlapping_bases)} 张有效重叠的参考底图")
    else:
        logger.warning("未找到与目标影像有足够重叠的参考底图")

    return overlapping_bases


class RegistrationValidationError(Exception):
    """配准验证失败异常"""

    pass


class GeoBlockRegistrator:
    """地理分块配准器 - 支持多参考底图"""

    def __init__(self, base_paths, target_path):
        if isinstance(base_paths, str):
            self.base_paths = [base_paths]
        else:
            self.base_paths = list(base_paths)
        self.target_path = target_path

    def validate_registration(
        self, old_transform, new_transform, width, height, max_diff_degrees=0.5
    ):
        """验证配准前后坐标差异是否在合理范围内"""
        corners = [(0, 0), (width, 0), (0, height), (width, height)]

        max_lon_diff = 0.0
        max_lat_diff = 0.0

        logger.info("=" * 40)
        logger.info("配准坐标差异校验:")

        for i, (col, row) in enumerate(corners):
            old_lon, old_lat = old_transform * (col, row)
            new_lon, new_lat = new_transform * (col, row)

            lon_diff = abs(new_lon - old_lon)
            lat_diff = abs(new_lat - old_lat)

            max_lon_diff = max(max_lon_diff, lon_diff)
            max_lat_diff = max(max_lat_diff, lat_diff)

        logger.info(f"最大经度差异: {max_lon_diff:.6f}°")
        logger.info(f"最大纬度差异: {max_lat_diff:.6f}°")
        logger.info(f"阈值设置: {max_diff_degrees}°")
        logger.info("=" * 40)

        is_valid = max_lon_diff <= max_diff_degrees and max_lat_diff <= max_diff_degrees

        if not is_valid:
            error_message = (
                f"配准验证失败! 坐标差异超出阈值 ({max_diff_degrees}°)\n"
                f"最大经度差异: {max_lon_diff:.6f}°, 最大纬度差异: {max_lat_diff:.6f}°"
            )
            return False, max_lon_diff, max_lat_diff, error_message

        return True, max_lon_diff, max_lat_diff, "配准验证通过"

    def _check_window_overlap(self, target_window, target_transform, base_bounds):
        """检查目标窗口是否与底图有重叠"""
        t_col_min = target_window.col_off
        t_row_min = target_window.row_off
        t_col_max = t_col_min + target_window.width
        t_row_max = t_row_min + target_window.height

        geo_ul = target_transform * (t_col_min, t_row_min)
        geo_br = target_transform * (t_col_max, t_row_max)

        target_left = min(geo_ul[0], geo_br[0])
        target_right = max(geo_ul[0], geo_br[0])
        target_bottom = min(geo_ul[1], geo_br[1])
        target_top = max(geo_ul[1], geo_br[1])

        overlap_left = max(target_left, base_bounds.left)
        overlap_right = min(target_right, base_bounds.right)
        overlap_bottom = max(target_bottom, base_bounds.bottom)
        overlap_top = min(target_top, base_bounds.top)

        if overlap_left < overlap_right and overlap_bottom < overlap_top:
            overlap_area = (overlap_right - overlap_left) * (
                overlap_top - overlap_bottom
            )
            target_area = (target_right - target_left) * (target_top - target_bottom)
            return overlap_area / target_area if target_area > 0 else 0
        return 0

    def run(self, output_path, vis_path, grid_size=(4, 4), max_coord_diff=0.5):
        """执行配准 - 每个分块与所有有重叠的底图进行匹配"""
        logger.info("=" * 60)
        logger.info(f"启动地理分块配准 (Grid: {grid_size})")
        logger.info(f"使用 {len(self.base_paths)} 张参考底图:")
        for bp in self.base_paths:
            logger.info(f"  - {os.path.basename(bp)}")

        # 初始检查内存
        is_sufficient, available_gb, usage_percent, msg = check_memory_available(
            required_gb=2.0
        )
        if not is_sufficient:
            raise MemoryError(f"配准前内存检查失败: {msg}")
        logger.info(
            f"初始内存状态: 可用 {available_gb:.2f}GB, 使用率 {usage_percent*100:.1f}%"
        )

        # 收集所有匹配点
        all_kp_target = []
        all_kp_base_geo = []
        all_kp_source = []

        # 打开所有底图
        base_sources = {}
        base_bounds_dict = {}
        for bp in self.base_paths:
            try:
                src = rasterio.open(bp)
                base_sources[bp] = src
                base_bounds_dict[bp] = src.bounds
            except Exception as e:
                logger.warning(f"无法打开底图 {bp}: {e}")

        if not base_sources:
            raise ValueError("没有可用的参考底图")

        try:
            with rasterio.open(self.target_path) as src_target:
                original_transform = src_target.transform
                target_width = src_target.width
                target_height = src_target.height
                target_crs = src_target.crs
                target_count = src_target.count
                target_dtype = src_target.dtypes[0]

                estimated_memory_gb = (
                    target_width
                    * target_height
                    * target_count
                    * np.dtype(target_dtype).itemsize
                ) / (1024**3)
                logger.info(
                    f"目标影像尺寸: {target_width}x{target_height}, {target_count}波段"
                )
                logger.info(
                    f"影像总大小约: {estimated_memory_gb:.2f}GB (将使用分块处理)"
                )

                t_w, t_h = src_target.width, src_target.height
                step_w = t_w // grid_size[1]
                step_h = t_h // grid_size[0]

                sift = cv2.SIFT_create(nfeatures=5000)
                bf = cv2.BFMatcher(cv2.NORM_L2, crossCheck=False)

                for r in range(grid_size[0]):
                    for c in range(grid_size[1]):
                        block_name = f"[{r+1},{c+1}]"

                        if (r * grid_size[1] + c) % 4 == 0:
                            is_sufficient, available_gb, _, _ = check_memory_available(
                                required_gb=1.0
                            )
                            if not is_sufficient:
                                raise MemoryError(
                                    f"配准过程中内存不足，处理到分块 {block_name}"
                                )

                        logger.info(
                            f"处理分块 {block_name} / {grid_size[0]*grid_size[1]} ..."
                        )

                        cur_t_w = step_w if c < grid_size[1] - 1 else t_w - c * step_w
                        cur_t_h = step_h if r < grid_size[0] - 1 else t_h - r * step_h
                        win_target = Window(c * step_w, r * step_h, cur_t_w, cur_t_h)

                        try:
                            img_t = normalize_to_uint8(
                                src_target.read(1, window=win_target)
                            )
                        except MemoryError as e:
                            raise MemoryError(
                                f"读取目标影像分块 {block_name} 时内存不足: {e}"
                            )

                        img_t_aug = enhance_edges(img_t)
                        kp_target, desc_target = sift.detectAndCompute(img_t_aug, None)

                        if desc_target is None or len(kp_target) < 5:
                            logger.warning(
                                f"  分块 {block_name} 目标影像特征点不足，跳过"
                            )
                            continue

                        block_match_count = 0

                        for base_path, src_base in base_sources.items():
                            base_bounds = base_bounds_dict[base_path]

                            overlap_ratio = self._check_window_overlap(
                                win_target, src_target.transform, base_bounds
                            )

                            if overlap_ratio < 0.1:
                                continue

                            win_base = get_corresponding_window(
                                win_target,
                                src_target.transform,
                                src_base.transform,
                                src_base.width,
                                src_base.height,
                                padding=200,
                            )

                            if win_base is None:
                                continue

                            try:
                                img_b = normalize_to_uint8(
                                    src_base.read(1, window=win_base)
                                )
                            except MemoryError as e:
                                logger.warning(f"读取底图分块时内存不足，���过: {e}")
                                continue

                            img_b_aug = enhance_edges(img_b)
                            kp_base, desc_base = sift.detectAndCompute(img_b_aug, None)

                            if desc_base is None or len(kp_base) < 5:
                                continue

                            matches = bf.knnMatch(desc_base, desc_target, k=2)
                            good = [
                                m for m, n in matches if m.distance < 0.75 * n.distance
                            ]

                            if len(good) < 3:
                                continue

                            logger.info(
                                f"    与 {os.path.basename(base_path)} 匹配: {len(good)} 个点"
                            )
                            block_match_count += len(good)

                            base_transform = src_base.transform
                            for m in good:
                                pt_t_local = kp_target[m.trainIdx].pt
                                global_t_x = pt_t_local[0] + win_target.col_off
                                global_t_y = pt_t_local[1] + win_target.row_off
                                all_kp_target.append((global_t_x, global_t_y))

                                pt_b_local = kp_base[m.queryIdx].pt
                                global_b_x = pt_b_local[0] + win_base.col_off
                                global_b_y = pt_b_local[1] + win_base.row_off
                                geo_x, geo_y = base_transform * (global_b_x, global_b_y)
                                all_kp_base_geo.append((geo_x, geo_y))

                                all_kp_source.append(os.path.basename(base_path))

                        if block_match_count > 0:
                            logger.info(
                                f"  分块 {block_name} 总计匹配 {block_match_count} 个点"
                            )
                        else:
                            logger.warning(f"  分块 {block_name} 无匹配点")

                total_pts = len(all_kp_target)
                logger.info(f"全局特征点收集完成: 共 {total_pts} 个")

                if total_pts < 10:
                    raise ValueError("匹配失败，总点数太少")

                is_sufficient, available_gb, _, msg = check_memory_available(
                    required_gb=1.0
                )
                if not is_sufficient:
                    raise MemoryError(f"RANSAC处理前内存不足: {msg}")

                # RANSAC筛选
                src_pts = np.float32(all_kp_target).reshape(-1, 1, 2)
                dst_pts = np.float32(all_kp_base_geo).reshape(-1, 1, 2)

                target_geo_pts = []
                for tx, ty in all_kp_target:
                    gx, gy = original_transform * (tx, ty)
                    target_geo_pts.append((gx, gy))

                src_geo_pts = np.float32(target_geo_pts).reshape(-1, 1, 2)

                ransac_threshold = 0.0001
                H, mask = cv2.findHomography(
                    src_geo_pts, dst_pts, cv2.RANSAC, ransac_threshold
                )

                mask_list = mask.ravel().tolist()
                inliers_count = np.sum(mask_list)
                inlier_ratio = inliers_count / total_pts * 100
                logger.info(f"RANSAC筛选后内点: {inliers_count} ({inlier_ratio:.1f}%)")
                logger.info(
                    f"RANSAC阈值: {ransac_threshold}度 (约{ransac_threshold * 111000:.0f}米)"
                )

                if inliers_count < 20 and total_pts >= 50:
                    logger.warning(f"内点数量过少，尝试放宽RANSAC阈值...")
                    ransac_threshold = 0.0002
                    H, mask = cv2.findHomography(
                        src_geo_pts, dst_pts, cv2.RANSAC, ransac_threshold
                    )
                    mask_list = mask.ravel().tolist()
                    inliers_count = np.sum(mask_list)
                    inlier_ratio = inliers_count / total_pts * 100
                    logger.info(
                        f"放宽阈值后内点: {inliers_count} ({inlier_ratio:.1f}%)"
                    )

                if inliers_count < 6:
                    raise ValueError(f"RANSAC后内点太少: {inliers_count}")

                first_base_path = self.base_paths[0]
                first_base = base_sources[first_base_path]

                try:
                    self.visualize_multi(
                        first_base,
                        src_target,
                        all_kp_base_geo,
                        all_kp_target,
                        mask_list,
                        vis_path,
                    )
                except MemoryError as e:
                    logger.warning(f"生成可视化图时内存不足，跳过可视化: {e}")
                except Exception as e:
                    logger.warning(f"生成可视化图失败，跳过: {e}")

                logger.info("正在执行几何校正...")
                gcps = []
                for i, is_inlier in enumerate(mask_list):
                    if is_inlier:
                        pix_x, pix_y = all_kp_target[i]
                        geo_x, geo_y = all_kp_base_geo[i]
                        gcps.append(
                            GroundControlPoint(row=pix_y, col=pix_x, x=geo_x, y=geo_y)
                        )

                new_transform = from_gcps(gcps)

                is_valid, max_lon_diff, max_lat_diff, message = (
                    self.validate_registration(
                        original_transform,
                        new_transform,
                        target_width,
                        target_height,
                        max_diff_degrees=max_coord_diff,
                    )
                )

                if not is_valid:
                    logger.error("配准失败!")
                    logger.error(message)
                    raise RegistrationValidationError(message)

                logger.info("配准验证通过,坐标差异在允许范围内")

                # 保存结果
                logger.info("=" * 40)
                logger.info("开始保存配准结果（分块写入模式）...")

                block_size = 4096
                block_memory_mb = (
                    block_size
                    * block_size
                    * target_count
                    * np.dtype(target_dtype).itemsize
                ) / (1024**2)

                required_gb_per_block = (block_memory_mb * 2) / 1024
                is_sufficient, available_gb, usage_percent, msg = (
                    check_memory_available(required_gb=max(required_gb_per_block, 0.5))
                )
                logger.info(
                    f"保存前内存状态: 可用 {available_gb:.2f}GB, 使用率 {usage_percent*100:.1f}%"
                )
                logger.info(
                    f"每块预计内存: {block_memory_mb:.1f}MB, 需要: {required_gb_per_block:.2f}GB"
                )

                if not is_sufficient:
                    logger.error(f"保存前内存不足: {msg}")
                    raise MemoryError(f"保存配准结果前内存不足: {msg}")

                profile = src_target.profile.copy()
                profile.update(
                    {
                        "transform": new_transform,
                        "crs": first_base.crs,
                        "compress": "lzw",
                        "tiled": True,
                        "blockxsize": 512,
                        "blockysize": 512,
                        "bigtiff": "IF_SAFER",
                    }
                )

                n_blocks_x = (target_width + block_size - 1) // block_size
                n_blocks_y = (target_height + block_size - 1) // block_size
                total_blocks = n_blocks_x * n_blocks_y

                logger.info(
                    f"采用分块写入: {n_blocks_x}x{n_blocks_y} = {total_blocks} 块"
                )

                try:
                    with rasterio.open(output_path, "w", **profile) as dst:
                        block_count = 0
                        for by in range(n_blocks_y):
                            for bx in range(n_blocks_x):
                                block_count += 1

                                col_off = bx * block_size
                                row_off = by * block_size
                                win_width = min(block_size, target_width - col_off)
                                win_height = min(block_size, target_height - row_off)

                                window = Window(col_off, row_off, win_width, win_height)

                                if block_count % 20 == 1 or block_count == total_blocks:
                                    is_sufficient, available_gb, usage_percent, _ = (
                                        check_memory_available(required_gb=0.3)
                                    )
                                    logger.info(
                                        f"保存进度: {block_count}/{total_blocks} 块, "
                                        f"内存: {available_gb:.2f}GB可用"
                                    )

                                    if not is_sufficient:
                                        raise MemoryError(
                                            f"保存过程中内存不足，已完成 {block_count}/{total_blocks} 块"
                                        )

                                try:
                                    for i in range(1, src_target.count + 1):
                                        block_data = src_target.read(i, window=window)
                                        dst.write(block_data, i, window=window)
                                        del block_data

                                except MemoryError as e:
                                    raise MemoryError(
                                        f"写入块 ({bx}, {by}) 时内存不足: {e}"
                                    )
                                except Exception as e:
                                    raise IOError(
                                        f"写入块 ({bx}, {by}) 时发生错误: {e}"
                                    )

                    logger.info(f"配准结果保存成功: {output_path}")

                except MemoryError as e:
                    logger.error(f"保存配准结果时内存不足: {e}")
                    if os.path.exists(output_path):
                        try:
                            os.remove(output_path)
                            logger.info(f"已删除未完成的输出文件: {output_path}")
                        except:
                            pass
                    raise

                except OSError as e:
                    error_msg = str(e).lower()
                    if "no space" in error_msg or "disk" in error_msg:
                        logger.error(f"磁盘空间不足: {e}")
                        raise IOError(f"保存配准结果时磁盘空间不足: {e}")
                    elif "memory" in error_msg or "cannot allocate" in error_msg:
                        logger.error(f"系统内存分配失败: {e}")
                        raise MemoryError(f"保存配准结果时系统内存分配失败: {e}")
                    else:
                        raise

                except Exception as e:
                    logger.error(f"保存配准结果时发生未知错误: {e}")
                    import traceback

                    logger.error(traceback.format_exc())
                    raise

                logger.info(f"配准完成: {output_path}")
                return True, max_lon_diff, max_lat_diff

        finally:
            for src in base_sources.values():
                try:
                    src.close()
                except:
                    pass

            gc.collect()
            logger.info("已释放资源并执行垃圾回收")

    def visualize_multi(
        self, src_base, src_target, kp_base_geo, kp_target, mask, out_path
    ):
        """生成全局预览图"""
        downsample = 30
        h_b, w_b = src_base.height // downsample, src_base.width // downsample
        h_t, w_t = src_target.height // downsample, src_target.width // downsample

        img_b = normalize_to_uint8(src_base.read(1, out_shape=(h_b, w_b)))
        img_t = normalize_to_uint8(src_target.read(1, out_shape=(h_t, w_t)))

        vis_h = max(h_b, h_t)
        vis_w = w_b + w_t
        canvas = np.zeros((vis_h, vis_w, 3), dtype=np.uint8)
        canvas[:h_b, :w_b] = cv2.cvtColor(img_b, cv2.COLOR_GRAY2BGR)
        canvas[:h_t, w_b : w_b + w_t] = cv2.cvtColor(img_t, cv2.COLOR_GRAY2BGR)

        indices = [i for i, m in enumerate(mask) if m]
        if len(indices) > 300:
            indices = random.sample(indices, 300)

        inv_transform = ~src_base.transform

        for idx in indices:
            geo_x, geo_y = kp_base_geo[idx]
            bx, by = inv_transform * (geo_x, geo_y)
            pt1 = (int(bx / downsample), int(by / downsample))

            tx, ty = kp_target[idx]
            pt2 = (int(tx / downsample) + w_b, int(ty / downsample))

            if (
                0 <= pt1[0] < w_b
                and 0 <= pt1[1] < h_b
                and 0 <= pt2[0] < vis_w
                and 0 <= pt2[1] < vis_h
            ):
                cv2.line(canvas, pt1, pt2, (0, 255, 0), 1)
                cv2.circle(canvas, pt1, 2, (0, 0, 255), -1)
                cv2.circle(canvas, pt2, 2, (0, 0, 255), -1)

        imwrite_chinese(out_path, canvas)
        logger.info(f"预览图已保存: {out_path}")


def geo_registration(
    base_path, target_path, output_path, vis_path, grid_size=(4, 4), max_coord_diff=0.5
):
    """执行精校正(地理配准) - 支持单底图、多底图或底图文件夹"""
    try:
        if isinstance(base_path, list):
            base_paths = [p for p in base_path if os.path.exists(p)]
        elif os.path.isdir(base_path):
            overlapping = find_overlapping_base_images(target_path, base_path)
            if not overlapping:
                logger.error("未找到有重叠的参考底图")
                return False
            base_paths = [item["path"] for item in overlapping]
        else:
            if os.path.exists(base_path):
                base_paths = [base_path]
            else:
                logger.error(f"参考底图不存在: {base_path}")
                return False

        if not base_paths:
            logger.error("没有有效的参考底图")
            return False

        logger.info(f"使用 {len(base_paths)} 张参考底图进行配准")

        reg = GeoBlockRegistrator(base_paths, target_path)
        success, max_lon_diff, max_lat_diff = reg.run(
            output_path, vis_path, grid_size=grid_size, max_coord_diff=max_coord_diff
        )
        return success

    except MemoryError as e:
        logger.error(f"精校正内存不足: {e}")
        logger.error("建议措施:")
        logger.error("  1. 关闭其他占用内存的程序")
        logger.error("  2. 减小影像尺寸或分块处理")
        logger.error("  3. 增加系统虚拟内存/交换空间")
        logger.error("  4. 升级物理内存")
        return False
    except RegistrationValidationError as e:
        logger.error(f"配准验证失败: {e}")
        return False
    except Exception as e:
        logger.error(f"配准过程出错: {e}")
        import traceback

        logger.error(traceback.format_exc())
        return False


# ==================== 镶嵌匀色相关函数 ====================


def create_distance_weight(valid_mask, feather_distance):
    """创建基于距离变换的权重图"""
    mask_uint8 = valid_mask.astype(np.uint8)
    dist = cv2.distanceTransform(mask_uint8, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    weight = np.clip(dist / feather_distance, 0, 1)
    weight[~valid_mask] = 0
    return weight.astype(np.float32)


def feather_mosaic(input_paths, output_path, feather_distance=50, nodata_value=None, build_overviews=True):
    """羽化镶嵌"""
    if len(input_paths) < 1:
        logger.warning("镶嵌需要至少1幅影像")
        return False

    if len(input_paths) == 1:
        logger.info("只有1幅影像，直接复制")
        shutil.copy(input_paths[0], output_path)
        return True

    logger.info("=" * 60)
    logger.info(
        f"开始羽化镶嵌, 输入影像数量: {len(input_paths)}, 羽化距离: {feather_distance} 像素"
    )
    logger.info("=" * 60)

    try:
        all_bounds = []
        src_files_info = []

        # 自动检测NoData值
        if nodata_value is None:
            try:
                with rasterio.open(input_paths[0]) as first_src:
                    detected_nodata = first_src.nodata
                    if detected_nodata is not None:
                        nodata_value = detected_nodata
                        logger.info(f"自动检测到NoData值: {nodata_value}")
                    else:
                        nodata_value = 0
                        logger.info(f"未检测到NoData，使用默认值: 0")
            except:
                nodata_value = 0
                logger.warning(f"NoData检测失败，使用默认值: 0")

        logger.info(f"使用NoData值: {nodata_value}")

        for path in input_paths:
            with rasterio.open(path) as src:
                all_bounds.append(src.bounds)
                src_files_info.append(
                    {
                        "path": path,
                        "bounds": src.bounds,
                        "transform": src.transform,
                        "crs": src.crs,
                        "width": src.width,
                        "height": src.height,
                        "count": src.count,
                        "dtype": src.dtypes[0],
                        "res": src.res,
                    }
                )

        left = min(b.left for b in all_bounds)
        bottom = min(b.bottom for b in all_bounds)
        right = max(b.right for b in all_bounds)
        top = max(b.top for b in all_bounds)

        out_crs = src_files_info[0]["crs"]
        out_res = src_files_info[0]["res"]
        band_count = src_files_info[0]["count"]
        dtype = src_files_info[0]["dtype"]

        out_width = int((right - left) / out_res[0])
        out_height = int((top - bottom) / out_res[1])
        out_transform = from_bounds(left, bottom, right, top, out_width, out_height)

        logger.info(f"输出尺寸: {out_width}x{out_height}")

        profile = {
            "driver": "GTiff",
            "height": out_height,
            "width": out_width,
            "count": band_count,
            "dtype": dtype,
            "crs": out_crs,
            "transform": out_transform,
            "nodata": nodata_value,
            "compress": "lzw",
            "predictor": 2,
            "tiled": True,
            "blockxsize": 512,
            "blockysize": 512,
            "bigtiff": "IF_SAFER",
        }

        block_size = 2048
        n_block_x = (out_width + block_size - 1) // block_size
        n_block_y = (out_height + block_size - 1) // block_size
        total_blocks = n_block_x * n_block_y

        logger.info(f"分块处理: {n_block_x}x{n_block_y} = {total_blocks} 块")

        with rasterio.open(output_path, "w", **profile) as dst:
            for by in range(n_block_y):
                for bx in range(n_block_x):
                    block_idx = by * n_block_x + bx + 1

                    col_off = bx * block_size
                    row_off = by * block_size
                    win_width = min(block_size, out_width - col_off)
                    win_height = min(block_size, out_height - row_off)

                    if block_idx % 10 == 1 or block_idx == total_blocks:
                        logger.info(f"处理块 {block_idx}/{total_blocks}...")

                    window = Window(col_off, row_off, win_width, win_height)
                    block_transform = rasterio.windows.transform(window, out_transform)
                    block_bounds = rasterio.windows.bounds(window, out_transform)

                    accumulated_data = np.zeros(
                        (band_count, win_height, win_width), dtype=np.float32
                    )
                    accumulated_weight = np.zeros(
                        (win_height, win_width), dtype=np.float32
                    )

                    for src_info in src_files_info:
                        src_bounds = src_info["bounds"]
                        if (
                            src_bounds.right < block_bounds[0]
                            or src_bounds.left > block_bounds[2]
                            or src_bounds.top < block_bounds[1]
                            or src_bounds.bottom > block_bounds[3]
                        ):
                            continue

                        with rasterio.open(src_info["path"]) as src:
                            resampled = np.zeros(
                                (band_count, win_height, win_width), dtype=np.float32
                            )
                            for i in range(band_count):
                                reproject(
                                    source=rasterio.band(src, i + 1),
                                    destination=resampled[i],
                                    src_transform=src.transform,
                                    src_crs=src.crs,
                                    dst_transform=block_transform,
                                    dst_crs=out_crs,
                                    resampling=WarpResampling.bilinear,
                                )

                            valid_mask = (
                                np.all(resampled != nodata_value, axis=0)
                                if band_count >= 3
                                else resampled[0] != nodata_value
                            )
                            if not valid_mask.any():
                                continue

                            weight = create_distance_weight(
                                valid_mask, feather_distance
                            )
                            for i in range(band_count):
                                accumulated_data[i] += resampled[i] * weight
                            accumulated_weight += weight

                    valid_output_mask = accumulated_weight > 0
                    if valid_output_mask.any():
                        safe_weight = accumulated_weight.copy()
                        safe_weight[~valid_output_mask] = 1
                        result = np.zeros(
                            (band_count, win_height, win_width), dtype=dtype
                        )
                        for i in range(band_count):
                            result[i] = (accumulated_data[i] / safe_weight).astype(
                                dtype
                            )
                            result[i][~valid_output_mask] = nodata_value
                    else:
                        result = np.full(
                            (band_count, win_height, win_width),
                            nodata_value,
                            dtype=dtype,
                        )

                    dst.write(result, window=window)

            if build_overviews:
                logger.info("构建影像金字塔...")
                dst.build_overviews([2, 4, 8, 16, 32, 64, 128], Resampling.average)

        logger.info(f"羽化镶嵌完成: {output_path}")
        return True

    except Exception as e:
        logger.error(f"羽化镶嵌过程出错: {e}")
        import traceback

        logger.error(traceback.format_exc())
        return False


def simple_mosaic(input_paths, output_path, method="first", build_overviews=True):
    """简单镶嵌函数"""
    if len(input_paths) < 1:
        return False
    if len(input_paths) == 1:
        shutil.copy(input_paths[0], output_path)
        return True

    logger.info(f"开始简单镶嵌，共 {len(input_paths)} 幅影像，方法: {method}")

    src_files = [rasterio.open(path) for path in input_paths]

    # 自动检测NoData
    detected_nodata = src_files[0].nodata if src_files[0].nodata is not None else 0
    logger.info(f"使用NoData值: {detected_nodata}")

    mosaic, out_transform = merge(src_files, method=method, nodata=detected_nodata)

    out_profile = src_files[0].profile.copy()
    out_profile.update(
        {
            "driver": "GTiff",
            "height": mosaic.shape[1],
            "width": mosaic.shape[2],
            "transform": out_transform,
            "count": mosaic.shape[0],
            "nodata": detected_nodata,
            "compress": "lzw",
            "tiled": True,
            "bigtiff": "IF_SAFER",
        }
    )

    with rasterio.open(output_path, "w", **out_profile) as dst:
        dst.write(mosaic)
        if build_overviews:
            dst.build_overviews([2, 4, 8, 16, 32, 64, 128], Resampling.average)

    for src in src_files:
        src.close()

    logger.info(f"简单镶嵌完成: {output_path}")
    return True


def mosaic_images(input_paths, output_path, method="first", feather_distance=0, build_overviews=True):
    """统一的镶嵌接口函数"""
    if method == "feather":
        if feather_distance <= 0:
            with rasterio.open(input_paths[0]) as src:
                feather_distance = max(50, min(src.width, src.height) // 20)
        return feather_mosaic(
            input_paths, output_path, feather_distance=feather_distance, build_overviews=build_overviews
        )
    else:
        return gdal_mosaic(input_paths, output_path)


def color_balance_to_reference(src_path, ref_path, output_path, block_size=4096, build_overviews=True):
    """
    将影像匀色到参考底图的颜色风格
    基于直方图统计匹配，与地理位置无关
    """
    logger.info("=" * 60)
    logger.info("开始单幅匀色处理")
    logger.info(f"待匀色影像: {os.path.basename(src_path)}")
    logger.info(f"参考底图: {os.path.basename(ref_path)}")

    try:
        # 读取基本信息
        with rasterio.open(src_path) as src_ds:
            src_band_count = src_ds.count
            src_nodata = src_ds.nodata if src_ds.nodata is not None else 0
            src_width = src_ds.width
            src_height = src_ds.height
            src_profile = src_ds.profile.copy()

        with rasterio.open(ref_path) as ref_ds:
            ref_band_count = ref_ds.count
            ref_nodata = ref_ds.nodata if ref_ds.nodata is not None else 0
            ref_width = ref_ds.width
            ref_height = ref_ds.height

        process_band_count = min(src_band_count, ref_band_count)
        logger.info(f"源影像: {src_width}x{src_height}, {src_band_count}波段")
        logger.info(f"参考底图: {ref_width}x{ref_height}, {ref_band_count}波段")
        logger.info(f"处理波段数: {process_band_count}")
        logger.info(f"输入NoData值: {src_nodata}")

        # ========== 第一步：采样统计 ==========
        logger.info("第一步: 采样统计颜色分布...")

        src_stats = []
        ref_stats = []

        with rasterio.open(src_path) as src_ds, rasterio.open(ref_path) as ref_ds:
            for band_idx in range(process_band_count):
                # 采样源影像
                src_samples = _sample_image_band(
                    src_ds, band_idx + 1, src_nodata, block_size, max_samples=100000
                )

                # 采样参考底图
                ref_samples = _sample_image_band(
                    ref_ds, band_idx + 1, ref_nodata, block_size, max_samples=100000
                )

                # 计算统计值
                if len(src_samples) > 0:
                    src_mean = np.mean(src_samples)
                    src_std = max(np.std(src_samples), 1e-5)
                else:
                    logger.warning(f"波段 {band_idx + 1}: 源影像无有效采样")
                    src_mean, src_std = 128, 50

                if len(ref_samples) > 0:
                    ref_mean = np.mean(ref_samples)
                    ref_std = max(np.std(ref_samples), 1e-5)
                else:
                    logger.warning(
                        f"波段 {band_idx + 1}: 参考底图无有效采样，使用源统计值"
                    )
                    ref_mean, ref_std = src_mean, src_std

                src_stats.append((src_mean, src_std))
                ref_stats.append((ref_mean, ref_std))

                logger.info(
                    f"波段 {band_idx + 1}: 源 mean={src_mean:.2f}, std={src_std:.2f} | "
                    f"参考 mean={ref_mean:.2f}, std={ref_std:.2f}"
                )

        # ========== 第二步：计算匀色参数 ==========
        logger.info("第二步: 计算匀色参数...")

        color_params = []
        for i in range(process_band_count):
            src_mean, src_std = src_stats[i]
            ref_mean, ref_std = ref_stats[i]
            gain = ref_std / src_std
            offset = ref_mean - (src_mean * gain)
            color_params.append((gain, offset))
            logger.info(f"波段 {i + 1}: gain={gain:.4f}, offset={offset:.4f}")

        # ========== 第三步：分块应用匀色 ==========
        logger.info("第三步: 分块应用匀色...")

        src_profile.update(
            {
                "driver": "GTiff",
                "dtype": "uint8",
                "count": src_band_count,
                "nodata": src_nodata,  # 继承输入NoData
                "compress": "lzw",
                "tiled": True,
                "blockxsize": 512,
                "blockysize": 512,
                "bigtiff": "IF_SAFER",
            }
        )

        logger.info(f"输出NoData值: {src_nodata}")

        n_blocks_x = (src_width + block_size - 1) // block_size
        n_blocks_y = (src_height + block_size - 1) // block_size
        total_blocks = n_blocks_x * n_blocks_y

        with rasterio.open(src_path) as src_ds, rasterio.open(
            output_path, "w", **src_profile
        ) as dst:
            block_count = 0

            for by in range(n_blocks_y):
                for bx in range(n_blocks_x):
                    block_count += 1

                    if block_count % 20 == 1 or block_count == total_blocks:
                        logger.info(f"匀色处理块 {block_count}/{total_blocks}...")

                    col_off = bx * block_size
                    row_off = by * block_size
                    win_width = min(block_size, src_width - col_off)
                    win_height = min(block_size, src_height - row_off)

                    window = Window(col_off, row_off, win_width, win_height)
                    src_block = src_ds.read(window=window)
                    out_block = np.zeros_like(src_block, dtype=np.uint8)

                    for band_idx in range(src_band_count):
                        band_data = src_block[band_idx].astype(np.float32)
                        valid_mask = (band_data != src_nodata) & (band_data > 0)

                        if band_idx < process_band_count:
                            gain, offset = color_params[band_idx]
                            matched = band_data * gain + offset
                            # 如果NoData是255，有效像素范围是0-254
                            if src_nodata == 255:
                                matched = np.clip(matched, 0, 254)
                            else:
                                matched = np.clip(matched, 0, 255)
                            out_block[band_idx] = matched.astype(np.uint8)
                            out_block[band_idx][~valid_mask] = src_nodata
                        else:
                            if src_nodata == 255:
                                out_block[band_idx] = np.clip(band_data, 0, 254).astype(
                                    np.uint8
                                )
                            else:
                                out_block[band_idx] = np.clip(band_data, 0, 255).astype(
                                    np.uint8
                                )
                            out_block[band_idx][~valid_mask] = src_nodata

                    dst.write(out_block, window=window)

            
            if build_overviews:
                logger.info("构建影像金字塔...")
                dst.build_overviews([2, 4, 8, 16, 32, 64, 128], Resampling.average)

        logger.info(f"单幅匀色完成: {output_path}")
        logger.info("=" * 60)
        return output_path

    except Exception as e:
        logger.error(f"匀色处理失败: {e}")
        import traceback

        logger.error(traceback.format_exc())
        raise


def _sample_image_band(
    dataset, band_num, nodata_val, block_size=4096, max_samples=100000
):
    """
    从影像中随机采样指定波段的像素值
    """
    width = dataset.width
    height = dataset.height

    n_blocks_x = (width + block_size - 1) // block_size
    n_blocks_y = (height + block_size - 1) // block_size
    total_blocks = n_blocks_x * n_blocks_y

    # 采样约10%的块，或者至少1块
    sample_block_count = max(1, min(total_blocks, int(total_blocks * 0.1)))

    # 随机选择要采样的块
    if total_blocks > sample_block_count:
        block_indices = np.random.choice(
            total_blocks, sample_block_count, replace=False
        )
    else:
        block_indices = np.arange(total_blocks)

    all_samples = []
    samples_per_block = max(1000, max_samples // sample_block_count)

    for block_idx in block_indices:
        by = block_idx // n_blocks_x
        bx = block_idx % n_blocks_x

        col_off = bx * block_size
        row_off = by * block_size
        win_width = min(block_size, width - col_off)
        win_height = min(block_size, height - row_off)

        if win_width <= 0 or win_height <= 0:
            continue

        window = Window(col_off, row_off, win_width, win_height)

        try:
            block_data = dataset.read(band_num, window=window)

            # 提取有效像素
            valid_mask = (
                (block_data != nodata_val) & (block_data > 0) & np.isfinite(block_data)
            )
            valid_pixels = block_data[valid_mask]

            if len(valid_pixels) > 0:
                # 随机采样
                if len(valid_pixels) > samples_per_block:
                    valid_pixels = np.random.choice(
                        valid_pixels, samples_per_block, replace=False
                    )
                all_samples.extend(valid_pixels.tolist())
        except Exception as e:
            logger.debug(f"采样块 ({bx}, {by}) 时出错: {e}")
            continue

        # 如果已经采够了就停止
        if len(all_samples) >= max_samples:
            break

    return np.array(all_samples[:max_samples])


# ==================== 6S大气校正类与函数 ====================

class GF6SCorrector:
    def __init__(self, dem_path, srf_dir=SRF_DEFAULT_DIR):
        self.dem_path = dem_path
        self.srf_dir = srf_dir
        self.sixs = SixS()
        
    def get_xml_val(self, dom, tags, default=None):
        for tag in tags:
            nodes = dom.getElementsByTagName(tag)
            if nodes and nodes[0].firstChild:
                return nodes[0].firstChild.data.strip()
        return default

    def parse_xml_metadata(self, xml_path):
        dom = xml.dom.minidom.parse(xml_path)
        sat_id = self.get_xml_val(dom, ['SatelliteID'])
        sen_id = self.get_xml_val(dom, ['SensorID'])
        
        # 使用全局 get_sensor_key 确保一致性
        sensor_key = get_sensor_key(sat_id, sen_id)
        if not sensor_key:
            sensor_key = f"{sat_id}_{sen_id}"
            
        solar_z = float(self.get_xml_val(dom, ['SolarZenith', 'SolarAngle'], 0))
        solar_a = float(self.get_xml_val(dom, ['SolarAzimuth'], 0))
        sat_z = float(self.get_xml_val(dom, ['SatelliteZenith', 'ViewZenith', 'ViewAngle'], 0))
        sat_a = float(self.get_xml_val(dom, ['SatelliteAzimuth', 'ViewAzimuth'], 0))
        center_time = self.get_xml_val(dom, ['CenterTime', 'Time'], '2024-01-01 12:00:00')
        parts = center_time.split(' ')[0].split('-')
        month, day = int(parts[1]), int(parts[2])
        tl_lat = float(self.get_xml_val(dom, ['TopLeftLatitude'], 0))
        br_lat = float(self.get_xml_val(dom, ['BottomRightLatitude'], 0))
        tl_lon = float(self.get_xml_val(dom, ['TopLeftLongitude'], 0))
        br_lon = float(self.get_xml_val(dom, ['BottomRightLongitude'], 0))
        
        doy = self.date_to_doy(month, day)
        d = 1.0 - 0.01672 * math.cos(math.radians((doy - 3) * 360 / 365))
        
        return {
            'sensor_key': sensor_key,
            'solar_z': solar_z, 'solar_a': solar_a,
            'view_z': sat_z, 'view_a': sat_a,
            'month': month, 'day': day,
            'center_lat': (tl_lat + br_lat) / 2.0,
            'center_lon': (tl_lon + br_lon) / 2.0,
            'doy': doy,
            'sun_earth_distance': d
        }

    def date_to_doy(self, month, day):
        month_days = [31,28,31,30,31,30,31,31,30,31,30,31]
        doy = sum(month_days[:month-1]) + day
        return doy

    def get_mean_dem(self, lon, lat):
        if not os.path.exists(self.dem_path): return 0.05
        try:
            ds = gdal.Open(self.dem_path)
            gt = ds.GetGeoTransform()
            px = int((lon - gt[0]) / gt[1])
            py = int((lat - gt[3]) / gt[5])
            if px < 0 or py < 0 or px >= ds.RasterXSize or py >= ds.RasterYSize:
                return 0.05
            val = ds.GetRasterBand(1).ReadAsArray(px, py, 1, 1)
            return max(0, val[0][0] / 1000.0) if val is not None else 0.05
        except: 
            return 0.05

    def load_resampled_srf(self, sensor_key, band_idx):
        filename = SRF_FILE_MAP.get(sensor_key)
        if not filename: return None
        filepath = os.path.join(self.srf_dir, filename)
        if not os.path.exists(filepath): return None
        try:
            df = pd.read_excel(filepath)
            col_name = BAND_COL_MAP.get(band_idx)
            if col_name not in df.columns: return None
            
            wv_col = None
            for c in df.columns:
                if '波长' in c or 'nm' in c or 'Wavelength' in c:
                    wv_col = c
                    break
            if wv_col is None: return None
            
            w_raw = df[wv_col].values 
            if np.max(w_raw) > 20: w_raw = w_raw / 1000.0
            r_raw = df[col_name].values
            
            valid_mask = (w_raw > 0) & (r_raw >= 0)
            w_raw = w_raw[valid_mask]
            r_raw = r_raw[valid_mask]
            
            if len(w_raw) < 2: return None
            
            start_w = np.min(w_raw)
            end_w = np.max(w_raw)
            new_w = np.arange(start_w, end_w + 0.0025, 0.0025)
            
            f = interp1d(w_raw, r_raw, kind='linear', fill_value=0, bounds_error=False)
            new_r = f(new_w)
            
            srf_sum = np.sum(new_r) * 0.0025
            if srf_sum > 0: new_r = new_r / srf_sum
            
            return start_w, end_w, new_r.tolist()
        except Exception as e:
            logger.error(f"加载SRF失败: {e}")
            return None

    def calculate_ndvi_ndwi(self, b1, b2, b3, b4):
        eps = 1e-8
        ndvi = (b4 - b3) / (b4 + b3 + eps)
        ndwi = (b2 - b4) / (b2 + b4 + eps)
        return ndvi, ndwi

    def calculate_rayleigh_optical_depth(self, wavelength, solar_z, lat):
        try:
            h = self.get_mean_dem(0, lat)
            solar_z = np.clip(solar_z, 0, 89.9)
            cos_sz = np.cos(np.deg2rad(solar_z))
            if cos_sz <= 0.01: cos_sz = 0.01
            
            air_mass = 1 / (cos_sz + 0.50572 * (96.07995 - solar_z) ** -1.6364)
            air_mass = air_mass * np.exp(-h / 8.4)
            
            tau_rayleigh_550 = 0.0145 * (1 + 0.00113 * lat ** 2 - 0.00013 * lat ** 4)
            tau_rayleigh = tau_rayleigh_550 * (0.55 / wavelength) ** 4
            return max(tau_rayleigh * air_mass, 1e-4)
        except:
            return 0.05

    def extract_global_dark_pixels(self, b1, valid_mask):
        try:
            b1_valid = b1[valid_mask]
            if b1_valid.size == 0: return np.zeros_like(b1, dtype=bool)
            
            dark_blue_upper = np.percentile(b1_valid, GLOBAL_DARK_PIXEL_PERCENT)
            dark_blue_upper = min(dark_blue_upper, DARK_TARGET_BLUE_REF_THRESH)
            dark_blue_lower = GLOBAL_DARK_BLUE_LOWER
            
            return (b1 >= dark_blue_lower) & (b1 <= dark_blue_upper) & valid_mask
        except:
            return np.zeros_like(b1, dtype=bool)

    def dark_blue_aod_retrieval(self, ds, meta, esun_list):
        try:
            b1 = ds.GetRasterBand(1).ReadAsArray().astype(np.float32)
            b2 = ds.GetRasterBand(2).ReadAsArray().astype(np.float32)
            b3 = ds.GetRasterBand(3).ReadAsArray().astype(np.float32)
            b4 = ds.GetRasterBand(4).ReadAsArray().astype(np.float32)
            
            b1 = np.clip(b1, 0, REFLECTANCE_CLIP_MAX)
            b2 = np.clip(b2, 0, REFLECTANCE_CLIP_MAX)
            b3 = np.clip(b3, 0, REFLECTANCE_CLIP_MAX)
            b4 = np.clip(b4, 0, REFLECTANCE_CLIP_MAX)
            
            valid_mask = (b1 > 0) & (b1 != -9999) & (b4 > 0) & (b4 != -9999)
            valid_count = np.sum(valid_mask)
            if valid_count == 0: 
                logger.warning("没有找到有效像素")
                return None
            
            # 简单的辐射定标检查
            if np.mean(b1[valid_mask]) > 1 and np.max(b1[valid_mask]) < 100:
                b1 /= 100
                b2 /= 100
                b3 /= 100
                b4 /= 100
            
            ndvi, ndwi = self.calculate_ndvi_ndwi(b1, b2, b3, b4)
            
            vegetation_dark_mask = (ndvi > DARK_TARGET_NDVI_THRESH) & (b1 < DARK_TARGET_BLUE_REF_THRESH) & (b3 < DARK_TARGET_RED_REF_THRESH) & valid_mask
            water_dark_mask = (ndwi > DARK_TARGET_NDWI_THRESH) & (b1 < DARK_TARGET_BLUE_REF_THRESH) & valid_mask
            global_dark_mask = self.extract_global_dark_pixels(b1, valid_mask)
            
            dark_target_mask = vegetation_dark_mask | water_dark_mask | global_dark_mask
            dark_pixel_count = np.sum(dark_target_mask)
            
            logger.info(f"有效像素数: {valid_count}, 暗像元数: {dark_pixel_count} (Veg:{np.sum(vegetation_dark_mask)}, Water:{np.sum(water_dark_mask)}, Global:{np.sum(global_dark_mask)})")
            
            if dark_pixel_count < MIN_VALID_DARK_PIXELS: 
                logger.warning(f"暗像元数量不足 ({dark_pixel_count} < {MIN_VALID_DARK_PIXELS})")
                return None
            
            b1_dark = b1[dark_target_mask]
            lambda_blue = BAND_WAVELENGTH_MAP[1]
            tau_rayleigh_blue = self.calculate_rayleigh_optical_depth(lambda_blue, meta['solar_z'], meta['center_lat'])
            rho_rayleigh = np.exp(-tau_rayleigh_blue)
            
            rho_aerosol_blue = b1_dark - rho_rayleigh + AEROSOL_SIGNAL_OFFSET
            rho_aerosol_blue = np.clip(rho_aerosol_blue, 1e-6, None)
            
            aod_blue = np.mean(rho_aerosol_blue) / rho_rayleigh
            aod_blue = max(aod_blue, AOD_MIN_THRESH)
            aod_550 = aod_blue * ((lambda_blue / 0.55) ** ANGSTROM_ALPHA)
            
            return aod_550 if 0 < aod_550 < 3.0 else None
        except Exception as e:
            logger.warning(f"深蓝算法AOD反演失败: {e}")
            return None

    def run_6s(self, meta, srf_info, aod_550):
        try:
            s = SixS()
            s.geometry = Geometry.User()
            s.geometry.solar_z = meta['solar_z']
            s.geometry.solar_a = meta['solar_a']
            s.geometry.view_z = meta['view_z']
            s.geometry.view_a = meta['view_a']
            s.geometry.month = meta['month']
            s.geometry.day = meta['day']
            
            lat = abs(meta['center_lat'])
            month = meta['month']
            atmos_desc = "Unknown"
            if lat < 15:
                s.atmos_profile = AtmosProfile.PredefinedType(AtmosProfile.Tropical)
                atmos_desc = "Tropical"
            elif 15 <= lat <= 60:
                if 4 <= month <= 9:
                    s.atmos_profile = AtmosProfile.PredefinedType(AtmosProfile.MidlatitudeSummer)
                    atmos_desc = "MidlatitudeSummer"
                else:
                    s.atmos_profile = AtmosProfile.PredefinedType(AtmosProfile.MidlatitudeWinter)
                    atmos_desc = "MidlatitudeWinter"
            else:
                if 4 <= month <= 9:
                    s.atmos_profile = AtmosProfile.PredefinedType(AtmosProfile.SubarcticSummer)
                    atmos_desc = "SubarcticSummer"
                else:
                    s.atmos_profile = AtmosProfile.PredefinedType(AtmosProfile.SubarcticWinter)
                    atmos_desc = "SubarcticWinter"
            
            s.aero_profile = AERO_PROFILE
            s.aot550 = aod_550
            
            target_alt = self.get_mean_dem(meta['center_lon'], meta['center_lat'])
            s.altitudes.set_target_custom_altitude(target_alt)
            s.altitudes.set_sensor_satellite_level()
            
            logger.info(f"  [6S内部] 模式:{atmos_desc}, AOD:{aod_550:.3f}, Alt:{target_alt:.3f}km")
            
            sw, ew, filt = srf_info
            s.wavelength = Wavelength(sw, ew, filt)
            s.atmos_corr = AtmosCorr.AtmosCorrLambertianFromRadiance(0.0)
            
            s.run()
            return s.outputs.coef_xa, s.outputs.coef_xb, s.outputs.coef_xc
        except Exception as e:
            logger.error(f"6S模型运行失败: {e}")
            return None, None, None

def atmospheric_correction(input_path, output_path, xml_path, srf_dir, dem_path):
    """执行大气校正"""
    try:
        logger.info("=" * 60)
        logger.info("开始大气校正处理")
        logger.info(f"输入影像: {input_path}")
        logger.info(f"XML元数据: {xml_path}")
        logger.info(f"输出路径: {output_path}")

        corrector = GF6SCorrector(dem_path, srf_dir)
        meta = corrector.parse_xml_metadata(xml_path)
        
        logger.info(f"传感器: {meta['sensor_key']}")
        logger.info(f"拍摄时间: {meta['month']}月{meta['day']}日 (DOY: {meta['doy']})")
        logger.info(f"中心位置: Lat {meta['center_lat']:.4f}, Lon {meta['center_lon']:.4f}")
        logger.info(f"太阳天顶角: {meta['solar_z']:.4f}°, 观测天顶角: {meta['view_z']:.4f}°")
        logger.info(f"日地距离因子: {meta['sun_earth_distance']:.6f}")

        ds = gdal.Open(input_path)
        if not ds: return False
        
        logger.info(f"影像尺寸: {ds.RasterXSize}x{ds.RasterYSize}, 波段数: {ds.RasterCount}")

        # 获取ESUN
        esun_all = CALIBRATION_DB.get(meta['sensor_key'], {}).get('esun', [])
        if len(esun_all) < 5:
            logger.warning(f"未找到传感器ESUN: {meta['sensor_key']}")
            return False
        ms_esun = esun_all[1:5]
        logger.info(f"使用ESUN: {ms_esun}")
        
        # 反演AOD
        logger.info("开始AOD反演(深蓝算法)...")
        aod_550 = corrector.dark_blue_aod_retrieval(ds, meta, ms_esun)
        if aod_550 is None:
            aod_550 = DEFAULT_AOD
            logger.info(f"反演失败或无有效暗像元, 使用默认AOD: {aod_550}")
        else:
            logger.info(f"反演AOD成功: {aod_550:.4f}")
            
        # 准备输出
        driver = gdal.GetDriverByName('GTiff')
        out_ds = driver.Create(output_path, ds.RasterXSize, ds.RasterYSize, ds.RasterCount, gdal.GDT_Float32,
                              options=["COMPRESS=LZW", "TILED=YES", "BIGTIFF=YES", "INTERLEAVE=BAND", "PHOTOMETRIC=MINISBLACK"])
        out_ds.SetGeoTransform(ds.GetGeoTransform())
        out_ds.SetProjection(ds.GetProjection())
        
        solar_z = meta['solar_z']
        cos_sz = max(np.cos(np.deg2rad(solar_z)), 0.01)
        
        block_size = 2048
        total_blocks_y = (ds.RasterYSize + block_size - 1) // block_size
        total_blocks_x = (ds.RasterXSize + block_size - 1) // block_size
        total_blocks = total_blocks_x * total_blocks_y
        logger.info(f"分块处理: {total_blocks_x}x{total_blocks_y} = {total_blocks} 块")

        for b in range(ds.RasterCount):
            band_idx = b + 1
            logger.info(f"处理波段 {band_idx}/{ds.RasterCount} ...")
            
            srf_info = corrector.load_resampled_srf(meta['sensor_key'], band_idx)
            if not srf_info: 
                logger.warning(f"  无法加载SRF, 跳过波段 {band_idx}")
                continue
            
            xa, xb, xc = corrector.run_6s(meta, srf_info, aod_550)
            if xa is None: 
                logger.warning(f"  6S模型计算失败, 跳过波段 {band_idx}")
                continue
            
            logger.info(f"  6S系数: xa={xa:.4e}, xb={xb:.4e}, xc={xc:.4e}")

            in_band = ds.GetRasterBand(band_idx)
            out_band = out_ds.GetRasterBand(band_idx)
            in_nodata = in_band.GetNoDataValue()
            if in_nodata is not None:
                out_band.SetNoDataValue(in_nodata)
            
            processed_blocks = 0
            for y in range(0, ds.RasterYSize, block_size):
                ys = min(block_size, ds.RasterYSize - y)
                for x in range(0, ds.RasterXSize, block_size):
                    xs = min(block_size, ds.RasterXSize - x)
                    
                    data = in_band.ReadAsArray(x, y, xs, ys).astype(np.float32)
                    # 继承输入NoData：仅对NoData/非有限值做掩膜，避免把有效的0值误判为无效
                    if in_nodata is None:
                        mask = ~np.isfinite(data)
                        nodata_fill = 0.0
                    else:
                        mask = (data == in_nodata) | (~np.isfinite(data))
                        nodata_fill = float(in_nodata)
                    
                    # TOA反射率转辐射率
                    esun = ms_esun[b]
                    d_sq = meta['sun_earth_distance'] ** 2
                    rad = (data * esun * cos_sz) / (np.pi * d_sq)
                    
                    # 6S校正
                    y_val = xa * rad - xb
                    surf_ref = y_val / (1.0 + xc * y_val)
                    
                    # 修正：负值截断为0，Mask区域设为0
                    surf_ref = np.nan_to_num(surf_ref, nan=nodata_fill, posinf=nodata_fill, neginf=nodata_fill)
                    surf_ref[surf_ref < 0] = 0.0
                    surf_ref[mask] = nodata_fill
                    
                    out_band.WriteArray(surf_ref, x, y)
                    
                    processed_blocks += 1
                    if processed_blocks % 10 == 0 or processed_blocks == total_blocks:
                         logger.info(f"  波段 {band_idx} 进度: {processed_blocks}/{total_blocks} 块")

            out_band.ComputeStatistics(False)
            
        out_ds = None
        ds = None
        logger.info("大气校正完成")
        logger.info("=" * 60)
        return True
    except Exception as e:
        logger.error(f"大气校正异常: {e}")
        logger.error(traceback.format_exc())
        return False


# ==================== 主流程函数 ====================


def process_single_scene(
    scene_id,
    scene_data,
    output_folder,
    dem_path,
    pixel_size=None,
    use_utm=False,
    enable_radiometric_calibration=False,
    radiometric_output_type="reflectance_scaled",
    enable_atmospheric_correction=False,
    srf_dir=SRF_DEFAULT_DIR,
    enable_fine_registration=False,
    base_image_path=None,
    registration_grid_size=(4, 4),
    max_coord_diff=0.5,
    enable_single_color_balance=False,
    color_reference_image=None,
    build_overviews=True,
    fusion_method="brovey",
):
    """处理单个场景: 粗校正 + 辐射定标(可选) + 大气校正(可选) + 融合(brovey/nndiffuse) + 精校正(可选) + 单幅匀色(可选)"""
    result = {
        "scene_id": scene_id,
        "pan_ortho": None,
        "mss_ortho": None,
        "pan_calibrated": None,
        "mss_calibrated": None,
        "mss_atcor": None,
        "fused": None,
        "registered": None,
        "color_balanced": None,
        "final_output": None,
        "success": False,
        "error": None,
    }

    logger.info("=" * 60)
    logger.info(f"处理场景: {scene_id}")
    logger.info("=" * 60)

    if not scene_data.get("PAN") or not scene_data.get("MSS"):
        result["error"] = "缺少PAN或MSS文件"
        logger.error(result["error"])
        return result

    # 定义输出路径
    pan_ortho_path = os.path.join(output_folder, f"{scene_id}_PAN_ortho.tif")
    mss_ortho_path = os.path.join(output_folder, f"{scene_id}_MSS_ortho.tif")
    pan_calibrated_path = os.path.join(output_folder, f"{scene_id}_PAN_calibrated.tif")
    mss_calibrated_path = os.path.join(output_folder, f"{scene_id}_MSS_calibrated.tif")
    mss_atcor_path = os.path.join(output_folder, f"{scene_id}_MSS_atcor.tif")
    fused_path = os.path.join(output_folder, f"{scene_id}_fused.tif")
    registered_path = os.path.join(output_folder, f"{scene_id}_registered.tif")
    rgb_path = os.path.join(output_folder, f"{scene_id}_rgb.tif")
    color_balanced_path = os.path.join(output_folder, f"{scene_id}_color_balanced.tif")
    vis_path = os.path.join(output_folder, f"{scene_id}_registration_vis.jpg")

    try:
        # Step 1: PAN粗校正
        logger.info("-" * 40)
        logger.info("Step 1: PAN粗校正")
        if not rpc_ortho_auto(
            scene_data["PAN"]["tiff"], dem_path, pan_ortho_path, pixel_size, use_utm
        ):
            result["error"] = "PAN粗校正失败"
            return result
        result["pan_ortho"] = pan_ortho_path

        # Step 2: MSS粗校正
        logger.info("-" * 40)
        logger.info("Step 2: MSS粗校正")
        if not rpc_ortho_auto(
            scene_data["MSS"]["tiff"], dem_path, mss_ortho_path, pixel_size, use_utm
        ):
            result["error"] = "MSS粗校正失败"
            return result
        result["mss_ortho"] = mss_ortho_path

        # Step 3: 辐射定标(可选)
        pan_for_fusion = pan_ortho_path
        mss_for_fusion = mss_ortho_path

        if enable_radiometric_calibration:
            logger.info("-" * 40)
            logger.info("Step 3: 辐射定标")

            pan_xml_path = scene_data["PAN"].get("xml")
            mss_xml_path = scene_data["MSS"].get("xml")

            if not pan_xml_path and mss_xml_path:
                pan_xml_path = mss_xml_path
            if not mss_xml_path and pan_xml_path:
                mss_xml_path = pan_xml_path

            if pan_xml_path:
                logger.info("--- PAN辐射定标 ---")
                pan_calib_params = parse_calibration_xml(pan_xml_path)
                if pan_calib_params:
                    if radiometric_calibration(
                        pan_ortho_path,
                        pan_calibrated_path,
                        pan_calib_params,
                        is_pan=True,
                        output_type=radiometric_output_type,
                        build_overviews=build_overviews,
                    ):
                        result["pan_calibrated"] = pan_calibrated_path
                        pan_for_fusion = pan_calibrated_path

            if mss_xml_path:
                logger.info("--- MSS辐射定标 ---")
                mss_calib_params = parse_calibration_xml(mss_xml_path)
                if mss_calib_params:
                    if radiometric_calibration(
                        mss_ortho_path,
                        mss_calibrated_path,
                        mss_calib_params,
                        is_pan=False,
                        output_type=radiometric_output_type,
                        build_overviews=build_overviews,
                    ):
                        result["mss_calibrated"] = mss_calibrated_path
                        mss_for_fusion = mss_calibrated_path

        # Step 3.5: 大气校正(可选)
        if enable_atmospheric_correction:
            logger.info("-" * 40)
            logger.info("Step 3.5: 大气校正")
            
            # 确保有XML
            target_xml = scene_data["MSS"].get("xml")
            if not target_xml:
                target_xml = scene_data["PAN"].get("xml")
            print(target_xml)
            print(srf_dir)
            print(os.path.exists(srf_dir))
            if target_xml and srf_dir and os.path.exists(srf_dir):
                # 输入必须是辐射定标后的MSS
                if mss_for_fusion == mss_calibrated_path:
                     if atmospheric_correction(
                        mss_calibrated_path,
                        mss_atcor_path,
                        target_xml,
                        srf_dir,
                        dem_path
                    ):
                        # 更新融合输入为大气校正后的结果
                        mss_for_fusion = mss_atcor_path
                        result["mss_atcor"] = mss_atcor_path
                else:
                    logger.warning("大气校正跳过: 未进行辐射定标或无有效MSS输入")
            else:
                logger.warning("大气校正跳过: 缺少XML或SRF目录")

        # Step 4: 影像融合 (支持 brovey / nndiffuse)
        logger.info("-" * 40)
        logger.info(f"Step 4: 影像融合 (算法: {fusion_method})")
        if fusion_method == "nndiffuse":
            fusion_ok = nndiffuse_fusion(pan_for_fusion, mss_for_fusion, fused_path, build_overviews=build_overviews)
        else:
            fusion_ok = brovey_fusion_minmax(pan_for_fusion, mss_for_fusion, fused_path, build_overviews=build_overviews)
        if not fusion_ok:
            result["error"] = f"融合失败 ({fusion_method})"
            return result
        result["fused"] = fused_path
        result["final_output"] = fused_path

        # Step 5: 精校正(可选)
        if enable_fine_registration:
            logger.info("-" * 40)
            logger.info("Step 5: 精校正")
            if base_image_path:
                if geo_registration(
                    base_image_path,
                    fused_path,
                    registered_path,
                    vis_path,
                    registration_grid_size,
                    max_coord_diff,
                ):
                    result["registered"] = registered_path
                    result["final_output"] = registered_path
                else:
                    result["error"] = "精校正失败"
                    return result
            else:
                logger.warning("未指定参考底图，跳过精校正")
        

        # Step 6: 单幅匀色(可选)
        if enable_single_color_balance:
            logger.info("-" * 40)
            logger.info("Step 6: 单幅匀色")
            result["final_output"] = registered_path
            shell_command(f"gdal_translate -b 3 -b 2 -b 1 {result['final_output']} {rgb_path}")
            result["final_output"] = rgb_path
            
            if color_reference_image and os.path.exists(color_reference_image):
                try:
                    res = color_balance(result["final_output"], color_balanced_path, method='percent')
                    if res:
                        result["color_balanced"] = color_balanced_path
                        result["final_output"] = color_balanced_path
                    else:
                        result["error"] = "单幅匀色失败"
                except Exception as e:
                    result["error"] = f"单幅匀色失败: {e}"
                    return result
        result["success"] = True
        logger.info(f"场景 {scene_id} 处理完成!")

    except Exception as e:
        result["error"] = str(e)
        logger.error(f"处理场景 {scene_id} 时发生错误", exc_info=True)

    return result


def batch_preprocess_pipeline(
    input_folder,
    output_folder,
    dem_path,
    pixel_size=None,
    use_utm=False,
    enable_radiometric_calibration=False,
    radiometric_output_type="reflectance_scaled",
    enable_atmospheric_correction=False,
    srf_dir=SRF_DEFAULT_DIR,
    enable_fine_registration=False,
    base_image_path=None,
    registration_grid_size=(4, 4),
    max_coord_diff=0.5,
    enable_single_color_balance=False,
    single_color_reference=None,
    enable_mosaic=False,
    mosaic_method="first",
    feather_distance=0,
    enable_final_color_balance=False,
    final_reference_image=None,
    build_overviews=True,
    fusion_method="brovey",
):
    """批量卫星影像预处理流水线"""
    logger.info("=" * 70)
    logger.info("卫星影像批量预处理流水线")
    logger.info(
        "功能: 粗校正 + 辐射定标(可选) + 大气校正(可选) + 融合 + 精校正(可选) + 匀色(可选) + 镶嵌(可选)"
    )
    logger.info("=" * 70)

    # 检查输入
    if not os.path.exists(input_folder):
        logger.error(f"输入文件夹不存在: {input_folder}")
        return None
    if not os.path.exists(dem_path):
        logger.error(f"DEM文件不存在: {dem_path}")
        return None

    # 检查精校正参考底图
    if enable_fine_registration:
        if not base_image_path:
            logger.error("启用精校正时必须指定参考底图路径")
            return None
        if not os.path.exists(base_image_path):
            logger.error(f"参考底图路径不存在: {base_image_path}")
            return None
        if os.path.isdir(base_image_path):
            logger.info(f"参考底图文件夹: {base_image_path}")
        else:
            logger.info(f"参考底图文件: {base_image_path}")

    # 创建输出文件夹
    os.makedirs(output_folder, exist_ok=True)

    # 扫描场景
    scenes = scan_input_directory(input_folder)
    if not scenes:
        logger.error("未找到任何可处理的场景")
        return None

    logger.info(f"共找到 {len(scenes)} 个完整场景")

    results = {
        "total": len(scenes),
        "success": 0,
        "failed": 0,
        "details": [],
        "mosaic_output": None,
        "final_output": None,
    }

    # 处理每个场景
    for i, (scene_id, scene_data) in enumerate(scenes.items(), 1):
        logger.info(f"\n处理进度: [{i}/{len(scenes)}]")

        result = process_single_scene(
            scene_id,
            scene_data,
            output_folder,
            dem_path,
            pixel_size,
            use_utm,
            enable_radiometric_calibration,
            radiometric_output_type,
            enable_atmospheric_correction,
            srf_dir,
            enable_fine_registration,
            base_image_path,
            registration_grid_size,
            max_coord_diff,
            enable_single_color_balance,
            single_color_reference,
            build_overviews,
            fusion_method,
        )

        results["details"].append(result)
        if result["success"]:
            results["success"] += 1
        else:
            results["failed"] += 1

    # 镶嵌处理
    if enable_mosaic and results["success"] >= 1:
        logger.info("\n开始镶嵌处理")
        mosaic_inputs = [
            d["final_output"]
            for d in results["details"]
            if d["success"] and d.get("final_output")
        ]

        if mosaic_inputs:
            mosaic_output_path = os.path.join(output_folder, "mosaic_result.tif")
            if mosaic_images(
                mosaic_inputs, mosaic_output_path, mosaic_method, feather_distance, build_overviews
            ):
                results["mosaic_output"] = mosaic_output_path
                results["final_output"] = mosaic_output_path

                # 整体匀色
                if (
                    enable_final_color_balance
                    and final_reference_image
                    and os.path.exists(final_reference_image)
                ):
                    final_output_path = os.path.join(output_folder, "final_result.tif")
                    try:
                        color_balance_to_reference(
                            mosaic_output_path, final_reference_image, final_output_path, build_overviews=build_overviews
                        )
                        results["final_output"] = final_output_path
                    except Exception as e:
                        logger.error(f"整体匀色失败: {e}")

    # 打印总结
    logger.info("\n" + "=" * 70)
    logger.info(
        f"批量处理完成: 总计 {results['total']} 个, 成功 {results['success']} 个, 失败 {results['failed']} 个"
    )
    if results.get("final_output"):
        logger.info(f"最终输出: {results['final_output']}")
    logger.info("=" * 70)

    return results


def gf_preprocess(input_folder, output_folder):

     # ==================== 配置参数 ====================
    dem_path = os.path.join(REFRENCE_BASE_DIR, "上海DEM/上海DEM.tif") #粗校正DEM位置

    pixel_size = None
    use_utm = False  # 是否将默认的wgs84投影改成UTM投影，代码会自动解析坐标值，计算分带

    # 辐射定标配置
    enable_radiometric_calibration = True

    """
    关键！！！
    'radiance', 'reflectance', 'reflectance_scaled'，
    默认reflectance用作波段分析
    """
    radiometric_output_type = (
        "reflectance"  
    )

    # 6S大气校正配置
    enable_atmospheric_correction = True  # 该选项必须开
    srf_dir = SRF_DEFAULT_DIR  # 确保此路径存在，在代码108行，必须手动进行配置

    # 精校正配置
    enable_fine_registration = True
    base_image_path = os.path.join(REFRENCE_BASE_DIR, "IPM3上海参考底图")  # 文件夹或单个文件
    registration_grid_size = (15, 15)  # 分块计算，块与块进行配准，如果精校正过程出问题，可调整该参数
    max_coord_diff = 0.5  # 精校正配准后结果阈值，如果有阈值大于该指定值，说明精校正特征点过少，有地方偏移过大

    # 单幅匀色配置，正常生产环境需要12张底图作为配准底图，每一张代表一个月
    enable_single_color_balance = True
    single_color_reference = os.path.join(REFRENCE_BASE_DIR, "IPM3上海参考底图/20250512_GF1B_镶嵌.tif")

    # 镶嵌配置，默认羽化镶嵌，会改变像素值
    enable_mosaic = True
    mosaic_method = "last"  # 镶嵌方法，可选羽化镶嵌、min、first跟last等等
    feather_distance = 200

    # 整体匀色配置，一般不要开这个选项，因为拼接后，每一幅图情况不一致
    enable_final_color_balance = False
    final_reference_image = os.path.join(REFRENCE_BASE_DIR, "IPM3上海参考底图/20250512_GF1B_镶嵌.tif")

    # 金字塔构建配置
    build_overviews = False  # 是否构建影像金字塔，设置为False可加快处理速度但会影响影像浏览性能

    # 融合算法配置
    # 融合算法，可选 "brovey" 或 "nndiffuse"
    # brovey: 快速，资源占用少
    # nndiffuse: 基于近邻扩散的自适应权重融合，质量更高但资源占用大
    fusion_method = "nndiffuse"  

    # 执行批量处理
    results = batch_preprocess_pipeline(
        input_folder=input_folder,
        output_folder=output_folder,
        dem_path=dem_path,
        pixel_size=pixel_size,
        use_utm=use_utm,
        enable_radiometric_calibration=enable_radiometric_calibration,
        radiometric_output_type=radiometric_output_type,
        enable_atmospheric_correction=enable_atmospheric_correction,
        srf_dir=srf_dir,
        enable_fine_registration=enable_fine_registration,
        base_image_path=base_image_path,
        registration_grid_size=registration_grid_size,
        max_coord_diff=max_coord_diff,
        enable_single_color_balance=enable_single_color_balance,
        single_color_reference=single_color_reference,
        enable_mosaic=enable_mosaic,
        mosaic_method=mosaic_method,
        feather_distance=feather_distance,
        enable_final_color_balance=enable_final_color_balance,
        final_reference_image=final_reference_image,
        build_overviews=build_overviews,
        fusion_method=fusion_method,
    )

    if results:
        print(f"\n处理结果: 成功 {results['success']}/{results['total']}")
        if results.get("final_output"):
            print(f"最终输出: {results['final_output']}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python gf_preporcess.py <input_folder> <output_folder>")
        sys.exit(1)
    input_folder = sys.argv[1]
    output_folder = sys.argv[2]
    gf_preprocess(input_folder, output_folder)
