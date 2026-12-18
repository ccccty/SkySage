"""情报流联调小工具（只供手工排查，不接入 backend/main.py）。

用法：
  python scripts/intel_sync.py                          # 只探活 8700 并打印统计/信源概览
  python scripts/intel_sync.py --hours 72
  python scripts/intel_sync.py --import                 # 调天穹 /api/v1/intel-hub/import
  python scripts/intel_sync.py --collect --per 15       # 调天穹 /api/v1/intel-hub/collect 并轮询同步
  python scripts/intel_sync.py --platform http://127.0.0.1:8600 --project prj_default

--base 默认指向 8700 情报流；--platform 默认指向天穹 8600。
导入/采集要求 lead 已在 backend/main.py 挂载 intel_hub.router，否则会提示 404。
"""
import argparse
import json
import sys
import time
from urllib.parse import urlparse
import httpx

DEFAULT_HUB = 'http://127.0.0.1:8700'
DEFAULT_PLATFORM = 'http://127.0.0.1:8600'
ALLOWED_HOSTS = {'127.0.0.1', 'localhost', '::1'}

def local_base(value):
    raw = value.strip().rstrip('/')
    parsed = urlparse(raw)
    if parsed.scheme != 'http' or parsed.hostname not in ALLOWED_HOSTS or parsed.path:
        raise SystemExit('只允许本机 http 地址（127.0.0.1 / localhost）：' + value)
    return raw

def show(title, data):
    print('== ' + title)
    print(json.dumps(data, ensure_ascii=False, indent=2)[:6000])

def hub_overview(base, hours, timeout=10):
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        stats = client.get(base + '/api/v1/intel/stats', params={'hours': hours})
        stats.raise_for_status()
        feeds = client.get(base + '/api/v1/intel/feeds')
        feeds.raise_for_status()
    feed_rows = feeds.json()
    if isinstance(feed_rows, dict):
        feed_rows = feed_rows.get('feeds', [])
    show('8700 统计（%dh）' % hours, stats.json())
    show('8700 有采到条目的信源', {'count': len(feed_rows),
                                   'top': feed_rows[:10]})

def platform_import(platform, project, hours, limit):
    with httpx.Client(timeout=httpx.Timeout(300, connect=5), trust_env=False) as client:
        response = client.post(platform + '/api/v1/intel-hub/import',
                               json={'project_id': project, 'hours': hours, 'limit': limit})
        if response.status_code == 404:
            raise SystemExit('天穹还没有挂载 intel_hub 路由：请 lead 在 backend/main.py 加 intel_hub.install(app)')
        response.raise_for_status()
        return response.json()

def platform_collect(platform, project, per, hours, wait=180):
    with httpx.Client(timeout=httpx.Timeout(120, connect=5), trust_env=False) as client:
        response = client.post(platform + '/api/v1/intel-hub/collect',
                               json={'project_id': project, 'per': per, 'import_after': True,
                                     'hours': hours, 'limit': 200})
        if response.status_code == 404:
            raise SystemExit('天穹还没有挂载 intel_hub 路由：请 lead 在 backend/main.py 加 intel_hub.install(app)')
        response.raise_for_status()
        sync = response.json()
        deadline = time.time() + wait
        while time.time() < deadline:
            detail = client.get(platform + '/api/v1/intel-hub/sync/' + sync['sync_id']).json()
            if detail.get('status') != 'RUNNING':
                return detail
            time.sleep(2)
        return {'sync_id': sync['sync_id'], 'status': 'TIMEOUT', 'hint': '采集仍在后台执行，可稍后查 sync'}

def main(argv=None):
    parser = argparse.ArgumentParser(description='天穹 · 防务情报流联调工具')
    parser.add_argument('--base', default=DEFAULT_HUB, help='8700 情报流基址，默认 ' + DEFAULT_HUB)
    parser.add_argument('--platform', default=DEFAULT_PLATFORM, help='天穹平台基址，默认 ' + DEFAULT_PLATFORM)
    parser.add_argument('--project', default='prj_default', help='项目 id，默认 prj_default')
    parser.add_argument('--hours', type=int, default=24, help='时间窗口（小时），默认 24')
    parser.add_argument('--limit', type=int, default=200, help='导入条数上限，默认 200')
    parser.add_argument('--per', type=int, default=15, help='每源采集条数，默认 15')
    parser.add_argument('--import', dest='do_import', action='store_true', help='把 8700 条目导入天穹资料库')
    parser.add_argument('--collect', dest='do_collect', action='store_true', help='触发 8700 采集并轮询同步状态')
    args = parser.parse_args(argv)
    base = local_base(args.base)
    platform = local_base(args.platform)
    try:
        hub_overview(base, args.hours)
    except (httpx.HTTPError, ValueError) as exc:
        print('!! 8700 未就绪（%s）：%s' % (base, exc))
        print('   启动爬虫后重试，或检查 --base；导入/采集仍需 8700 在线。')
    if args.do_collect:
        show('天穹采集同步', platform_collect(platform, args.project, args.per, args.hours))
    if args.do_import:
        show('天穹导入结果', platform_import(platform, args.project, args.hours, args.limit))
    return 0

if __name__ == '__main__':
    sys.exit(main())
