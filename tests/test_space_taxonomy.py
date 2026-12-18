# -*- coding: utf-8 -*-
"""太空态势与防护域标签词表单测：正例、双语义硬闸、共现闸、标题优先、型号白名单、空输入。"""
from backend import space_taxonomy as st

TAG_KEYS = {"space_domain", "space_nodes", "space_hits", "space_score"}


def test_domains_and_nodes_shape():
    assert set(st.DOMAINS) == {"SSA", "SPT", "CSW", "ENB", "POL"}
    assert all(set(item) == {"name", "description"} for item in st.DOMAINS.values())
    assert st.DOMAIN_ORDER == ("SSA", "SPT", "CSW", "ENB", "POL")
    ids = [node["id"] for node in st.NODES]
    assert len(ids) == len(set(ids)) == 47
    assert {node["id"][0] for node in st.NODES} == {"S", "P", "C", "E", "G"}
    level2 = {(node["domain"], node["level2"]) for node in st.NODES}
    assert len(level2) == 18
    for node in st.NODES:
        assert set(node) == {
            "id", "domain", "level2", "name", "boundary", "keywords_zh",
            "keywords_en", "systems", "intel_types", "confusions",
        }
        assert node["domain"] in st.DOMAINS
        assert 3 <= len(node["keywords_zh"]) <= 6
        assert 3 <= len(node["keywords_en"]) <= 6
        assert all(word.strip() and word == word.strip() for word in node["keywords_zh"] + node["keywords_en"])
        assert "含" in node["boundary"] and "不含" in node["boundary"]
    assert set(st.NODE_GUARDS) <= set(ids)
    assert len(st.NODE_GUARDS) >= 15


def test_ssa_positive():
    awareness = st.tag("太空态势感知卫星编目与在轨目标跟踪")
    assert awareness["space_domain"] == "SSA"
    radar = st.tag("空间监视雷达网完成升级，提升空间碎片观测与交会评估能力")
    assert radar["space_domain"] == "SSA"
    assert set(radar["space_nodes"]) & {"S2.1", "S2.2"}


def test_spt_positive():
    hardening = st.tag("卫星采用抗辐射加固设计，提升星上器件在轨生存能力")
    assert hardening["space_domain"] == "SPT"
    assert "P1.1" in hardening["space_nodes"]
    resilience = st.tag("星座冗余与分散部署提升体系韧性，支持快速补网恢复")
    assert resilience["space_domain"] == "SPT"
    assert set(resilience["space_nodes"]) & {"P2.1", "P2.2"}


def test_csw_positive():
    asat = st.tag("俄军进行直升式反卫试验，产生大量轨道碎片")
    assert asat["space_domain"] == "CSW"
    assert "C1.1" in asat["space_nodes"] and "C1.3" in asat["space_nodes"]
    jam = st.tag("对手对在轨卫星实施上行干扰与转发器干扰压制")
    assert jam["space_domain"] == "CSW"
    assert "C2.1" in jam["space_nodes"]


def test_enb_positive():
    launch = st.tag("长征系列运载火箭发射任务创新高，航天发射节奏明显加快")
    assert launch["space_domain"] == "ENB"
    assert "E1.1" in launch["space_nodes"]
    constellation = st.tag("巨型星座部署加速，星链星座与卫星互联网用户终端同步扩张")
    assert constellation["space_domain"] == "ENB"
    assert "E2.1" in constellation["space_nodes"]


def test_pol_positive():
    force = st.tag("美国太空军宣布成立新的太空作战司令部")
    assert force["space_domain"] == "POL"
    assert "G1.1" in force["space_nodes"]
    treaty = st.tag("外空条约框架下的太空军控倡议进入磋商")
    assert treaty["space_domain"] == "POL"
    assert "G2.1" in treaty["space_nodes"]


