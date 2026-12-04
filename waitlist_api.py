"""MediRoute wait queue. Import during booking blueprint setup, never after registration.
All mutations for a professor serialize on the professor row, including normal booking.
Timestamps are naive Korean local time, consistent with booking_api.
"""
from datetime import date, timedelta
from flask import jsonify, request, session
from booking_api import bp, login_required, body, value, now_kst, uid, RES_SELECT, get_connection

ACTIVE = "('예약대기','알림발송')"
# MEDIROUTE_SLOT_WAIT_V3
ORDER = 'x.`등록순서`'
BASE = '''SELECT w.`대기ID` AS id,w.`회원ID` AS member_id,w.`교수ID` AS professor_id,
 w.`희망날짜` AS day,w.`희망일정ID` AS desired_slot,w.`자리번호` AS position,w.`회원자리` AS member_position,
 w.`상태` AS status,w.`등록일시` AS created,x.`등록순서` AS seq,
 x.`선택분야ID` AS field_id,x.`배정일정ID` AS slot_id,x.`확정기한` AS deadline,
 x.`확정예약ID` AS reservation_id
 FROM `대기` w LEFT JOIN `대기연동` x ON x.`대기ID`=w.`대기ID`'''

class Conflict(Exception): pass

@bp.errorhandler(Conflict)
def conflict(exc):
    return jsonify(error=str(exc)),409


def lock_professor(cur,pid):
    cur.execute('SELECT `교수ID` FROM `교수` WHERE `교수ID`=%s FOR UPDATE',(pid,))
    if not cur.fetchone(): raise ValueError('교수를 찾을 수 없습니다.')


def lock_member(cur,mid):
    cur.execute('SELECT `회원ID` FROM `회원` WHERE `회원ID`=%s FOR UPDATE',(mid,))
    if not cur.fetchone(): raise ValueError('회원이 존재하지 않습니다.')


def queue(cur,pid,desired_slot=None,lock=True):
    sql=BASE+f' WHERE w.`교수ID`=%s AND w.`상태` IN {ACTIVE}'
    params=[pid]
    if desired_slot is not None:
        sql+=' AND w.`희망일정ID`=%s';params.append(desired_slot)
    cur.execute(sql+' ORDER BY '+ORDER+(' FOR UPDATE' if lock else ''),tuple(params))
    rows=cur.fetchall()
    if any(r['seq'] is None or not r['desired_slot'] or (r['slot_id'] and r['slot_id']!=r['desired_slot']) for r in rows):
        raise Conflict('대기 데이터의 희망 일정과 배정 일정이 일치하지 않습니다. 관리자에게 문의하세요.')
    return rows


def release(cur,w,status):
    cur.execute('UPDATE `대기` SET `상태`=%s WHERE `대기ID`=%s',(status,w['id']))
    cur.execute('UPDATE `대기연동` SET `배정일정ID`=NULL,`확정기한`=NULL WHERE `대기ID`=%s',(w['id'],))


def offer_slot(cur,pid,slot,now):
    """Professor already locked. Only call on a known cancelled/released slot."""
    cur.execute('''SELECT `날짜` AS day,TIMESTAMP(`날짜`,`시간`) AS visit
        FROM `진료일정` WHERE `일정ID`=%s AND `교수ID`=%s FOR UPDATE''',(slot,pid))
    s=cur.fetchone()
    if not s: raise Conflict('배정할 진료일정을 찾을 수 없습니다.')
    cur.execute('SELECT `예약ID` FROM `예약` WHERE `유효일정ID`=%s FOR UPDATE',(slot,))
    if cur.fetchone(): raise Conflict('이미 예약된 일정입니다.')
    cur.execute('SELECT `대기ID` FROM `대기연동` WHERE `배정일정ID`=%s FOR UPDATE',(slot,))
    if cur.fetchone(): raise Conflict('이미 다른 대기자에게 배정된 일정입니다.')
    if s['visit']<=now:
        cur.execute('UPDATE `진료일정` SET `예약가능여부`=0 WHERE `일정ID`=%s',(slot,));return
    for w in queue(cur,pid,slot):
        if w['status']!='예약대기': continue
        deadline=min(now+timedelta(hours=2),s['visit'])
        cur.execute("UPDATE `대기` SET `상태`='알림발송',`알림일시`=%s WHERE `대기ID`=%s",(now,w['id']))
        cur.execute('UPDATE `대기연동` SET `배정일정ID`=%s,`확정기한`=%s WHERE `대기ID`=%s',(slot,deadline,w['id']))
        cur.execute('UPDATE `진료일정` SET `예약가능여부`=0 WHERE `일정ID`=%s',(slot,));return
    cur.execute('UPDATE `진료일정` SET `예약가능여부`=1 WHERE `일정ID`=%s',(slot,))


