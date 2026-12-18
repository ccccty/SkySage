"""自动采集计划：关闭 / 每 12 小时 / 每 24 小时（半天一爬、一天一爬）。

配置落在平台设置里（runtime/settings.json 的 intel_collect_plan 键），读写复用 core.settings /
core.save_settings，不新建第二套存储，也不改数据库 schema。后台守护线程由 backend/main.py 的
lifespan 注册，每 60 秒检查一次是否到期；到期后先调本机 8700 的采集接口，再直接调用
intel_hub.intel_import 入库，全程无需人工确认。重启后按 last_run_at 继续排队，不会每次重启都
立刻重跑（除非从未跑过）。
"""
from __future__ import annotations

import threading
import traceback
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

from . import core, intel_hub

router = APIRouter(prefix='/api/v1/intel-hub', tags=['自动采集'])

SETTINGS_KEY = 'intel_collect_plan'
INTERVALS = (0, 12, 24)
PROJECT_ID = 'prj_default'
IMPORT_HOURS = 48
IMPORT_LIMIT = 200
COLLECT_URL = 'http://127.0.0.1:8700/api/v1/intel/collect'
COLLECT_PER = 15
COLLECT_TIMEOUT = 1800.0  # 与 intel_hub 内部采集调用一致；本机 8700 一轮约 2-5 分钟，120 秒会误判超时
TICK_SECONDS = 60.0
LOG_NAME = 'collect-plan.log'
LOG_LIMIT = 512 * 1024

RUN_LOCK = threading.Lock()
STOP = threading.Event()
THREAD: 'threading.Thread | None' = None

# ---------------------------------------------------------------- 时间与状态

def _now():
    return datetime.now(timezone.utc)

def _iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec='seconds')

def _parse(text):
    text = str(text or '').strip()
    if not text:
        return None
    try:
        value = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

def _state():
    """读平台设置里的计划状态；任何脏数据都收敛为默认的「关闭」。"""
    try:
        raw = core.settings(True).get(SETTINGS_KEY)
    except Exception:
        raw = None
    state = raw if isinstance(raw, dict) else {}
    try:
        interval = int(state.get('interval_hours') or 0)
    except (TypeError, ValueError):
        interval = 0
    if interval not in INTERVALS:
        interval = 0
    result = state.get('last_result')
    return {'interval_hours': interval,
            'last_run_at': state.get('last_run_at') or None,
            'last_result': result if isinstance(result, dict) else None}

def _write(state):
    core.save_settings({SETTINGS_KEY: {'interval_hours': int(state.get('interval_hours') or 0),
                                       'last_run_at': state.get('last_run_at') or None,
                                       'last_result': state.get('last_result')}})

def _remember(last_run_at, last_result):
    """写回上一次执行；重新读取 interval，避免执行期间用户改了间隔被覆盖。"""
    state = _state()
    state['last_run_at'] = last_run_at
    state['last_result'] = last_result
    _write(state)

def _next_run(state):
    hours = int(state.get('interval_hours') or 0)
    if hours <= 0:
        return None
    last = _parse(state.get('last_run_at'))
    if last is None:                     # 从未跑过：第一轮即刻到期
        return _iso(_now())
    return _iso(last + timedelta(hours=hours))

def _due(state):
    hours = int(state.get('interval_hours') or 0)
    if hours <= 0:
        return False
    last = _parse(state.get('last_run_at'))
    if last is None:            # 从未跑过：可以立刻跑第一轮
        return True
    return _now() >= last + timedelta(hours=hours)

def _payload():
    state = _state()
    return {'interval_hours': state['interval_hours'],
            'last_run_at': state['last_run_at'],
            'last_result': state['last_result'],
            'next_run_at': _next_run(state),
            'enabled': state['interval_hours'] > 0}

def _log(text):
    try:
        path = core.RUNTIME / LOG_NAME
        if path.exists() and path.stat().st_size > LOG_LIMIT:
            path.unlink()
        with path.open('a', encoding='utf-8') as stream:
            stream.write(_iso(_now()) + ' ' + str(text).replace('\n', ' ')[:600] + '\n')
    except OSError:
        pass

def _error(exc):
    try:
        return core.redact(exc)[:300]
    except Exception:
        return str(exc)[:300]

# ---------------------------------------------------------------- 两步执行

def _collect():
    """a. 本机 8700 采集：失败只记录，不抛。"""
    try:
        with httpx.Client(timeout=httpx.Timeout(COLLECT_TIMEOUT, connect=5.0), trust_env=False,
                          follow_redirects=False,
                          headers={'User-Agent': 'TianqiongCollectPlan/1.0'}) as client:
            response = client.post(COLLECT_URL, params={'per': COLLECT_PER})
            response.raise_for_status()
            data = response.json()
        items = data.get('items') if isinstance(data, dict) else None
        return {'ok': True, 'items': items if type(items) in (int, list) else None, 'error': ''}
    except Exception as exc:
        return {'ok': False, 'items': None, 'error': _error(exc)}

