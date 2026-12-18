from __future__ import annotations
import hashlib
import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.environ.get("TQ_RUNTIME", str(ROOT / "runtime"))).resolve()
RUNTIME.mkdir(parents=True, exist_ok=True)
FILES = RUNTIME / "files"
FILES.mkdir(exist_ok=True)
DB = RUNTIME / "platform.sqlite3"
SETTINGS_LOCK=threading.RLock()
KNOWN_SECRETS=set()

def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def redact(value):
    text=str(value)
    # Includes saved keys even when an upstream exception is raised before a private read.
    try:
        cfg=settings(True)
        secrets=[cfg.get(k,'') for k in ('api_key','search_api_key','local_api_key','kb_api_key')]
    except Exception:secrets=[]
    for secret in sorted(KNOWN_SECRETS|{x for x in secrets if x},key=len,reverse=True):
        text=text.replace(secret,'[REDACTED]')
    return text

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def uid(prefix):
    return prefix + "_" + uuid.uuid4().hex[:16]

def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"),allow_nan=False)

@contextmanager
def connect():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()

def init():
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript('''
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),name TEXT NOT NULL,url TEXT NOT NULL,kind TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),title TEXT NOT NULL,url TEXT,kind TEXT NOT NULL,created_at TEXT NOT NULL,current_version_id TEXT);
        CREATE TABLE IF NOT EXISTS document_versions(id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES documents(id),content TEXT NOT NULL,hash TEXT NOT NULL,file_path TEXT,metadata TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(document_id,hash));
        CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES document_versions(id),quote TEXT NOT NULL,start_char INTEGER NOT NULL,end_char INTEGER NOT NULL,note TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS manuscripts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),kind TEXT NOT NULL,title TEXT NOT NULL,content TEXT NOT NULL,revision INTEGER NOT NULL,metadata TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS manuscript_versions(id TEXT PRIMARY KEY,manuscript_id TEXT NOT NULL REFERENCES manuscripts(id),revision INTEGER NOT NULL,content TEXT NOT NULL,metadata TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(manuscript_id,revision));
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),kind TEXT NOT NULL,status TEXT NOT NULL,payload TEXT NOT NULL,result TEXT NOT NULL,error TEXT,progress INTEGER NOT NULL,phase TEXT NOT NULL,attempt INTEGER NOT NULL,idempotency_key TEXT,input_hash TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(project_id,kind,idempotency_key));
        CREATE TABLE IF NOT EXISTS job_logs(seq INTEGER PRIMARY KEY AUTOINCREMENT,job_id TEXT NOT NULL REFERENCES jobs(id),message TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),job_id TEXT NOT NULL REFERENCES jobs(id),name TEXT NOT NULL,status TEXT NOT NULL,metadata TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS artifacts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),job_id TEXT REFERENCES jobs(id),name TEXT NOT NULL,kind TEXT NOT NULL,path TEXT NOT NULL,sha256 TEXT NOT NULL,size INTEGER NOT NULL,metadata TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),name TEXT NOT NULL,metadata TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_doc_project ON documents(project_id);
        CREATE INDEX IF NOT EXISTS ix_job_status ON jobs(status,created_at);
        ''')
        if 'current_version_id' not in {r['name'] for r in c.execute('PRAGMA table_info(documents)')}:
            backup_dir=RUNTIME/'backups';backup_dir.mkdir(exist_ok=True)
            with sqlite3.connect(backup_dir/('platform-pre-v0.1.1-'+uid('backup')+'.sqlite3')) as backup:c.backup(backup)
            c.execute('ALTER TABLE documents ADD COLUMN current_version_id TEXT')
        c.execute('UPDATE documents SET current_version_id=(SELECT id FROM document_versions WHERE document_id=documents.id ORDER BY rowid DESC LIMIT 1) WHERE current_version_id IS NULL')
        if not c.execute("SELECT 1 FROM projects LIMIT 1").fetchone():
            c.execute("INSERT INTO projects VALUES(?,?,?,?)", ("prj_default", "我的科研项目", "导入资料、建立证据，开始你的研究工作。", now()))
    from . import workflows,autopilot,research_runs,portal
    workflows.init();autopilot.init();research_runs.init();portal.init()

def rows(sql, args=()):
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]

def one(sql, args=()):
    rs = rows(sql, args)
    return rs[0] if rs else None

def execute(sql, args=()):
    with connect() as c:
        c.execute(sql, args)

def decode(r, fields=("metadata", "payload", "result")):
    if r is not None:
        for f in fields:
            if f in r:
                r[f] = json.loads(r[f])
    return r

