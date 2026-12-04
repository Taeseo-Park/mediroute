"""MediRoute educational booking API. All member data must be synthetic."""
import os
import hmac
import secrets
from datetime import datetime, timezone, timedelta, date
from functools import wraps
from uuid import uuid4
from flask import Blueprint, jsonify, request, session, current_app
from werkzeug.security import generate_password_hash, check_password_hash
import pymysql
from db import get_connection

bp = Blueprint('booking', __name__, url_prefix='/api')
KST = timezone(timedelta(hours=9))
ACTIVE_WAIT = "('예약대기','알림발송')"


def now_kst():
    return datetime.now(KST).replace(tzinfo=None)


def uid(prefix):
    return prefix + uuid4().hex[:18].upper()


def body():
    obj = request.get_json(silent=True)
    if not isinstance(obj, dict):
        raise ValueError('JSON 입력을 확인하세요.')
    return obj


def value(obj, key, limit, required=False):
    v = obj.get(key, '')
    if not isinstance(v, str):
        raise ValueError(f'{key} 입력을 확인하세요.')
    v = v.strip()
    if len(v) > limit or (required and not v):
        raise ValueError(f'{key} 입력 길이를 확인하세요.')
    return v


def csrf():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    return session['csrf']


@bp.before_request
def check_csrf():
    if request.method in ('POST','PUT','PATCH','DELETE'):
        token = session.get('csrf', '')
        if not token or not hmac.compare_digest(token, request.headers.get('X-CSRF-Token', '')):
            return jsonify(error='세션이 만료되었습니다. 새로고침해 주세요.'), 403


@bp.after_request
def no_cache(response):
    response.headers['Cache-Control'] = 'no-store'
    return response


@bp.errorhandler(ValueError)
def bad_request(exc):
    return jsonify(error=str(exc)), 400


@bp.errorhandler(pymysql.MySQLError)
def db_error(exc):
    # Do not log SQL values or credentials.
    current_app.logger.error('Booking DB error: %s code=%s', type(exc).__name__, exc.args[0] if exc.args else '')
    return jsonify(error='DB 처리에 실패했습니다. 서버 로그를 확인하세요.'), 503


def login_required(fn):
    @wraps(fn)
    def inner(*a, **kw):
        if not session.get('member_id'):
            return jsonify(error='로그인이 필요합니다.'), 401
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute('SELECT 1 FROM `앱계정` WHERE `회원ID`=%s',(session['member_id'],))
            exists=cur.fetchone()
        if not exists:
            session.clear()
            return jsonify(error='로그인이 필요합니다.'),401
        return fn(*a, **kw)
    return inner


def login_username(obj):
    username = value(obj, 'username', 20, True)
    if not (4 <= len(username) <= 20 and username.isascii() and username.isalnum()):
        raise ValueError('아이디는 영문·숫자 4~20자로 입력하세요.')
    return username.lower()


def member(cur, mid):
    cur.execute('SELECT `이름` AS name, `주소` AS address FROM `회원` WHERE `회원ID`=%s', (mid,))
    return cur.fetchone()


def start_session(mid):
    session.clear()
    session['member_id'] = mid
    return csrf()


@bp.get('/auth/me')
def me():
    m = None
    if session.get('member_id'):
        with get_connection() as conn, conn.cursor() as cur:
            m = member(cur, session['member_id'])
        if not m:
            session.clear()
    return jsonify(member=m, csrf=csrf())


