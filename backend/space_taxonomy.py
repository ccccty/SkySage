# -*- coding: utf-8 -*-
"""太空态势与防护域标签词表（纯规则，零外部依赖）。

设计沿用 2026-12-07 反导/反无人机域体系的约定：防御域标签是并列维度，不替代既有的
category（领域）/ topic（主题），三个字段统一写入 document_versions.metadata：
space_domain（域代码，可为空串）、space_nodes（三级节点 id，最多 3 个）、
space_hits（命中词，最多 24 个）、space_score（所选域的命中节点数）。

五个域与编号前缀：
SSA 太空态势感知（S 系列）、SPT 太空防护（P 系列）、CSW 太空对抗与威胁（C 系列）、
ENB 使能支撑（E 系列）、POL 政策与产业（G 系列）。

判定分五步：
0. 全局太空语境闸：全篇不出现太空、航天、卫星、星座、在轨、入轨、运载火箭、空间站、
   地面段一类太空语境词时直接返回空标签，五角大楼拨款、海军造舰、反无人机原型这类
   与太空无关的稿子不进入后续计分。
1. 逐节点做中英关键词命中。中文按子串，英文按 \b 整词 + re.I，避开 isr/Israel、
   HEL/helicopter 这类前后缀污染；一个节点命中即记 1 分。
2. 节点共现闸（NODE_GUARDS）：组织名（太空军、太空司令部、SDA）要与成立、组建、
   晋升、部长、训练一类组织动作相邻；预算、采购、军控、干扰、加固、冗余、地面站、
   星链要与对应的太空或链路限定词相邻，窗口 60 至 80 字符。
3. 域分 = 该域命中节点数之和，取最高分；同分按 SSA>SPT>CSW>ENB>POL 收敛。
4. 双语义硬闸：CSW 必须「太空载具语义 + 对抗动作语义」同现，SPT 必须
   「太空载具语义 + 防护动作语义」同现，SSA 必须出现态势/编目/预警一类语义。
   只出现 satellite/space 的通用稿不落任何域，宁可空标签也不给错标签。

对外接口：tag(text)、extract_models(text)、domain_name(code)、node_name(node_id)、
node_index()。词表数据在 DOMAINS / NODES / MODELS 三个模块级常量里，代码不写死任何
业务判断之外的取值。
"""
from __future__ import annotations

import re

# 域代码 -> 展示名与判据说明
DOMAINS: dict[str, dict[str, str]] = {
    "SSA": {
        "name": "太空态势感知",
        "description": "对在轨目标、碎片与空间环境的探测、编目、融合与服务，回答「天上有什么、会不会撞」。",
    },
    "SPT": {
        "name": "太空防护",
        "description": "卫星、星座、地面段与体系的防护、韧性与任务保障，回答「挨打之后还能不能用」。",
    },
    "CSW": {
        "name": "太空对抗与威胁",
        "description": "对太空资产的动能、非动能与在轨对抗行动，回答「谁在打、怎么打、打到什么程度」。",
    },
    "ENB": {
        "name": "使能支撑",
        "description": "发射入轨、星座与商业航天、在轨试验等支撑条件，回答「能力从哪来、上不上得去」。",
    },
    "POL": {
        "name": "政策与产业",
        "description": "军力编制、规则治理、预算采办与联盟产业，回答「谁在管、钱从哪来、规则怎么定」。",
    },
}

# 同分时的收敛顺序，同时用于遍历顺序
DOMAIN_ORDER: tuple[str, ...] = ("SSA", "SPT", "CSW", "ENB", "POL")

NODE_LIMIT = 3
HIT_LIMIT = 24

