# -*- coding: utf-8 -*-
"""用 OAuth2 code 换 access token，然后批量下载 Sketchfab 模型。

用法：
  python sketchfab_token.py exchange <client_id> <client_secret>
  python sketchfab_token.py download <uid1> <uid2> ...
"""
import sys, os, json, time, urllib.parse, urllib.request

PROXY = 'http://127.0.0.1:7897'
OAUTH = r'D:\work\天穹谋断\破甲\_data\sketchfab_oauth.json'
TOKEN_FILE = r'D:\work\天穹谋断\破甲\_data\sketchfab_token.json'
DL_DIR = r'D:\work\天穹谋断\破甲\_models_src\sketchfab'
REDIRECT = 'http://127.0.0.1:8765/callback'

def opener():
    op = urllib.request.build_opener(urllib.request.ProxyHandler({'http': PROXY, 'https': PROXY}))
    op.addheaders = [('User-Agent', 'Mozilla/5.0 Tianqiong/1.0')]
    return op

def post(url, data, headers=None):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method='POST')
    req.add_header('Content-Type', 'application/x-www-form-urlencoded')
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with opener().open(req, timeout=40) as r:
        return json.loads(r.read().decode('utf-8'))

def get(url, headers=None):
    req = urllib.request.Request(url)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with opener().open(req, timeout=60) as r:
        return json.loads(r.read().decode('utf-8'))

def exchange(cid, secret):
    code = json.load(open(OAUTH, encoding='utf-8'))['code']
    if not code or code == 'TESTCODE':
        print('未拿到有效 code：先在浏览器完成授权')
        return 1
    try:
        tok = post('https://sketchfab.com/oauth2/token/',
                   {'grant_type': 'authorization_code', 'code': code,
                    'client_id': cid, 'client_secret': secret, 'redirect_uri': REDIRECT})
    except Exception as exc:
        print('token 交换失败:', exc)
        return 1
    tok['obtained_at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    json.dump(tok, open(TOKEN_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('access_token 已保存，expires_in =', tok.get('expires_in'))
    return 0

def download(uids):
    tok = json.load(open(TOKEN_FILE, encoding='utf-8'))
    at = tok.get('access_token')
    if not at:
        print('没有 access_token')
        return 1
    os.makedirs(DL_DIR, exist_ok=True)
    for uid in uids:
        try:
            d = get('https://api.sketchfab.com/v3/models/%s/download' % uid,
                    {'Authorization': 'Bearer ' + at})
            url = d.get('url')
            if not url:
                print(uid, '无下载链接:', d)
                continue
            out = os.path.join(DL_DIR, uid + '.zip')
            with opener().open(url, timeout=300) as r, open(out, 'wb') as f:
                f.write(r.read())
            print('OK', uid, os.path.getsize(out) // 1024, 'KB')
        except Exception as exc:
            print('FAIL', uid, exc)
        time.sleep(1.0)
    return 0

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'exchange':
        sys.exit(exchange(sys.argv[2], sys.argv[3]))
    elif cmd == 'download':
        sys.exit(download(sys.argv[2:]))
    else:
        print(__doc__)
