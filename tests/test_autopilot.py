"""v0.3.0「技能式一键生成」验收：计划契约、一键全跑、断点续跑、去元信息、并发编辑。

复用 test_platform 的 client / run_job fixture，模型调用用 monkeypatch model_gateway.chat 打桩。
"""
import json
import zipfile
from pathlib import Path

import pytest
from test_platform import client, run_job
from backend import autopilot, core, model_gateway, workflows

CLEAN_STAGE = ('<正文>\n## 研究内容\n\n本研究围绕研究目标与方法展开，摘要、实验与结论以冻结材料为准，'
               '权利要求与说明书据此撰写。\n</正文>\n<核实>\n- 无\n</核实>')
DIRTY_STAGE = ('<正文>\n## 研究内容\n\n本研究围绕研究目标与方法展开，摘要、实验与结论以冻结材料为准，'
               '权利要求与说明书据此撰写。\n\n来源：https://example.org/original\n\n'
               '关键指标 12 个月【待核实】。\n\n本文件为辅助生成草稿，需人工审阅。\n</正文>\n'
               '<核实>\n- 关键指标 12 个月\n</核实>')
JUNK = ('【待核实】', '（待补充）', '(待补充)', '来源：', '本文件为')


def project(client, name='验收项目', description='多模态感知立项论证'):
    r = client.post('/api/v1/projects', json={'name': name, 'description': description})
    assert r.status_code == 201, r.text
    return r.json()['id']


def manuscript(client, project_id, kind='patent', title='一种多模态感知方法'):
    r = client.post('/api/v1/manuscripts', json={'project_id': project_id, 'kind': kind, 'title': title})
    assert r.status_code == 201, r.text
    return r.json()


def document(client, project_id, title, content):
    r = client.post('/api/v1/documents/text', json={'project_id': project_id, 'title': title, 'content': content})
    assert r.status_code == 201, r.text
    return r.json()


def plan(client, ident):
    r = client.get('/api/v1/manuscripts/' + ident + '/autopilot/plan')
    assert r.status_code == 200, r.text
    return r.json()


def defaults(value):
    return {q['id']: (q.get('default') or '') for q in value['questions']}


def mock_chat(calls, text=CLEAN_STAGE):
    def chat(messages):
        calls.append(messages)
        return text, {'mode': 'test', 'model': 'mock'}
    return chat


def run(client, ident, body):
    r = client.post('/api/v1/manuscripts/' + ident + '/autopilot', json=body)
    assert r.status_code == 202, r.text
    return r.json()


def artifact_path(ident):
    row = core.one('SELECT path,name,size FROM artifacts WHERE id=?', (ident,))
    assert row and Path(row['path']).is_file(), row
    return row


# ---------------------------------------------------------------- 计划契约

def test_plan_contract_fields_and_questions_shrink_with_materials(client):
    empty = project(client, '空项目', '')
    m_empty = manuscript(client, empty, 'patent', '一种多模态感知方法')
    value = plan(client, m_empty['id'])

    for key in ('kind', 'manuscript_id', 'revision', 'engine', 'preset', 'materials', 'questions', 'estimate', 'blocking', 'last_run'):
        assert key in value, key
    assert value['kind'] == 'patent' and value['manuscript_id'] == m_empty['id'] and value['revision'] == 1
    assert value['engine']['id'] == 'patent-china'
    assert value['engine']['skill'] == 'SKILL.md'
    assert value['engine']['stages'] == len(workflows.PIPELINES['patent'])
    assert value['engine']['rule_chars'] > 0 and value['engine']['label']
    assert value['preset']['deliverable'] == 'docx'
    assert value['preset']['template'] and value['preset']['language'] == '中文'
    assert value['preset']['deliverable_label']
    assert value['estimate'] == {'stages': len(workflows.PIPELINES['patent']),
                                 'model_calls': len(workflows.PIPELINES['patent']) + 1,
                                 'minutes': value['estimate']['minutes'], 'deliverable': 'docx'}
    assert value['materials']['auto'] is True and value['materials']['documents'] == []
    assert any('没有资料' in str(note) for note in value['materials']['notes'])
    assert value['last_run'] is None
    # 无资料且项目描述为空：阻塞问题出现，并且每个问题都带默认值
    assert value['blocking'] == ['invention']
    assert 'invention' in {q['id'] for q in value['questions']}
    for q in value['questions']:
        assert {'id', 'header', 'question', 'hint', 'kind', 'options', 'default', 'required'} <= set(q)
        assert q['kind'] in {'choice', 'text'}
        if q['kind'] == 'choice':
            assert q['options'] and any('默认' in str(x['label']) for x in q['options'])

    # 有交底资料：发明点等可自动推断，问题卡变少、阻塞消失
    rich = project(client, '有资料项目', '多模态感知立项论证')
    document(client, rich, '技术交底书', '技术方案：多模态感知方法，实施例给出装置与权利要求要点，查新对比文件另行整理。')
    m_rich = manuscript(client, rich, 'patent', '一种多模态感知方法')
    full = plan(client, m_rich['id'])
    assert full['materials']['documents'] and full['materials']['documents'][0]['chars'] > 0
    assert full['materials']['documents'][0]['reason']
    assert full['blocking'] == []
    assert len(full['questions']) < len(value['questions'])
    assert 'invention' not in {q['id'] for q in full['questions']}


