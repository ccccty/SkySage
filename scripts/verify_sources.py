import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
records=json.loads((ROOT/'config/source-manifest.json').read_text('utf-8'))
original_changes=[];copy_changes=[];checked=0
for source in records:
    for f in source['source_code_hashes']:
        checked+=1
        for key,result in [('source',original_changes),('copy',copy_changes)]:
            path=Path(source[key])/f['path']
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=f['sha256']:
                result.append(source['name']+'/'+f['path'])
report={'checked_source_files':checked,'changed_originals':original_changes,'changed_copies':copy_changes}
print(json.dumps(report,ensure_ascii=False,indent=2))
(ROOT/'docs/source-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
if original_changes:raise SystemExit(1)
