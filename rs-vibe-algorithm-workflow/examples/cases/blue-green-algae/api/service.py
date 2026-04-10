import datetime
from data_model.model_entity import BlueGreenAlgaePrediction, DayTask, JobState
from config.database import session_scope, add_data
from data_model.model_vo import BlueGreenAlgaePredictionSchema, ModelAlertingSchema, DayTaskSchema, BlueGreenAlgaePointSchema, JobSchema
from util.util import Util, APIUtil
from sqlalchemy import desc
from prediction.predict import est_area as predict_est_area
import os
import tarfile

def est_area(id: int):
    with session_scope() as session:
        prediction = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.id == id).first()
        if prediction is None:
            return 0
        if prediction.area is None:
            if prediction.type == 1:
                return predict_est_area(prediction.src_image)
            return 0
        return prediction.area

def predictions_of_day(day_str):
    from_time = datetime.datetime.strptime(day_str, '%Y-%m-%d')
    to_time = from_time + datetime.timedelta(days=1)
    with session_scope() as session:
        predictions =  session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.time >= from_time).filter(BlueGreenAlgaePrediction.time < to_time).all()
        predictions = [BlueGreenAlgaePredictionSchema.model_validate(p, from_attributes=True) for p in predictions]
        return predictions
    

def model_alertings(day_from: str, day_to: str):
    from_time = datetime.datetime.strptime(day_from, '%Y-%m-%d')
    to_time = datetime.datetime.strptime(day_to, '%Y-%m-%d')
    with session_scope() as session:
        predictions = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.time >= from_time).filter(BlueGreenAlgaePrediction.time < to_time).all()
        alertings = list()
        for prediction in predictions:
            id = prediction.id
            time  = datetime.datetime.strftime(prediction.time, '%Y-%m-%d %H:%M:%S')
            img_url = APIUtil.model_result_img_to_url(prediction.dst_image)
            alerting = ModelAlertingSchema(id=id, time=time, info=None, img_url=img_url)
            alertings.append(alerting)
        return alertings
    
def jobs():
    with session_scope() as session:
        jobs = session.query(JobState).all()
        jobs = [JobSchema(id=p.id, time=datetime.datetime.strftime(p.begin_time, '%Y-%m-%d %H:%M:%S'), date=datetime.datetime.strftime(p.begin_time, '%Y-%m-%d')) for p in jobs]
        jobs.sort(key=lambda x: x.time, reverse=True)
        return jobs

def job_options(id: int, level: int):
    if level == 1:
        with session_scope() as session:
            jobs = session.query(JobState).all()
            filter = set()
            jobs = [JobSchema(id=p.id, time=datetime.datetime.strftime(p.begin_time, '%Y-%m-%d'), date=datetime.datetime.strftime(p.begin_time, '%Y-%m-%d')) for p in jobs]
            day_jobs = list()
            for job in jobs:
                if job.time not in filter:
                    day_jobs.append(job)
                    filter.add(job.time)
            day_jobs.sort(key=lambda x: x.time, reverse=True)
            return day_jobs
    elif level == 2:
        with session_scope() as session:
            job = session.query(JobState).filter(JobState.id == id).first()
            begin_time = datetime.datetime.strftime(job.begin_time, '%Y-%m-%d')
            begin_time = datetime.datetime.strptime(begin_time, '%Y-%m-%d')
            end_time = begin_time + datetime.timedelta(days=1)
            jobs = session.query(JobState).filter(JobState.begin_time >= begin_time, JobState.begin_time < end_time).all()
            jobs = [JobSchema(id=p.id, time=datetime.datetime.strftime(p.begin_time, '%H:%M:%S'), date=datetime.datetime.strftime(p.begin_time, '%Y-%m-%d')) for p in jobs]
            jobs.sort(key=lambda x: x.time, reverse=True)
        
            return jobs


def day_tasks():
    with session_scope() as session:
        day_tasks = session.query(DayTask).all()
        day_tasks = [DayTaskSchema(id=p.id, time=datetime.datetime.strftime(p.time, '%Y-%m-%d')) for p in day_tasks]
        day_tasks.sort(key=lambda x: x.time, reverse=True)
        return day_tasks
    
def day_images(day_task_id):
    with session_scope() as session:
        day_task = session.query(DayTask).filter(DayTask.id == day_task_id).first()
        if day_task is None:
            return []
        
        day_from = day_task.time
        day_to = datetime.datetime.strftime(day_task.time + datetime.timedelta(days=1), '%Y-%m-%d')
        predictions = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.time >= day_from).filter(BlueGreenAlgaePrediction.time < day_to).all()
        predictions = [BlueGreenAlgaePointSchema(id=p.id, lon=p.lon, lat=p.lat, img_url=APIUtil.model_result_img_to_url(p.dst_image), img_type=p.type, confidence=p.confidence, area=p.area) for p in predictions]
        predictions = sorted(predictions, key=lambda p: -p.lon)
        return predictions

def pack_day_images(job_id):
    with session_scope() as session:
        job = session.query(JobState).filter(JobState.id == job_id).first()
        if job is None:
            return []
        predictions = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.job_id == job.job_id).all()

        output_tar = f'/tmp/{job.job_id}.tar.gz'
        if not predictions:
            return None
        image_paths = []
        for prediction in predictions:
            if prediction.src_image and os.path.exists(prediction.src_image):
                image_paths.append(prediction.src_image)

        if not image_paths:
            print("没有找到有效的图片文件")
            return None

        with tarfile.open(output_tar, 'w:gz') as tar:
            for img_path in image_paths:
                try:
                    tar.add(img_path, arcname=os.path.basename(img_path))
                except Exception as e:
                    return None
        return output_tar
        

        
        
def job_images(job_id, type):
    with session_scope() as session:
        job = session.query(JobState).filter(JobState.id == job_id).first()
        if job is None:
            return []
        
        predictions = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.job_id == job.job_id).all()
        if type is not None:
            predictions = [p for p in predictions if p.type == type]
        
        predictions = [BlueGreenAlgaePointSchema(id=p.id, lon=p.lon, lat=p.lat, img_url=APIUtil.src_image_to_url(p.src_image), type=p.type, name=APIUtil.point_name(p.src_image), confidence=p.confidence, area=p.area) for p in predictions]
        
        predictions = sorted(predictions, key=lambda p: p.name)
        return predictions

def mark_blue_green_algae_prediction(marks):
    ids = [mark.id for mark in marks]
    changes = dict()
    for mark in marks:
        changes[mark.id] = mark.type

    with session_scope() as session:
        predicitions = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.id.in_(ids)).all()
        for predicition in predicitions:
            if predicition.id in changes:
                predicition.type = changes[predicition.id]
        # if job is None:
        #     return False

    #     prediction = BlueGreenAlgaePrediction(job_id=job.job_id, lon=lon, lat=lat, type=type)
    #     session.add(prediction)


def alert_stat():
    with session_scope() as session:
        jobs = session.query(JobState).order_by(desc(JobState.begin_time)).limit(10)
        stats = list()
        for job in jobs:
            num_count = session.query(BlueGreenAlgaePrediction).filter(BlueGreenAlgaePrediction.job_id == job.job_id, BlueGreenAlgaePrediction.type == 1).count()
            stats.append({'time': datetime.datetime.strftime(job.begin_time, '%Y-%m-%d %H'), 'alert': num_count > 0})
        return stats