def expire_professor(cur,pid,now):
    """Professor lock held. Expire each specific slot, not an entire day."""
    rows=queue(cur,pid)
    freed=[]
    for w in rows:
        cur.execute('SELECT TIMESTAMP(`날짜`,`시간`) AS visit FROM `진료일정` WHERE `일정ID`=%s AND `교수ID`=%s AND `날짜`=%s FOR UPDATE',(w['desired_slot'],pid,w['day']))
        s=cur.fetchone()
        if not s: raise Conflict('희망 진료일정이 일치하지 않습니다.')
        if w['status']=='알림발송':
            if not w['deadline'] or not w['slot_id']: raise Conflict('배정 데이터가 일치하지 않습니다.')
            if w['deadline']<=now or s['visit']<=now:
                freed.append(w['slot_id']);release(cur,w,'기한만료')
        elif s['visit']<=now:
            release(cur,w,'기한만료')
    for slot in freed: offer_slot(cur,pid,slot,now)


def refresh_due():
    """Request-driven expiration and optional scheduled worker."""
    now=now_kst()
    with get_connection() as conn,conn.cursor() as cur:
        cur.execute(f'''SELECT DISTINCT w.`교수ID` AS pid FROM `대기` w
          JOIN `대기연동` x ON x.`대기ID`=w.`대기ID`
          JOIN `진료일정` s ON s.`일정ID`=w.`희망일정ID`
          WHERE w.`상태` IN {ACTIVE}
          AND ((w.`상태`='알림발송' AND x.`확정기한`<=%s)
               OR TIMESTAMP(s.`날짜`,s.`시간`)<=%s)''',(now,now))
        ids=sorted(r['pid'] for r in cur.fetchall())
    for pid in ids:
        with get_connection() as conn,conn.cursor() as cur:
            lock_professor(cur,pid);expire_professor(cur,pid,now_kst());conn.commit()








def read_wait(cur,w,now):
    cur.execute('''SELECT p.`이름` AS professor_name,h.`병원명` AS hospital_name,
        p.`병원ID` AS hospital_id,f.`분야명` AS field_name,
        TIMESTAMP(s.`날짜`,s.`시간`) AS visit
        FROM `진료일정` s JOIN `교수` p ON p.`교수ID`=s.`교수ID`
        JOIN `병원` h ON h.`병원ID`=p.`병원ID`
        JOIN `분야` f ON f.`분야ID`=%s WHERE s.`일정ID`=%s AND p.`교수ID`=%s''',(w['field_id'],w['desired_slot'],w['professor_id']))
    info=cur.fetchone()
    if not info: raise Conflict('희망 진료일정 정보를 찾을 수 없습니다.')
    visit=info.pop('visit')
    rows=queue(cur,w['professor_id'],w['desired_slot'],lock=False)
    ordered=[r['id'] for r in rows]
    rank=ordered.index(w['id'])+1 if w['id'] in ordered else None
    result=dict(id=w['id'],slot_id=w['desired_slot'],professor_id=w['professor_id'],date=visit.date().isoformat(),time=visit.strftime('%H:%M'),status=w['status'],count=len(rows),position=rank,**info)
    if w['status']=='알림발송' and w['deadline']:
        result.update(remaining_seconds=max(0,int((w['deadline']-now).total_seconds())),deadline=w['deadline'].isoformat()+'+09:00')
    return result


