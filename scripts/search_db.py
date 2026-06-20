import pymysql

def search_nezha():
    try:
        connection = pymysql.connect(host='127.0.0.1', user='root', password='')
    except Exception as e:
        print(f"Cannot connect to MySQL: {e}")
        return

    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW DATABASES")
            dbs = [row[0] for row in cursor.fetchall()]
            found = False
            for db in dbs:
                if db in ('information_schema', 'mysql', 'performance_schema', 'sys'):
                    continue
                
                try:
                    cursor.execute(f"USE `{db}`")
                    cursor.execute("SHOW TABLES")
                    tables = [row[0] for row in cursor.fetchall()]
                    
                    for table in tables:
                        cursor.execute(f"SHOW COLUMNS FROM `{table}`")
                        columns = [row[0] for row in cursor.fetchall() if 'char' in row[1] or 'text' in row[1] or 'json' in row[1]]
                        if not columns:
                            continue
                        
                        for col in columns:
                            try:
                                query = f"SELECT * FROM `{table}` WHERE `{col}` LIKE '%哪吒%' LIMIT 1"
                                cursor.execute(query)
                                res = cursor.fetchall()
                                if res:
                                    print(f"🚀 找到了！【哪吒】存在于 -> 数据库: `{db}`, 数据表: `{table}`, 字段: `{col}`")
                                    found = True
                            except Exception as e:
                                pass
                except Exception as e:
                    print(f"Error accessing DB {db}: {e}")
            if not found:
                print("❌ 遍历了所有数据库，没有找到包含【哪吒】的数据。")
    finally:
        connection.close()

if __name__ == '__main__':
    search_nezha()
