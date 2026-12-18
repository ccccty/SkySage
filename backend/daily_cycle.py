"""24 小时循环任务：持续采集入库，按天生成研报与型号。

一条后台线程按分钟粒度调度四个阶段：
1. 守护爬虫：本机 8700 掉线即拉起，保证采集不中断；
2. 采集入库：每 collect_minutes 分钟向 8700 取一轮增量，随后导入当前项目（默认 20 分钟一轮，即 24 小时不间断）；
3. 研报：每 report_hours 小时按当天情报选题成稿，写入 intelligence 稿件并可自动上架；
4. 型号：每 weapon_hours 小时从当天情报抽取武器型号，写入型号库。

配置与执行状态都落在平台设置键 daily_cycle 里；日志写 runtime/daily-cycle.log。
平台原有的自动采集计划（intel_collect_plan）与本循环重复，启动时若发现它开启会自动归零。
"""
from __future__ import annotations

import threading
import traceback
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field

from . import collect_plan, core, crawler_service, intel_hub, report_autogen, weapon_autogen

router = APIRouter(prefix='/api/v1/intel-hub', tags=['循环任务'])

SETTINGS_KEY = 'daily_cycle'
LOG_NAME = 'daily-cycle.log'
LOG_LIMIT = 512 * 1024
TICK_SECONDS = 60.0
COLLECT_URL = 'http://127.0.0.1:8700/api/v1/intel/collect'
COLLECT_PER = 15
COLLECT_TIMEOUT = 900.0

DEFAULTS = {
    'enabled': True,
    'project_id': 'prj_default',
    'collect_minutes': 10,
    'import_hours': 8,
    'force_crawl_minutes': 180,
    'import_limit': 200,
    'report_hours': 24,
    'weapon_hours': 24,
    'max_reports': 1,
    'max_weapons': 10,
    'auto_publish': True,
    'ensure_crawler': True,
    # 定时采集额外通道：dsh（DSH 检索）/ kb（外部知识库），默认只用爬虫
    'extra_sources': [],
}

LIMITS = {
    'collect_minutes': (5, 240),
    'force_crawl_minutes': (15, 720),
    'import_hours': (1, 72),
    'import_limit': (20, 1000),
    'report_hours': (4, 168),
    'weapon_hours': (4, 168),
    'max_reports': (1, 3),
    'max_weapons': (1, 30),
}

RUN_LOCK = threading.Lock()
STOP = threading.Event()
THREAD: 'threading.Thread | None' = None


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec='seconds')


def _parse(text):
    try:
        value = datetime.fromisoformat(str(text or '').replace('Z', '+00:00'))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _log(text):
    try:
        path = core.RUNTIME / LOG_NAME
        if path.exists() and path.stat().st_size > LOG_LIMIT:
            path.unlink()
        with path.open('a', encoding='utf-8') as stream:
            stream.write(_iso(_now()) + ' ' + str(text).replace('\n', ' ')[:800] + '\n')
    except OSError:
        pass


def config():
    raw = core.settings(True).get(SETTINGS_KEY) or {}
    state = raw if isinstance(raw, dict) else {}
    merged = {**DEFAULTS, **{key: state.get(key) for key in DEFAULTS if key in state}}
    for key, (low, high) in LIMITS.items():
        try:
            merged[key] = max(low, min(high, int(merged.get(key) or DEFAULTS[key])))
        except (TypeError, ValueError):
            merged[key] = DEFAULTS[key]
    for key in ('enabled', 'auto_publish', 'ensure_crawler'):
        merged[key] = bool(merged.get(key))
    merged['extra_sources'] = [name for name in (merged.get('extra_sources') or [])
                               if name in ('dsh', 'kb')]
    merged['last_collect_at'] = state.get('last_collect_at')
    merged['last_crawl_at'] = state.get('last_crawl_at')
    merged['last_report_at'] = state.get('last_report_at')
    merged['last_weapon_at'] = state.get('last_weapon_at')
    merged['last_result'] = state.get('last_result') if isinstance(state.get('last_result'), dict) else None
    return merged


