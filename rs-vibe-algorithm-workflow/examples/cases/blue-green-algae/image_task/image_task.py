import os
import json
import requests
import datetime
from config.config import fly_src_images_dir
from data_model.model_entity import JobState, BlueGreenAlgaePrediction
from config.database import session_scope
from util.util import Util
from apscheduler.schedulers.blocking import BlockingScheduler
import logging

from prediction.predict import predict
# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



def request_day_images(day_begin_timestamp_ms:int):
    day_end_timestamp_ms = day_begin_timestamp_ms + 86400000
    url = f'http://192.168.11.186:6100/media/api/v1/files/search_files/for_semc?start_time={day_begin_timestamp_ms}&stop_time={day_end_timestamp_ms}&camera_type=visable'
    response = requests.get(url)
    if response.status_code == 200 and 'code' in response.json() and response.json()['code'] == 0:
        images = response.json()['data']
        images.sort(key=lambda x: x['createTime'])
        return images
    return []



def download_image(url, save_path):
    try:
        # 发送GET请求获取图片数据
        response = requests.get(url)
        
        # 检查响应状态码是否为200（成功）
        if response.status_code == 200:
            # 将图片数据写入文件
            with open(save_path, 'wb') as file:
                file.write(response.content)
            print(f"Image downloaded successfully to {save_path}")
        else:
            print(f"Failed to download image. Status code: {response.status_code}")
    except Exception as e:
        print(f"An error occurred: {e}")


def day_air_drone_sync_task(day_begin, update=False):
    day_begin_timestamp_ms = int(day_begin.timestamp() * 1000)
    images = request_day_images(day_begin_timestamp_ms)
    for image in images:
        with session_scope() as session:
            job_id = image['jobId']
            job_state = session.query(JobState).filter(JobState.job_id == image['jobId']).first()
            if job_state is None:
                begin_time = datetime.datetime.strptime(image['createTime'], '%Y-%m-%dT%H:%M:%S.%f')
                end_time =  begin_time
                completed_time =  begin_time
                job_state = JobState(job_id=job_id, state=1, begin_time=begin_time, end_time=end_time, completed_time=completed_time)
                session.add(job_state)
    
            save_dir = os.path.join(fly_src_images_dir, job_id)
            os.makedirs(save_dir, exist_ok=True)
            image_file = os.path.join(save_dir, image['fileName'])
            predicition = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.src_image == image_file).first()
            if predicition is None:
                try:
                    # 文件可能已经下载了
                    if not os.path.exists(image_file):
                        download_image(image['downloadUrl'], image_file)
                        
                    meta = Util.get_meta_from_exif(image_file)

                    # 调用模型
                    image_time = datetime.datetime.strptime(meta[2], '%Y:%m:%d %H:%M:%S')
                    judge, confidence, area = predict(image_file, image_time)
                    logger.info(f"预测{image_file}结果: judge: {judge}, confidence: {confidence}, area: {area}")
                    predicition = BlueGreenAlgaePrediction(lon=meta[0], lat=meta[1], time=image_time, src_image=image_file, dst_image = "", state=0, type=judge, job_id=job_id, confidence=confidence, area=area)
                    session.add(predicition)
                except Exception as e:
                    logger.error(f"处理文件{image_file}时发生错误: {str(e)}")
            elif update is True:
                try:
                    # 文件可能已经下载了
                    if not os.path.exists(image_file):
                        download_image(image['downloadUrl'], image_file)
                    # 调用模型
                    image_time = datetime.datetime.strptime(meta[2], '%Y:%m:%d %H:%M:%S')
                    judge, confidence, area = predict(image_file, image_time)
                    logger.info(f"预测并更新{image_file}结果: judge: {judge}, confidence: {confidence}, area: {area}")
                    predicition.type = judge
                    predicition.confidence = confidence
                    predicition.area = area
                except Exception as e:
                    logger.error(f"处理文件{image_file}时发生错误: {str(e)}")


def history_air_drone_sync_task(day_begin, day_end, update=False):
    while day_begin < day_end:
        day_air_drone_sync_task(day_begin, update)
        day_begin = day_begin + datetime.timedelta(days=1)
        logger.info(f"同步日期{day_begin}完成")

def history_update_task(day_begin, day_end):
    """
    从数据库中更新指定时间范围的数据
    查询数据库中指定时间范围内的所有预测记录，重新进行预测并更新结果
    """
    # 先查询所有需要更新的记录ID和文件路径
    day = day_begin
    while day < day_end:
        start_time = day
        end_time = day + datetime.timedelta(days=1)
        with session_scope() as session:
            predictions = session.query(BlueGreenAlgaePrediction).filter(
                BlueGreenAlgaePrediction.time >= start_time
            ).filter(
                BlueGreenAlgaePrediction.time < end_time
            ).order_by(BlueGreenAlgaePrediction.time.asc()).all()
            
            logger.info(f"找到 {len(predictions)} 条记录需要更新，时间范围: {start_time} 到 {end_time}")

            for predicition in predictions:
                if os.path.exists(predicition.src_image):
                    image_time = predicition.time
                    judge, confidence, area = predict(predicition.src_image, image_time)
                    logger.info(f"更新预测{predicition.src_image}结果: judge: {judge}, confidence: {confidence}, area: {area}")
                    predicition.type = judge
                    predicition.confidence = confidence
                    predicition.area = area
        day = day + datetime.timedelta(days=1)

def air_drone_sync_task(): 
    day_begin = datetime.datetime.combine(datetime.date.today(), datetime.time.min)
    day_air_drone_sync_task(day_begin)

if __name__ == '__main__':
    print('yy')
    # fly_jobs_task()
    # scheduler = BlockingScheduler()
    # # 使用 cron 触发器设置任务在每小时的 0, 10, 20, 30, 40, 50 分钟执行
    # scheduler.add_job(fly_jobs_task, 'cron', minute='0,10,20,30,40,50')
    # # 开始调度器
    # scheduler.start()
    


    

        
        
    
                
                