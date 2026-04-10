import cv2
import numpy as np
import os
from pathlib import Path
import gc

def imread_chinese(image_path):
    """支持中文路径的图像读取函数"""
    with open(image_path, "rb") as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    return img


def imwrite_chinese(image_path, img):
    """支持中文路径的图像保存函数"""
    ext = os.path.splitext(image_path)[1]
    success, encoded_img = cv2.imencode(ext, img)
    if success:
        with open(image_path, "wb") as f:
            f.write(encoded_img.tobytes())
    return success


def analyze_block_rgb(img_block):
    """分析图像块的RGB统计值"""
    if img_block is None or img_block.size == 0:
        return None

    img_rgb = cv2.cvtColor(img_block, cv2.COLOR_BGR2RGB)

    r_mean = np.mean(img_rgb[:, :, 0])
    g_mean = np.mean(img_rgb[:, :, 1])
    b_mean = np.mean(img_rgb[:, :, 2])

    rgb_range = max(r_mean, g_mean, b_mean) - min(r_mean, g_mean, b_mean)
    brightness = (r_mean + g_mean + b_mean) / 3

    return {
        "r_mean": r_mean,
        "g_mean": g_mean,
        "b_mean": b_mean,
        "g_minus_b": g_mean - b_mean,
        "r_minus_b": r_mean - b_mean,
        "g_minus_r": g_mean - r_mean,
        "green_ratio": g_mean / (r_mean + g_mean + b_mean + 1e-6),
        "rgb_range": rgb_range,
        "color_std": np.std([r_mean, g_mean, b_mean]),
        "brightness": brightness,
        "r_minus_g": r_mean - g_mean,
    }


def is_cyanobacteria(
    stats,
    min_g_minus_b=20,
    min_r_minus_b=8,
    min_green_ratio=0.36,
    min_g_mean=85,
    max_b_mean=130,
    min_rgb_range=20,
    min_color_std=12,
    max_brightness=170,
    max_r_minus_g=12,
    min_g_minus_r=-5,
):
    """根据RGB统计值判断是否为蓝藻"""
    if stats is None:
        return False

    # 灰色/淡色排除
    is_gray_or_pale = (
        stats["rgb_range"] < min_rgb_range or stats["color_std"] < min_color_std
    )
    if is_gray_or_pale:
        return False

    # 淡黄色/黄绿色排除
    is_pale_yellow = stats["r_minus_g"] > max_r_minus_g or (
        stats["brightness"] > max_brightness - 10 and stats["r_minus_g"] > 5
    )
    if is_pale_yellow:
        return False

    # 淡绿色排除
    is_pale_green_non_algae = (
        stats["brightness"] > max_brightness - 20
        and stats["color_std"] < min_color_std + 3
    ) or stats["brightness"] > max_brightness + 10
    if is_pale_green_non_algae:
        return False

    # 蓝藻判定条件
    conditions = [
        stats["g_minus_b"] >= min_g_minus_b,
        stats["r_minus_b"] >= min_r_minus_b,
        stats["green_ratio"] >= min_green_ratio,
        stats["g_mean"] >= min_g_mean,
        stats["b_mean"] <= max_b_mean,
        stats["g_mean"] > stats["b_mean"],
        stats["brightness"] <= max_brightness,
        stats["r_minus_g"] <= max_r_minus_g,
    ]

    return all(conditions)


def analyze_image_by_blocks(img, grid_size=16, **threshold_kwargs):
    """将图像分块分析，返回蓝藻检测结果"""
    h, w = img.shape[:2]
    block_h = h // grid_size
    block_w = w // grid_size

    total_blocks = 0
    cyanobacteria_blocks = 0

    for i in range(grid_size):
        for j in range(grid_size):
            y_start = i * block_h
            y_end = (i + 1) * block_h if i < grid_size - 1 else h
            x_start = j * block_w
            x_end = (j + 1) * block_w if j < grid_size - 1 else w

            block = img[y_start:y_end, x_start:x_end]
            stats = analyze_block_rgb(block)

            if stats:
                total_blocks += 1
                is_cyano = is_cyanobacteria(stats, **threshold_kwargs)
                if is_cyano:
                    cyanobacteria_blocks += 1

    cyano_ratio = cyanobacteria_blocks / total_blocks if total_blocks > 0 else 0

    return {
        "total_blocks": total_blocks,
        "cyanobacteria_blocks": cyanobacteria_blocks,
        "cyano_ratio": cyano_ratio,
    }


