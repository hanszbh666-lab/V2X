# clean_database.py
import pymysql
import os 
import sys
os.chdir(sys.path[0])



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