# ---- 复核里点名要求补上的 5 条漏检 ----
def test_reported_misses_now_tagged():
    supply = st.tag("美国政府问责局关于太空供应链的报告\n报告评估卫星元器件供应与承包商集中度")
    assert supply["space_domain"] == "SPT" and "P3.2" in supply["space_nodes"]

    chief = st.tag("太空作战部长B·钱斯·萨尔茨曼将军谈提升太空能力")
    assert chief["space_domain"] == "POL" and "G1.1" in chief["space_nodes"]

    iran = st.tag("伊朗的太空发射能力：已落地？")
    assert iran["space_domain"] == "ENB" and "E1.1" in iran["space_nodes"]

    starshield = st.tag("美国务卿：乌曾请求用“星盾”打击俄纵深目标，未获权限\n星盾是星链的军用型号")
    assert starshield["space_domain"] == "ENB" and "E2.1" in starshield["space_nodes"]

    satcom = st.tag("CTech新一代卫星通信技术")
    assert satcom["space_domain"] == "ENB" and "E2.3" in satcom["space_nodes"]


# ---- 复核里点名要求压掉的 3 条误命中 ----
def test_reported_false_positives_suppressed():
    icbm = st.tag("美国空军全球打击司令部试射了一架非武装民兵 III 洲际轰炸机\n摘要提到太空军承担核指挥通信任务")
    assert icbm["space_domain"] == ""

    storm = st.tag("Over 200 homes impacted, 20 families relocated after Florida storms\nnear a Space Force base, residents say housing is wrecked")
    assert storm["space_domain"] == ""

    blacksea = st.tag("俄军锁死黑海命脉：精确打击常态化，西方武器通道彻底瘫痪\n俄军以电子干扰压制乌军，卫星导航受到干扰")
    assert blacksea["space_domain"] != "SPT"
    assert "P1.2" not in blacksea["space_nodes"]


def test_generic_satellite_article_stays_untagged():
    text = (
        "Satellite operators report strong demand for broadband capacity\n"
        "the space industry expects another record year of orders."
    )
    assert st.tag(text)["space_domain"] == ""
    for value in ("卫星电视直播服务在东南亚扩容", "卫星城商业综合体开业，配套住宅同步交付"):
        assert st.tag(value)["space_domain"] == ""


def test_space_weather_and_satellite_internet_fall_into_reasonable_domains():
    weather = st.tag("空间天气预报显示地磁暴将影响卫星通信与导航")
    assert weather["space_domain"] == "SSA"
    assert "S4.1" in weather["space_nodes"]
    internet = st.tag("卫星互联网商用服务扩展到民航市场，机载终端开始批量交付")
    assert internet["space_domain"] in ("", "ENB")
    assert internet["space_domain"] != "CSW"


def test_csw_gate_requires_space_actor_and_action():
    no_action = st.tag("卫星星座发射计划公布，运载火箭完成总装测试")
    assert no_action["space_domain"] != "CSW"
    no_actor = st.tag("对手在网络空间发起干扰与攻击，攻击目标尚未公布")
    assert no_actor["space_domain"] == ""


def test_spt_gate_requires_protection_semantics():
    assert st.tag("地面站完成例行维护，测控链路恢复正常")["space_domain"] != "SPT"
    protected = st.tag("地面段防护与链路冗余改造完成，地面站同步加固")
    assert protected["space_domain"] == "SPT"
    assert "P3.1" in protected["space_nodes"]


def test_ssa_gate_requires_awareness_semantics():
    assert st.tag("卫星制造商公布新一代平台参数")["space_domain"] == ""
    assert st.tag("太空监视数据向盟友共享")["space_domain"] == "SSA"


def test_organization_guard_blocks_passing_mentions():
    """机构名单独出现不落 G1.1，与组织动作同句才落。"""
    assert st.tag("美军试射洲际导弹\n太空军派出观察员到场")["space_domain"] != "POL"
    org = st.tag("太空军组建新的太空作战司令部\n该司令部负责训练与晋升")
    assert org["space_domain"] == "POL" and "G1.1" in org["space_nodes"]