def test_plan_question_catalog_respects_module_limits(client):
    rich = project(client, '三模块', '申报指南已下达，经费 120 万元。')
    document(client, rich, '申报指南', '指南要求按评分点逐条响应。')
    document(client, rich, '实验记录', '已登记的消融实验与数据集来源。')
    counts = {}
    for kind in ('proposal', 'paper', 'patent'):
        m = manuscript(client, rich, kind, '模块限额验证')
        value = plan(client, m['id'])
        counts[kind] = len(value['questions'])
        assert len(value['questions']) <= 4, (kind, value['questions'])
        assert value['estimate']['stages'] == len(workflows.PIPELINES[kind])
        assert value['estimate']['model_calls'] == len(workflows.PIPELINES[kind]) + 1
        assert value['preset']['deliverable'] in {'docx', 'pdf', 'latex'}
    assert counts['proposal'] <= 4


# ---------------------------------------------------------------- 提交校验

def test_submit_rejects_stale_revision_foreign_material_and_unknown_question(client):
    mine = project(client, '本项目', '研究多模态感知')
    document(client, mine, '技术交底', '技术方案与实施例。')
    m = manuscript(client, mine, 'patent', '一种多模态感知方法')
    value = plan(client, m['id'])
    base = {'revision': 1, 'answers': defaults(value)}

    stale = dict(base, revision=99)
    r = client.post('/api/v1/manuscripts/' + m['id'] + '/autopilot', json=stale)
    assert r.status_code == 409

    other = project(client, '他项目', '别的研究')
    foreign = document(client, other, '他项目资料', '他项目私有内容。')
    r = client.post('/api/v1/manuscripts/' + m['id'] + '/autopilot',
                    json=dict(base, document_ids=[foreign['document_id']]))
    assert r.status_code == 422
    assert '不属于当前项目' in r.text

    r = client.post('/api/v1/manuscripts/' + m['id'] + '/autopilot',
                    json=dict(base, answers=dict(base['answers'], made_up='x')))
    assert r.status_code == 422
    assert '未知问题' in r.text

    assert core.one('SELECT COUNT(*) n FROM jobs')['n'] == 0
    assert core.one('SELECT revision FROM manuscripts WHERE id=?', (m['id'],))['revision'] == 1


# ---------------------------------------------------------------- 一键全跑

