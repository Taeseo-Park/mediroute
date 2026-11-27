# SQL로 데이터를 가져오는 함수을 정의
# %s는 PyMySQL에서 사용하는 SQL 매개변수, 실제 값은 cursor.execute()로 전달

# 특정 표준진료과에 속한 교수와 그 교수의 분야 등록 정보를 가져올 수 있어.

## 중요: 교수 한 명이 여러 전문분야를 보유한다면 조회 결과는 여러 행이 나옴. 
# 따라서 결과를 교수ID별로 묶어 보유 분야 목록과 예약불가 분야 목록을 
# 별도로 만들고, 적합도 함수(calculate_fit_score)에 전달
# 즉, 분야 테이블도 조회해 분야ID별 상위분야ID와 수준을 딕셔너리로 만들어야 
# 적합도 계산이 가능함.

from db import get_connection


def fetch_professors(standard_code):

    query = """
        SELECT DISTINCT
            p.`교수ID`,
            p.`이름`,
            p.`직급`,
            p.`경력_년`,
            p.`경력_정확도`,
            p.`상세페이지URL`,
            p.`예약안내`,
            h.`병원ID`,
            h.`병원명`,
            d.`표준코드`,
            pf.`분야ID`,
            pf.`구분`
        FROM `교수` AS p
        JOIN `병원` AS h
            ON p.`병원ID` = h.`병원ID`
        JOIN `교수_진료과` AS pd
            ON p.`교수ID` = pd.`교수ID`
        JOIN `진료과` AS d
            ON pd.`진료과ID` = d.`진료과ID`
        LEFT JOIN `교수분야` AS pf
            ON p.`교수ID` = pf.`교수ID`
        WHERE d.`표준코드` = %s
        ORDER BY p.`교수ID`
    """

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, (standard_code,))
            return cursor.fetchall()