def save(changes):
    state = config()
    for key in DEFAULTS:
        if key in changes and changes[key] is not None:
            state[key] = changes[key]
    keep = {key: state.get(key) for key in list(DEFAULTS) + ['last_collect_at', 'last_crawl_at',
                                                            'last_report_at', 'last_weapon_at', 'last_result']}
    for key, (low, high) in LIMITS.items():
        try:
            keep[key] = max(low, min(high, int(keep.get(key) or DEFAULTS[key])))
        except (TypeError, ValueError):
            keep[key] = DEFAULTS[key]
    keep['project_id'] = str(keep.get('project_id') or 'prj_default')[:100]
    keep['extra_sources'] = [name for name in (keep.get('extra_sources') or [])
                             if name in ('dsh', 'kb')]
    core.save_settings({SETTINGS_KEY: keep})
    _log('配置更新：' + ', '.join('%s=%s' % (key, keep[key]) for key in
                                 ('enabled', 'collect_minutes', 'report_hours', 'weapon_hours',
                                  'max_reports', 'max_weapons')))
    return config()


def _due(last, hours=None, minutes=None):
    moment = _parse(last)
    if moment is None:
        return True
    span = timedelta(hours=hours) if hours is not None else timedelta(minutes=minutes or 0)
    return _now() >= moment + span


def _next_at(last, hours=None, minutes=None):
    moment = _parse(last)
    if moment is None:
        return _iso(_now())
    span = timedelta(hours=hours) if hours is not None else timedelta(minutes=minutes or 0)
    return _iso(moment + span)


def payload():
    state = config()
    if not state['enabled']:
        return {**state, 'next_collect_at': None, 'next_crawl_at': None,
                'next_report_at': None, 'next_weapon_at': None,
                'log': str(core.RUNTIME / LOG_NAME)}
    return {**state,
            'next_collect_at': _next_at(state.get('last_collect_at'), minutes=state['collect_minutes']),
            'next_crawl_at': _next_at(state.get('last_crawl_at'), minutes=state['force_crawl_minutes']),
            'next_report_at': _next_at(state.get('last_report_at'), hours=state['report_hours']),
            'next_weapon_at': _next_at(state.get('last_weapon_at'), hours=state['weapon_hours']),
            'log': str(core.RUNTIME / LOG_NAME)}


def _remember(**changes):
    state = config()
    state.update(changes)
    core.save_settings({SETTINGS_KEY: {key: state.get(key) for key in list(DEFAULTS) + [
        'last_collect_at', 'last_crawl_at', 'last_report_at', 'last_weapon_at', 'last_result']}})


def ensure_crawler():
    try:
        ok, message = crawler_service.probe(timeout=3.0)
    except Exception as exc:
        ok, message = False, str(exc)
    if ok:
        return {'ok': True, 'action': 'running'}
    _log('爬虫离线（%s），尝试拉起' % str(message)[:120])
    try:
        result = crawler_service.start()
        return {'ok': bool(result.get('started') or result.get('state') == 'running'),
                'action': 'started', 'message': str(result.get('message') or '')[:200]}
    except Exception as exc:
        return {'ok': False, 'action': 'failed', 'message': str(exc)[:200]}