@pytest.mark.parametrize('kind,deliverable', [('proposal', 'docx'), ('paper', 'docx'), ('paper', 'pdf'), ('patent', 'docx')])
def test_autopilot_full_run_cleans_body_and_ships_complete_bundle(client, monkeypatch, kind, deliverable):
    owner = project(client, '一键生成-' + kind, '多模态感知项目立项与实施说明')
    document(client, owner, '技术交底与申报指南', '技术方案：多模态感知方法。经费 120 万元，指南要求逐条响应，含实施例与权利要求要点。')
    m = manuscript(client, owner, kind, '一种多模态感知方法')
    calls = []
    monkeypatch.setattr(model_gateway, 'chat', mock_chat(calls, DIRTY_STAGE))

    value = plan(client, m['id'])
    submitted = run(client, m['id'], {'revision': value['revision'], 'answers': defaults(value), 'deliverable': deliverable})
    assert submitted['status'] == 'QUEUED' and submitted['run_id'] and submitted['job_id']
    assert submitted['plan']['deliverable'] == deliverable

    result = run_job(submitted['job_id'])
    assert result['status'] == 'SUCCEEDED', result['error']
    payload = result['result']
    assert payload['adopted_revision'] == 2 and payload['conflict'] is False
    assert payload['pending_questions'] == []
    assert payload['model_calls'] == len(workflows.PIPELINES[kind]) - 1 == len(calls)

    # 阶段表全部落地，没有复用
    rows = core.rows('SELECT stage FROM workflow_outputs WHERE job_id=?', (submitted['job_id'],))
    assert len(rows) == len(workflows.PIPELINES[kind])
    assert len({row['stage'] for row in rows}) == len(workflows.PIPELINES[kind])
    assert all(not phase.get('reused') for phase in payload['phases'])

    # 正文已提交为 revision 2，且不含元信息
    stored = core.decode(core.one('SELECT * FROM manuscripts WHERE id=?', (m['id'],)))
    assert stored['revision'] == 2
    for junk in JUNK:
        assert junk not in stored['content'], junk
    assert '研究' in stored['content']

    # 成稿：docx 可读
    assert payload['deliverables'], payload
    docx = next(d for d in payload['deliverables'] if d['format'] == 'docx')
    assert docx['format'] == 'docx' and docx['name'].endswith('.docx') and docx['size'] > 0
    path = artifact_path(docx['artifact_id'])
    assert zipfile.is_zipfile(path['path'])
    from docx import Document
    assert len(Document(path['path']).paragraphs) > 0
    assert client.get('/api/v1/artifacts/' + docx['artifact_id'] + '/download').status_code == 200

    # 核实清单：记录移出项与默认值
    checklist = Path(artifact_path(payload['checklist_artifact_id'])['path'])
    text = checklist.read_text('utf-8')
    assert '核实清单' in text and '正文清洗移出的项' in text and '采用默认' in text
    # 被移出正文的来源行与行内标记：来源行整条进清单，标记句以“人工确认项”记录
    assert '来源/草稿说明' in text and '来源：https://example.org/original' in text
    assert '人工确认项' in text and '关键指标 12 个月。' in text

    # 交付包只保留最终文件；内部凭证仍在任务目录中。
    bundle = artifact_path(payload['bundle_artifact_id'])
    assert bundle['name'].startswith('交付包') and bundle['name'].endswith('.zip')
    with zipfile.ZipFile(bundle['path']) as archive:
        names = archive.namelist()
        assert any(name.endswith('.docx') for name in names)
        assert any(name.endswith('.pdf') for name in names)
        assert all(name.startswith(('文书/', '图源/', '配图/')) for name in names)
        assert not any(name.endswith(('.json', '.md', '.tex', '.log')) for name in names)
    manifest = json.loads((Path(bundle['path']).parent / 'autopilot-run.json').read_text('utf-8'))
    assert manifest['kind'] == kind and manifest['adopted_revision'] == 2
    assert manifest['model_calls'] == len(calls) and manifest['conflict'] is False
    assert manifest['quality'] in {'PASS', 'WARN', 'FAIL'}

    # GET plan 的 last_run 反映本次运行
    after = plan(client, m['id'])
    last = after['last_run']
    assert last['job_id'] == submitted['job_id'] and last['status'] == 'SUCCEEDED'
    assert last['progress'] == 100 and last['adopted_revision'] == 2
    assert [d['artifact_id'] for d in last['deliverables']] == [d['artifact_id'] for d in payload['deliverables']]
    assert last['checklist_artifact_id'] == payload['checklist_artifact_id']
    assert last['bundle_artifact_id'] == payload['bundle_artifact_id']
    assert last['conflict'] is False and last['quality'] in {'PASS', 'WARN', 'FAIL'}
    assert len(last['phases']) == len(workflows.PIPELINES[kind])


# ---------------------------------------------------------------- 断点续跑