NODES: list[dict] = [
    # ---------------- SSA 太空态势感知 ----------------
    {
        "id": "S1.1",
        "domain": "SSA",
        "level2": "天基监视与编目",
        "name": "光学监视卫星",
        "boundary": "含：天基光学监视、凝视与扫描成像、天基空间目标观测；不含：导弹预警红外卫星（归 导弹防御与预警）、商业对地成像（归 E2.2）",
        "keywords_zh": ["天基监视", "太空监视", "空间监视", "卫星监视", "卫星情报", "太空监控"],
        "keywords_en": ["space-based surveillance", "optical surveillance satellite", "space surveillance", "staring camera", "space-based telescope"],
        "systems": ["SBSS", "Sapphire（蓝宝石）"],
        "intel_types": ["研制", "试验", "部署"],
        "confusions": "「卫星」二字过宽，不带监视/观测语义时不计",
    },
    {
        "id": "S1.2",
        "domain": "SSA",
        "level2": "天基监视与编目",
        "name": "雷达监视与在轨编目",
        "boundary": "含：天基雷达监视、目标编目与定轨、目录维护；不含：地基雷达网（归 S2.1）",
        "keywords_zh": ["在轨编目", "目标编目", "定轨", "编目", "天基雷达"],
        "keywords_en": ["space object catalog", "orbital catalog", "orbit determination", "catalog maintenance", "space-based radar"],
        "systems": [],
        "intel_types": ["技术", "研制", "部署"],
        "confusions": "「编目」也用于图书与数据编目，必须带在轨/空间目标语境",
    },
    {
        "id": "S1.3",
        "domain": "SSA",
        "level2": "天基监视与编目",
        "name": "抵近观察与在轨目标特征描述",
        "boundary": "含：抵近观察、非合作目标特征描述、在轨巡检；不含：共轨拦截与轨道追击（归 C1.2）",
        "keywords_zh": ["抵近观察", "抵近", "在轨巡检", "非合作目标", "目标特征描述"],
        "keywords_en": ["rendezvous and proximity operations", "proximity observation", "non-cooperative target", "characterization", "inspector satellite"],
        "systems": ["GSSAP"],
        "intel_types": ["部署", "技术", "战例"],
        "confusions": "rendezvous 也用于载人交会对接，需看目标是否在轨航天器",
    },
    {
        "id": "S2.1",
        "domain": "SSA",
        "level2": "地基与商业探测",
        "name": "空间监视雷达网",
        "boundary": "含：地基空间监视雷达、深空雷达、雷达网协同；不含：导弹预警雷达（归 导弹防御与预警）",
        "keywords_zh": ["空间监视雷达", "深空雷达", "雷达网", "空间目标雷达", "监视雷达网"],
        "keywords_en": ["space surveillance radar", "deep space radar", "radar network", "DARC", "space fence"],
        "systems": ["Space Fence", "DARC"],
        "intel_types": ["部署", "研制", "试验"],
        "confusions": "「雷达」单用会命中防空与气象雷达，必须带空间目标/监视限定",
    },
    {
        "id": "S2.2",
        "domain": "SSA",
        "level2": "地基与商业探测",
        "name": "光电望远镜与广域巡天",
        "boundary": "含：地基光电阵、广域巡天、碎片光学观测；不含：无空间目标语义的天文科研巡天",
        "keywords_zh": ["光电望远镜", "广域巡天", "光电观测站", "碎片观测", "跟踪望远镜"],
        "keywords_en": ["optical telescope", "wide-field survey", "GEODSS", "telescope tracking", "space debris observation"],
        "systems": ["GEODSS"],
        "intel_types": ["部署", "技术"],
        "confusions": "survey 也用于问卷调查与行业调查",
    },
    {
        "id": "S2.3",
        "domain": "SSA",
        "level2": "地基与商业探测",
        "name": "商业 SSA 服务",
        "boundary": "含：商业太空态势服务、商业编目、碰撞预警订阅；不含：政府编目体系（归 S3.1）",
        "keywords_zh": ["商业太空态势", "太空态势服务", "商业编目", "碰撞预警服务", "商业空间监视"],
        "keywords_en": ["commercial space situational awareness", "commercial SSA", "conjunction service", "LeoLabs", "space tracking service"],
        "systems": ["LeoLabs"],
        "intel_types": ["合同", "技术", "部署"],
        "confusions": "SSA 三字母也作社会科学等缩写，必须带太空/在轨语境",
    },
    {
        "id": "S3.1",
        "domain": "SSA",
        "level2": "数据融合与服务",
        "name": "编目共享与太空交通管理服务",
        "boundary": "含：太空交通管理、编目数据共享、轨道数据交换；不含：商业订阅服务（归 S2.3）",
        "keywords_zh": ["太空交通管理", "编目共享", "轨道数据共享", "空间交通管理", "太空态势数据"],
        "keywords_en": ["space traffic management", "catalog sharing", "orbital data sharing", "TraCSS", "space situational awareness data"],
        "systems": ["TraCSS", "第 18 太空防御中队"],
        "intel_types": ["政策", "部署", "合同"],
        "confusions": "STM 缩写也用于扫描隧道显微镜，禁用裸缩写",
    },
    {
        "id": "S3.2",
        "domain": "SSA",
        "level2": "数据融合与服务",
        "name": "多源融合与 AI 判读",
        "boundary": "含：多源数据融合、AI 目标识别、异常行为判读；不含：无太空目标语义的通用军事 AI",
        "keywords_zh": ["多源融合", "数据融合", "AI 判读", "空间目标识别", "异常行为判读"],
        "keywords_en": ["sensor fusion", "data fusion", "AI-enabled tracking", "machine learning", "anomaly detection"],
        "systems": [],
        "intel_types": ["技术", "研制"],
        "confusions": "fusion 也用于核聚变与企业并购",
    },
    {
        "id": "S3.3",
        "domain": "SSA",
        "level2": "数据融合与服务",
        "name": "碰撞预警与规避处置",
        "boundary": "含：交会评估、碰撞预警、规避机动决策；不含：星上自主避碰算法（归 P1.3）",
        "keywords_zh": ["碰撞预警", "交会评估", "规避机动", "碎片规避", "近距离告警"],
        "keywords_en": ["conjunction assessment", "collision warning", "collision avoidance maneuver", "close approach", "debris avoidance"],
        "systems": [],
        "intel_types": ["技术", "战例", "政策"],
        "confusions": "conjunction 也作语法连词，必须带轨道/交会语境",
    },
    {
        "id": "S4.1",
        "domain": "SSA",
        "level2": "空间环境",
        "name": "空间天气与卫星效应",
        "boundary": "含：空间天气、地磁暴与电离层扰动、卫星单粒子效应；不含：地面气象预报",
        "keywords_zh": ["空间天气", "太阳风暴", "地磁暴", "电离层扰动", "单粒子效应"],
        "keywords_en": ["space weather", "solar storm", "geomagnetic storm", "ionospheric disturbance", "single event effect"],
        "systems": [],
        "intel_types": ["技术", "研判"],
        "confusions": "「天气」单用会命中地面气象新闻",
    },
    {
        "id": "S4.2",
        "domain": "SSA",
        "level2": "空间环境",
        "name": "碎片环境与长期演化",
        "boundary": "含：碎片环境评估、碎片云演化、凯斯勒效应；不含：碎片减缓规则与准则（归 G2.2）",
        "keywords_zh": ["空间碎片", "轨道碎片", "碎片云", "凯斯勒", "碎片"],
        "keywords_en": ["space debris", "orbital debris", "debris cloud", "Kessler syndrome", "debris environment"],
        "systems": [],
        "intel_types": ["研判", "技术"],
        "confusions": "debris 也用于灾害废墟报道",
    },
    # ---------------- SPT 太空防护 ----------------
    {
        "id": "P1.1",
        "domain": "SPT",
        "level2": "卫星本体",
        "name": "抗辐射与加固",
        "boundary": "含：器件抗辐射、星上辐射加固设计、单粒子翻转抑制；不含：核生化防护与工事加固",
        "keywords_zh": ["抗辐射", "辐射加固", "抗辐照", "单粒子翻转", "加固"],
        "keywords_en": ["radiation hardening", "rad-hard", "radiation tolerant", "single event upset", "shielding design"],
        "systems": [],
        "intel_types": ["技术", "研制"],
        "confusions": "「加固」也指工事与网络加固，需带星上/器件语境",
    },
    {
        "id": "P1.2",
        "domain": "SPT",
        "level2": "卫星本体",
        "name": "抗干扰通信与受保护链路",
        "boundary": "含：抗干扰载荷、受保护卫星通信、跳频与抗干扰天线；不含：一般通信装备的抗干扰宣传",
        "keywords_zh": ["抗干扰", "受保护通信", "跳频", "抗干扰天线", "受保护卫星通信"],
        "keywords_en": ["anti-jam", "protected communications", "frequency hopping", "jam-resistant", "protected tactical waveform"],
        "systems": ["AEHF", "ESS", "PTW"],
        "intel_types": ["研制", "部署", "技术"],
        "confusions": "「抗干扰」也用于雷达与电台通用描述，需带卫星链路语境",
    },
    {
        "id": "P1.3",
        "domain": "SPT",
        "level2": "卫星本体",
        "name": "星上自主与自卫感知",
        "boundary": "含：星上自主运行、自主避碰、自卫威胁感知；不含：地面运控自动化",
        "keywords_zh": ["星上自主", "自主避碰", "自卫感知", "星上处理", "威胁告警"],
        "keywords_en": ["onboard autonomy", "autonomous collision avoidance", "self-protection", "onboard processing", "threat warning"],
        "systems": [],
        "intel_types": ["技术", "试验"],
        "confusions": "autonomous 也用于自动驾驶，需带星上/在轨限定",
    },
    {
        "id": "P2.1",
        "domain": "SPT",
        "level2": "星座韧性",
        "name": "分布式星座与冗余",
        "boundary": "含：分布式架构、功能分解、星座冗余与备份；不含：商业星座的一般组网报道（归 E2.1）",
        "keywords_zh": ["分布式星座", "星座冗余", "分散部署", "冗余", "星座架构"],
        "keywords_en": ["distributed constellation", "disaggregation", "proliferation", "redundancy", "resilient architecture"],
        "systems": ["SDA Transport Layer"],
        "intel_types": ["政策", "采办", "技术"],
        "confusions": "proliferation 也指核扩散，需带星座/卫星语境",
    },
    {
        "id": "P2.2",
        "domain": "SPT",
        "level2": "星座韧性",
        "name": "快速补网与响应急发射",
        "boundary": "含：补网发射、应急补星、星座快速恢复；不含：常规商业发射节奏（归 E1.1）",
        "keywords_zh": ["快速补网", "应急发射", "补网", "补星", "快速恢复星座"],
        "keywords_en": ["responsive launch", "rapid reconstitution", "tactically responsive space", "launch on demand", "replenishment"],
        "systems": [],
        "intel_types": ["政策", "试验", "部署"],
        "confusions": "与 E1.2 机动发射重叠，按是否以补网/恢复星座为目的分流",
    },
    {
        "id": "P2.3",
        "domain": "SPT",
        "level2": "星座韧性",
        "name": "在轨服务与延寿",
        "boundary": "含：在轨加注、延寿飞行器、在轨维修与离轨服务；不含：地面维修与翻修",
        "keywords_zh": ["在轨服务", "卫星延寿", "在轨加注", "在轨维修", "在轨保障"],
        "keywords_en": ["on-orbit servicing", "satellite servicing", "life extension", "refueling", "deorbit service"],
        "systems": ["MEV"],
        "intel_types": ["技术", "合同", "试验"],
        "confusions": "servicing 也用于金融服务与售后服务",
    },
    {
        "id": "P3.1",
        "domain": "SPT",
        "level2": "地面段与体系",
        "name": "地面站与地面段网络防护",
        "boundary": "含：地面站与测控链路防护、地面段网络安全；不含：卫星平台本体的加固（归 P1.1）",
        "keywords_zh": ["地面站", "地面段", "测控站", "地面段防护", "测控链路"],
        "keywords_en": ["ground segment", "ground station", "TT&C", "ground system cybersecurity", "telemetry tracking and command"],
        "systems": [],
        "intel_types": ["部署", "技术", "战例"],
        "confusions": "「地面站」也用于民航与气象地面站，需带航天/测控语境",
    },
    {
        "id": "P3.2",
        "domain": "SPT",
        "level2": "地面段与体系",
        "name": "供应链与反情报",
        "boundary": "含：航天供应链安全、元器件依赖、供应商审查与反情报；不含：一般商业物流与采购管理",
        "keywords_zh": ["太空供应链", "供应链安全", "元器件依赖", "反情报", "供应链"],
        "keywords_en": ["supply chain", "counterintelligence", "component dependency", "vendor risk", "trusted supply chain"],
        "systems": [],
        "intel_types": ["政策", "研判"],
        "confusions": "「供应链」泛用于商业物流，需带航天/国防限定",
    },
    {
        "id": "P3.3",
        "domain": "SPT",
        "level2": "地面段与体系",
        "name": "任务保障与韧性评估",
        "boundary": "含：任务保障体系、韧性量化评估、作战可用性分析；不含：单星可靠性试验数据",
        "keywords_zh": ["任务保障", "韧性评估", "体系韧性", "作战可用性", "防护评估"],
        "keywords_en": ["mission assurance", "resilience assessment", "mission resilience", "operational availability", "protection assessment"],
        "systems": [],
        "intel_types": ["研判", "政策"],
        "confusions": "resilience 也用于心理韧性与经济韧性",
    },
    {
        "id": "P4.1",
        "domain": "SPT",
        "level2": "防护性作战与规则",
        "name": "防护性太空控制",
        "boundary": "含：防护性太空控制概念、主动防护作战、太空防御任务；不含：进攻性对抗行动（归 CSW）",
        "keywords_zh": ["防护性太空控制", "防御性太空控制", "太空防护作战", "主动防护", "太空防御"],
        "keywords_en": ["defensive space control", "protective space control", "active defense", "space protection", "DSC"],
        "systems": [],
        "intel_types": ["政策", "演训"],
        "confusions": "「防护」单用会命中辐射防护与网络安全防护；DSC 两字母缩写禁用",
    },
    {
        "id": "P4.2",
        "domain": "SPT",
        "level2": "防护性作战与规则",
        "name": "防护演习与红队评估",
        "boundary": "含：太空防护演习、红队对抗评估、桌面推演；不含：进攻性太空军演（归 C3.2）",
        "keywords_zh": ["太空演习", "红队评估", "防护演习", "太空作战演练", "桌面推演"],
        "keywords_en": ["space exercise", "red team", "wargame", "tabletop exercise", "defense drill"],
        "systems": [],
        "intel_types": ["演训", "研判"],
        "confusions": "exercise 也指体能训练与行使权力",
    },
    {
        "id": "P4.3",
        "domain": "SPT",
        "level2": "防护性作战与规则",
        "name": "交战规则与授权",
        "boundary": "含：太空交战规则、行动授权与自卫权界定；不含：一般国际法条约谈判（归 G2.1）",
        "keywords_zh": ["交战规则", "太空交战规则", "授权规则", "自卫权", "行动授权"],
        "keywords_en": ["rules of engagement", "ROE", "authorization", "self-defense", "space operations authority"],
        "systems": [],
        "intel_types": ["政策"],
        "confusions": "ROE 三字母也作净资产收益率，须整词并带语境",
    },
    # ---------------- CSW 太空对抗与威胁 ----------------
    {
        "id": "C1.1",
        "domain": "CSW",
        "level2": "动能对抗",
        "name": "直升式反卫",
        "boundary": "含：直接上升式反卫拦截弹、反卫星导弹试射；不含：共轨式拦截与伴飞追击（归 C1.2）",
        "keywords_zh": ["直升式反卫", "直接上升式", "反卫星导弹", "反卫拦截弹", "上升式反卫"],
        "keywords_en": ["direct ascent anti-satellite", "direct-ascent ASAT", "anti-satellite missile", "ASAT interceptor", "hit-to-kill"],
        "systems": ["SM-3 Block IA（2008 年 USA-193 拦截）"],
        "intel_types": ["试验", "技术", "政策"],
        "confusions": "ASAT 也作人名与机构缩写，需带反卫语境",
    },
    {
        "id": "C1.2",
        "domain": "CSW",
        "level2": "动能对抗",
        "name": "共轨式反卫与伴飞拦截",
        "boundary": "含：共轨式反卫、伴飞拦截器、轨道追击与抵近攻击；不含：抵近观察与特征描述（归 S1.3）",
        "keywords_zh": ["共轨式反卫", "共轨", "伴飞拦截", "共轨卫星", "轨道追击"],
        "keywords_en": ["co-orbital", "co-orbital ASAT", "inspector satellite", "orbital pursuit", "rendezvous intercept"],
        "systems": ["Kosmos 2519 及其子星"],
        "intel_types": ["部署", "战例", "技术"],
        "confusions": "inspector 也作海关稽查，需带在轨语境",
    },
    {
        "id": "C1.3",
        "domain": "CSW",
        "level2": "动能对抗",
        "name": "反卫试验与碎片生成事件",
        "boundary": "含：反卫试验、碎片生成事件与后续影响评估；不含：反卫武器总体设计（归 C1.1/C1.2）",
        "keywords_zh": ["反卫试验", "反卫星试验", "碎片生成", "反卫碎片", "直升式试验"],
        "keywords_en": ["ASAT test", "anti-satellite test", "debris-generating event", "Cosmos 1408", "Fengyun-1C"],
        "systems": ["Kosmos 1408（2021 年试验）", "风云一号 C"],
        "intel_types": ["试验", "战例", "研判"],
        "confusions": "test 泛用，必须带反卫或碎片语境",
    },
    {
        "id": "C2.1",
        "domain": "CSW",
        "level2": "非动能对抗",
        "name": "上行下行干扰与压制",
        "boundary": "含：上行/下行链路干扰、转发器压制、地面干扰站；不含：GPS 专用干扰与欺骗（归 C2.2）",
        "keywords_zh": ["上行干扰", "下行干扰", "卫星干扰", "转发器干扰", "干扰", "卫星电磁战"],
        "keywords_en": ["uplink jamming", "downlink jamming", "satellite jamming", "transponder interference", "interference"],
        "systems": [],
        "intel_types": ["战例", "技术", "部署"],
        "confusions": "jamming 也指雷达干扰与交通拥堵，需带卫星链路语境",
    },
    {
        "id": "C2.2",
        "domain": "CSW",
        "level2": "非动能对抗",
        "name": "GNSS 干扰与欺骗",
        "boundary": "含：GPS/GNSS 压制与欺骗、导航战；不含：无人机反制的导航欺骗（归 C2.x 无人机域）",
        "keywords_zh": ["GPS 干扰", "导航欺骗", "卫星导航", "卫星导航干扰", "导航战"],
        "keywords_en": ["GPS jamming", "GNSS spoofing", "navigation warfare", "spoofing", "GNSS interference"],
        "systems": [],
        "intel_types": ["战例", "技术", "研判"],
        "confusions": "spoofing 也用于身份伪造与邮件欺诈，需带导航语境",
    },
    {
        "id": "C2.3",
        "domain": "CSW",
        "level2": "非动能对抗",
        "name": "定向能与激光致盲",
        "boundary": "含：激光致盲与干扰光学载荷、定向能反卫；不含：反无人机与反火箭弹的定向能（归反无人机域）",
        "keywords_zh": ["激光致盲", "致盲", "定向能", "高能激光", "激光武器"],
        "keywords_en": ["laser dazzling", "directed energy", "high energy laser", "laser weapon", "optical blinding"],
        "systems": ["Peresvet（佩列斯韦特）"],
        "intel_types": ["研制", "试验", "技术"],
        "confusions": "HEL 三字母会命中 helicopter，必须整词匹配",
    },
    {
        "id": "C2.4",
        "domain": "CSW",
        "level2": "非动能对抗",
        "name": "太空网络攻击",
        "boundary": "含：卫星与地面段的网络入侵、链路接管、终端劫持；不含：一般企业网络攻击（归 网络与电磁）",
        "keywords_zh": ["太空网络攻击", "卫星网络攻击", "地面段网络攻击", "卫星黑客", "网络接管"],
        "keywords_en": ["space cyber attack", "satellite hacking", "ground segment cyberattack", "cyber intrusion", "hack"],
        "systems": [],
        "intel_types": ["战例", "技术", "研判"],
        "confusions": "hack 也用于生活窍门类标题，需带卫星/地面段语境",
    },
    {
        "id": "C3.1",
        "domain": "CSW",
        "level2": "在轨对抗行动",
        "name": "抵近监视与威慑性机动",
        "boundary": "含：抵近监视、伴飞施压、威慑性在轨机动；不含：常规轨道调整与姿态控制",
        "keywords_zh": ["抵近监视", "伴飞监视", "威慑性机动", "在轨机动", "近距离接近"],
        "keywords_en": ["proximity surveillance", "shadowing", "maneuver", "close approach", "co-orbital inspection"],
        "systems": ["Luch（奥林匹斯）", "Olymp"],
        "intel_types": ["战例", "部署", "研判"],
        "confusions": "maneuver 也用于演习机动与商业策略调整",
    },
    {
        "id": "C3.2",
        "domain": "CSW",
        "level2": "在轨对抗行动",
        "name": "太空对抗演习与条令",
        "boundary": "含：进攻性太空军演、对抗条令与战法；不含：防护演习与红队评估（归 P4.2）",
        "keywords_zh": ["太空对抗演习", "太空军演", "对抗条令", "太空作战条令", "兵棋推演"],
        "keywords_en": ["counter-space exercise", "space warfighting", "space doctrine", "warfighting doctrine", "military space exercise"],
        "systems": ["Schriever Wargame"],
        "intel_types": ["演训", "政策", "研判"],
        "confusions": "「条令」也用于军种一般条令，需带太空/对抗语境",
    },
    {
        "id": "C3.3",
        "domain": "CSW",
        "level2": "在轨对抗行动",
        "name": "太空威慑与信号传递",
        "boundary": "含：太空威慑理论、威慑性信号传递、战略稳定互动；不含：核威慑与常规威慑的一般讨论",
        "keywords_zh": ["太空威慑", "威慑信号", "太空战略稳定", "太空军备竞赛", "太空武器"],
        "keywords_en": ["space deterrence", "space weapon", "space-based weapon", "space-based nuclear", "orbital weapon"],
        "systems": [],
        "intel_types": ["政策", "研判"],
        "confusions": "「战略稳定」裸词会命中核军控稿，只认「太空战略稳定」；deterrence 需带太空资产语境",
    },
    # ---------------- ENB 使能支撑 ----------------
    {
        "id": "E1.1",
        "domain": "ENB",
        "level2": "发射与入轨",
        "name": "发射节奏与运力",
        "boundary": "含：年度发射次数、运载能力与工位、拼单发射；不含：单次任务过程报道（归 发射与在轨）",
        "keywords_zh": ["发射任务", "航天发射", "太空发射", "运载能力", "长征", "猎鹰"],
        "keywords_en": ["launch vehicle", "launch", "Falcon 9", "Soyuz", "Ariane", "rocket"],
        "systems": ["Falcon 9", "长征系列"],
        "intel_types": ["部署", "研判", "合同"],
        "confusions": "launch 也用于产品发布，需带运载/入轨语境",
    },
    {
        "id": "E1.2",
        "domain": "ENB",
        "level2": "发射与入轨",
        "name": "响应急发射与机动发射",
        "boundary": "含：机动发射车与海上发射、快速响应发射流程；不含：以补网恢复为目的的应急补星（归 P2.2）",
        "keywords_zh": ["应急发射", "机动发射", "快速响应发射", "发射准备时间", "移动发射"],
        "keywords_en": ["responsive launch", "mobile launch", "rapid launch", "launch on demand", "quick response launch"],
        "systems": [],
        "intel_types": ["政策", "试验", "部署"],
        "confusions": "与 P2.2 重叠，按发射目的分流，同一稿只标一侧",
    },
    {
        "id": "E2.1",
        "domain": "ENB",
        "level2": "星座与商业航天",
        "name": "巨型星座与军事运用",
        "boundary": "含：巨型星座规模与军事运用、低轨宽带星座的军用化；不含：单星研制与在轨故障",
        "keywords_zh": ["巨型星座", "低轨星座", "星链", "星盾", "卫星互联网"],
        "keywords_en": ["megaconstellation", "satellite constellation", "Starlink", "Starshield", "satellite internet"],
        "systems": ["Starlink", "OneWeb", "Kuiper", "千帆", "国网"],
        "intel_types": ["部署", "政策", "合同"],
        "confusions": "「星链」裸词会命中乌战无人机稿，只认「星链星座」「星盾」等星座语义",
    },
    {
        "id": "E2.2",
        "domain": "ENB",
        "level2": "星座与商业航天",
        "name": "商业遥感与 ISR 服务",
        "boundary": "含：商业光学与 SAR 成像、商业 ISR 服务合同；不含：军用侦察卫星型号（归 侦察与监视）",
        "keywords_zh": ["商业遥感", "商业成像", "光学遥感卫星", "雷达成像卫星", "遥感卫星"],
        "keywords_en": ["commercial remote sensing", "remote sensing", "SAR satellite", "SAR", "commercial ISR"],
        "systems": ["Planet", "Maxar", "ICEYE", "Capella"],
        "intel_types": ["合同", "技术", "政策"],
        "confusions": "imagery 也用于医学影像与心理意象",
    },
    {
        "id": "E2.3",
        "domain": "ENB",
        "level2": "星座与商业航天",
        "name": "地面终端与卫星通信服务",
        "boundary": "含：卫星用户终端、相控阵与平板天线、卫星通信链路与服务采购；不含：地面段测控设施（归 P3.1）、抗干扰载荷（归 P1.2）",
        "keywords_zh": ["用户终端", "卫星终端", "卫星通信", "卫星天线", "相控阵终端"],
        "keywords_en": ["user terminal", "satellite terminal", "satellite communications", "phased array terminal", "ground terminal"],
        "systems": [],
        "intel_types": ["研制", "合同"],
        "confusions": "terminal 也指航站楼与终端设备",
    },
    {
        "id": "E3.1",
        "domain": "ENB",
        "level2": "试验与验证",
        "name": "在轨试验与演示验证",
        "boundary": "含：在轨技术验证、演示验证飞行器、试验卫星；不含：已列装型号的作战试验（归各域试验节点）",
        "keywords_zh": ["在轨试验", "技术验证卫星", "演示验证", "在轨验证", "试验卫星"],
        "keywords_en": ["on-orbit demonstration", "technology demonstration", "in-orbit test", "spaceplane", "prototype"],
        "systems": ["X-37B"],
        "intel_types": ["试验", "研制"],
        "confusions": "demonstration 也用于街头示威报道",
    },
    # ---------------- POL 政策与产业 ----------------
    {
        "id": "G1.1",
        "domain": "POL",
        "level2": "军力与编制",
        "name": "太空军种与司令部",
        "boundary": "含：太空军种组建、太空司令部与作战司令部调整；不含：具体装备项目（归 G3）",
        "keywords_zh": ["太空军", "太空作战部长", "太空军种", "军事航天", "太空发展局"],
        "keywords_en": ["Space Force", "Space Command", "space operations command", "military space organization", "USSPACECOM"],
        "systems": ["USSF", "USSPACECOM"],
        "intel_types": ["政策", "部署"],
        "confusions": "「航天部队」会命中伊朗革命卫队航空航天部队，「太空部队」多为定语，故只收「太空军」「太空军种」等编制语义词",
    },
    {
        "id": "G1.2",
        "domain": "POL",
        "level2": "军力与编制",
        "name": "编制训练与人员",
        "boundary": "含：太空岗位编制、人员培训体系、职业认证；不含：装备采购与预算（归 G3）",
        "keywords_zh": ["太空作战人员", "航天岗位", "太空训练", "岗位认证", "人员编制"],
        "keywords_en": ["space operator", "space training", "space cadre", "personnel pipeline", "space workforce"],
        "systems": [],
        "intel_types": ["政策", "演训"],
        "confusions": "manpower 会命中外军战损稿，只认太空语境合成词",
    },
    {
        "id": "G2.1",
        "domain": "POL",
        "level2": "规则与治理",
        "name": "外空条约与军控倡议",
        "boundary": "含：外空条约体系、防止外空军备竞赛倡议、太空法解释；不含：碎片减缓技术准则（归 G2.2）",
        "keywords_zh": ["外空条约", "太空军控", "军控", "防止外空军备竞赛", "太空法"],
        "keywords_en": ["Outer Space Treaty", "arms control", "PAROS", "prevention of an arms race", "space law"],
        "systems": [],
        "intel_types": ["政策"],
        "confusions": "arms control 也覆盖核军控，需带太空语境",
    },
    {
        "id": "G2.2",
        "domain": "POL",
        "level2": "规则与治理",
        "name": "碎片减缓与负责任行为准则",
        "boundary": "含：碎片减缓准则、负责任行为规范、透明度与建立信任措施；不含：碎片环境物理演化（归 S4.2）",
        "keywords_zh": ["碎片减缓", "负责任行为", "太空行为准则", "离轨准则", "透明度与建立信任"],
        "keywords_en": ["debris mitigation", "responsible behavior", "norms of behavior", "space sustainability", "transparency and confidence building"],
        "systems": [],
        "intel_types": ["政策"],
        "confusions": "sustainability 也用于环保与 ESG 议题",
    },
    {
        "id": "G3.1",
        "domain": "POL",
        "level2": "预算与采办",
        "name": "预算与重大专项",
        "boundary": "含：太空预算申请与拨款、重大专项立项；不含：单笔合同授予（归 G3.2）",
        "keywords_zh": ["太空预算", "航天预算", "太空专项经费", "航天经费", "太空开支"],
        "keywords_en": ["space budget", "space funding", "budget for space", "appropriation", "program funding"],
        "systems": [],
        "intel_types": ["政策", "采办"],
        "confusions": "「拨款」「预算」裸词会命中北约军费稿，只认太空/航天合成词",
    },
    {
        "id": "G3.2",
        "domain": "POL",
        "level2": "预算与采办",
        "name": "采办改革与商业服务采购",
        "boundary": "含：采办流程改革、商业服务采购模式、合同授予；不含：预算总额与专项立项（归 G3.1）",
        "keywords_zh": ["采办改革", "商业服务采购", "合同授予", "航天采购", "订单"],
        "keywords_en": ["acquisition reform", "commercial space services", "contract award", "space procurement", "commercial procurement"],
        "systems": [],
        "intel_types": ["采办", "合同", "政策"],
        "confusions": "procurement 泛用于企业采购",
    },
    {
        "id": "G4.1",
        "domain": "POL",
        "level2": "联盟与产业",
        "name": "联盟协同与数据共享",
        "boundary": "含：盟国太空协同、联合太空作战倡议、态势数据共享协议；不含：单国国内政策（归 G1/G2）",
        "keywords_zh": ["联盟协同", "太空数据共享", "太空合作", "联合太空作战", "盟友合作"],
        "keywords_en": ["allied cooperation", "combined space operations", "space data sharing", "space partner", "CSpO"],
        "systems": ["CSpO（联合太空作战倡议）"],
        "intel_types": ["政策", "演训"],
        "confusions": "data sharing 与 partnership 也用于企业合作，须带太空/联盟限定",
    },
    {
        "id": "G4.2",
        "domain": "POL",
        "level2": "联盟与产业",
        "name": "出口管制与产业政策",
        "boundary": "含：航天出口管制清单、技术出口审查、产业扶持政策；不含：具体军贸合同履行（归 军贸与国防工业）",
        "keywords_zh": ["航天出口管制", "出口管制", "航天产业", "航天工业", "航天产业政策"],
        "keywords_en": ["space export control", "export control list", "ITAR", "space industry", "space industrial policy"],
        "systems": ["ITAR"],
        "intel_types": ["政策", "研判"],
        "confusions": "「出口管制」裸词会命中贸易战稿，只认航天/航天产业合成词",
    },
]