def _import():
    """b. 直接调用 intel_hub.intel_import 入库：失败只记录，不抛。"""
    try:
        result = intel_hub.intel_import(intel_hub.ImportInput(
            project_id=PROJECT_ID, hours=IMPORT_HOURS, limit=IMPORT_LIMIT))
        result = result if isinstance(result, dict) else {}
        return {'ok': bool(result.get('online')),
                'imported': int(result.get('imported') or 0),
                'skipped': int(result.get('skipped') or 0),
                'duplicates': int(result.get('duplicates') or 0),
                'leads': int(result.get('leads') or 0),
                'extracted_articles': int(result.get('extracted_articles') or 0),
                'error': str(result.get('error') or '')}
    except Exception as exc:
        return {'ok': False, 'imported': 0, 'skipped': 0, 'duplicates': 0, 'leads': 0,
                'extracted_articles': 0, 'error': _error(exc)}

def _summary(collect, imported):
    parts = []
    if collect['ok']:
        count = collect.get('items')
        parts.append('采集完成' + ('（%d 条）' % count if isinstance(count, int) else ''))
    else:
        parts.append('采集失败：' + (collect.get('error') or '未知错误'))
    if imported['ok'] or imported['imported']:
        text = '入库 %d 条' % imported['imported']
        if imported['extracted_articles']:
            text += '，补抓正文 %d 条' % imported['extracted_articles']
        if imported['leads']:
            text += '，留存线索 %d 条' % imported['leads']
        parts.append(text)
    else:
        parts.append('入库失败：' + (imported.get('error') or '未知错误'))
    return ' · '.join(parts)

def run_once(trigger='schedule'):
    """执行一轮：采集 + 导入，并把结果写回设置。返回结果字典（不抛异常）。"""
    if not RUN_LOCK.acquire(blocking=False):
        return {'status': 'skipped', 'text': '上一轮自动采集仍在执行'}
    started = _now()
    try:
        try:
            _remember(_iso(started), {'status': 'running', 'text': '自动采集执行中…',
                                      'trigger': trigger, 'started_at': _iso(started)})
        except Exception as exc:
            _log('写入执行状态失败：' + _error(exc))
        collect = _collect()
        imported = _import()
        finished = _now()
        status = 'ok' if collect['ok'] and imported['ok'] else ('failed' if not collect['ok'] and not imported['ok'] else 'partial')
        result = {'status': status, 'text': _summary(collect, imported), 'trigger': trigger,
                  'started_at': _iso(started), 'finished_at': _iso(finished),
                  'collect': collect, 'import': imported}
        try:
            _remember(_iso(started), result)
        except Exception as exc:
            _log('写入执行结果失败：' + _error(exc))
        _log('自动采集结束（%s）：%s' % (status, result['text']))
        return result
    finally:
        RUN_LOCK.release()

def tick():
    """线程单步：到期则跑一轮。"""
    state = _state()
    if not _due(state):
        return None
    return run_once('schedule')

def _loop(stop):
    while not stop.is_set():
        try:
            tick()
        except Exception:
            _log('自动采集线程异常：' + traceback.format_exc(limit=3))
        stop.wait(TICK_SECONDS)

def start_background():
    """由 main.py 的 lifespan 调用：注册守护线程（重复调用不会起第二个）。"""
    global THREAD, STOP
    if THREAD is not None and THREAD.is_alive():
        return THREAD
    STOP = threading.Event()          # 每次启动用独立事件，旧线程收到旧的停止信号后自行退出
    THREAD = threading.Thread(target=_loop, args=(STOP,), name='intel-collect-plan', daemon=True)
    THREAD.start()
    _log('自动采集线程已注册，每 %.0f 秒检查一次' % TICK_SECONDS)
    return THREAD

def stop_background():
    STOP.set()

# ---------------------------------------------------------------- 端点

class PlanInput(BaseModel):
    interval_hours: int = Field(default=0, ge=0, le=24)

    @field_validator('interval_hours')
    @classmethod
    def allowed(cls, value):
        if value not in INTERVALS:
            raise ValueError('自动采集间隔只支持 0（关闭）、12、24 小时')
        return value

@router.get('/collect-plan')
def read_collect_plan():
    """当前计划：interval_hours / last_run_at / last_result / next_run_at / enabled。"""
    return _payload()

@router.put('/collect-plan')
def write_collect_plan(p: PlanInput):
    """设置间隔：0 关闭、12 每半天、24 每天。"""
    state = _state()
    state['interval_hours'] = p.interval_hours
    _write(state)
    _log('自动采集间隔设为 %d 小时' % p.interval_hours)
    return _payload()
