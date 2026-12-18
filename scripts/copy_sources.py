"""Copy supplied projects without modifying their originals. Safe to rerun."""
import hashlib
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "simulation": Path(r"D:\work\多模态数据集生成\RGB_SAR_LIDAR_SIMU"),
    "sourcing": Path(r"D:\skill合集\爬虫\sourcing"),
    "Scrapling": Path(r"D:\skill合集\爬虫\Scrapling"),
}
SKIP = {".git", ".venv", "env", "node_modules", "__pycache__", "out", "datasets", "_tmp", "_src", "_cache", ".agents", ".claude", ".swarm", ".workbuddy", ".claude-flow", ".dsh-vision-router", ".pytest_cache"}
SECRET_WORDS = {".env", "cookies.json", "storage_state.json", ".mcp.json"}

def main():
    records = []
    for name, source in SOURCES.items():
        dest = ROOT / "engines" / name
        dest.mkdir(parents=True, exist_ok=True)
        files = []
        paths=[]
        for directory,dirs,names in os.walk(source):
            dirs[:]=[x for x in dirs if x not in SKIP]
            paths.extend(Path(directory)/name for name in names)
        for path in paths:
            rel = path.relative_to(source)
            if any(p in SKIP for p in rel.parts) or path.name in SECRET_WORDS or path.is_symlink():
                continue
            if not path.is_file():
                continue
            target = dest / rel
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
            if path.suffix in {".py", ".toml", ".json", ".yaml"} and "data" not in rel.parts:
                files.append({"path": rel.as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        records.append({"name": name, "source": str(source), "copy": str(dest), "source_code_hashes": files})
        print(f"Copied {name}: {len(files)} source records", flush=True)
    (ROOT / "config").mkdir(exist_ok=True)
    (ROOT / "config" / "source-manifest.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