# 太空型号系统白名单：只收公开可核验、且在太空语境下歧义可控的名字。
# ESS 只认全称，ITAR 之外的裸三字母缩写不入表；Kosmos 必须带编号。
MODELS: dict[str, str] = {
    "SBIRS": r"\bSBIRS\b",
    "Next-Gen OPIR": r"\bNext[ -]Gen(?:eration)?[ -]OPIR\b",
    "HBTSS": r"\bHBTSS\b",
    "GSSAP": r"\bGSSAP\b",
    "X-37B": r"\bX-?37B\b",
    "Space Fence": r"\bSpace[ -]Fence\b",
    "GEODSS": r"\bGEODSS\b",
    "DARC": r"\bDARC\b",
    "LeoLabs": r"\bLeoLabs\b",
    "TraCSS": r"\bTraCSS\b",
    "Starlink": r"\bStarlink\b",
    "Starshield": r"\bStar\s?shield\b",
    "OneWeb": r"\bOneWeb\b",
    "Kuiper": r"\bKuiper\b",
    "Iridium": r"\bIridium\b",
    "AEHF": r"\bAEHF\b",
    "ESS": r"\bEvolved[ -]Strategic[ -]SATCOM\b",
    "MUOS": r"\bMUOS\b",
    "WGS": r"\bWGS\b",
    "GPS III": r"\bGPS[ -]III\b",
    "Luch": r"\bLuch\b",
    "Olymp": r"\bOlymp\b",
    "Kosmos": r"\bKosmos[ -]?\d{3,4}\b",
    "NROL": r"\bNROL-?\d{2,3}\b",
    "SDA Transport Layer": r"\bSDA'?s?[ -]Transport[ -]Layer\b",
    "SDA Tracking Layer": r"\bSDA'?s?[ -]Tracking[ -]Layer\b",
}