def member_waits(mid):
    refresh_due();now=now_kst()
    with get_connection() as conn,conn.cursor() as cur:
        cur.execute(BASE+f' WHERE w.`회원ID`=%s AND w.`상태` IN {ACTIVE} ORDER BY w.`희망날짜`,w.`희망일정ID`',(mid,))
        rows=cur.fetchall()
        out=[]
        # Consistent read-only snapshot; no queue write locks.
        for w in rows:
            if w['seq'] is None: raise Conflict('기존 미연동 활성 대기가 있습니다. 관리자에게 문의하세요.')
            out.append(read_wait(cur,w,now))
    return sorted(out,key=lambda w:(w['status']!='알림발송',w['date'],w['time'],w['id']))


def validate_selection(cur,pid,slot,mid,now):
    cur.execute('SELECT TIMESTAMP(`날짜`,`시간`) AS visit FROM `진료일정` WHERE `일정ID`=%s AND `교수ID`=%s FOR UPDATE',(slot,pid))
    s=cur.fetchone()
    if not s or s['visit']<=now: raise Conflict('지난 일정 또는 잘못된 진료일정입니다.')
    visit=s['visit']
    rows=queue(cur,pid,slot)
    cur.execute('SELECT `회원ID` AS mid FROM `예약` WHERE `유효일정ID`=%s AND `상태`=\'예약확정\' FOR UPDATE',(slot,))
    booked=cur.fetchone()
    held=any(x['status']=='알림발송' and x['slot_id']==slot for x in rows)
    if not booked: raise Conflict('해당 시간에 확정 예약이 없습니다. 예약 가능 일정을 다시 조회하세요.')
    if booked and booked['mid']==mid: raise Conflict('이미 본인이 예약한 시간입니다.')
    if len(rows)>=3: raise Conflict('해당 시간의 대기가 마감되었습니다.')
    cur.execute(f'SELECT `회원자리` AS pos,`교수ID` AS pid FROM `대기` WHERE `회원ID`=%s AND `상태` IN {ACTIVE} FOR UPDATE',(mid,))
    mine=cur.fetchall()
    if len(mine)>=3: raise Conflict('회원당 대기는 최대 3건입니다.')
    if any(x['pid']==pid for x in mine): raise Conflict('이미 이 교수에게 대기 중입니다.')
    return rows,mine,len(rows)+1,visit,held


def selection(b):
    pid=value(b,'professor_id',20,True);slot=value(b,'slot_id',20,True)
    field=value(b,'field_id',12,True);standard=value(b,'standard_code',20,True)
    from db_api import rank_professors_db
    if not any(str(p['id'])==pid for p in rank_professors_db(standard,field)): raise ValueError('추천 가능한 교수와 분야를 확인하세요.')
    return pid,slot,field

@bp.post('/waitlist/preview')
@login_required
def wait_preview():
    pid,slot,field=selection(body());mid=session['member_id']
    with get_connection() as conn,conn.cursor() as cur:
        lock_professor(cur,pid);expire_professor(cur,pid,now_kst());lock_member(cur,mid);now=now_kst()
        rows,mine,rank,visit,_=validate_selection(cur,pid,slot,mid,now)
        conn.commit()
    return jsonify(slot_id=slot,date=visit.date().isoformat(),time=visit.strftime('%H:%M'),count=len(rows),position=rank)

@bp.post('/waitlist')
@login_required
def register_wait():
    pid,slot,field=selection(body());mid=session['member_id'];wid=uid('W')
    with get_connection() as conn,conn.cursor() as cur:
        lock_professor(cur,pid);expire_professor(cur,pid,now_kst());lock_member(cur,mid);now=now_kst()
        rows,mine,rank,visit,_=validate_selection(cur,pid,slot,mid,now)
        pos=next(i for i in (1,2,3) if i not in [x['position'] for x in rows]);mp=next(i for i in (1,2,3) if i not in [x['pos'] for x in mine])
        cur.execute('''INSERT INTO `대기` (`대기ID`,`회원ID`,`교수ID`,`희망날짜`,`희망일정ID`,`자리번호`,`회원자리`,`등록일시`,`상태`)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'예약대기')''',(wid,mid,pid,visit.date(),slot,pos,mp,now))
        cur.execute('INSERT INTO `대기연동` (`대기ID`,`선택분야ID`,`신청순번`) VALUES (%s,%s,%s)',(wid,field,rank))
        conn.commit()
    return jsonify(wait=dict(id=wid,slot_id=slot,date=visit.date().isoformat(),time=visit.strftime('%H:%M'),position=rank,count=len(rows)+1)),201


