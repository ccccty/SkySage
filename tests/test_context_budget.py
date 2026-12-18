"""阶段上下文预算：长稿的已完成阶段要等分压缩，避免整段提示词超限。"""
import json
from backend import workflows

def test_prior_text_clips_long_outputs_and_keeps_keys():
    outputs = {"intake": "甲" * 50000, "outline": "乙" * 50000, "background": "丙" * 10}
    text = workflows.prior_text(outputs, budget=20000)
    data = json.loads(text)
    assert set(data) == {"intake", "outline", "background"}
    assert "本次上下文已截断" in text
    assert len(text) < 25000
    assert data["background"] == "丙" * 10

def test_prior_text_keeps_short_outputs_verbatim():
    outputs = {"intake": "材料拆解完成", "outline": "骨架 A"}
    assert json.loads(workflows.prior_text(outputs)) == outputs

def test_prior_text_handles_empty_outputs():
    assert workflows.prior_text({}) == "{}"

def test_renumber_chapters_removes_cross_stage_numbering_gaps():
    body = "# 题目\n\n## 一、立项依据\n\n甲\n\n## 三、研究目标\n\n乙\n\n## 四、技术指标\n\n丙"
    out = workflows.renumber_chapters(body)
    assert '## 一、立项依据' in out and '## 二、研究目标' in out and '## 三、技术指标' in out
    assert '## 三、研究目标' not in out

def test_split_body_extracts_text_and_gaps():
    raw = "<正文>\n# 阶段产物 03\n\n## 一、立项依据\n\n正文段落。\n</正文>\n<核实>\n1. 需确认的数值\n2. 无\n</核实>"
    body, gaps = workflows.split_body(raw, '题目')
    assert body.startswith('## 一、立项依据')
    assert '阶段产物' not in body
    assert gaps == ['需确认的数值']

def test_split_body_falls_back_without_markers():
    body, gaps = workflows.split_body('## 章节\n\n内容', '题目')
    assert body == '## 章节\n\n内容'
    assert gaps == []

def test_clean_part_drops_duplicate_title():
    assert workflows.clean_part('# 题目\n\n## 章节\n\n正文', '题目') == '## 章节\n\n正文'

def test_snapshot_caps_long_draft_instead_of_failing():
    data = workflows.build_snapshot({'project_id': 'prj_default', 'content': '甲' * 50000}, [], [], [], {}, '')
    assert len(data['draft']) < 8200
    assert '只截取开头作为写作上下文' in data['draft']
    assert len(data['draft']) <= 8000 + 60