MODEL_LIMIT = 8

# 全局太空语境闸：整篇必须至少出现一个太空语境词，本表之外的稿子（五角大楼拨款、
# 海军造舰合同、反无人机原型）一律不进入域判定，这是 POL 侧误命中的主要来源。
SPACE_CONTEXT: tuple[str, ...] = (
    "太空", "航天", "卫星", "星座", "在轨", "入轨", "运载火箭", "空间站",
    "空间目标", "空间监视", "空间天气", "轨道碎片", "近地轨道", "地面段", "地面站", "测控", "星链", "星盾",
    "satellite", "spacecraft", "orbital", "constellation", "aerospace", "space",
    "launch vehicle", "space-based", "spaceflight",
)

# 双语义硬闸：载具语义 + 动作语义，缺一侧即不成立
CSW_ACTORS: tuple[str, ...] = ("太空", "卫星", "在轨", "轨道", "星座", "反卫", "反卫星", "satellite", "spacecraft", "orbital", "constellation", "space")
CSW_ACTIONS: tuple[str, ...] = (
    "对抗", "干扰", "攻击", "反卫", "致盲", "网络攻击", "共轨", "追击", "压制", "武器",
    "威慑", "军演", "条令", "演习", "电磁战",
    "jamming", "anti-satellite", "ASAT", "dazzling", "counter-space", "counterspace",
    "attack", "co-orbital", "deterrence", "doctrine", "warfighting", "suppression", "weapon",
)
SPT_ACTORS: tuple[str, ...] = ("卫星", "星座", "地面站", "链路", "航天", "太空", "satellite", "constellation", "ground station", "spacecraft", "link")
SPT_ACTIONS: tuple[str, ...] = (
    "防护", "抗干扰", "加固", "韧性", "冗余", "补网", "抗毁",
    "弹性", "生存性", "补星", "延寿", "在轨服务", "在轨保障", "任务保障", "供应链", "反情报", "自卫",
    "protection", "anti-jam", "hardening", "resilience", "redundancy", "reconstitution",
    "survivability", "life extension", "mission assurance", "supply chain", "counterintelligence",
)
SSA_SIGNALS: tuple[str, ...] = (
    "态势", "监视", "编目", "跟踪", "预警", "碰撞", "碎片", "空间天气", "在轨目标",
    "观测", "抵近", "特征", "轨道数据",
    "situational awareness", "surveillance", "catalog", "tracking", "conjunction",
    "debris", "space weather", "observation", "proximity",
)


