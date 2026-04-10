import os
from pathlib import Path
import numpy as np
import torch
from ultralytics import YOLO
from .second_predict import judge_single_image
from .summer_predict import judge_single_image as judge_single_image_summer
from .cv_predict import cv_predict_cyanobacteria
from util.util import Util
import datetime

CWD = Path(os.path.dirname(os.path.abspath(__file__)))
MODEL_NAME = "models/blue-algae-seg.pt"
MODEL_PATH = CWD / MODEL_NAME
SAVE_DIR = CWD / "runs"

if not SAVE_DIR.exists():
    SAVE_DIR.mkdir(parents=True)

DEVICE = "cuda:0" if torch.cuda.is_available() else "cpu"


CLASS_MAP = {"0": "big_algae_bloom", "1": "clean_water", "2": "algae"}

### 需要预警的类别ID（big_algae_bloom 和 algae）
WARNING_CLASSES = {0, 2}

### 预警的置信度
WARNING_CONFIDENCE = 0.3
IMG_AREA = 160


def calculate_union_area(result):

    if result is None:
        return None

    if result.boxes is None:
        return None
    
    boxes = result.boxes.data.cpu().numpy()
    h, w = result.orig_img.shape[:2]

    if len(boxes) == 0:
        return None
    
    # 初始化画布（二进制矩阵）
    canvas = np.zeros((h, w), dtype=np.uint8)
    
    # 将预警类别的检测框区域填充为1
    for box in boxes:
        x1, y1, x2, y2, conf, cls_id = box
        if conf < WARNING_CONFIDENCE:
            continue
        if int(cls_id) not in WARNING_CLASSES:
            continue
        canvas[int(y1):int(y2), int(x1):int(x2)] = 1
    
    # 统计非零像素数量
    union_area = np.count_nonzero(canvas)
    return union_area / (h * w) * IMG_AREA


def est_area(
    img: str,
    conf=WARNING_CONFIDENCE,
    iou=0.4,
    device=DEVICE,
):
    model = YOLO(MODEL_PATH)
    # 预测
    results = model.predict(
        source=img,
        conf=conf,
        iou=iou,
        max_det=100,
        device=device,
        save=False,
        verbose=False,
    )

    # 获取预警类别中最高置信度的面积
    max_confidence = 0.0
    area_result = None
    for result in results:
        if hasattr(result, "masks") and result.masks is not None and len(result.masks) > 0:
            if hasattr(result, "boxes") and result.boxes is not None:
                boxes_data = result.boxes.data.cpu().numpy()
                # 只取预警类别的检测框
                warning_mask = np.isin(boxes_data[:, 5].astype(int), list(WARNING_CLASSES))
                if warning_mask.any():
                    current_max = float(boxes_data[warning_mask, 4].max())
                    if current_max > max_confidence:
                        max_confidence = current_max
                        area_result = result

    area = calculate_union_area(area_result)

    if area is None:
        area = IMG_AREA
    
    return area

def predict_summer(img: str):
    return judge_single_image_summer(img)

def predict_other(
    img: str,
     # Inference arguments
    conf=WARNING_CONFIDENCE,
    iou=0.4,
    device=DEVICE,):

    model = YOLO(MODEL_PATH)
    results = list()
    # 预测
    try :
        results = model.predict(
            source=img,
            conf=conf,
            iou=iou,
            max_det=100,
            device=device,
            save=False,
            verbose=False,
        )
    except Exception as e:
        print(f"Run Model Error: {e}")
    
    # 获取预警类别中的最高置信度
    max_confidence = 0.0
    area_result = None
    for result in results:
        if hasattr(result, "masks") and result.masks is not None and len(result.masks) > 0:
            if hasattr(result, "boxes") and result.boxes is not None:
                boxes_data = result.boxes.data.cpu().numpy()
                # 只取预警类别的检测框
                warning_mask = np.isin(boxes_data[:, 5].astype(int), list(WARNING_CLASSES))
                if warning_mask.any():
                    current_max = float(boxes_data[warning_mask, 4].max())
                    if current_max > max_confidence:
                        max_confidence = current_max
                        area_result = result

    judge = max_confidence >= WARNING_CONFIDENCE

    if judge:
        # 二次筛查
        judge = judge_single_image(img)

    # 不管 judge 的结果是什么，都计算面积, 因为后面都有可能人为调整结果
    area = calculate_union_area(area_result)

    # 当 area 是 None, 直接按整图计算面积 
    if area is None:
        area = IMG_AREA

    if judge:
        return 1, max_confidence, area
    else:
        return 0, max_confidence, area
    


def predict(
    img: str,
    image_time: datetime.datetime,
):

    month = image_time.month
    if month in [1, 2]:
        return 0, 1, 160

    return predict_other(img)
    # return cv_predict_cyanobacteria(img)
    # if month >= 8 and month <= 9:
    #     # 如果时间是夏季则按照夏季的算法来算
    #     return predict_summer(img)
    
    # else:
    #     return predict_other(img)
    



if __name__ == "__main__":
    img_path = "/mnt/dataset/fly_images/jobs/c4cc4aa1-6a84-49d0-85dd-6b88144c4fcb/DJI_20250729104439_0141_V.jpeg"
    print(predict(img_path, datetime.datetime(2025, 7, 1)))