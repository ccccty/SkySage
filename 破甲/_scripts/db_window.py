import sys, os, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import intel_hub
for hours,label in [(720,'30天'),(2160,'90天'),(8760,'1年'),(876000,'全部')]:
    r=intel_hub.intel_library(hours=hours, section='', category='', topic='', source='', keyword='', kind='intel', limit=1, offset=0, project_id='')
    print(label, 'intel total', r['total'])
r=intel_hub.intel_library(hours=876000, section='', category='', topic='', source='', keyword='tianwang', kind='intel', limit=1, offset=0, project_id='')
print('keyword test total', r['total'])