# 节点共现闸：node id -> (A 组词, B 组词, 窗口字符数)。A 与 B 必须有一对命中位置
# 相距不超过窗口，该节点才计分。组织名、预算、采购、军控、干扰、加固、冗余、地面站、
# 星链一类泛词只有贴着自己的限定词出现才算数，这是压误命中与保召回的主要旋钮。
ORG_TERMS: tuple[str, ...] = (
    "太空军", "太空作战部长", "太空军种", "太空发展局", "军事航天", "太空司令部",
    "Space Force", "Space Command", "Space Systems Command", "USSPACECOM", "STARCOM",
)
ORG_ACTIONS: tuple[str, ...] = (
    "成立", "组建", "改编", "扩编", "裁撤", "晋升", "任命", "部长", "参谋长", "主官",
    "招募", "入伍", "训练", "课程", "改组", "新设", "启动", "进驻", "移交", "隶属",
    "编制", "军种",
    "promotion", "promotions", "recruiting", "established", "stands up",
    "reorganization", "training", "leadership",
)
BUDGET_TERMS: tuple[str, ...] = ("预算", "经费", "拨款", "开支", "专项", "budget", "funding", "appropriation")
PROCURE_TERMS: tuple[str, ...] = ("采购", "采办", "订单", "合同", "procurement", "acquisition", "contract")
SPACE_ACTOR_TERMS: tuple[str, ...] = ("太空", "航天", "卫星", "星座", "太空军", "space", "satellite")