def process_single_image(
    img_file, grid_size, min_cyano_ratio, threshold_kwargs
):

    img = imread_chinese(str(img_file))
    if img is None:
        return None

    try:
        analysis = analyze_image_by_blocks(img, grid_size, **threshold_kwargs)

        cyano_blocks = analysis["cyanobacteria_blocks"]
        total_blocks = analysis["total_blocks"]
        cyano_ratio = analysis["cyano_ratio"]
        has_cyano = cyano_ratio >= min_cyano_ratio

        result = {
            "has_cyanobacteria": has_cyano,
            "cyano_blocks": cyano_blocks,
            "total_blocks": total_blocks,
            "cyano_ratio": cyano_ratio,
        }

        del img
        del analysis
        return result

    except Exception as e:
        print(f"\n处理 {img_file.name} 时出错: {e}")
        if img is not None:
            del img
        return None


def filter_cyanobacteria_images(
    image_path,
    grid_size=16,
    min_cyano_ratio=0.05,
    verbose=False,
    gc_interval=100,
    **threshold_kwargs,
):
    return process_single_image(
        image_path, grid_size, min_cyano_ratio, threshold_kwargs
    )


def judge_single_image(image_path):
    """
    判断单张图像是否含有蓝藻。

    Args:
        image_path (str): 图像文件路径，支持常见图像格式（jpg、jpeg 等）。
        grid_size (int): 图片划分网格大小，5 表示 5×5。默认 5。
        min_cyano_ratio (float): 蓝藻块占比阈值，超过则判定含蓝藻（如 0.12 即 12%）。默认 0.12。
        verbose (bool): 是否在控制台打印每张图片的处理详情。默认 False。
        gc_interval (int): 每处理多少张图片执行一次垃圾回收，用于控制内存。默认 50。
        min_g_minus_b (float): 绿色通道均值减蓝色通道均值的最小值。默认 20。
        min_r_minus_b (float): 红色通道均值减蓝色通道均值的最小值。默认 8。
        min_green_ratio (float): 绿色分量在 RGB 总和中的最小占比。默认 0.36。
        min_g_mean (float): 绿色通道均值下限。默认 85。
        max_b_mean (float): 蓝色通道均值上限。默认 130。
        min_rgb_range (float): R、G、B 均值极差下限，用于排除灰色。默认 20。
        min_color_std (float): R、G、B 均值标准差下限，用于排除单色。默认 12。
        max_brightness (float): 亮度上限，用于排除过曝。默认 170。
        max_r_minus_g (float): 红色减绿色通道均值上限，用于排除黄绿色。默认 12。
        min_g_minus_r (float): 绿色减红色通道均值下限。默认 -5。

    以上颜色相关参数为蓝藻颜色特征判定阈值，可按实际数据微调。
    """
    result = filter_cyanobacteria_images(
        image_path,
        grid_size=7,            
        min_cyano_ratio=0.12,     
        verbose=False,           
        gc_interval=50,           
        min_g_minus_b=20,       
        min_r_minus_b=8,         
        min_green_ratio=0.36,     
        min_g_mean=85,           
        max_b_mean=130,          
        min_rgb_range=20,         
        min_color_std=12,         
        max_brightness=170,      
        max_r_minus_g=18,         
        min_g_minus_r=-5,         
    )

    if result is not None:
        res = 0
        if result["has_cyanobacteria"]:
            res = 1
        return res, 0.5, result['cyano_ratio'] * 160
    else:
        return 0, 0.5, 160



    