@bp.post('/auth/register')
def register():
    b = body()
    username = login_username(b)
    expected = os.environ.get('DEMO_SIGNUP_CODE', '')
    code = value(b, 'signup_code', 128, True)
    if not expected or not hmac.compare_digest(expected.encode(), code.encode()):
        return jsonify(error='가입 코드가 올바르지 않습니다.'), 403
    name = value(b, 'name', 50, True)
    password = value(b, 'password', 128, True)
    if len(password) < 10:
        raise ValueError('비밀번호는 10자 이상으로 입력하세요.')
    dob = value(b, 'birth', 10)
    if dob:
        dob = date.fromisoformat(dob)
        if dob > now_kst().date():
            raise ValueError('생년월일을 확인하세요.')
    gender = value(b, 'gender', 10)
    phone = value(b, 'phone', 20)
    address = value(b, 'address', 200)
    hashed = generate_password_hash(password)
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT `마지막번호` AS n FROM `회원번호관리` WHERE `관리ID`=1 FOR UPDATE')
        seq=cur.fetchone()
        if not seq: raise ValueError('회원번호관리 DB 설정을 확인하세요.')
        cur.execute('SELECT 1 FROM `앱계정` WHERE `로그인아이디`=%s FOR UPDATE',(username,))
        if cur.fetchone():
            conn.rollback()
            return jsonify(error='이미 사용 중인 아이디입니다.'),409
        # Compare candidate to existing salted hashes; do not store plaintext or equality fingerprints.
        cur.execute('SELECT `비밀번호해시` AS h FROM `앱계정` FOR UPDATE')
        if any(check_password_hash(row['h'],password) for row in cur.fetchall()):
            return jsonify(error='다른 비밀번호를 선택해 주세요.'),400
        cur.execute("SELECT MAX(CASE WHEN `회원ID` REGEXP '^U[0-9]{1,19}$' THEN CAST(SUBSTRING(`회원ID`,2) AS UNSIGNED) END) AS n FROM `회원`")
        n=max(int(seq['n']),int(cur.fetchone()['n'] or 0))+1
        mid=f'U{n:06d}'
        if len(mid)>20: raise ValueError('회원번호 범위를 초과했습니다.')
        cur.execute('UPDATE `회원번호관리` SET `마지막번호`=%s WHERE `관리ID`=1',(n,))
        cur.execute('INSERT INTO `회원` (`회원ID`,`이름`,`생년월일`,`성별`,`전화번호`,`주소`) VALUES (%s,%s,%s,%s,%s,%s)', (mid,name,dob or None,gender or None,phone or None,address or None))
        try:
            cur.execute('INSERT INTO `앱계정` (`회원ID`,`로그인아이디`,`비밀번호해시`) VALUES (%s,%s,%s)', (mid,username,hashed))
        except pymysql.IntegrityError as exc:
            conn.rollback()
            if exc.args and exc.args[0] == 1062:
                return jsonify(error='이미 사용 중인 아이디이거나 회원번호 충돌입니다. 다시 시도하세요.'),409
            raise
        conn.commit()
    return jsonify(member={'name':name,'address':address}, csrf=start_session(mid)), 201


@bp.post('/auth/login')
def login():
    b = body()
    username = login_username(b)
    password = value(b,'password',128,True)
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT `회원ID` AS mid, `비밀번호해시` AS password_hash FROM `앱계정` WHERE `로그인아이디`=%s', (username,))
        a = cur.fetchone()
        m = member(cur,a['mid']) if a else None
    if not a or not m or not check_password_hash(a['password_hash'], password):
        return jsonify(error='아이디 또는 비밀번호가 올바르지 않습니다.'), 401
    return jsonify(member=m,csrf=start_session(a['mid']))


@bp.post('/auth/logout')
def logout():
    session.clear()
    return jsonify(csrf=csrf())


def preferences(args):
    days = args.get('days','')
    parts = days.split(',') if days else []
    if any(d not in ('0','1','2','3','4','5') for d in parts):
        raise ValueError('희망 요일을 확인하세요.')
    period = args.get('period','any')
    if period not in ('any','am','pm'):
        raise ValueError('시간대를 확인하세요.')
    return sorted(set(int(d) for d in parts)), period


def pref_clause(days, period):
    sql = ''
    params = []
    if days:
        sql += ' AND WEEKDAY(s.`날짜`) IN (' + ','.join(['%s']*len(days)) + ')'
        params += days
    if period == 'am':
        sql += " AND s.`시간` < '12:00:00'"
    elif period == 'pm':
        sql += " AND s.`시간` >= '12:00:00'"
    return sql, params