NODE_GUARDS: dict[str, tuple[tuple[str, ...], tuple[str, ...], int]] = {
    "E2.2": (("卫星", "商业", "太空", "航天", "satellite", "commercial", "space"), ("遥感", "成像", "remote sensing", "imagery"), 80),
    "E1.1": (("卫星", "太空", "航天", "发射", "运载", "satellite", "space", "launch", "orbit"), ("rocket", "火箭"), 80),
    "E2.1": (("星链", "星盾", "Starlink", "Starshield"),
             ("星座", "卫星", "互联网", "终端", "组网", "部署", "发射", "通信", "FCC", "constellation", "satellite"), 40),
    "E2.3": (("卫星通信", "satellite communications", "satellite communication"),
             ("终端", "技术", "服务", "系统", "链路", "带宽", "项目", "采购", "升级", "网络", "天线", "terminal", "service", "system"), 40),
    "G1.1": (ORG_TERMS, ORG_ACTIONS, 60),
    "G2.1": (("太空", "外空", "航天", "卫星", "space"), ("军控", "条约", "arms control", "PAROS"), 60),
    "G3.1": (SPACE_ACTOR_TERMS, BUDGET_TERMS, 25),
    "G3.2": (SPACE_ACTOR_TERMS, PROCURE_TERMS, 25),
    "G4.2": (("航天", "太空", "卫星", "space"), ("出口管制", "出口", "export control", "ITAR"), 60),
    "P1.1": (("卫星", "星上", "航天", "太空", "satellite", "spacecraft"), ("加固", "抗辐射", "辐射"), 80),
    "P1.2": (("卫星", "星链", "通信", "链路", "上行", "下行", "satellite", "link", "uplink", "downlink"),
             ("抗干扰", "干扰", "跳频", "anti-jam", "jam"), 80),
    "P2.1": (("星座", "卫星", "constellation"), ("冗余", "分布式", "redundancy", "disaggregation"), 80),
    "P3.1": (("卫星", "航天", "太空", "测控", "空间", "satellite"),
             ("地面站", "地面段", "ground station", "ground segment"), 80),
    "P3.2": (("太空", "航天", "卫星", "国防", "军工", "space", "defense"),
             ("供应链", "反情报", "supply chain", "counterintelligence"), 25),
    "C2.1": (("卫星", "星链", "上行", "下行", "链路", "转发器", "satellite", "uplink", "downlink"),
             ("干扰", "压制", "jamming", "interference"), 80),
    "C2.3": (("卫星", "太空", "在轨", "反卫", "光学", "satellite", "space"),
             ("致盲", "定向能", "激光", "dazzling", "directed energy", "laser"), 80),
    "C3.2": (("太空", "卫星", "航天", "space"), ("演习", "条令", "兵棋", "warfighting", "doctrine", "exercise"), 80),

}


