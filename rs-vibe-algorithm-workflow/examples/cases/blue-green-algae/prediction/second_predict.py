import cv2
import numpy as np
import os

def analyze_image_rgb(image_path):
    """
    分析图像的RGB统计值
    """
    img = cv2.imread(image_path)
    if img is None:
        return None

    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    r_mean = np.mean(img_rgb[:, :, 0])
    g_mean = np.mean(img_rgb[:, :, 1])
    b_mean = np.mean(img_rgb[:, :, 2])

    r_std = np.std(img_rgb[:, :, 0])
    g_std = np.std(img_rgb[:, :, 1])
    b_std = np.std(img_rgb[:, :, 2])

    rgb_range = max(r_mean, g_mean, b_mean) - min(r_mean, g_mean, b_mean)
    brightness = (r_mean + g_mean + b_mean) / 3

    return {
        "r_mean": r_mean,
        "g_mean": g_mean,
        "b_mean": b_mean,
        "r_std": r_std,
        "g_std": g_std,
        "b_std": b_std,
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
    max_brightness=180,
    max_r_minus_g=15,
    min_g_minus_r=-5,
):
    """
    根据RGB统计值判断是否为蓝藻
    """
    if stats is None:
        return False

    # 灰色/淡色排除
    is_gray_or_pale = (
        stats["rgb_range"] < min_rgb_range or stats["color_std"] < min_color_std
    )
    if is_gray_or_pale:
        return False

    # 淡黄色排除
    is_pale_yellow = stats["r_minus_g"] > max_r_minus_g or (
        stats["brightness"] > max_brightness and stats["g_minus_r"] < min_g_minus_r
    )
    if is_pale_yellow:
        return False

    # 淡绿色排除
    is_pale_green = (
        stats["brightness"] > max_brightness and stats["color_std"] < min_color_std + 5
    )
    if is_pale_green:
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
    ]

    return all(conditions)


def judge_single_image(
    image_path,
    min_g_minus_b=20,
    min_r_minus_b=8,
    min_green_ratio=0.36,
    min_g_mean=85,
    max_b_mean=130,
    min_rgb_range=20,
    min_color_std=12,
    max_brightness=180,
    max_r_minus_g=18,
    min_g_minus_r=-5,
):
    """
    判断单张图像是否为蓝藻
    
    Args:
        image_path (str): 图像文件路径，支持常见图像格式（jpg, jpeg等）
        min_g_minus_b (float): 绿色通道与蓝色通道差值的最小阈值，默认15。
                              蓝藻图像通常绿色明显高于蓝色，提高此值可更严格筛选
        min_r_minus_b (float): 红色通道与蓝色通道差值的最小阈值，默认5。
                              用于识别偏黄特征，蓝藻通常呈现黄绿色
        min_green_ratio (float): 绿色通道在RGB总和中占比的最小阈值，默认0.35。
                                 范围0-1，值越大筛选越严格
        min_g_mean (float): 绿色通道平均亮度的最小阈值，默认80。
                           确保图像有足够的绿色亮度，过低可能误判
        max_b_mean (float): 蓝色通道平均亮度的最大阈值，默认140。
                           蓝藻图像蓝色不应过高，超过此值会被排除
        min_rgb_range (float): RGB三通道极差的最小阈值，默认15。
                               用于排除灰色水体，灰色时RGB值接近，极差很小
        min_color_std (float): RGB三通道标准差的最小阈值，默认8。
                               用于排除灰色水体，灰色时RGB标准差很小
        max_gray_ratio (float): 最大灰度比阈值，默认0.9。未在当前实现中使用，保留用于未来扩展
        max_r_minus_g (float): 红色通道与绿色通道差值的最大阈值，默认18。
                               用于排除淡黄色特征，蓝藻通常呈现黄绿色
        min_g_minus_r (float): 绿色通道与红色通道差值的最小阈值，默认-5。
                               用于排除淡绿色特征，蓝藻通常呈现黄绿色
    """
    stats = analyze_image_rgb(image_path)

    if stats:

        return is_cyanobacteria(
                    stats,
                    min_g_minus_b=min_g_minus_b,
                    min_r_minus_b=min_r_minus_b,
                    min_green_ratio=min_green_ratio,
                    min_g_mean=min_g_mean,
                    max_b_mean=max_b_mean,
                    min_rgb_range=min_rgb_range,
                    min_color_std=min_color_std,
                    max_brightness=max_brightness,
                    max_r_minus_g=max_r_minus_g,
                    min_g_minus_r=min_g_minus_r
                )
    else:
        return False