def run_collect():
    """一轮采集：必要时催一次爬虫全量抓取，随后把增量导入项目。

    抓取本身由 8700 常驻循环持续进行（默认 15 分钟一轮）；这里只在超过
    force_crawl_minutes 没有催过时补一次，其余轮次只做入库，保证 10 分钟级增量与秒级回执。
    """
    state = config()
    started = _now()
    crawler = {'ok': True, 'action': 'skipped'}
    if state['ensure_crawler']:
        crawler = ensure_crawler()
        if not crawler['ok']:
            because = '爬虫不可用：' + (crawler.get('message') or '未启动')
            _remember(last_result={'stage': 'collect', 'status': 'failed', 'text': because,
                                   'finished_at': _iso(_now())})
            _log('采集跳过：' + because)
            return {'status': 'failed', 'text': because, 'crawler': crawler}
    forced = _due(state.get('last_crawl_at'), minutes=state['force_crawl_minutes'])
    collected = None
    crawl_error = ''
    if forced:
        try:
            with httpx.Client(timeout=httpx.Timeout(COLLECT_TIMEOUT, connect=5.0), trust_env=False,
                              follow_redirects=False,
                              headers={'User-Agent': 'TianqiongDailyCycle/1.0'}) as client:
                response = client.post(COLLECT_URL, params={'per': COLLECT_PER})
                response.raise_for_status()
                data = response.json()
            items = data.get('items') if isinstance(data, dict) else None
            collected = items if isinstance(items, int) else (len(items) if isinstance(items, list) else None)
        except Exception as exc:
            crawl_error = str(exc)[:200]
        _remember(last_crawl_at=_iso(started))
    imported = {'imported': 0, 'skipped': 0, 'leads': 0, 'error': ''}
    try:
        result = intel_hub.intel_import(intel_hub.ImportInput(
            project_id=state['project_id'], hours=state['import_hours'],
            limit=state['import_limit']))
        imported = {'imported': int(result.get('imported') or 0),
                    'skipped': int(result.get('skipped') or 0),
                    'leads': int(result.get('leads') or 0),
                    'filtered': int(result.get('filtered') or 0),
                    'error': str(result.get('error') or '')}
    except Exception as exc:
        imported['error'] = str(exc)[:200]
    extra = {}
    if state.get('extra_sources'):
        try:
            queries = intel_hub.watch_terms() or intel_hub._hot_queries(state['project_id'])
            extra = intel_hub.run_search_sources(state['project_id'], state['extra_sources'], queries)
        except Exception as exc:
            extra = {'error': str(exc)[:200]}
    ok = not imported['error'] or imported['imported'] > 0
    progress = ('抓取 %s 条' % collected) if collected is not None else ('抓取回执超时' if forced else '增量入库')
    text = ('%s，入库 %d 条' % (progress, imported['imported'])
            if ok else '入库失败：' + imported['error'])
    for key, chunk in extra.items() if isinstance(extra, dict) else []:
        if isinstance(chunk, dict) and chunk.get('imported'):
            text += '；%s +%d 条' % (chunk.get('label') or key, chunk['imported'])
    if crawl_error and forced:
        text += '；抓取回执异常：' + crawl_error
    if imported.get('filtered'):
        text += '，过滤无关 %d 条' % imported['filtered']
    if imported['leads']:
        text += '，留存线索 %d 条' % imported['leads']
    result = {'status': 'ok' if ok else 'failed', 'text': text, 'crawler': crawler, 'forced': forced,
              'collect': {'items': collected, 'error': crawl_error}, 'import': imported}
    if extra:
        result['extra'] = extra
    _remember(last_collect_at=_iso(started),
              last_result={'stage': 'collect', **result, 'finished_at': _iso(_now())})
    _log('采集轮次结束：' + text)
    return result


def run_report():
    state = config()
    started = _now()
    try:
        stats = report_autogen.generate(state['project_id'], hours=max(24, state['report_hours']),
                                        max_reports=state['max_reports'],
                                        publish=state['auto_publish'])
    except Exception as exc:
        stats = {'created': 0, 'error': str(exc)[:300]}
    text = ('生成研报 %d 篇' % stats['created']) if stats.get('created') else '本轮没有生成研报'
    if stats.get('error'):
        text += '；' + stats['error']
    result = {'status': 'ok' if stats.get('created') else 'skipped', 'text': text, 'stats': stats}
    _remember(last_report_at=_iso(started),
              last_result={'stage': 'report', **result, 'finished_at': _iso(_now())})
    _log('研报轮次结束：' + text)
    return result