def _has_cjk(value: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in value)


def _terms(words) -> tuple:
    """中文词原样留存（子串匹配），英文词编译成 ASCII 前后断言的整词正则。"""
    out = []
    for word in words:
        if _has_cjk(word):
            out.append((word, None))
        else:
            out.append((word, re.compile(r"\b" + re.escape(word.strip()) + r"\b", re.I)))
    return tuple(out)


def _matched(matchers, value: str) -> list[str]:
    got = []
    for word, pattern in matchers:
        if pattern is None:
            if word in value:
                got.append(word)
        elif pattern.search(value):
            got.append(word)
    return got


def _spans(matchers, value: str) -> list[tuple[int, int]]:
    """每个命中词在文本中的起止位置，用于共现窗口判断。"""
    spans: list[tuple[int, int]] = []
    for word, pattern in matchers:
        if pattern is None:
            start = value.find(word)
            while start != -1:
                spans.append((start, start + len(word)))
                start = value.find(word, start + 1)
        else:
            spans.extend((match.start(), match.end()) for match in pattern.finditer(value))
    return spans


def _segments(value: str) -> list[str]:
    """按句号、问号、叹号、分号与换行切段；共现闸在段内判定，跨句不算。"""
    return [part for part in re.split(r"[。！？；\n]+", value) if part.strip()]


