"""
针对蓝藻多形态（绿色、黄绿色、亮黄色、橙黄色、荧光绿/黄）的检测方案。

三通道并联（任一通过即判定为蓝藻块）：
  CH1 绿色蓝藻通道: H=33-80, NGRDI高, green_ratio高, G明显大于B
  CH2 黄色蓝藻通道: H=15-45, S高, R≈G, R-B/G-B大, GLI过滤
  CH3 高饱和水华通道: S高 + 色彩对比度高，兜底捕获混合/边缘形态
"""

import cv2
import numpy as np
import os
import gc
import csv
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from scipy.ndimage import convolve


def imread_chinese(image_path):
    """支持中文路径的图像读取函数"""
    with open(image_path, "rb") as f:
        data = np.frombuffer(f.read(), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def imwrite_chinese(image_path, img):
    """支持中文路径的图像保存函数"""
    ext = os.path.splitext(image_path)[1]
    success, encoded_img = cv2.imencode(ext, img)
    if success:
        with open(image_path, "wb") as f:
            f.write(encoded_img.tobytes())
    return success


def analyze_blocks_vectorized(img, grid_size, thresholds):
    """
    三通道并联的向量化分块分析
    """
    h, w = img.shape[:2]
    bh = h // grid_size
    bw = w // grid_size
    total_blocks = grid_size * grid_size
    crop_h = bh * grid_size
    crop_w = bw * grid_size

    # 整图一次性转换
    img_f32 = img[:crop_h, :crop_w].astype(np.float32)
    b_full = img_f32[:, :, 0]
    g_full = img_f32[:, :, 1]
    r_full = img_f32[:, :, 2]

    img_hsv = cv2.cvtColor(img[:crop_h, :crop_w], cv2.COLOR_BGR2HSV)
    h_full = img_hsv[:, :, 0].astype(np.float32)
    s_full = img_hsv[:, :, 1].astype(np.float32)
    del img_f32, img_hsv

    # reshape批量求均值
    def block_means(arr):
        return arr.reshape(grid_size, bh, grid_size, bw).mean(axis=(1, 3))

    r_m = block_means(r_full)
    g_m = block_means(g_full)
    b_m = block_means(b_full)
    h_m = block_means(h_full)
    s_m = block_means(s_full)

    # 全图向量化计算 NGRDI / GLI
    ngrdi_full = (g_full - r_full) / (g_full + r_full + 1e-6)
    ngrdi_m = block_means(ngrdi_full)
    del ngrdi_full

    gli_num = 2.0 * g_full - r_full - b_full
    gli_den = 2.0 * g_full + r_full + b_full + 1e-6
    gli_m = block_means(gli_num / gli_den)
    del gli_num, gli_den, r_full, g_full, b_full, h_full, s_full

    # 派生特征
    g_minus_b = g_m - b_m
    r_minus_g = r_m - g_m
    r_minus_b = r_m - b_m
    rgb_stack = np.stack([r_m, g_m, b_m], axis=0)
    rgb_range = rgb_stack.max(axis=0) - rgb_stack.min(axis=0)
    color_std = rgb_stack.std(axis=0)
    del rgb_stack
    brightness = (r_m + g_m + b_m) / 3.0
    green_ratio = g_m / (r_m + g_m + b_m + 1e-6)

    t = thresholds

    # 公共排除条件

    common_keep = np.ones((grid_size, grid_size), dtype=bool)
    common_keep &= rgb_range >= t["min_rgb_range"]
    common_keep &= brightness <= t["max_brightness"] + 10
    common_keep &= ~(
        (brightness > t["max_brightness"] - 10)
        & (r_minus_g > 5)
        & (color_std < t["min_color_std"] + 5)
    )

    # CH1: 绿色蓝藻通道（全向量化）

    ch1 = common_keep.copy()
    ch1 &= color_std >= t["ch1_min_color_std"]
    ch1 &= r_minus_g <= t["ch1_max_r_minus_g"]
    ch1 &= (h_m >= t["ch1_min_h"]) & (h_m <= t["ch1_max_h"])
    ch1 &= s_m >= t["ch1_min_s"]
    ch1 &= ngrdi_m >= t["ch1_min_ngrdi"]
    ch1 &= (
        (g_minus_b >= t["ch1_min_g_minus_b"])
        & (r_minus_b >= t["ch1_min_r_minus_b"])
        & (green_ratio >= t["ch1_min_green_ratio"])
        & (g_m >= t["ch1_min_g_mean"])
        & (b_m <= t["ch1_max_b_mean"])
        & (g_m > b_m)
        & (brightness <= t["max_brightness"])
    )

    # CH2: 黄色蓝藻通道（全向量化GLI）

    ch2 = common_keep.copy()
    ch2 &= (h_m >= t["ch2_min_h"]) & (h_m <= t["ch2_max_h"])
    ch2 &= s_m >= t["ch2_min_s"]
    ch2 &= (r_minus_g >= t["ch2_min_r_minus_g"]) & (r_minus_g <= t["ch2_max_r_minus_g"])
    ch2 &= g_minus_b >= t["ch2_min_g_minus_b"]
    ch2 &= r_minus_b >= t["ch2_min_r_minus_b"]
    ch2 &= brightness <= t["ch2_max_brightness"]
    ch2 &= brightness >= t["ch2_min_brightness"]
    ch2 &= rgb_range >= t["ch2_min_rgb_range"]
    ch2 &= gli_m >= t["ch2_min_gli"]

    # CH3: 高饱和水华通道

    ch3 = common_keep.copy()
    ch3 &= s_m >= t["ch3_min_s"]
    ch3 &= rgb_range >= t["ch3_min_rgb_range"]
    ch3 &= color_std >= t["ch3_min_color_std"]
    ch3 &= brightness <= t["max_brightness"]
    ch3 &= brightness >= t["ch3_min_brightness"]
    ch3 &= g_m > b_m
    ch3 &= (h_m >= t["ch3_min_h"]) & (h_m <= t["ch3_max_h"])

    # 合并三通道

    block_results = ch1 | ch2 | ch3

    channel_results = {
        "green": ch1,
        "yellow": ch2,
        "saturated": ch3,
    }

    return block_results, channel_results, total_blocks


def apply_spatial_filter(block_results):
    """空间连续性过滤：用卷积替代Python循环"""


    grid_size = block_results.shape[0]
    if grid_size < 3:
        return block_results
    # 上下左右邻居计数
    kernel = np.array([[0, 1, 0], [1, 0, 1], [0, 1, 0]], dtype=np.int32)
    neighbor_count = convolve(
        block_results.astype(np.int32), kernel, mode="constant", cval=0
    )
    # 有至少一个邻居的保留
    filtered = block_results & (neighbor_count > 0)
    return filtered


def draw_detection_mask(
    img, block_results, grid_size, alpha=0.35, channel_results=None
):
    """
    在原图上叠加蓝藻检测掩膜（向量化版本）。
    """
    h, w = img.shape[:2]
    block_h = h // grid_size
    block_w = w // grid_size

    overlay = img.copy()

    # 构建颜色掩膜（向量化）
    if channel_results is not None:
        for i in range(grid_size):
            y0 = i * block_h
            y1 = (i + 1) * block_h if i < grid_size - 1 else h
            for j in range(grid_size):
                if not block_results[i, j]:
                    continue
                x0 = j * block_w
                x1 = (j + 1) * block_w if j < grid_size - 1 else w
                if channel_results["green"][i, j]:
                    color = (0, 0, 255)
                elif channel_results["yellow"][i, j]:
                    color = (0, 140, 255)
                elif channel_results["saturated"][i, j]:
                    color = (255, 0, 200)
                else:
                    color = (0, 0, 255)
                overlay[y0:y1, x0:x1] = color
    else:
        for i in range(grid_size):
            y0 = i * block_h
            y1 = (i + 1) * block_h if i < grid_size - 1 else h
            for j in range(grid_size):
                if block_results[i, j]:
                    x0 = j * block_w
                    x1 = (j + 1) * block_w if j < grid_size - 1 else w
                    overlay[y0:y1, x0:x1] = (0, 0, 255)

    result = cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)
    del overlay

    for i in range(1, grid_size):
        cv2.line(result, (0, i * block_h), (w, i * block_h), (255, 255, 255), 1)
    for j in range(1, grid_size):
        cv2.line(result, (j * block_w, 0), (j * block_w, h), (255, 255, 255), 1)

    cyano_count = int(np.sum(block_results))
    total = grid_size * grid_size
    ratio = cyano_count / total * 100

    if channel_results is not None:
        green_n = int(np.sum(channel_results["green"]))
        yellow_n = int(np.sum(channel_results["yellow"]))
        sat_n = int(np.sum(channel_results["saturated"]))
        label = f"Cyano: {cyano_count}/{total} ({ratio:.1f}%) G:{green_n} Y:{yellow_n} S:{sat_n}"
    else:
        label = f"Cyanobacteria: {cyano_count}/{total} ({ratio:.1f}%)"

    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = max(0.5, min(h, w) / 1500)
    thickness = max(1, int(font_scale * 2))
    (tw, th_text), _ = cv2.getTextSize(label, font, font_scale, thickness)
    cv2.rectangle(result, (5, 5), (15 + tw, 15 + th_text), (0, 0, 0), -1)
    cv2.putText(
        result, label, (10, 10 + th_text), font, font_scale, (255, 255, 255), thickness
    )

    return result


