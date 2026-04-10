from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from typing import Optional, List
from .service import  predictions_of_day, model_alertings 
from .service import day_tasks, day_images, jobs, job_images, pack_day_images
from .service import mark_blue_green_algae_prediction
from .service import job_options, alert_stat, est_area
from data_model.model_dto import PointMarkDto
from util.util import APIUtil
import os

app = FastAPI()


@app.get("/est-area")
async def est_area_api(id: int):
    return APIUtil.response_ok({'area': est_area(id)})

@app.get("/model-alertings")
async def model_alertings_api(token: Optional[str], timeBegin: Optional[str], timeEnd: Optional[str]):
    if token  != 'D29BC2F8-AC09-6C89-FAB0-5FAA775497D5':
        return APIUtil.response_error('无效 token')

    try:
        return APIUtil.response_ok(model_alertings(timeBegin, timeEnd)) 
    except Exception as e:
        return APIUtil.response_error('')


@app.get("/day-options")
async def day_options_api():
    return jobs()

@app.get("/job-options")
async def day_options_api(level: int, id: Optional[int]=Query(None, title="id", description="任务id")):
    return job_options(id, level)


@app.get("/day-images")
async def day_images_api(day_task_id: int, type: Optional[int] = Query(None, title="type", description="点位类型：空为全部, 0-正常, 1-蓝藻图")):
    return job_images(day_task_id, type)


@app.get("/download-day-images")
async def download_day_images_api(day_task_id: int):
    output_tar = pack_day_images(day_task_id)
    if output_tar is None:
        return APIUtil.response_error('没有有效数据')
    async def cleanup():
        try:
            os.remove(output_tar)
        except Exception:
            pass
    return FileResponse(
        path=output_tar,
        media_type='application/gzip',
        filename=f'{os.path.basename(output_tar)}',
        background=cleanup
    )



@app.get("/day-images-page")
async def day_images_page_api(day_task_id: int, type: Optional[int] = Query(None, title="type", description="点位类型：空为全部, 0-正常, 1-蓝藻图"), page: int = 1, page_size: int = 10):
    images = job_images(day_task_id, type)
    start = (page - 1) * page_size
    end = start + page_size
    images_length = len(images)
    if start >= images_length:
        return []
    end = min(end, images_length)
    return images[start:end]

@app.post("/point-mark")
async def mark_points_api(marks: List[PointMarkDto]):
    mark_blue_green_algae_prediction(marks)
    return  APIUtil.response_ok()


@app.get("/alert-stat")
async def alert_stat_api():
    return  alert_stat()

    