SLOT_COLS = "s.`일정ID` AS id,s.`교수ID` AS professor_id,DATE_FORMAT(s.`날짜`,'%%Y-%%m-%%d') AS date,TIME_FORMAT(s.`시간`,'%%H:%%i') AS time"
FREE = "s.`예약가능여부`=1 AND NOT EXISTS (SELECT 1 FROM `예약` r WHERE r.`유효일정ID`=s.`일정ID`) AND NOT EXISTS (SELECT 1 FROM `대기연동` x WHERE x.`배정일정ID`=s.`일정ID`)"


def enrich_recommendations(items, args):
    from waitlist_api import refresh_due
    refresh_due()
    if not items:
        return items
    days, period = preferences(args)
    extra, ep = pref_clause(days, period)
    ids = [p['id'] for p in items]
    marks = ','.join(['%s']*len(ids))
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(f'SELECT `교수ID` AS id, `상세페이지URL` AS profile_url, `예약안내` AS booking_notice, `병원ID` AS hospital_id FROM `교수` WHERE `교수ID` IN ({marks})', tuple(ids))
        info = {p['id']:p for p in cur.fetchall()}
        cur.execute(f'''SELECT q.id,q.professor_id,q.`date`,q.`time` FROM (
            SELECT {SLOT_COLS}, ROW_NUMBER() OVER(PARTITION BY s.`교수ID` ORDER BY s.`날짜`,s.`시간`,s.`일정ID`) AS rn
            FROM `진료일정` s WHERE s.`교수ID` IN ({marks}) AND s.`날짜` >= %s
              AND TIMESTAMP(s.`날짜`,s.`시간`)>%s AND {FREE} {extra}
            ) q WHERE rn<=2 ORDER BY professor_id,`date`,`time`''', (*ids,now_kst().date(),now_kst(),*ep))
        grouped = {}
        for r in cur.fetchall():
            grouped.setdefault(r['professor_id'], []).append(r)
    for p in items:
        p.update(info.get(p['id'],{}))
        slots = grouped.get(p['id'],[])
        p.update(reservation_available=bool(slots), first_available=slots[0] if slots else None,second_available=slots[1] if len(slots)>1 else None)
    return items


@bp.get('/professors/<pid>/slots')
@login_required
def slots(pid):
    from waitlist_api import refresh_due
    refresh_due()
    days, period = preferences(request.args)
    extra, ep = pref_clause(days,period)
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(f'''SELECT {SLOT_COLS} FROM `진료일정` s WHERE s.`교수ID`=%s AND s.`날짜` >= %s AND TIMESTAMP(s.`날짜`,s.`시간`)>%s AND {FREE} {extra} ORDER BY s.`날짜`,s.`시간`''',(pid,now_kst().date(),now_kst(),*ep))
        rows = cur.fetchall()
        cur.execute('SELECT DISTINCT `요일` AS day, `시간대` AS period FROM `주간진료` WHERE `교수ID`=%s ORDER BY FIELD(`요일`,\'월\',\'화\',\'수\',\'목\',\'금\',\'토\'),`시간대`',(pid,))
        weekly = cur.fetchall()
    return jsonify(slots=rows,weekly=weekly)


