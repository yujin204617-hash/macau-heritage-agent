"""Chinese trip constraints. Only site IDs and validated options cross requests."""
import re
from .planner import walk_minutes

DIGITS = "零一二三四五六七八九"
NUMBER = r"(?:\d{1,5}(?:\.\d{1,3})?|[零〇一二两三四五六七八九十百]{1,6})"
SPAN = re.compile(rf"(?:(?P<n>{NUMBER})\s*个?\s*(?P<half>半)?|(?P<only>半)个?)\s*(?P<u>小时|钟头|分钟|刻钟|小時|分鐘)")
CLOCK = re.compile(r"(?<!\d)(\d{1,2})[:：](\d{2})(?!\d)")
REMOVE = r"不(?:要|想|再|用|打算|想再)?(?:去|看|到|逛|游览|参观|加|安排|包括|经过|走|爬)|不要|别去|略过|去除|排除|跳过|删掉|删除|去掉|取消|避开|移除|舍弃"
EDIT = REMOVE + r"|保留|少走|加入|加上|加个|可以加站|再加|增加|添加|改成|改为|换成|换为|替换|改到|缩短|延长|只去|只看|只剩|还剩|改去|多走|再去|加回|出发时间"
LIMITED = r"少走|只去|只看|只保留|不加站|不要加站|不额外"

def number(s):
    if s[0].isdigit():
        return float(s)
    s = s.replace('两','二').replace('〇','零')
    total = 0
    for unit, value in [('百',100), ('十',10)]:
        if unit in s:
            left, s = s.split(unit,1)
            total += (DIGITS.find(left[-1]) if left else 1) * value
    return total + (DIGITS.find(s[-1]) if s else 0)

def duration(q):
    matches = list(SPAN.finditer(q))
    if not matches:
        return None
    if matches[0].start() and q[matches[0].start()-1] in '0123456789.-负':
        return -1
    minutes = 0
    for i, match in enumerate(matches):
        if i and q[matches[i-1].end():match.start()].strip() not in ('','又','零','加'):
            return -1
        n = number(match['n']) if match['n'] else 0
        if match['half'] or match['only']:
            n += .5
        minutes += n * {'分钟':1,'分鐘':1,'刻钟':15}.get(match['u'],60)
    if q[matches[-1].end():].startswith('半'):
        minutes += 30
    return int(round(minutes)) if abs(minutes-round(minutes)) < 1e-7 else -1

def memory_for(kb, data):
    if not isinstance(data,dict):
        return None
    known = {s['id'] for s in kb.sites}
    required, excluded = data.get('required'), data.get('excluded',[])
    for group in (required, excluded):
        if not isinstance(group,list) or len(group)>len(known) or any(
                not isinstance(x,str) or x not in known for x in group):
            return None
    minutes, start = data.get('minutes'), data.get('start','09:30')
    if (not required or len(set(required)) != len(required) or set(required).intersection(excluded)
            or type(minutes) is not int or not 10 <= minutes <= 720
            or not isinstance(start,str) or not re.fullmatch(r'(?:[01]?\d|2[0-3]):[0-5]\d',start)):
        return None
    return dict(minutes=minutes,start=start,required=required[:],excluded=excluded[:],
                short=data.get('short') is True)

