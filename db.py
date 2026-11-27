
import os
from pathlib import Path

import pymysql
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def get_connection():
    settings = {
        "host": os.environ["DB_HOST"],
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "connect_timeout": 7,
        "read_timeout": 15,
        "write_timeout": 15,
        "autocommit": False,
    }

    ca = os.getenv("DB_SSL_CA")
    if not ca:
        raise RuntimeError("DB_SSL_CA 인증서 경로를 설정하세요.")

    if ca:
        settings.update({
            "ssl_ca": ca,
            "ssl_verify_cert": True,
            "ssl_verify_identity": False,
        })

        return pymysql.connect(**settings)

    return pymysql.connect(**settings)