@bp.get('/professors/<pid>/wait-dates')
@login_required
def wait_dates(pid):
    from waitlist_api import refresh_due
    refresh_due()
    now=now_kst();mid=session['member_id']
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(f'''SELECT {SLOT_COLS},r.`회원ID` AS booked_member,
            x.`대기ID` AS held_id,
            (SELECT COUNT(*) FROM `대기` w WHERE w.`희망일정ID`=s.`일정ID` AND w.`상태` IN {ACTIVE_WAIT}) AS wait_count,
            EXISTS(SELECT 1 FROM `대기` w WHERE w.`희망일정ID`=s.`일정ID` AND w.`회원ID`=%s AND w.`상태` IN {ACTIVE_WAIT}) AS own_wait
            FROM `진료일정` s LEFT JOIN `예약` r ON r.`유효일정ID`=s.`일정ID`
            LEFT JOIN `대기연동` x ON x.`배정일정ID`=s.`일정ID`
            WHERE s.`교수ID`=%s AND s.`날짜` >= %s AND TIMESTAMP(s.`날짜`,s.`시간`)>%s
            AND r.`예약ID` IS NOT NULL AND r.`상태`='예약확정'
            ORDER BY s.`날짜`,s.`시간`''',(mid,pid,now.date(),now))
        rows=cur.fetchall()
    grouped={}
    for r in rows:
        count=int(r['wait_count']); own_booking=r['booked_member']==mid; own_wait=bool(r['own_wait']); held=bool(r['held_id'])
        eligible=count<3 and not own_booking and not own_wait
        item=dict(id=r['id'],date=r['date'],time=r['time'],count=count,held=held,own_booking=own_booking,own_wait=own_wait,eligible=eligible)
        grouped.setdefault(r['date'],[]).append(item)
    return jsonify(dates=[dict(date=day,slots=items,open_count=sum(x['eligible'] for x in items)) for day,items in grouped.items()])


RES_SELECT = '''SELECT r.`예약ID` AS id,r.`일정ID` AS slot_id,r.`상태` AS status,r.`선택분야ID` AS field_id,
    r.`요청사항` AS notes,DATE_FORMAT(r.`예약일시`,'%%Y-%%m-%%d %%H:%%i') AS created,
    s.`교수ID` AS professor_id,p.`이름` AS professor_name,p.`병원ID` AS hospital_id,h.`병원명` AS hospital_name,
    COALESCE(f.`표준코드`,d.`표준코드`) AS standard_code,std.`표준진료과` AS department,f.`분야명` AS field_name,
    DATE_FORMAT(s.`날짜`,'%%Y-%%m-%%d') AS date,TIME_FORMAT(s.`시간`,'%%H:%%i') AS time,
    CASE WHEN b.`병원환자번호` LIKE '%%-DEMO-%%' THEN NULL ELSE b.`병원환자번호` END AS patient_number
    FROM `예약` r JOIN `진료일정` s ON r.`일정ID`=s.`일정ID` JOIN `교수` p ON s.`교수ID`=p.`교수ID`
    JOIN `병원` h ON p.`병원ID`=h.`병원ID`
    JOIN `진료과` d ON d.`진료과ID`=p.`진료과ID` AND d.`병원ID`=p.`병원ID`
    LEFT JOIN `분야` f ON r.`선택분야ID`=f.`분야ID`
    JOIN `표준진료과` std ON std.`표준코드`=COALESCE(f.`표준코드`,d.`표준코드`)
    LEFT JOIN `병원별_환자번호` b ON b.`회원ID`=r.`회원ID` AND b.`병원ID`=p.`병원ID`'''


@bp.get('/reservations')
@login_required
def reservations():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(RES_SELECT+' WHERE r.`회원ID`=%s ORDER BY s.`날짜`,s.`시간`', (session['member_id'],))
        rows = cur.fetchall()
    from waitlist_api import member_waits
    waits = member_waits(session['member_id'])

    now = now_kst().strftime('%Y-%m-%d %H:%M:%S')
    upcoming = [r for r in rows if r['status']=='예약확정' and r['date']+' '+r['time']+':00'>now]
    past = [r for r in rows if r['status']=='예약확정' and r['date']+' '+r['time']+':00'<=now]
    return jsonify(upcoming=upcoming,past=list(reversed(past)),waiting=waits)


@bp.get('/reservations/<rid>')
@login_required
def reservation(rid):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(RES_SELECT+' WHERE r.`예약ID`=%s AND r.`회원ID`=%s',(rid,session['member_id']))
        row = cur.fetchone()
    return (jsonify(reservation=row) if row else (jsonify(error='예약을 찾을 수 없습니다.'),404))