def constraints(kb, q, memory=None):
    old = memory_for(kb,memory)
    required = old['required'] if old else []
    excluded = set(old['excluded']) if old else set()
    short = bool(old and old['short']) or bool(re.search(LIMITED,q))
    if '可以加站' in q:
        short = False
    mins = duration(q)
    if mins is None:
        if re.search('小时|分钟|钟头|刻钟',q):
            raise ValueError('没有读懂可用时间，请说具体时长，例如「一个半小时」。')
        mins = 480 if re.search('一天|一日',q) else 240 if '半天' in q or '半日' in q or not old else old['minutes']
    elif old and mins > 0:
        if re.search(r"(?:延长|增加|再加)(?!到|至)\s*(?:" + NUMBER + r"|半)(?:个)?(?:半)?(?:小时|分钟)",q):
            mins += old["minutes"]
        elif re.search("缩短(?!到|至)",q):
            mins = old["minutes"] - mins
    if not 10 <= mins <= 720 or re.search('两日|两天|2天',q):
        raise ValueError('请给出一段明确的单日可用时间（10–720 分钟）。')
    if re.search(r"\d+(?:到|至|[-~～])\d+(?:小时|分钟)",q):
        raise ValueError("可用时间有范围，请告诉我按多少分钟规划。")
    start = old['start'] if old else '09:30'
    # Normalize spoken departure times before reading the clock.
    def normalize_clock(match):
        period, hour, minute = match.groups()
        hour = int(number(hour))
        if period in ('下午','晚上','中午') and hour < 12:
            hour += 12
        if period == '凌晨' and hour == 12:
            hour = 0
        minute = 30 if minute == '半' else int(number(minute)) if minute else 0
        return f'{hour:02}:{minute:02}'
    spoken = r'(上午|下午|晚上|中午|早上|凌晨)?([一二两三四五六七八九十\d]{1,3})点(?:钟|(半|[零一二三四五六七八九十\d]{1,3})分?)?'
    clocks = list(CLOCK.finditer(re.sub(spoken, normalize_clock, q)))
    if clocks:
        h,m = map(int,clocks[0].groups())
        if len(clocks)>1 or h>23 or m>59:
            raise ValueError('请用 24 小时制给出一个出发时间，例如 14:30，再告诉我可用时长。')
        start = f'{h:02}:{m:02}'
    elif re.search(r'\d+\s*[:：]\s*\d+|[一二三四五六七八九十\d]+点(?:半|钟)?出发',q):
        raise ValueError('请用 24 小时制告诉我出发时间，例如 14:30。')

    lookup = {alias:s['id'] for s in kb.sites for alias in [s['name'], *s.get('alias',[])] if alias}
    pattern = '|'.join(map(re.escape,sorted(lookup,key=len,reverse=True)))
    hits = list(re.finditer(pattern,q))
    if old and hits and re.search('保留|只去|只看',q):
        required = required[:1]
        short = True
    if old and len(hits)==1 and re.search(r"(?:改去|换成|改为|换为)\s*$",q[:hits[0].start()]) and len(required)>1:
        excluded.add(required.pop())
    negative = False
    insert_at = None
    for i, hit in enumerate(hits):
        sid = lookup[hit[0]]
        before = q[hits[i-1].end() if i else 0:hit.start()]
        after = q[hit.end():hits[i+1].start() if i+1<len(hits) else None]
        if re.search(r'[,，。;；]|改去|改为|换成|再去|想去|想看|加入|保留|加回',before):
            negative = False
        actions = list(re.finditer(REMOVE+r'|想去|想看|改去|再去|换成|保留|加入|加回',before))
        if actions:
            negative = bool(re.fullmatch(REMOVE,actions[-1][0]))
        replace = i+1 < len(hits) and re.match(r'\s*(?:替换成|替换为|换为|换成|改为|改成)',after)
        drop = negative or replace or re.match(r'\s*(?:就)?(?:不去了|不要了|删掉|取消|去掉|跳过)',after)
        if drop:
            if old and not replace:
                short = True
            if replace:
                insert_at = required.index(sid) if sid in required else len(required)
            if sid in required:
                required.remove(sid)
            excluded.add(sid)
        else:
            excluded.discard(sid)
            if sid not in required:
                required.insert(insert_at if insert_at is not None else len(required),sid)
            insert_at = None
    if (not hits and re.search(REMOVE + r"|换成|再加|加上|加入|添加",q)
            and not re.search("不要加站|不加站",q)):
        raise ValueError("请告诉我要调整的具体景点名称，例如「去掉大炮台」。")
    if not required:
        raise ValueError('还需要一个出发地点或想看的景点。你想从哪里开始？')
    return dict(minutes=mins,start=start,required=required,excluded=sorted(excluded),short=short)

def validate_plan(kb, plan, spec):
    """Recompute time, walking legs, membership and order independently of formatting."""
    if len(plan['days']) != 1:
        return False
    day = plan['days'][0]
    sites = {s['id']:s for s in kb.sites}
    h,m = map(int,spec['start'].split(':'))
    start = clock = h*60+m
    visited, walked, leg = [], 0, 0
    for b in day['blocks']:
        if b['time'] != f'{clock//60:02}:{clock%60:02}' or b['duration']<=0:
            return False
        clock += b['duration']
        if b['type']=='walk':
            if not visited or leg:
                return False
            leg = b['duration']
            walked += leg
        elif b['type']=='site':
            sid = b['site_id']
            if sid not in sites or sid in visited or sid in spec['excluded'] or b['duration']<10:
                return False
            if visited and leg != walk_minutes(sites[visited[-1]]['coord'],sites[sid]['coord']):
                return False
            visited.append(sid)
            leg = 0
        else:
            return False
    return (not leg and clock < 1440 and clock-start <= spec['minutes']
            and day['end_time']==f'{clock//60:02}:{clock%60:02}' and walked==day['walk_minutes']
            and visited[:len(spec['required'])]==spec['required']
            and (not spec['short'] or visited==spec['required']))
