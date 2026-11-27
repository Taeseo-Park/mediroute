
from db import get_connection

try:
    with get_connection() as conn:
        with conn.cursor() as cursor:

            cursor.execute("""
                SELECT VERSION() AS version,
                       DATABASE() AS database_name
            """)
            info = cursor.fetchone()

            print("DB 연결 성공")
            print("MySQL 버전:", info["version"])
            print("데이터베이스:", info["database_name"])

            cursor.execute("SHOW TABLES")
            tables = [
                next(iter(row.values()))
                for row in cursor.fetchall()
            ]

            print("\n테이블 목록:")
            for table in tables:
                print("-", table)

            if "교수" in tables:
                cursor.execute("SHOW COLUMNS FROM `교수`")
                print("\n교수 테이블 컬럼:")
                for col in cursor.fetchall():
                    print(col["Field"], col["Type"])

except Exception as e:
    print("DB 연결 실패")
    print(type(e).__name__, str(e))
