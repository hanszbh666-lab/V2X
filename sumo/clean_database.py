# clean_database.py
import pymysql
import sys  
sys.path.append('..')  # 将上级目录添加到模块搜索路径中 




connection = pymysql.connect(
    host='localhost',
    port=3306,
    user='root',
    password='123456',
    database='traffic_cloud_platform'
)

cursor = connection.cursor()
cursor.execute("TRUNCATE TABLE vehicle_logs")
cursor.execute("TRUNCATE TABLE tls_logs")
connection.commit()
connection.close()

print("✓ 数据表已清空")