def test_jamming_guard_needs_link_context():
    """泛词干扰必须与链路类限定词同句共现。"""
    assert st.tag("俄军在黑海实施电子干扰，压制乌军通信")["space_domain"] == ""
    jam = st.tag("俄军对卫星上行链路实施干扰，转发器被迫关闭")
    assert jam["space_domain"] == "CSW" and "C2.1" in jam["space_nodes"]


def test_title_first_scoring():
    """标题命中视为主题，正文命中要过共现闸。"""
    body_only = "乌军无人机战术调整\n前线部队仍在使用星链通信"
    assert "E2.1" not in st.tag(body_only)["space_nodes"]
    titled = "星链终端在乌军无人机部队中的使用\n前线部队依赖卫星链路"
    assert st.tag(titled)["space_domain"] == "ENB"
    assert "E2.1" in st.tag(titled)["space_nodes"]


def test_models_whitelist_boundaries():
    hits = st.extract_models("SBIRS、Next-Gen OPIR、HBTSS 与 GSSAP 同步推进")
    assert hits == ["SBIRS", "Next-Gen OPIR", "HBTSS", "GSSAP"]
    assert st.extract_models("X-37B 完成第七次在轨试验") == ["X-37B"]
    assert st.extract_models("Space Fence 与 LeoLabs 共同提供编目") == ["Space Fence", "LeoLabs"]
    assert st.extract_models("SDA Tranche 1 与 Tranche 0 的卫星交付") == []
    assert st.extract_models("SDA Transport Layer 与 SDA Tracking Layer 同步推进") == [
        "SDA Transport Layer", "SDA Tracking Layer",
    ]
    assert st.extract_models("Kosmos 2519 释放子星") == ["Kosmos"]
    assert st.extract_models("Kosmos 与 Kosmos 2 都不是编目对象") == []
    assert st.extract_models("对 Kosmos2519 的观测") == ["Kosmos"]
    assert st.extract_models("ESS 计划进入下一阶段") == []
    assert st.extract_models("Evolved Strategic SATCOM 进入下一阶段") == ["ESS"]
    assert st.extract_models("Starshield 与 Starlink 同步部署") == ["Starlink", "Starshield"]


def test_models_limit_eight():
    text = "SBIRS HBTSS GSSAP X-37B Space Fence GEODSS LeoLabs TraCSS Starlink OneWeb Kuiper"
    assert len(st.extract_models(text)) == st.MODEL_LIMIT == 8
    assert st.extract_models("") == [] and st.extract_models(None) == []


def test_empty_and_none_input():
    for value in (None, "", "   ", "\n\t"):
        assert st.tag(value) == {"space_domain": "", "space_nodes": [], "space_hits": [], "space_score": 0}
    assert st.tag(None) == st.tag("")


def test_tag_returns_complete_keys_and_caps():
    result = st.tag("卫星干扰与上行干扰叠加，反卫试验制造碎片，太空态势感知编目与碰撞预警同时告警")
    assert set(result) == TAG_KEYS
    assert isinstance(result["space_score"], int)
    assert len(result["space_nodes"]) <= st.NODE_LIMIT == 3
    assert len(result["space_hits"]) <= st.HIT_LIMIT == 24


def test_tie_break_prefers_ssa_over_pol():
    result = st.tag("太空军发布空间碎片环境评估报告")
    assert result["space_domain"] == "SSA"
    assert result["space_score"] == 1


def test_helpers():
    assert st.domain_name("CSW") == "太空对抗与威胁"
    assert st.domain_name("") == "" and st.domain_name("XXX") == ""
    assert st.node_name("C2.2") == "GNSS 干扰与欺骗"
    assert st.node_name("E2.3") == "地面终端与卫星通信服务"
    assert st.node_name("") == "" and st.node_name("Z9.9") == ""
    index = st.node_index()
    assert index["S1.1"]["domain"] == "SSA" and len(index) == 47
    index["S1.1"]["name"] = "改动"
    assert st.node_name("S1.1") == "光学监视卫星"