def _get_default_thresholds():
    """获取默认检测阈值参数"""
    return {
        # ---- 公共参数 ----
        "min_rgb_range": 20,
        "max_brightness": 155,
        "min_color_std": 11,
        # ---- CH1: 绿色蓝藻通道 ----
        "ch1_min_green_ratio": 0.37,
        "ch1_min_g_minus_b": 20,
        "ch1_min_r_minus_b": 8,
        "ch1_min_g_mean": 85,
        "ch1_max_b_mean": 130,
        "ch1_min_color_std": 9,
        "ch1_max_r_minus_g": -3,
        "ch1_min_h": 33,
        "ch1_max_h": 80,
        "ch1_min_s": 38,
        "ch1_min_ngrdi": 0.02,
        # ---- CH2: 黄色蓝藻通道 ----
        "ch2_min_h": 15,
        "ch2_max_h": 45,
        "ch2_min_s": 65,
        "ch2_min_r_minus_g": -15,
        "ch2_max_r_minus_g": 5,
        "ch2_min_g_minus_b": 20,
        "ch2_min_r_minus_b": 5,
        "ch2_min_brightness": 85,
        "ch2_max_brightness": 155,
        "ch2_min_rgb_range": 25,
        "ch2_min_gli": 0.085,
        # ---- CH3: 高饱和水华通道 ----
        "ch3_min_s": 90,
        "ch3_min_rgb_range": 25,
        "ch3_min_color_std": 15,
        "ch3_min_brightness": 80,
        "ch3_min_h": 15,
        "ch3_max_h": 80,
    }