@bp.post('/reservations')
@login_required
def create_reservation():
    from waitlist_api import lock_professor, expire_professor, refresh_due
    refresh_due()
    b = body()
    slot = value(b,'slot_id',20,True)
    pid = value(b,'professor_id',20,True)
    field = value(b,'field_id',12,True)
    standard = value(b,'standard_code',20,True)
    notes = value(b,'notes',1000)
    from db_api import rank_professors_db
    if not any(str(p['id'])==pid for p in rank_professors_db(standard,field)):
        raise ValueError('선택한 분야의 예약 가능한 추천 교수인지 확인하세요.')
    mid = session['member_id']
    rid = uid('R')
    with get_connection() as conn, conn.cursor() as cur:
        try:
            lock_professor(cur,pid)
            expire_professor(cur,pid,now_kst())
            cur.execute('SELECT `회원ID` FROM `회원` WHERE `회원ID`=%s FOR UPDATE',(mid,))
            if not cur.fetchone():
                return jsonify(error='회원이 존재하지 않습니다.'),401
            cur.execute('''SELECT s.`교수ID` AS professor_id,s.`예약가능여부` AS available,
                TIMESTAMP(s.`날짜`,s.`시간`) AS visit,p.`병원ID` AS hospital_id
                FROM `진료일정` s JOIN `교수` p ON p.`교수ID`=s.`교수ID` WHERE s.`일정ID`=%s FOR UPDATE''',(slot,))
            row = cur.fetchone()
            if not row or row['professor_id']!=pid or not row['available'] or row['visit']<=now_kst():
                conn.rollback()
                return jsonify(error='이미 마감되었거나 지난 일정입니다. 다시 선택하세요.'),409
            cur.execute('SELECT `예약ID` FROM `예약` WHERE `유효일정ID`=%s FOR UPDATE',(slot,))
            if cur.fetchone():
                conn.rollback()
                return jsonify(error='다른 회원이 먼저 예약했습니다.'),409
            cur.execute('SELECT `대기ID` FROM `대기연동` WHERE `배정일정ID`=%s FOR UPDATE',(slot,))
            if cur.fetchone():
                conn.rollback();return jsonify(error='대기자 우선 배정 중인 일정입니다.'),409
            # MEDIROUTE_SLOT_WAIT_V3: normal bookings and exact-slot waits may coexist.
            hid = row['hospital_id']
            cur.execute('SELECT `병원환자번호` FROM `병원별_환자번호` WHERE `회원ID`=%s AND `병원ID`=%s',(mid,hid))
            if not cur.fetchone():
                cur.execute('INSERT INTO `병원별_환자번호` (`회원ID`,`병원ID`,`병원환자번호`) VALUES (%s,%s,%s)',(mid,hid,f'{hid}-DEMO-{mid}'))
            cur.execute('INSERT INTO `예약` (`예약ID`,`일정ID`,`회원ID`,`선택분야ID`,`요청사항`,`상태`,`예약일시`) VALUES (%s,%s,%s,%s,%s,\'예약확정\',%s)',(rid,slot,mid,field,notes or None,now_kst()))
            cur.execute('UPDATE `진료일정` SET `예약가능여부`=0 WHERE `일정ID`=%s',(slot,))
            cur.execute(RES_SELECT+' WHERE r.`예약ID`=%s AND r.`회원ID`=%s',(rid,mid))
            result = cur.fetchone()
            conn.commit()
        except pymysql.IntegrityError as exc:
            conn.rollback()
            if exc.args[0]==1062:
                return jsonify(error='중복 예약 또는 ID 충돌입니다. 다시 조회하세요.'),409
            raise
        except Exception:
            conn.rollback()
            raise
    return jsonify(reservation=result),201


