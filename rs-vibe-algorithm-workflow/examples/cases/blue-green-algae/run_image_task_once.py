#!/usr/bin/env python3
"""
手动执行一次图片任务处理
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    from image_task.image_task import air_drone_sync_task
    import logging
    
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    print("开始执行蓝绿藻图片任务处理...")
    
    try:
        # 执行一次任务
        air_drone_sync_task()
        logger.info("图片任务处理完成")
        
    except Exception as e:
        logger.error(f"任务执行出错: {e}")
        sys.exit(1)