def detect_cyanobacteria_single(
    image_path,
    grid_size=5,
    min_cyano_ratio=0.20,
    check_spatial=True,
    save_output=None,
    save_mask=False,
    thresholds=None,
    **threshold_kwargs,
):
    """
    单张图像蓝藻检测接口
    
    参数:
        image_path: 图像文件路径（支持中文路径）
        grid_size: 分块网格大小，默认5x5=25块
        min_cyano_ratio: 蓝藻占比阈值，默认0.20（20%）
        check_spatial: 是否启用空间连续性过滤，默认True
        save_output: 保存输出图像的文件夹路径，None则不保存，默认None
        save_mask: 是否保存检测掩膜图像，默认False
        thresholds: 完整的阈值参数字典，如果提供则覆盖默认值
        **threshold_kwargs: 检测阈值参数，可覆盖默认值
    
    返回:
        dict: 包含以下字段的结果字典
            - filename: 文件名
            - has_cyanobacteria: 是否包含蓝藻（bool）
            - cyano_blocks: 检测到的蓝藻块数
            - total_blocks: 总块数
            - cyano_ratio: 蓝藻占比（0-1）
            - green_channel_hits: CH1绿色通道命中块数
            - yellow_channel_hits: CH2黄色通道命中块数
            - saturated_channel_hits: CH3高饱和通道命中块数
    
    示例:
        >>> result = detect_cyanobacteria_single("image.jpg")
        >>> print(f"是否含蓝藻: {result['has_cyanobacteria']}")
        >>> print(f"蓝藻占比: {result['cyano_ratio']*100:.1f}%")
    """
    # 合并阈值参数
    if thresholds is None:
        thresholds = _get_default_thresholds()
    thresholds = {**thresholds, **threshold_kwargs}
    
    img_file = Path(image_path)
    if not img_file.exists():
        raise FileNotFoundError(f"图像文件不存在: {image_path}")
    
    # 读取图像
    img = imread_chinese(str(img_file))
    if img is None:
        raise ValueError(f"无法读取图像文件: {image_path}")
    
    try:
        # 分析分块
        block_results, channel_results, total_blocks = analyze_blocks_vectorized(
            img, grid_size, thresholds
        )
        
        # 空间连续性过滤
        if check_spatial:
            block_results = apply_spatial_filter(block_results)
            for key in channel_results:
                channel_results[key] = channel_results[key] & block_results
        
        # 计算统计信息
        cyano_blocks = int(np.sum(block_results))
        cyano_ratio = cyano_blocks / total_blocks if total_blocks > 0 else 0
        has_cyano = cyano_ratio >= min_cyano_ratio
        
        green_hits = int(np.sum(channel_results["green"]))
        yellow_hits = int(np.sum(channel_results["yellow"]))
        sat_hits = int(np.sum(channel_results["saturated"]))
        
        # 保存输出（如果需要）
        if save_output is not None:
            output_path = Path(save_output)
            output_path.mkdir(parents=True, exist_ok=True)
            
            sub_folder = "是蓝藻" if has_cyano else "不是蓝藻"
            (output_path / sub_folder).mkdir(parents=True, exist_ok=True)
            imwrite_chinese(str(output_path / sub_folder / img_file.name), img)
            
            if save_mask and has_cyano:
                (output_path / "检测掩膜").mkdir(parents=True, exist_ok=True)
                mask_img = draw_detection_mask(
                    img, block_results, grid_size, channel_results=channel_results
                )
                imwrite_chinese(str(output_path / "检测掩膜" / img_file.name), mask_img)
        
        # 构建返回结果
        return {
            "filename": image_path,
            "has_cyanobacteria": has_cyano,
            "cyano_blocks": cyano_blocks,
            "total_blocks": total_blocks,
            "cyano_ratio": cyano_ratio,
            "green_channel_hits": green_hits,
            "yellow_channel_hits": yellow_hits,
            "saturated_channel_hits": sat_hits,
        }
        
    except Exception as e:
        raise RuntimeError(f"处理图像 {image_path} 时出错: {e}")