@bp.post('/reservations/<rid>/cancel')
@login_required
def cancel(rid):
    from waitlist_api import lock_professor, expire_professor, offer_slot
    mid=session['member_id']
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT r.`일정ID` AS slot,s.`교수ID` AS pid FROM `예약` r JOIN `진료일정` s ON s.`일정ID`=r.`일정ID` WHERE r.`예약ID`=%s AND r.`회원ID`=%s',(rid,mid))
        found=cur.fetchone()
    if not found: return jsonify(error='예약을 찾을 수 없습니다.'),404
    slot,pid=found['slot'],found['pid']
    with get_connection() as conn,conn.cursor() as cur:
        try:
            lock_professor(cur,pid);expire_professor(cur,pid,now_kst())
            cur.execute('SELECT TIMESTAMP(`날짜`,`시간`) AS visit FROM `진료일정` WHERE `일정ID`=%s FOR UPDATE',(slot,))
            visit=cur.fetchone()['visit']
            cur.execute('SELECT `상태` AS status,`예약일시` AS created FROM `예약` WHERE `예약ID`=%s AND `회원ID`=%s FOR UPDATE',(rid,mid))
            row=cur.fetchone();now=now_kst()
            if not row or row['status']!='예약확정' or visit<=now or row['created']>now:
                conn.rollback();return jsonify(error='취소 가능한 예약이 아닙니다.'),409
            cur.execute("UPDATE `예약` SET `상태`='예약취소',`취소일시`=%s WHERE `예약ID`=%s AND `회원ID`=%s",(now,rid,mid))
            offer_slot(cur,pid,slot,now)
            conn.commit()
        except Exception:
            conn.rollback();raise
    return jsonify(ok=True)

@bp.get('/hospital-directory')
@login_required
def directory():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute('SELECT `병원ID` AS id,`병원명` AS name,`대표전화` AS phone,`주소` AS address FROM `병원` ORDER BY `병원ID`')
        return jsonify(hospitals=cur.fetchall())


def install_booking(app, kakao_get):
    secret = os.environ.get('APP_SECRET_KEY','')
    if len(secret)<32:
        raise RuntimeError('APP_SECRET_KEY 환경변수에 32자 이상 임의 문자열을 설정하세요.')
    app.config.update(SECRET_KEY=secret,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=os.getenv('RENDER','').lower()=='true' or os.getenv('SESSION_COOKIE_SECURE')=='1')
    app.extensions['booking_kakao_get'] = kakao_get
    # MEDIROUTE_WAIT_V1
    import waitlist_api  # register routes before the blueprint is installed
    app.register_blueprint(bp)


@bp.get('/address-search')
def address_search():
    q = value(request.args,'q',80,True)
    if len(q)<2:
        raise ValueError('주소를 두 글자 이상 입력하세요.')
    # Existing app's Kakao REST helper, no separate key required.
    try:
        data = current_app.extensions['booking_kakao_get']('https://dapi.kakao.com/v2/local/search/address.json',{'query':q,'size':8})
        rows=[]
        for p in data.get('documents',[]):
            road=p.get('road_address') or {}
            addr=road.get('address_name') or p.get('address_name')
            if addr:
                rows.append({'address':addr,'lat':float(p['y']),'lng':float(p['x'])})
        return jsonify(results=rows)
    except Exception:
        return jsonify(error='주소 검색 실패. 기존 카카오 REST API 설정을 확인하세요.'),502


