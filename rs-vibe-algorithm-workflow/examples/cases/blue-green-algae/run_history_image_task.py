#!/usr/bin/env python3
"""
历史图片任务处理脚本
用于处理指定日期范围内的历史图片数据
"""

import sys
import os
import datetime
import argparse

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    from image_task.image_task import history_air_drone_sync_task
    import logging
    
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    # 创建命令行参数解析器
    parser = argparse.ArgumentParser(description='历史图片任务处理')
    parser.add_argument('--start-date', type=str, required=True, 
                       help='开始日期 (格式: YYYY-MM-DD)')
    parser.add_argument('--end-date', type=str, required=True,
                       help='结束日期 (格式: YYYY-MM-DD)')
    parser.add_argument('--days', type=int, default=None,
                       help='从开始日期开始处理的天数 (与end-date二选一)')
    
    parser.add_argument('--update', type=bool, default=False,
                       help='是否更新已有的数据')
    
    args = parser.parse_args()
    

    try:
        # 解析开始日期
        start_date = datetime.datetime.strptime(args.start_date, '%Y-%m-%d')
        
        # 确定结束日期
        if args.days:
            end_date = start_date + datetime.timedelta(days=args.days)
        else:
            end_date = datetime.datetime.strptime(args.end_date, '%Y-%m-%d')
        
        update = False
        if args.update:
            update = True
        
        print(f"开始执行历史图片任务处理...")
        print(f"处理日期范围: {start_date.strftime('%Y-%m-%d')} 到 {end_date.strftime('%Y-%m-%d')}")
        print(f"总共处理 {(end_date - start_date).days} 天的数据, 是否更新存在数据: {update}")
        
        # 执行历史任务
        history_air_drone_sync_task(start_date, end_date, update)
        logger.info("历史图片任务处理完成")
        
    except ValueError as e:
        logger.error(f"日期格式错误: {e}")
        print("请使用正确的日期格式: YYYY-MM-DD")
        sys.exit(1)
    except Exception as e:
        logger.error(f"任务执行出错: {e}")
        sys.exit(1)