def cv_predict_cyanobacteria(image_path):
    try:
        result = detect_cyanobacteria_single(image_path)
        if result is not None:
            if result["has_cyanobacteria"]:
                return 1, 0.5, result['cyano_ratio'] * 160
            else:
                return 0, 0.5, 160
    except Exception as e:
        print(f"处理图像 {image_path} 时出错: {e}")
    
    return 0, 0.5, 160

# def _process_worker(args):
#     """独立worker函数，用于多进程调用。"""
#     (
#         img_path,
#         output_str,
#         grid_size,
#         min_cyano_ratio,
#         check_spatial,
#         save_mask,
#         thresholds,
#     ) = args
    
#     try:
#         result = detect_cyanobacteria_single(
#             image_path=img_path,
#             grid_size=grid_size,
#             min_cyano_ratio=min_cyano_ratio,
#             check_spatial=check_spatial,
#             save_output=output_str,
#             save_mask=save_mask,
#             thresholds=thresholds,
#         )
#         return result
#     except Exception as e:
#         print(f"\n处理 {Path(img_path).name} 时出错: {e}")
#         return None


# def filter_cyanobacteria_images(
#     input_folder,
#     output_folder,
#     grid_size=5,
#     min_cyano_ratio=0.20,
#     check_spatial=True,
#     save_mask=True,
#     verbose=False,
#     gc_interval=100,
#     max_workers=None,
#     batch_size=200,
#     **threshold_kwargs,
# ):
#     """
#     对文件夹中的图像进行三通道并联蓝藻检测
#     """
#     input_path = Path(input_folder)
#     output_path = Path(output_folder)

#     (output_path / "是蓝藻").mkdir(parents=True, exist_ok=True)
#     (output_path / "不是蓝藻").mkdir(parents=True, exist_ok=True)
#     if save_mask:
#         (output_path / "检测掩膜").mkdir(parents=True, exist_ok=True)

#     thresholds = {**_get_default_thresholds(), **threshold_kwargs}

#     image_files = [
#         f for f in input_path.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png")
#     ]
#     total_images = len(image_files)
#     if total_images == 0:
#         print("未找到图像文件！")
#         return None

#     if max_workers is None:
#         cpu_count = os.cpu_count() or 4
#         max_workers = max(1, cpu_count - 1)
#     use_parallel = max_workers > 1 and total_images > 1

#     has_cyano_count = 0
#     no_cyano_count = 0
#     results_details = []
#     total_green_hits = 0
#     total_yellow_hits = 0
#     total_sat_hits = 0