def _within_segment(value: str, group_a, group_b, window: int) -> bool:
    for segment in _segments(value):
        if _within(segment, group_a, group_b, window):
            return True
    return False


def _within(value: str, group_a, group_b, window: int) -> bool:
    """两组词在窗口字符内共现：任意一对命中的间距（重叠计 0）不超过 window。"""
    spans_a = _spans(group_a, value)
    spans_b = _spans(group_b, value)
    if not spans_a or not spans_b:
        return False
    for start_a, end_a in spans_a:
        for start_b, end_b in spans_b:
            if start_b >= end_a:
                gap = start_b - end_a
            elif start_a >= end_b:
                gap = start_a - end_b
            else:
                gap = 0
            if gap <= window:
                return True
    return False


_NODE_TERMS = {node["id"]: _terms(list(node["keywords_zh"]) + list(node["keywords_en"])) for node in NODES}
_NODE_ORDER = {node["id"]: index for index, node in enumerate(NODES)}
_NODE_DOMAIN = {node["id"]: node["domain"] for node in NODES}
_MODEL_TERMS = tuple((name, re.compile(pattern, re.I)) for name, pattern in MODELS.items())

_GUARDS = {
    node_id: (_terms(group_a), _terms(group_b), window)
    for node_id, (group_a, group_b, window) in NODE_GUARDS.items()
}
_SPACE_CONTEXT = _terms(SPACE_CONTEXT)
_CSW_ACTORS = _terms(CSW_ACTORS)
_CSW_ACTIONS = _terms(CSW_ACTIONS)
_SPT_ACTORS = _terms(SPT_ACTORS)
_SPT_ACTIONS = _terms(SPT_ACTIONS)
_SSA_SIGNALS = _terms(SSA_SIGNALS)


def _gate_ok(domain: str, value: str) -> bool:
    if domain == "CSW":
        return bool(_matched(_CSW_ACTORS, value)) and bool(_matched(_CSW_ACTIONS, value))
    if domain == "SPT":
        return bool(_matched(_SPT_ACTORS, value)) and bool(_matched(_SPT_ACTIONS, value))
    if domain == "SSA":
        return bool(_matched(_SSA_SIGNALS, value))
    return True


# 只认标题的弱词：卫星通信、太空发射这类短语在正文里常作为能力描述出现，
# 出现在标题才说明稿件主题就是它，正文提及不计分。
TITLE_ONLY: dict[str, tuple[str, ...]] = {
    "E2.3": ("卫星通信", "satellite communications", "satellite communication"),
    "E1.1": ("太空发射",),
    "E2.1": ("星链", "星盾", "Starlink", "Starshield"),
}
_TITLE_ONLY = {node_id: frozenset(words) for node_id, words in TITLE_ONLY.items()}


def _node_hits(node: dict, value: str) -> list[str]:
    """节点命中词。首行是标题：标题命中即视为主题命中，不受共现闸约束；
    正文（第二行起）命中要过共现闸，避免一句带过的提及把稿子拉进域里。"""
    keywords = _NODE_TERMS[node["id"]]
    head, _, body = value.partition("\n")
    words = _matched(keywords, head)
    body_words = _matched(keywords, body) if body.strip() else []
    weak = _TITLE_ONLY.get(node["id"]) or ()
    if weak:
        body_words = [word for word in body_words if word not in weak]
    if not body_words:
        return words
    guard = _GUARDS.get(node["id"])
    if guard and not _within_segment(value, guard[0], guard[1], guard[2]):
        body_words = []
    for word in body_words:
        if word not in words:
            words.append(word)
    return words


def tag(text: str) -> dict:
    """打标：返回 space_domain / space_nodes / space_hits / space_score 四个键。"""
    value = text or ""
    result = {"space_domain": "", "space_nodes": [], "space_hits": [], "space_score": 0}
    if not value.strip() or not _matched(_SPACE_CONTEXT, value):
        return result
    per_node: dict[str, list[str]] = {}
    for node in NODES:
        words = _node_hits(node, value)
        if words:
            per_node[node["id"]] = words
    if not per_node:
        return result
    scores: dict[str, int] = {}
    for node_id in per_node:
        domain = _NODE_DOMAIN[node_id]
        scores[domain] = scores.get(domain, 0) + 1
    allowed = {domain: score for domain, score in scores.items() if _gate_ok(domain, value)}
    if not allowed:
        return result
    domain = max(allowed, key=lambda code: (allowed[code], -DOMAIN_ORDER.index(code)))
    chosen = sorted(
        ((node_id, words) for node_id, words in per_node.items() if _NODE_DOMAIN[node_id] == domain),
        key=lambda item: (-len(item[1]), _NODE_ORDER[item[0]]),
    )[:NODE_LIMIT]
    hits: list[str] = []
    for _, words in chosen:
        for word in words:
            if word not in hits:
                hits.append(word)
    return {
        "space_domain": domain,
        "space_nodes": [node_id for node_id, _ in chosen],
        "space_hits": hits[:HIT_LIMIT],
        "space_score": allowed[domain],
    }


def extract_models(text: str) -> list[str]:
    """白名单型号抽取，按词表顺序返回，最多 8 个。"""
    value = text or ""
    return [name for name, pattern in _MODEL_TERMS if pattern.search(value)][:MODEL_LIMIT]


def domain_name(code: str) -> str:
    entry = DOMAINS.get((code or "").strip())
    return entry["name"] if entry else ""


def node_name(node_id: str) -> str:
    index = _NODE_ORDER.get((node_id or "").strip())
    return NODES[index]["name"] if index is not None else ""


def node_index() -> dict[str, dict]:
    """节点 id -> 节点副本（列表字段也复制），调用方改写不会污染词表。"""
    return {
        node["id"]: {
            key: (list(value) if isinstance(value, list) else value)
            for key, value in node.items()
        }
        for node in NODES
    }
