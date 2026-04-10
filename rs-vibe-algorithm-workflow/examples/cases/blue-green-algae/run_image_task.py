#!/usr/bin/env python3
"""
启动图片任务处理服务
"""
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    from image_task.image_task import air_drone_sync_task
    from apscheduler.schedulers.blocking import BlockingScheduler
    import logging

    
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    print("启动蓝绿藻图片任务处理服务...")
    print("任务将在每小时的 0, 10, 20, 30, 40, 50 分钟执行")
    print("按 Ctrl+C 停止服务")
    
    try:
        # 创建调度器
        scheduler = BlockingScheduler()
        
        # 添加定时任务 - 每小时的 0, 10, 20, 30, 40, 50 分钟执行
        scheduler.add_job(
            air_drone_sync_task, 
            'cron', 
            minute='0,10,20,30,40,50',
            id='air_drone_sync_task',
            name='蓝绿藻图片处理任务'
        )
        
        # 可选：添加立即执行一次的任务（用于测试）
        # scheduler.add_job(fly_jobs_task, 'date', run_date=None, id='immediate_task')
        
        logger.info("调度器配置完成，开始运行...")
        
        # 开始调度器
        scheduler.start()
        
    except KeyboardInterrupt:
        logger.info("收到停止信号，正在关闭服务...")
        scheduler.shutdown()
        logger.info("服务已停止")
    except Exception as e:
        logger.error(f"服务运行出错: {e}")
        sys.exit(1)