def owned_pid(wid,mid):
    with get_connection() as conn,conn.cursor() as cur:
        cur.execute('SELECT `교수ID` AS pid FROM `대기` WHERE `대기ID`=%s AND `회원ID`=%s',(wid,mid));row=cur.fetchone()
    if not row: raise Conflict('대기 내역을 찾을 수 없습니다.')
    return row['pid']

@bp.post('/waitlist/<wid>/cancel')
@login_required
def cancel_wait(wid):
    mid=session['member_id'];pid=owned_pid(wid,mid)
    with get_connection() as conn,conn.cursor() as cur:
        lock_professor(cur,pid);expire_professor(cur,pid,now_kst());lock_member(cur,mid)
        w=next((r for r in queue(cur,pid) if r['id']==wid and r['member_id']==mid),None)
        if not w: conn.commit();raise Conflict('이미 처리된 대기입니다.')
        release(cur,w,'대기취소')
        if w['slot_id']: offer_slot(cur,pid,w['slot_id'],now_kst())
        conn.commit()
    return jsonify(ok=True)

@bp.post('/waitlist/<wid>/confirm')
@login_required
def confirm_wait(wid):
    mid=session['member_id'];pid=owned_pid(wid,mid);rid=uid('R')
    with get_connection() as conn,conn.cursor() as cur:
        lock_professor(cur,pid);expire_professor(cur,pid,now_kst());lock_member(cur,mid);now=now_kst()
        w=next((r for r in queue(cur,pid) if r['id']==wid and r['member_id']==mid),None)
        if not w or w['status']!='알림발송' or not w['deadline'] or w['deadline']<=now:
            conn.commit();raise Conflict('확정 가능한 자리가 없거나 기한이 지났습니다.')
        slot=w['slot_id']
        if slot!=w['desired_slot']: raise Conflict('배정된 시간이 희망 시간과 일치하지 않습니다.')
        cur.execute('''SELECT TIMESTAMP(s.`날짜`,s.`시간`) AS visit,p.`병원ID` AS hid
            FROM `진료일정` s JOIN `교수` p ON p.`교수ID`=s.`교수ID`
            WHERE s.`일정ID`=%s AND s.`교수ID`=%s AND s.`날짜`=%s FOR UPDATE''',(slot,pid,w['day']))
        s=cur.fetchone()
        if not s or s['visit']<=now: raise Conflict('진료시간이 지났습니다.')
        cur.execute('SELECT `예약ID` FROM `예약` WHERE `유효일정ID`=%s FOR UPDATE',(slot,))
        if cur.fetchone(): raise Conflict('배정된 슬롯이 이미 예약되었습니다.')
        # Existing normal reservations remain unchanged on wait conversion.
        cur.execute('SELECT `병원환자번호` FROM `병원별_환자번호` WHERE `회원ID`=%s AND `병원ID`=%s',(mid,s['hid']))
        if not cur.fetchone():
            cur.execute('INSERT INTO `병원별_환자번호` (`회원ID`,`병원ID`,`병원환자번호`) VALUES (%s,%s,%s)',(mid,s['hid'],f"{s['hid']}-DEMO-{mid}"))
        cur.execute('''INSERT INTO `예약` (`예약ID`,`일정ID`,`회원ID`,`선택분야ID`,`상태`,`예약일시`)
          VALUES (%s,%s,%s,%s,'예약확정',%s)''',(rid,slot,mid,w['field_id'],now))
        release(cur,w,'예약전환')
        cur.execute('UPDATE `대기연동` SET `확정예약ID`=%s WHERE `대기ID`=%s',(rid,wid))
        cur.execute('UPDATE `진료일정` SET `예약가능여부`=0 WHERE `일정ID`=%s',(slot,))
        cur.execute(RES_SELECT+' WHERE r.`예약ID`=%s AND r.`회원ID`=%s',(rid,mid));result=cur.fetchone()
        conn.commit()
    return jsonify(reservation=result),201

# MEDIROUTE_NO_WAIT_PROBABILITY_V1