@bp.post('/auth/withdraw')
@login_required
def withdraw_member():
    from waitlist_api import lock_professor, lock_member, offer_slot, Conflict
    mid=session['member_id']
    password=value(body(),'password',128,True)
    # All affected professor locks precede member lock, matching the booking/waitlist order.
    def affected(cur, locking=False):
        suffix=' FOR UPDATE' if locking else ''
        cur.execute('SELECT w.`교수ID` AS pid FROM `대기` w WHERE w.`회원ID`=%s'+suffix,(mid,))
        ids={r['pid'] for r in cur.fetchall()}
        cur.execute('SELECT s.`교수ID` AS pid FROM `예약` r JOIN `진료일정` s ON s.`일정ID`=r.`일정ID` WHERE r.`회원ID`=%s'+suffix,(mid,))
        return ids | {r['pid'] for r in cur.fetchall()}
    with get_connection() as conn,conn.cursor() as cur:
        cur.execute('SELECT `비밀번호해시` AS h FROM `앱계정` WHERE `회원ID`=%s',(mid,))
        a=cur.fetchone()
        if not a or not check_password_hash(a['h'],password):
            return jsonify(error='비밀번호가 올바르지 않습니다.'),403
        ids=affected(cur)
    with get_connection() as conn,conn.cursor() as cur:
        try:
            for pid in sorted(ids): lock_professor(cur,pid)
            lock_member(cur,mid)
            if not affected(cur,True).issubset(ids):
                raise Conflict('예약 또는 대기 내역이 변경되었습니다. 다시 시도하세요.')
            cur.execute('SELECT `비밀번호해시` AS h FROM `앱계정` WHERE `회원ID`=%s FOR UPDATE',(mid,))
            a=cur.fetchone()
            if not a or not check_password_hash(a['h'],password):
                raise Conflict('계정이 변경되었습니다. 다시 로그인하세요.')
            # Refuse unreviewed schema dependencies; rollback on any unexpected FK failure.
            cur.execute("""SELECT TABLE_NAME AS t,COLUMN_NAME AS c,REFERENCED_TABLE_NAME AS p
                FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE()
                AND REFERENCED_TABLE_NAME IN ('회원','예약','대기')""")
            allowed={('앱계정','회원ID','회원'),('병원별_환자번호','회원ID','회원'),('예약','회원ID','회원'),('대기','회원ID','회원'),('대기연동','대기ID','대기'),('대기연동','확정예약ID','예약')}
            if any((r['t'],r['c'],r['p']) not in allowed for r in cur.fetchall()):
                raise Conflict('추가 DB 참조 관계가 있습니다. 관리자에게 문의하세요.')
            cur.execute("""SELECT w.`교수ID` AS pid,x.`배정일정ID` AS slot
                FROM `대기` w JOIN `대기연동` x ON x.`대기ID`=w.`대기ID`
                WHERE w.`회원ID`=%s AND x.`배정일정ID` IS NOT NULL FOR UPDATE""",(mid,))
            freed={(r['pid'],r['slot']) for r in cur.fetchall()}
            cur.execute("""SELECT s.`교수ID` AS pid,r.`일정ID` AS slot
                FROM `예약` r JOIN `진료일정` s ON s.`일정ID`=r.`일정ID`
                WHERE r.`회원ID`=%s AND r.`상태`='예약확정' FOR UPDATE""",(mid,))
            freed.update((r['pid'],r['slot']) for r in cur.fetchall())
            # Delete dependent rows first. Do not disable FK checks.
            cur.execute('DELETE x FROM `대기연동` x JOIN `대기` w ON x.`대기ID`=w.`대기ID` WHERE w.`회원ID`=%s',(mid,))
            cur.execute('DELETE FROM `대기` WHERE `회원ID`=%s',(mid,))
            cur.execute("DELETE FROM `예약` WHERE `회원ID`=%s AND `상태`='예약확정'",(mid,))
            # Preserve cancellation statistics, remove direct identifying free text as well.
            cur.execute("UPDATE `예약` SET `회원ID`=NULL,`요청사항`=NULL WHERE `회원ID`=%s AND `상태`='예약취소'",(mid,))
            cur.execute('DELETE FROM `병원별_환자번호` WHERE `회원ID`=%s',(mid,))
            cur.execute('DELETE FROM `앱계정` WHERE `회원ID`=%s',(mid,))
            cur.execute('DELETE FROM `회원` WHERE `회원ID`=%s',(mid,))
            now=now_kst()
            for pid,slot in sorted(freed): offer_slot(cur,pid,slot,now)
            conn.commit()
        except Exception:
            conn.rollback();raise
    session.clear()
    return jsonify(ok=True,csrf=csrf())


# JINRYOITGIL_MEMBER_V1

# JINRYOITGIL_LOGIN_V1
