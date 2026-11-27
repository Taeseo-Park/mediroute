
from collections import defaultdict

from db import get_connection



HOSPITAL_ID_MAP = {
    "AJ": "ajou",
    "CH": "cha",
    "SN": "snubh",
    "SV": "vincent",
    "YS": "yongin",
}


def hospital_key(db_hospital_id):
    key = str(db_hospital_id).strip().upper()

    if key not in HOSPITAL_ID_MAP:
        raise ValueError(
            f"등록되지 않은 병원ID: {key}"
        )

    return HOSPITAL_ID_MAP[key]

def load_catalog_db():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT `표준코드`, `표준진료과`
                FROM `표준진료과`
            """)
            departments = cursor.fetchall()

            cursor.execute("""
                SELECT `분야ID`, `표준코드`,
                       `상위분야ID`, `분야명`, `수준`
                FROM `분야`
            """)
            fields = cursor.fetchall()

    catalog = {}
    field_ids = {}

    for dept in departments:
        code = str(dept["표준코드"])
        name = dept["표준진료과"]

        catalog[name] = {}
        field_ids[name] = {
            "standard_code": code,
            "upper": {}
        }

        uppers = [
            row for row in fields
            if str(row["표준코드"]) == code
            and row["수준"] == "상위"
        ]

        for upper in uppers:
            upper_id = str(upper["분야ID"])
            upper_name = upper["분야명"]

            children = [
                row for row in fields
                if str(row["표준코드"]) == code
                and row["수준"] == "세부"
                and str(row["상위분야ID"]) == upper_id
            ]

            details = {
                row["분야명"]: str(row["분야ID"])
                for row in children
            }

            catalog[name][upper_name] = (
                list(details.keys())
                + [f"잘 모르겠어요 · {upper_name} 전반"]
            )

            field_ids[name]["upper"][upper_name] = {
                "id": upper_id,
                "details": details,
            }

    return {
        "departments": catalog,
        "field_ids": field_ids,
    }


def rank_professors_db(standard_code, selected_field_id):
    standard_code = str(standard_code)
    selected_field_id = str(selected_field_id)

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT `분야ID`, `상위분야ID`,
                       `분야명`, `수준`
                FROM `분야`
                WHERE `표준코드` = %s
            """, (standard_code,))
            field_rows = cursor.fetchall()

            cursor.execute("""
                SELECT DISTINCT
                    p.`교수ID` AS id,
                    p.`이름` AS name,
                    p.`상세페이지URL` AS profile_url,
                    p.`경력_년` AS career_years,
                    p.`경력_정확도` AS career_accuracy,
                    h.`병원ID` AS db_hospital_id,
                    h.`병원명` AS hospital_name,
                    s.`표준진료과` AS department
                FROM `교수` AS p
                JOIN `병원` AS h
                    ON p.`병원ID` = h.`병원ID`
                JOIN `교수_진료과` AS pd
                    ON p.`교수ID` = pd.`교수ID`
                JOIN `진료과` AS d
                    ON pd.`진료과ID` = d.`진료과ID`
                JOIN `표준진료과` AS s
                    ON d.`표준코드` = s.`표준코드`
                WHERE d.`표준코드` = %s
            """, (standard_code,))
            professors = cursor.fetchall()

            assignments = []
            if professors:
                ids = [p["id"] for p in professors]
                placeholders = ",".join(["%s"] * len(ids))

                cursor.execute(f"""
                    SELECT `교수ID`, `분야ID`, `구분`
                    FROM `교수분야`
                    WHERE `교수ID` IN ({placeholders})
                """, tuple(ids))
                assignments = cursor.fetchall()

    field_map = {
        str(row["분야ID"]): row
        for row in field_rows
    }

    selected = field_map.get(selected_field_id)
    if selected is None:
        raise ValueError("선택 분야가 해당 진료과에 없습니다.")

    parent_id = (
        str(selected["상위분야ID"])
        if selected["상위분야ID"] is not None
        else None
    )

    owned = defaultdict(set)
    blocked = defaultdict(set)

    for row in assignments:
        professor_id = str(row["교수ID"])
        field_id = str(row["분야ID"])

        if row["구분"] == "보유":
            owned[professor_id].add(field_id)
        elif row["구분"] == "예약불가":
            blocked[professor_id].add(field_id)

    results = []

    for professor in professors:
        professor_id = str(professor["id"])
        my_fields = owned[professor_id]
        blocked_fields = blocked[professor_id]

        # 선택 분야가 명시적으로 예약불가이면 제외
        if selected_field_id in blocked_fields:
            continue
        if parent_id is not None and parent_id in blocked_fields:
            continue

        if selected["수준"] == "세부":
            if selected_field_id in my_fields:
                fit = 1.0
            elif parent_id is not None and (
                parent_id in my_fields
                or any(
                    str(field_map[fid]["상위분야ID"]) == parent_id
                    for fid in my_fields if fid in field_map
                )
            ):
                fit = 0.6
            else:
                fit = 0.3

        elif selected["수준"] == "상위":
            if selected_field_id in my_fields or any(
                str(field_map[fid]["상위분야ID"])
                == selected_field_id
                for fid in my_fields if fid in field_map
            ):
                fit = 1.0
            else:
                fit = 0.3
        else:
            raise ValueError("분야 수준을 확인하세요.")

        # 적합도 0.6 미만은 추천하지 않음
        if fit < 0.6:
            continue

        years = professor["career_years"]
        if years is None:
            continue

        years = float(years)
        if years < 0:
            continue

        career = min(years / 15.0, 1.0)
        expertise = round(0.8 * fit + 0.2 * career, 4)

        specialty_names = [
            field_map[fid]["분야명"]
            for fid in sorted(my_fields)
            if fid in field_map
        ]

        results.append({
            "id": professor["id"],
            "hospital_id": hospital_key(
                professor["db_hospital_id"]
            ),
            "name": professor["name"],
            "profile_url": professor["profile_url"],
            "department": professor["department"],
            "specialty": ", ".join(specialty_names[:4])
                         or "전문분야 정보 없음",
            "fitness_score": fit,
            "career_score": round(career, 4),
            "career_basis":
                professor["career_accuracy"]
                or "경력 연차 기준",
            "expertise_score": expertise,
            "expertise_score_100":
                round(expertise * 100, 1),
            "reservation_available": None,
        })

    results.sort(
        key=lambda row: (
            -row["expertise_score"],
            str(row["id"])
        )
    )

    for rank, row in enumerate(results, 1):
        row["rank"] = rank

    return results
