
from db import get_connection

with get_connection() as conn:
    with conn.cursor() as cursor:

        cursor.execute("SELECT VERSION() AS version")
        print("MySQL 버전:", cursor.fetchone()["version"])

        cursor.execute("SELECT DATABASE() AS db_name")
        print("DB 이름:", cursor.fetchone()["db_name"])

        cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
        result = cursor.fetchone()

        cipher = result["Value"]

        if cipher:
            print("SSL 연결 성공")
            print("암호화 방식:", cipher)
        else:
            raise RuntimeError("SSL 암호화 연결 실패")