def keybox():
    p = RUNTIME / ".secret-key"
    with SETTINGS_LOCK:
        try:
            with p.open('xb') as stream:stream.write(Fernet.generate_key())
            p.chmod(0o600)
        except FileExistsError:
            pass
        return Fernet(p.read_bytes())

def settings(private=False):
    p = RUNTIME / "settings.json"
    d = json.loads(p.read_text("utf-8")) if p.exists() else {}
    d.setdefault("model", "deepseek-chat")
    d.setdefault("model_base_url", "https://api.deepseek.com")
    d.setdefault("llm_mode", "provider")
    d.setdefault("local_model_base_url", "")
    d.setdefault("local_model_name", "")
    d.setdefault("kb", {"enabled": False,"base_url": "","search_path": "","query_field": "query","results_field": "results","text_field": "text","title_field": "title","id_field": "id","version_field": "version","locator_field": "locator","allow_external_model": False})
    for name in ("api_key", "kb_api_key", "search_api_key", "local_api_key"):
        encrypted = d.pop(name + "_encrypted", "")
        env_name={"api_key":"TQ_MODEL_API_KEY","search_api_key":"DEEPSEEK_API_KEY","kb_api_key":"TQ_KB_API_KEY","local_api_key":"TQ_LOCAL_API_KEY"}[name]
        value = keybox().decrypt(encrypted.encode()).decode() if encrypted else os.environ.get(env_name, "")
        if value:KNOWN_SECRETS.add(value)
        d[name if private else name + "_configured"] = value if private else bool(value)
    return d

def save_settings(changes):
    with SETTINGS_LOCK:
        return _save_settings(dict(changes))

def _save_settings(changes):
    p = RUNTIME / "settings.json"
    d = json.loads(p.read_text("utf-8")) if p.exists() else {}
    for name in ("api_key", "kb_api_key", "search_api_key", "local_api_key"):
        if name in changes:
            value = changes.pop(name)
            if value:
                KNOWN_SECRETS.add(value)
                d[name + "_encrypted"] = keybox().encrypt(value.encode()).decode()
        if changes.pop("clear_" + name, False):
            d.pop(name + "_encrypted", None)
    d.update(changes)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(dump(d), "utf-8")
    tmp.replace(p)
    return settings()

def require_project(project_id):
    if not one("SELECT id FROM projects WHERE id=?", (project_id,)):
        raise ValueError("项目不存在")

def store_document(project_id, title, content, url=None, kind="text", metadata=None, file_path=None, *, keep_current=False):
    require_project(project_id)
    content = content.strip()
    if not content:
        raise ValueError("没有可入库的正文")
    if len(content)>2_000_000:raise ValueError('正文超过 200 万字符限制')
    digest = hashlib.sha256(content.encode()).hexdigest()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        existing = c.execute("SELECT id, current_version_id FROM documents WHERE project_id=? AND url=?", (project_id,url)).fetchone() if url else None
        if not existing and not url:
            existing = c.execute("SELECT d.id, d.current_version_id FROM documents d JOIN document_versions v ON d.id=v.document_id WHERE d.project_id=? AND v.hash=?", (project_id,digest)).fetchone()
        if keep_current and existing and existing["current_version_id"]:
            return {"document_id": existing["id"], "version_id": existing["current_version_id"], "duplicate": True}
        doc_id = existing["id"] if existing else uid("doc")
        if not existing:
            c.execute("INSERT INTO documents(id,project_id,title,url,kind,created_at) VALUES(?,?,?,?,?,?)", (doc_id,project_id,title,url,kind,now()))
        found = c.execute("SELECT id FROM document_versions WHERE document_id=? AND hash=?",(doc_id,digest)).fetchone()
        version_id = found["id"] if found else uid("dv")
        if not found:
            c.execute("INSERT INTO document_versions VALUES(?,?,?,?,?,?,?)", (version_id,doc_id,content,digest,str(file_path) if file_path else None,dump(metadata or {}),now()))
        c.execute('UPDATE documents SET current_version_id=? WHERE id=?',(version_id,doc_id))
    return {"document_id": doc_id,"version_id": version_id,"duplicate":bool(found)}

def artifact(project_id, job_id, path, kind="file", metadata=None):
    p = Path(path).resolve()
    if not p.is_relative_to(RUNTIME) or not p.is_file():
        raise ValueError("产物必须位于平台运行目录")
    ident = uid("art")
    execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?)",(ident,project_id,job_id,p.name,kind,str(p),file_hash(p),p.stat().st_size,dump(metadata or {}),now()))
    return ident