#     print("=" * 70)
#     print("三通道并联蓝藻检测 v4（性能优化版）")
#     print("=" * 70)
#     print(f"图像数: {total_images} 张")
#     print(f"分块: {grid_size}x{grid_size} = {grid_size * grid_size} 块")
#     print(f"蓝藻占比阈值: {min_cyano_ratio * 100:.0f}%")
#     print(f"空间连续性过滤: {'开' if check_spatial else '关'}")
#     print(f"掩膜叠加图: {'开' if save_mask else '关'}")
#     print(f"并行进程数: {max_workers if use_parallel else 1}")
#     print(f"分批大小: {batch_size}")
#     print(
#         f"CH1(绿色): H=[{thresholds['ch1_min_h']},{thresholds['ch1_max_h']}] "
#         f"NGRDI>={thresholds['ch1_min_ngrdi']} green_ratio>={thresholds['ch1_min_green_ratio']}"
#     )
#     print(
#         f"CH2(黄色): H=[{thresholds['ch2_min_h']},{thresholds['ch2_max_h']}] "
#         f"S>={thresholds['ch2_min_s']} GLI>={thresholds['ch2_min_gli']} "
#         f"R-G=[{thresholds['ch2_min_r_minus_g']},{thresholds['ch2_max_r_minus_g']}]"
#     )
#     print(
#         f"CH3(高饱和): S>={thresholds['ch3_min_s']} rgb_range>={thresholds['ch3_min_rgb_range']}"
#     )
#     print("=" * 70)

#     output_str = str(output_path)

#     def make_args(f):
#         return (
#             str(f),
#             output_str,
#             grid_size,
#             min_cyano_ratio,
#             check_spatial,
#             save_mask,
#             thresholds,
#         )

#     def _collect_result(result):
#         nonlocal has_cyano_count, no_cyano_count
#         nonlocal total_green_hits, total_yellow_hits, total_sat_hits
#         if result is None:
#             return
#         results_details.append(result)
#         if result["has_cyanobacteria"]:
#             has_cyano_count += 1
#         else:
#             no_cyano_count += 1
#         total_green_hits += result.get("green_channel_hits", 0)
#         total_yellow_hits += result.get("yellow_channel_hits", 0)
#         total_sat_hits += result.get("saturated_channel_hits", 0)
#         if verbose:
#             status = "Y" if result["has_cyanobacteria"] else "N"
#             tqdm.write(
#                 f"  {status} {result['filename']}: "
#                 f"{result['cyano_blocks']}/{result['total_blocks']} "
#                 f"({result['cyano_ratio']*100:.1f}%) "
#                 f"G:{result['green_channel_hits']} Y:{result['yellow_channel_hits']} S:{result['saturated_channel_hits']}"
#             )

#     # ====== 分批提交，避免 futures 字典无限膨胀 ======
#     pbar = tqdm(total=total_images, desc="处理进度", ncols=80)

#     if use_parallel:
#         for batch_start in range(0, total_images, batch_size):
#             batch_files = image_files[batch_start : batch_start + batch_size]
#             with ProcessPoolExecutor(max_workers=max_workers) as executor:
#                 futures = {
#                     executor.submit(_process_worker, make_args(f)): f
#                     for f in batch_files
#                 }
#                 for future in as_completed(futures):
#                     _collect_result(future.result())
#                     pbar.update(1)
#             # 每批结束后GC，释放该批所有futures和子进程残留
#             gc.collect()
#     else:
#         for idx, f in enumerate(image_files, 1):
#             _collect_result(_process_worker(make_args(f)))
#             pbar.update(1)
#             if idx % gc_interval == 0:
#                 gc.collect()

#     pbar.close()
#     gc.collect()

#     print("\n" + "=" * 70)
#     print("筛选完成")
#     print(
#         f"包含蓝藻: {has_cyano_count} 张 ({has_cyano_count / total_images * 100:.1f}%)"
#     )
#     print(f"不含蓝藻: {no_cyano_count} 张 ({no_cyano_count / total_images * 100:.1f}%)")
#     print(f"\n各通道命中块统计:")
#     print(f"  CH1 绿色蓝藻: {total_green_hits} 块")
#     print(f"  CH2 黄色蓝藻: {total_yellow_hits} 块")
#     print(f"  CH3 高饱和水华: {total_sat_hits} 块")
#     print("=" * 70)

