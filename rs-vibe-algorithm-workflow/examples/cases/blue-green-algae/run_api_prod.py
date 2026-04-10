#!/usr/bin/env python3
"""
启动 API 服务（生产环境版本）
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import uvicorn
    
    print("启动蓝绿藻预测 API 服务（生产环境）...")
    print("API 文档地址: http://localhost:10007/docs")
    print("API 根地址: http://localhost:10007")
    
    uvicorn.run(
        "api.api:app",  # 使用导入字符串
        host="0.0.0.0",
        port=10007,
        workers=1,  # 生产环境使用多进程
        reload=False
    )