def test_waiting_input_blocking_question_then_answers_resume(client, monkeypatch):
    empty = project(client, '空专利项目', '')
    m = manuscript(client, empty, 'patent', '一种多模态感知方法')
    calls = []
    monkeypatch.setattr(model_gateway, 'chat', mock_chat(calls))

    value = plan(client, m['id'])
    assert value['blocking'] == ['invention']
    submitted = run(client, m['id'], {'revision': 1, 'answers': {}})
    result = run_job(submitted['job_id'])
    assert result['status'] == 'WAITING_INPUT'
    assert calls == [] and core.one('SELECT COUNT(*) n FROM workflow_outputs')['n'] == 0
    pending = result['result']['pending_questions']
    assert [q['id'] for q in pending] == ['invention']
    assert pending[0]['question'] and pending[0]['options']
    assert result['result']['status'] == 'WAITING_INPUT'

    waiting = plan(client, m['id'])['last_run']
    assert waiting['status'] == 'WAITING_INPUT'
    assert [q['id'] for q in waiting['pending_questions']] == ['invention']

    resumed = client.post('/api/v1/jobs/' + submitted['job_id'] + '/answers',
                          json={'answers': {'invention': '一种多模态自适应感知方法'}})
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()['status'] == 'QUEUED'
    assert resumed.json()['payload']['answers']['invention'] == '一种多模态自适应感知方法'

    second = run_job(submitted['job_id'])
    assert second['status'] == 'SUCCEEDED', second['error']
    assert len(calls) == len(workflows.PIPELINES['patent']) - 1
    assert second['result']['adopted_revision'] == 2
    assert plan(client, m['id'])['last_run']['status'] == 'SUCCEEDED'
    assert core.one('SELECT revision FROM manuscripts WHERE id=?', (m['id'],))['revision'] == 2


def test_answers_resume_skips_completed_stages_without_extra_model_calls(client, monkeypatch):
    owner = project(client, '续跑项目', '多模态感知')
    document(client, owner, '技术交底', '技术方案与实施例，含查新对比。')
    m = manuscript(client, owner, 'patent', '一种多模态感知方法')
    calls = []
    served = []

    def flaky(messages):
        calls.append(messages)
        if len(calls) == 3:
            raise model_gateway.NeedsInput('模型连接中断')
        served.append(messages)
        return CLEAN_STAGE, {'mode': 'test'}

    monkeypatch.setattr(model_gateway, 'chat', flaky)
    value = plan(client, m['id'])
    submitted = run(client, m['id'], {'revision': 1, 'answers': defaults(value)})
    first = run_job(submitted['job_id'])
    assert first['status'] == 'WAITING_INPUT'
    assert len(calls) == 3
    done = core.rows('SELECT stage FROM workflow_outputs WHERE job_id=?', (submitted['job_id'],))
    assert [row['stage'] for row in done] == [stage['id'] for stage in workflows.PIPELINES['patent'][:2]]

    assert client.post('/api/v1/jobs/' + submitted['job_id'] + '/answers',
                       json={'answers': {'invention': '一种多模态自适应感知方法'}}).status_code == 200
    monkeypatch.setattr(model_gateway, 'chat', mock_chat(calls))
    before = len(calls)
    second = run_job(submitted['job_id'])
    assert second['status'] == 'SUCCEEDED', second['error']
    remaining = len(workflows.PIPELINES['patent']) - 2 - 1  # 已复用 2 个阶段，assemble 本地合并
    assert len(calls) - before == remaining
    # 首次尝试成功 2 个阶段后被中断；续跑只补剩余 8 个阶段调用，总计 10 次成功 + 1 次失败
    assert len(served) == 2
    assert len(calls) == len(workflows.PIPELINES['patent'])
    reused = [phase['id'] for phase in second['result']['phases'] if phase.get('reused')]
    assert reused == ['intake', 'points']
    assert len(core.rows('SELECT stage FROM workflow_outputs WHERE job_id=?', (submitted['job_id'],)))         == len(workflows.PIPELINES['patent'])


# ---------------------------------------------------------------- 并发人工编辑

