import pymysql

connection = pymysql.connect(
    host='127.0.0.1',
    user='root',
    password='',
    charset='utf8mb4',
    cursorclass=pymysql.cursors.DictCursor
)

try:
    with connection.cursor() as cursor:
        sql = "CREATE DATABASE IF NOT EXISTS movie_recommender_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
        cursor.execute(sql)
    connection.commit()
    print("Database created or already exists.")
except Exception as e:
    print(f"Error creating database: {e}")
finally:
    connection.close()
