import os
from config.config import img_url_prefix, img_type_model_result
from PIL import Image
from PIL.ExifTags import TAGS

class Util(object):

    @staticmethod
    def dms_to_decimal(degrees, minutes, seconds, direction):
        """
        将经纬度从度分秒格式转换为十进制格式。
        
        参数:
        degrees -- 度数
        minutes -- 分
        seconds -- 秒
        direction -- 方向，'N' 或 'S' 为纬度，'E' 或 'W' 为经度，影响正负号
        
        返回:
        十进制表示的经纬度值
        """
        decimal_value = float(degrees) + float(minutes) / 60 + float(seconds) / 3600
        if (direction == 'S' or direction == 'W'):
            decimal_value = -decimal_value  # 南纬或西经为负值
        return round(decimal_value, 6)

    @staticmethod
    def get_meta_from_exif(image_path):
        image = Image.open(image_path)
        exif_data = image._getexif()
        exif_data = {TAGS[k]: v for k, v in exif_data.items() if k in TAGS}
        gps_info = exif_data.get('GPSInfo')
        date = exif_data.get('DateTime')

        lon = Util.dms_to_decimal(gps_info[4][0], gps_info[4][1], gps_info[4][2], gps_info[3])
        lat = Util.dms_to_decimal(gps_info[2][0], gps_info[2][1], gps_info[2][2], gps_info[1])
        return lon, lat, str(date)
    
    @staticmethod
    def image_pixel_num(image_path):
        image = Image.open(image_path)
        return image.size[0] * image.size[1]
    

class APIUtil(object):

    @staticmethod
    def response_ok(data=None):
        return {'code': 0, 'data': data}

    @staticmethod
    def response_error(msg):
        return {'code': 1, 'msg': msg}
    

    @staticmethod
    def model_result_img_to_url(image_path):
        basename = os.path.basename(image_path)
        return os.path.join(img_url_prefix, basename)
    
    @staticmethod
    def src_image_to_url(image_path):
        dirs = image_path.split('/')[:]
        path = '/'.join(dirs[4:])
        return os.path.join(img_url_prefix, path)
    
    @staticmethod
    def point_name(path):
        basename = os.path.basename(path)
        return basename.split('_')[-2]