#     save_results_to_csv(results_details, output_path / "detection_results.csv")
#     print(f"结果已保存: {output_path / 'detection_results.csv'}")

#     return {
#         "has_cyanobacteria_count": has_cyano_count,
#         "no_cyanobacteria_count": no_cyano_count,
#         "details": results_details,
#     }


# def save_results_to_csv(results, csv_path):
#     """保存结果到CSV文件"""
#     with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
#         writer = csv.writer(f)
#         writer.writerow(
#             [
#                 "文件名",
#                 "判定结果",
#                 "蓝藻块数",
#                 "总块数",
#                 "蓝藻占比(%)",
#                 "绿色通道命中",
#                 "黄色通道命中",
#                 "高饱和通道命中",
#             ]
#         )
#         for result in results:
#             status = "包含蓝藻" if result["has_cyanobacteria"] else "不含蓝藻"
#             writer.writerow(
#                 [
#                     result["filename"],
#                     status,
#                     result["cyano_blocks"],
#                     result["total_blocks"],
#                     f"{result['cyano_ratio']*100:.1f}",
#                     result.get("green_channel_hits", ""),
#                     result.get("yellow_channel_hits", ""),
#                     result.get("saturated_channel_hits", ""),
#                 ]
#             )


# if __name__ == "__main__":
#     input_folder = r"test1"
#     output_folder = "test1-out4"

#     results = filter_cyanobacteria_images(
#         input_folder,
#         output_folder,
#         grid_size=5,  # 分块网格大小：5x5=25个分块
#         min_cyano_ratio=0.1,  # 蓝藻占比阈值：≥10%判定为含蓝藻
#         check_spatial=True,  # 是否启用空间连续性过滤
#         save_mask=True,  # 是否保存检测掩膜图像
#         verbose=False,  # 是否打印详细处理日志
#         gc_interval=50,  # 垃圾回收间隔（单进程模式每50张执行一次）
#         max_workers=None,  # 并行进程数（None自动设为CPU数-1）
#         batch_size=200,  # 每批处理张数，控制内存峰值
#         # ======== 公共参数 ========
#         min_rgb_range=20,  # RGB范围最小值（色彩对比度）
#         max_brightness=155,  # 最大亮度阈值
#         min_color_std=11,  # 最小颜色标准差
#         # ======== CH1: 绿色蓝藻通道 ========
#         ch1_min_green_ratio=0.37,  # 绿色通道最小占比
#         ch1_min_g_minus_b=20,  # G-B最小值
#         ch1_min_r_minus_b=8,  # R-B最小值
#         ch1_min_g_mean=85,  # G通道平均值最小值
#         ch1_max_b_mean=135,  # B通道平均值最大值
#         ch1_min_color_std=9,  # 颜色标准差最小值
#         ch1_max_r_minus_g=-3,  # R-G最大值（负值表示G>R）
#         ch1_min_h=33,  # 色调H最小值
#         ch1_max_h=80,  # 色调H最大值
#         ch1_min_s=38,  # 饱和度S最小值
#         ch1_min_ngrdi=0.02,  # NGRDI指数最小值（绿度指标）
#         # ======== CH2: 黄色蓝藻通道 ========
#         ch2_min_h=15,  # 色调H最小值
#         ch2_max_h=45,  # 色调H最大值
#         ch2_min_s=60,  # 饱和度S最小值
#         ch2_min_r_minus_g=-15,  # R-G最小值
#         ch2_max_r_minus_g=5,  # R-G最大值
#         ch2_min_g_minus_b=20,  # G-B最小值
#         ch2_min_r_minus_b=5,  # R-B最小值
#         ch2_min_brightness=85,  # 亮度最小值
#         ch2_max_brightness=155,  # 亮度最大值
#         ch2_min_rgb_range=25,  # RGB范围最小值
#         ch2_min_gli=0.085,  # GLI指数最小值（绿叶指数）
#         # ======== CH3: 高饱和水华通道 ========
#         ch3_min_s=90,  # 饱和度S最小值
#         ch3_min_rgb_range=25,  # RGB范围最小值
#         ch3_min_color_std=15,  # 颜色标准差最小值
#         ch3_min_brightness=80,  # 亮度最小值
#         ch3_min_h=15,  # 色调H最小值
#         ch3_max_h=80,  # 色调H最大值
#     )

#     print(f"\n包含蓝藻: {results['has_cyanobacteria_count']} 张")
#     print(f"不含蓝藻: {results['no_cyanobacteria_count']} 张")
