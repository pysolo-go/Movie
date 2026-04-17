import pymysql

passwords = [
    '',
    'password',
    'root',
    '123456',
    '12345678',
    'admin',
    'mysql'
]

host = '127.0.0.1'
port = 3306
user = 'root'

for pwd in passwords:
    try:
        conn = pymysql.connect(host=host, port=port, user=user, password=pwd)
        print(f"Success! Password is: '{pwd}'")
        conn.close()
        break
    except Exception as e:
        print(f"Failed with '{pwd}': {e}")