def test_concurrent_manual_edit_keeps_human_body_and_still_exports(client, monkeypatch):
    owner = project(client, '并发项目', '多模态感知立项')
    document(client, owner, '技术交底', '技术方案与实施例。')
    m = manuscript(client, owner, 'proposal', '一种多模态感知方法')
    patched = []

    def concurrent(messages):
        if not patched:
            patched.append(1)
            assert client.patch('/api/v1/manuscripts/' + m['id'],
                                json={'revision': 1, 'content': '人工编辑的正文，必须保留。'}).status_code == 200
        return CLEAN_STAGE, {'mode': 'test'}

    monkeypatch.setattr(model_gateway, 'chat', concurrent)
    value = plan(client, m['id'])
    submitted = run(client, m['id'], {'revision': 1, 'answers': defaults(value)})
    result = run_job(submitted['job_id'])
    assert result['status'] == 'SUCCEEDED', result['error']
    payload = result['result']
    assert payload['conflict'] is True and payload['adopted_revision'] is None
    stored = core.decode(core.one('SELECT * FROM manuscripts WHERE id=?', (m['id'],)))
    assert stored['content'] == '人工编辑的正文，必须保留。' and stored['revision'] == 2
    # 候选成稿仍然是可用交付物
    assert payload['deliverables'] and payload['deliverables'][0]['name'].endswith('.docx')
    docx = artifact_path(payload['deliverables'][0]['artifact_id'])
    assert zipfile.is_zipfile(docx['path'])
    checklist = Path(artifact_path(payload['checklist_artifact_id'])['path']).read_text('utf-8')
    assert '人工版本优先' in checklist and '未覆盖正文' in checklist
    last = plan(client, m['id'])['last_run']
    assert last['conflict'] is True and last['status'] == 'SUCCEEDED' and last['adopted_revision'] is None


# ---------------------------------------------------------------- 去元信息单元

def test_clean_body_strips_trailing_section_source_lines_and_inline_markers():
    body = ('# 一种多模态感知方法\n\n## 技术领域\n\n本发明涉及多模态感知。\n\n'
            '## 核实清单\n\n- 待确认：经费总额\n- 待确认：检索范围\n')
    clean, extracted = autopilot.clean_body(body)
    assert '核实清单' not in clean and '待确认' not in clean
    assert '本发明涉及多模态感知。' in clean
    assert any('文末整节移入核实清单' in item for item in extracted)

    body = '正文第一段。\n来源：https://example.org/a\n本文件为辅助生成草稿，请人工审阅。\n正文第二段。'
    clean, extracted = autopilot.clean_body(body)
    assert '来源' not in clean and '本文件为' not in clean
    assert '正文第一段。' in clean and '正文第二段。' in clean
    assert sum('来源/草稿说明' in item for item in extracted) == 2
    assert any('第 2 行' in item for item in extracted) and any('第 3 行' in item for item in extracted)

    body = '## 指标\n\n经费 120 万元【待核实】，分项合计待验算。\n'
    clean, extracted = autopilot.clean_body(body)
    assert '【待核实】' not in clean
    assert '经费 120 万元' in clean and '分项合计待验算。' in clean
    assert any('第 3 行' in item and '分项合计待验算' in item for item in extracted)

    body = '## 公式\n\n$$\nE = mc^2\n$$\n\n图 1 系统框图\n\n（1）第一项权利要求\n'
    clean, _ = autopilot.clean_body(body)
    assert '$$' in clean and 'E = mc^2' in clean
    assert '图 1 系统框图' in clean and '（1）第一项权利要求' in clean

    assert autopilot.clean_body('## 正文\n\n没有元信息。')[1] == []


# ---------------------------------------------------------------- 答案端点边界

def test_answers_endpoint_rejects_other_kinds_and_states(client, monkeypatch):
    other = manuscript(client, project(client, '边界项目', '研究说明'), 'paper', '边界验证论文')
    legacy = client.post('/api/v1/manuscripts/' + other['id'] + '/generate', json={'revision': 1}).json()
    assert run_job(legacy['id'])['status'] == 'WAITING_INPUT'
    r = client.post('/api/v1/jobs/' + legacy['id'] + '/answers', json={'answers': {'invention': 'x'}})
    assert r.status_code == 409 and '仅一键生成任务' in r.text

    patent = manuscript(client, project(client, '边界专利', '多模态感知'), 'patent', '一种多模态感知方法')
    submitted = run(client, patent['id'], {'revision': 1, 'answers': {}})
    queued = client.post('/api/v1/jobs/' + submitted['job_id'] + '/answers', json={'answers': {'invention': 'x'}})
    assert queued.status_code == 409 and '不需要补充信息' in queued.text

    assert client.post('/api/v1/jobs/' + submitted['job_id'] + '/answers', json={'answers': {}}).status_code == 422
    assert client.post('/api/v1/jobs/job_missing/answers', json={'answers': {'invention': 'x'}}).status_code == 404