def run_weapons():
    state = config()
    started = _now()
    try:
        stats = weapon_autogen.extract(state['project_id'], hours=max(24, state['weapon_hours']),
                                       limit=12, max_batches=max(1, min(4, state['max_weapons'] // 4 + 1)))
    except Exception as exc:
        stats = {'created': 0, 'error': str(exc)[:300]}
    text = ('新增型号 %d 个，参数 %d 条' % (stats.get('created', 0), stats.get('params', 0))) \
        if stats.get('created') else '本轮没有新增型号'
    if stats.get('error'):
        text += '；' + stats['error']
    result = {'status': 'ok' if stats.get('created') else 'skipped', 'text': text, 'stats': stats}
    _remember(last_weapon_at=_iso(started),
              last_result={'stage': 'weapon', **result, 'finished_at': _iso(_now())})
    _log('型号轮次结束：' + text)
    return result


def run_once(stage='all'):
    """手动或计划触发一轮；stage=collect|report|weapons|all。"""
    if not RUN_LOCK.acquire(blocking=False):
        return {'status': 'skipped', 'text': '上一轮循环任务仍在执行'}
    try:
        if stage == 'collect':
            return {'collect': run_collect()}
        if stage == 'report':
            return {'report': run_report()}
        if stage == 'weapons':
            return {'weapons': run_weapons()}
        state = config()
        return {'crawler': ensure_crawler() if state['ensure_crawler'] else None,
                'report': run_report(), 'weapons': run_weapons(), 'collect': run_collect()}
    finally:
        RUN_LOCK.release()


def tick():
    state = config()
    if not state['enabled']:
        return None
    result = {}
    if _due(state.get('last_report_at'), hours=state['report_hours']):
        result['report'] = run_report()
    if _due(state.get('last_weapon_at'), hours=state['weapon_hours']):
        result['weapons'] = run_weapons()
    if _due(state.get('last_collect_at'), minutes=state['collect_minutes']):
        result['collect'] = run_collect()
    return result or None


def _loop(stop):
    while not stop.is_set():
        try:
            tick()
        except Exception:
            _log('循环任务异常：' + traceback.format_exc(limit=3))
        stop.wait(TICK_SECONDS)


def start_background():
    global THREAD, STOP
    if THREAD is not None and THREAD.is_alive():
        return THREAD
    try:
        plan = collect_plan._state()
        if int(plan.get('interval_hours') or 0) > 0:
            collect_plan.write_collect_plan(collect_plan.PlanInput(interval_hours=0))
            _log('检测到自动采集计划已开启，已归零；采集改由循环任务负责')
    except Exception as exc:
        _log('检查自动采集计划失败：' + str(exc)[:200])
    STOP = threading.Event()
    THREAD = threading.Thread(target=_loop, args=(STOP,), name='daily-cycle', daemon=True)
    THREAD.start()
    _log('循环任务线程已注册，每 %.0f 秒调度一次' % TICK_SECONDS)
    return THREAD


def stop_background():
    STOP.set()


class CycleInput(BaseModel):
    enabled: bool | None = None
    project_id: str | None = Field(default=None, max_length=100)
    collect_minutes: int | None = Field(default=None, ge=5, le=240)
    import_hours: int | None = Field(default=None, ge=1, le=72)
    force_crawl_minutes: int | None = Field(default=None, ge=15, le=720)
    import_limit: int | None = Field(default=None, ge=20, le=1000)
    report_hours: int | None = Field(default=None, ge=4, le=168)
    weapon_hours: int | None = Field(default=None, ge=4, le=168)
    max_reports: int | None = Field(default=None, ge=1, le=3)
    max_weapons: int | None = Field(default=None, ge=1, le=30)
    auto_publish: bool | None = None
    ensure_crawler: bool | None = None


@router.get('/daily-cycle')
def read_cycle():
    return payload()


@router.put('/daily-cycle')
def write_cycle(p: CycleInput):
    return save(p.model_dump(exclude_none=True))


@router.post('/daily-cycle/run')
def run_cycle(stage: str = 'all'):
    if stage not in {'all', 'collect', 'report', 'weapons'}:
        raise ValueError('stage 只支持 all / collect / report / weapons')
    return run_once(stage)
