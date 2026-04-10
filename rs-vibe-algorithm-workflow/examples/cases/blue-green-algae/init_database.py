#!/usr/bin/env python3
"""
数据库初始化脚本
用于创建 PostgreSQL 数据库表结构
"""

import os
import sys
from config.database import engine, DATABASE_CONFIG
from data_model.model_entity import create_tables

def main():
    """初始化数据库"""
    print("正在初始化 PostgreSQL 数据库...")
    print(f"数据库配置: {DATABASE_CONFIG['host']}:{DATABASE_CONFIG['port']}/{DATABASE_CONFIG['database']}")
    
    try:
        # 测试数据库连接
        with engine.connect() as conn:
            print("✅ 数据库连接成功")
        
        # 创建表结构
        create_tables()
        print("✅ 数据库表结构创建成功")
        
        print("\n数据库初始化完成！")
        
    except Exception as e:
        print(f"❌ 数据库初始化失败: {e}")
        print("\n请确保:")
        print("1. PostgreSQL 服务器正在运行")
        print("2. 数据库配置正确")
        print("3. 数据库用户有足够的权限")
        sys.exit(1)

if __name__ == "__main__":
    main()
