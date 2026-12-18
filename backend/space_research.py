"""太空态势与防护「专题研判」：12 个固定专题，取证→成稿或降级证据卡。

取证口径：先看文档 metadata 的域/节点标签（space_taxonomy 落库的 space_domain /
space_nodes），命中专题节点所属域或节点交集即收；标签缺失时回退关键词（节点词表 +
专题词表），宽泛词（"卫星""太空""launch"等）不单独构成命中，必须与专指词共现。
成稿沿用 backend/report_autogen.py 的正文规范：只依据库内公开情报，正文不写来源链接
与媒体名，出处留在 manuscripts.metadata.source_document_ids；四节正文扩为五节
（判断／事实／分析／影响／观察点）。模型未配置或调用失败时输出证据卡（evidence_only），
只给计数分布与提纲骨架，不生成判断文字。

域标签模块 backend/space_taxonomy.py 由另一分工维护，此处导入失败即降级为内置的
节点前缀映射（S→SSA、P→SPT、C→CSW、E→ENB、G→POL），保证 taxonomy 缺位也能跑。
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from . import core, intel_geo, model_gateway, report_autogen

# taxonomy 是并行分工的产物：文件缺失、半成品语法、常量结构不符都不能让本模块挂掉。
try:
    from . import space_taxonomy as _taxonomy_module
except ImportError:
    _taxonomy_module = None
except Exception:                       # 语法未完成的半成品文件
    _taxonomy_module = None

router = APIRouter(prefix='/space', tags=['太空态势'])

KINDS = ('intel', 'rss')
OUTLINE_TITLES = ('判断', '事实', '分析', '影响', '观察点')
MIN_DOCUMENTS = 3
EVIDENCE_CHARS = 1200                    # 关键词匹配只看标题＋摘要＋正文前 1200 字
MAX_MATERIALS = 14                       # 送模型的材料条数上限

# 宽泛词：任何专题都可能出现的通用词，不能单独构成命中（"launch"命中导弹发射就是典型误收）。
BROAD_TERMS = {
    '卫星', '太空', '航天', '空间', '发射', '星座', '轨道', '太空安全', '太空能力',
    'space', 'satellite', 'launch', 'orbit', 'orbital', 'constellation', 'rocket',
    'aerospace', 'spacecraft', 'space-based', 'space domain',
}
# 太空锚词：判定「这条稿子是不是太空题材」。节点词表里有 debris / timing /
# proliferation 这类跨领域词（无人机碎片、产品节奏、核扩散都会命中），必须先用锚词
# 把非太空稿挡在门外，再做节点与关键词匹配。
ANCHOR_TERMS = (
    '卫星', '太空', '航天', '在轨', '星座', '火箭', '星链', '星盾', '空间站', '测控',
    '地面站', '发射场', '空间碎片', '轨道碎片', '反卫', '深空', '探空', '导弹预警',
    '轨道', '天基', 'GPS', 'GNSS', '导航', 'PNT', '补网', '遥感', '商业航天',
    '空间态势', '空间目标',
    'satellite', 'space', 'orbit', 'orbital', 'spacecraft', 'constellation',
    'launch vehicle', 'space-based', 'Starlink', 'SpaceX', 'NASA', 'GEO', 'LEO',
)

# 通用词：在防务稿里高频但与太空无关（maneuver 命中陆战队训练、supply chain 命中物流），
# 单独命中不构成证据，必须与专指词共现。
GENERIC_TERMS = {
    'maneuver', 'maneuvers', 'characterization', 'interference', 'replenishment', 'hack',
    'shadowing', 'supply chain', 'counterintelligence', 'vendor risk', 'component dependency',
    'personnel', 'personnel pipeline', 'training', 'space training', 'exercise', 'wargame',
    'red team', 'data fusion', 'machine learning', 'anomaly detection', 'proximity observation',
    'close approach', 'budget', 'procurement', 'acquisition', 'contract award', 'deployment',
    'integration', 'resilience', 'interoperability', 'cooperation', 'agreement', 'strategy',
    'spoofing', 'launch on demand', 'redundancy', 'mesh', 'data sharing', 'data fusion',
    '预算', '采办', '拨款', '编制', '演习', '训练', '采购', '合同', '数据共享', '抗毁',
    '太空军', '太空部队', '太空司令部', 'space force', 'space command', 'usspacecom',
    '联盟协同', 'allied cooperation', 'coalition', 'commercial space', '商业航天',
}

# 边界词：出现在仅靠关键词命中的稿件里时，说明更像消费电子/民用广播题材。
VETO_TERMS = ('卫星电视', '卫星锅', '卫星直播', '机顶盒', 'set-top box', 'satellite tv',
              'satellite dish', 'dish network', 'direct-to-home', '电视直播卫星')
# taxonomy 缺位时的域归属兜底（节点编号首字母）。taxonomy 存在时以它的 domain 字段为准。
PREFIX_DOMAIN = {'S': 'SSA', 'P': 'SPT', 'C': 'CSW', 'E': 'ENB', 'G': 'POL'}
DOMAIN_ORDER = ('SSA', 'SPT', 'CSW', 'ENB', 'POL')

STRUCTURE = ('结构：开篇一节「判断」给 3-5 句总体判断；随后四节，标题分别为「事实」「分析」'
             '「影响」「观察点」。事实一节只复述材料中的事件、装备、数量与时间；分析一节给机理与'
             '约束条件；影响一节写对作战运用、采办与地区态势的影响；观察点列 4-6 条后续需要跟踪的'
             '指标。全文 1200-1800 字，段落连贯，不用项目符号堆砌，不写媒体名与网址，'
             '不写核对标记。')


def _ol(judge, facts, analysis, impact, watch):
    """五节提纲：判断／事实／分析／影响／观察点，每节给 2-3 条要点。"""
    return [{'title': title, 'points': list(points)}
            for title, points in zip(OUTLINE_TITLES, (judge, facts, analysis, impact, watch))]


TOPICS = [
    {
        'id': 'SP-T01',
        'title': '美国天基预警与跟踪星座进展与能力边界',
        'question': ['美国导弹预警卫星的代际替换推进到哪一步，在轨规模与发射批次如何分布',
                     '跟踪层对高超声速滑翔目标的火控级跟踪能力公开到什么程度',
                     '预警链从探测到指令下达的时延由哪些环节决定，公开信息能支撑到什么精度',
                     '星座规模扩张对地面段与数据处理链的约束在哪'],
        'node_ids': ['S1.1', 'S1.2', 'S3.2', 'C1.1'],
        'keywords_zh': ['天基预警', '预警卫星', '导弹预警', '跟踪层', '传输层', '高超声速跟踪',
                        '太空发展局', '过顶持续红外', '下一代过顶持续红外', '中段跟踪',
                        '火控级跟踪', '预警星座', '红外预警'],
        'keywords_en': ['OPIR', 'Next-Gen OPIR', 'missile warning', 'tracking layer',
                        'transport layer', 'hypersonic tracking', 'missile tracking',
                        'fire control quality', 'HBTSS', 'SDA satellites', 'proliferated constellation'],
        'countries': ['美国'],
        'window_days': 120,
        'outline': _ol(
            ['预警星座已从少量大型卫星转向规模化小星座，跟踪层单星能力尚未公开验证',
             '火控级跟踪的公开证据多为项目节点与合同，缺实测精度'],
            ['卫星与批次的公开数量、发射时间、承包商与载荷类型',
             '跟踪层与传输层的分工表述、与地面指挥控制系统的接口'],
            ['小星座把单星失效风险摊薄，代价是发射与测控节奏成为新的薄弱环节',
             '火控级跟踪要求星上处理与低时延数据链同时到位，公开材料只覆盖前者'],
            ['量产后单星成本与补网节奏改变导弹预警的可用性假设',
             '对中段拦截与滑翔段拦截的支撑取决于跟踪精度而非卫星数量'],
            ['跟踪层在轨卫星数与批次间隔', '火控级跟踪精度或等效指标的公开表述',
             '发射节奏与测控资源占用的公开变化', '与拦截系统联试的公开节点']),
        'indicators': ['跟踪层在轨卫星数与年度发射批次',
                       '星座轨道面数与单面卫星数的编目复算值',
                       '火控级跟踪相关试验、联试或交付节点的公开次数',
                       '预警数据链路公开时延指标与地面段投入',
                       '单星批产成本与采购合同金额'],

    },
    {
        'id': 'SP-T02',
        'title': '商业太空态势感知的军事价值与依赖风险',
        'question': ['军方在编目、交会预警与机动判定上对商业数据的依赖达到什么程度',
                     '商业光学与雷达观测网的覆盖空域与重访周期公开到什么粒度',
                     '数据采购合同如何规定数据权属、转用限制与断供时的替代方案',
                     '商业信源集中度带来的单点失效风险如何评估'],
        'node_ids': ['S2.3', 'S3.1', 'G4.1'],
        'keywords_zh': ['商业太空态势感知', '太空域感知', '商业编目', '交会预警', '商业数据采购',
                        '轨道编目', '数据共享协议', '商业观测网', '商业雷达编目', '商业集成'],
        'keywords_en': ['commercial SSA', 'space domain awareness', 'commercial space situational',
                        'conjunction assessment', 'commercial integration', 'orbital catalog',
                        'TraCSS', 'data sharing agreement', 'LeoLabs', 'ExoAnalytic',
                        'commercial RF sensing', 'SSA data'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['商业公司已承担编目与交会筛查的常规工作，军方保留判定与发布权',
             '依赖风险集中在观测网地理分布与单一供应商合同'],
            ['合同主体、期限、数据交付物与覆盖范围的公开表述',
             '商业观测站的选址、口径与重访能力的公开数字'],
            ['光学观测受天气与日照约束，雷达编目补盲但成本高，两者叠加才形成连续覆盖',
             '数据权属与二次分发限制决定断供时的替代难度'],
            ['常规态势感知外包化后，军方的自主判定能力与技术审查能力成为关键',
             '商业信源集中会放大区域冲突期间的观测挤兑'],
            ['公开合同的数量与金额', '商业观测站在轨/地面数量变化',
             '交会预警发布的时效指标', '替代供应商与主权编目的建设进度']),
        'indicators': ['商业态势感知合同数量、金额与期限',
                       '商业观测站在轨与地面台站数量的变化',
                       '交会预警发布时效的公开表述（小时级或分钟级）',
                       '主权编目与替代供应商建设的里程碑数'],

    },
    {
        'id': 'SP-T03',
        'title': '在轨抵近侦察与共轨对抗动向',
        'question': ['地球同步轨道带内的抵近与伴飞活动由哪些平台执行、频次如何',
                     '共轨式对抗手段的公开证据停留在试验还是已具备值班能力',
                     '抵近操作与在轨服务的技术边界在哪里，如何区分',
                     '机动后的事后判定依赖哪些观测数据，公开数据的判定分辨率有多粗'],
        'node_ids': ['S1.3', 'C3.1', 'C1.2'],
        'keywords_zh': ['抵近侦察', '共轨', '在轨伴飞', '交会接近', '在轨机动', '检查器卫星',
                        '机械臂', '抵近操作', '不明机动', '轨道追逐', '在轨服务',
                        '同步轨道带', '抵近监视'],
        'keywords_en': ['rendezvous proximity', 'proximity operations', 'RPO', 'co-orbital',
                        'inspector satellite', 'on-orbit servicing', 'grappling',
                        'close approach', 'co-orbital anti-satellite', 'GEO neighborhood',
                        'uncooperative rendezvous', 'maneuver detection'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['抵近与伴飞活动集中在同步轨道带，公开证据以观测公告与商业编目复算为主',
             '共轨式对抗尚未出现公开的战时使用记录'],
            ['被观测对象的编号、轨道位置、机动时刻与相对距离的公开表述',
             '执行方的型号、在轨服务经验与既有试验记录'],
            ['共轨手段要求长时间段的轨道保持与相对导航，公开数据只能给出离散机动点',
             '在轨服务与共轨对抗共用同一套交会技术，意图判定依赖任务背景与后续动作'],
            ['同步轨道带内的高价值资产面临持续抵近压力，规避机动消耗推进剂与任务寿命',
             '商业编目公开化使抵近行为难以完全隐蔽，形成事实上的透明化'],
            ['公开抵近公告的条数与间隔', '同步轨道带内不明机动的复算命中率',
             '在轨服务任务的合同与实施进度', '共轨试验的公开试验窗口']),
        'indicators': ['抵近与伴飞事件的公开公告条数与持续天数',
                       '同步轨道带内不明机动的复算命中次数',
                       '在轨服务任务的合同与实施节点数',
                       '抵近最近距离与持续时间的编目复算值',
                       '共轨试验的公开试验窗口数'],

    },
    {
        'id': 'SP-T04',
        'title': '卫星通信抗干扰与受扰事件',
        'question': ['卫星通信受扰事件的公开记录集中在哪些频段与场景',
                     '抗干扰手段（跳波束、抗干扰天线、星上处理）进展到什么程度',
                     '干扰方的定位与归因依赖哪些技术证据，公开材料的归因强度如何',
                     '商用星座在冲突中的抗扰表现对军用采购有什么含义'],
        'node_ids': ['P1.2', 'C2.1'],
        'keywords_zh': ['卫星通信', '抗干扰', '上行干扰', '频段压制', '通信卫星', '跳波束',
                        '抗干扰天线', '转发器', '卫星终端干扰', '通信干扰'],
        'keywords_en': ['SATCOM', 'satellite communications', 'satcom jamming', 'uplink jamming',
                        'anti-jam', 'frequency jamming', 'Ka-band', 'spot beam',
                        'transponder', 'electronic warfare', 'interference event',
                        'frequency hopping'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['受扰事件多发生在区域冲突的高强度时段，公开材料以使用方通报为主',
             '抗干扰能力的公开证据集中在体系设计层面，缺实测数据'],
            ['受扰时间、频段、覆盖区域与影响时长的公开描述',
             '抗干扰载荷与终端的型号、批量与交付节点'],
            ['上行干扰需要地理上接近地面终端，压制效果随天线口径与功率密度变化',
             '星上处理与跳波束把干扰规避从链路层推到波束调度层，代价是星上算力与功耗'],
            ['通信可用性下降直接压缩无人机与精确制导弹药的使用窗口',
             '商用星座的抗扰表现改变军方对备份链路的采购偏好'],
            ['公开受扰事件条数与地域分布', '抗干扰载荷的交付批次',
             '跳波束与星上处理的公开技术指标', '备份链路的合同数量']),
        'indicators': ['受扰事件的公开条数与影响时长',
                       '抗干扰载荷与终端的交付批次、数量',
                       '跳波束与星上处理的公开技术指标',
                       '备份链路与星座互操作合同数量'],

    },
    {
        'id': 'SP-T05',
        'title': '卫星导航干扰欺骗对精确打击与民用航空的影响',
        'question': ['导航干扰与欺骗事件的公开记录分布在哪些空域与时段',
                     '欺骗攻击的技术门槛与可观测特征，公开材料能给到什么程度',
                     '军用导航在卫星信号失效时的备份手段进展如何',
                     '民航与海事对导航异常的处置流程变化'],
        'node_ids': ['C2.2', 'P1.2'],
        'keywords_zh': ['卫星导航', '导航干扰', '定位欺骗', '导航战', '授时', '航空导航',
                        '惯性导航', '导航异常', '信号欺骗', '定位异常'],
        'keywords_en': ['GNSS', 'GPS jamming', 'GPS spoofing', 'spoofing', 'navigation warfare',
                        'PNT', 'Galileo', 'BeiDou', 'GLONASS', 'aviation navigation',
                        'alternative PNT', 'timing', 'navigation interference'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['导航干扰事件数量远多于欺骗事件，欺骗的公开证据多为航班与船舶轨迹异常',
             '军用备份导航的公开进展停留在项目与试验层面'],
            ['事件发生的时间、空域、受影响航班或船舶的数量与处置结果',
             '干扰源定位的技术手段与公开归因表述'],
            ['宽带压制干扰的作用半径随功率与天线增益变化，欺骗需要与真实信号同步的伪码',
             '惯性与天文等备份手段的精度随时间漂移，短时遮蔽可容忍、长时失效不可'],
            ['精确打击对卫星导航的依赖集中在末段修正，长时间失效会退化到中段精度',
             '民航与海事已把导航异常纳入常态告警，运行成本向承运方转移'],
            ['导航异常告警条数与空域分布', '欺骗事件的轨迹异常复算数量',
             '备份导航项目试验节点', '民航处置流程修订的公开记录']),
        'indicators': ['导航异常告警条数与空域分布',
                       '欺骗事件的轨迹异常复算数量',
                       '备份导航（惯性、地基、天文）试验节点数',
                       '民航与海事处置流程修订次数'],

    },
    {
        'id': 'SP-T06',
        'title': '太空网络攻击与地面段安全',
        'question': ['针对卫星运营与地面段的攻击事件公开到什么粒度',
                     '地面段（测控站、运控中心、终端）的脆弱环节集中在哪一层',
                     '太空网络作战的组织归属与授权链条有哪些公开表述',
                     '攻击后的恢复时间与业务中断规模如何被披露'],
        'node_ids': ['C2.4', 'P3.1', 'P3.2'],
        'keywords_zh': ['太空网络', '地面段', '测控站', '地面站', '卫星终端', '运控中心',
                        '卫星黑客', '终端漏洞', '载荷控制', '通信链路加密', '卫星网络攻击'],
        'keywords_en': ['space cyber', 'ground segment', 'satellite ground station', 'TT&C',
                        'terminal vulnerability', 'satellite hacking', 'ground system',
                        'network attack', 'Viasat', 'AcidRain', 'payload control',
                        'satellite operator breach'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['公开证据以运营方公告与厂商补丁通告为主，作战归属很少直接披露',
             '地面段是攻击面最集中的部分，终端固件与运维通道是常见入口'],
            ['事件时间、受影响业务范围、恢复时长与官方表述的公开记录',
             '终端型号、固件版本与补丁发布的时间线'],
            ['地面段与互联网相连，攻击者无需接触太空即可达成效果，门槛低于动能手段',
             '卫星平台的在轨重编程能力有限，多数攻击效果来自业务中断而非在轨控制'],
            ['业务中断的连带影响覆盖军事通信、民航与应急通信，恢复依赖现场更换终端',
             '供应链补丁节奏决定同类攻击的复发概率'],
            ['公开攻击事件与补丁通告条数', '终端固件更新的公开时间差',
             '地面段安全标准与认证要求的变化', '运营方演练与红队活动的公开记录']),
        'indicators': ['攻击事件与补丁通告条数',
                       '受影响业务范围条目数与恢复时长',
                       '终端固件从披露到更新的滞后天数',
                       '地面段安全标准与认证要求的变化条数'],

    },
    {
        'id': 'SP-T07',
        'title': '星座韧性与快速补网能力',
        'question': ['规模化星座的补网节奏由哪些环节决定，公开数据能支撑到什么结论',
                     '响应式发射的合同与流程把准备周期压缩到什么程度',
                     '在轨备份与地面备件的配比如何公开表述',
                     '星座韧性的评价指标是否有公开口径'],
        'node_ids': ['P2.1', 'P2.2', 'E1.2'],
        'keywords_zh': ['星座韧性', '快速补网', '快速发射', '响应式发射', '备用星', '在轨备份',
                        '分布式星座', '抗毁性', '发射节奏', '补星', '一箭多星', '批量生产'],
        'keywords_en': ['constellation resilience', 'rapid replenishment', 'responsive launch',
                        'tactically responsive space', 'spare satellite', 'on-orbit spare',
                        'proliferated architecture', 'launch cadence', 'reconstitution',
                        'rideshare', 'mass production satellite'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['补网能力已从单星备份转到批量生产加高频发射，瓶颈落在整备与测控',
             '响应式发射的公开证据多为合同与演练，实际压缩幅度没有统一口径'],
            ['发射次数、批量卫星数量、单星生产周期与合同节点的公开数字',
             '响应式发射任务的准备周期与载荷适配说明'],
            ['批量生产把单星成本压低，但发射工位与测控通道成为新的稀缺资源',
             '在轨备份要求轨道面预留与推进剂余量，与寿命管理冲突'],
            ['补网速度决定星座在受扰后恢复覆盖的时间，直接影响战术可用性',
             '商业发射能力被纳入军事备份后，采购关系从项目转向服务'],
            ['月均发射次数与批量卫星数量', '响应式发射任务准备周期的公开表述',
             '在轨备份星占比', '测控通道与地面站扩容进度']),
        'indicators': ['月均发射次数与单次批量卫星数',
                       '响应式发射任务的准备周期（天）',
                       '在轨备份星占比与推进剂余量的公开表述',
                       '测控通道与地面站扩容节点数'],

    },
    {
        'id': 'SP-T08',
        'title': '反卫试验与碎片环境治理',
        'question': ['反卫试验与在轨解体事件的公开记录如何分布',
                     '碎片治理的规则进展与主要国家的立场差异在哪',
                     '碎片减缓要求对星座部署节奏的实际约束',
                     '碰撞预警与规避机动的公开数据质量'],
        'node_ids': ['C1.3', 'S4.2', 'G2.2'],
        'keywords_zh': ['反卫星', '直升式反卫', '动能拦截', '空间碎片', '碎片', '碰撞风险',
                        '解体事件', '碎片减缓', '碎片治理', '主动移除', '轨道碎片',
                        '长期可持续', '碰撞预警'],
        'keywords_en': ['ASAT', 'direct ascent', 'kinetic kill', 'space debris', 'debris',
                        'conjunction', 'breakup event', 'debris mitigation',
                        'active debris removal', 'orbital debris', 'long-term sustainability',
                        'collision avoidance'],
        'countries': [],
        'window_days': 180,
        'outline': _ol(
            ['反卫试验频次下降但解体事件仍在累积碎片，治理规则停在自愿承诺层面',
             '碎片治理的约束力取决于主要航天国家的执行而非文本'],
            ['试验与解体事件的时间、高度、产生的可编目碎片数量',
             '治理议程的会议节点、提案方与表态内容'],
            ['低轨碎片密度上升使规避机动次数增加，推进剂消耗改变寿命预期',
             '减缓规则对批量星座的约束集中在离轨时限与失效概率'],
            ['碎片环境恶化抬高所有在轨资产的风险成本，军事与民用同受影响',
             '主动移除的商业化程度决定治理能否从规则走向作业'],
            ['公开解体事件与碎片增量', '规避机动次数的公开统计',
             '治理提案与承诺的签署方数量', '主动移除任务的合同与实施进度']),
        'indicators': ['解体事件数与可编目碎片增量',
                       '规避机动次数的公开统计',
                       '治理提案的签署方数量',
                       '主动移除任务的合同与实施节点数',
                       '减缓要求（离轨时限）的执行口径变化'],

    },
    {
        'id': 'SP-T09',
        'title': '太空态势数据共享与联盟协同',
        'question': ['联盟内的态势数据共享推进到什么程度，接口与权限如何设计',
                     '多国太空演习的科目设置反映什么协同深度',
                     '共享数据的分级与保密边界在哪里',
                     '商业数据在联盟共享中的角色'],
        'node_ids': ['S3.1', 'G4.1', 'G2.2'],
        'keywords_zh': ['态势数据共享', '联盟协同', '太空伙伴关系', '联合编目', '多国演习',
                        '太空联盟', '信息共享协议', '联合太空作战', '数据共享'],
        'keywords_en': ['data sharing', 'space partnership', 'SSA sharing',
                        'combined space operations', 'CSpO', 'coalition',
                        'shared catalog', 'allied SSA', 'space exercise',
                        'Operation Olympic Defender', 'space cooperation agreement'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['共享以编目数据为主，涉及能力参数与意图判定的部分仍留在国家级',
             '多国演习把共享流程从文本推进到操作层'],
            ['共享协议签署方、数据类别与接口规范的公开内容',
             '演习时间、参演国、科目与公开总结'],
            ['编目共享的技术前提是统一的时间基准与轨道模型，接口标准化决定共享效率',
             '分级共享在联盟内部形成信息差，影响协同决策的一致性'],
            ['共享扩大预警覆盖但增加数据泄露与误判的传导路径',
             '商业数据进入联盟共享后，出口管制与再分发限制成为新的摩擦点'],
            ['共享协议签署方数量', '联合演习的科目与频次',
             '共享编目的目标数量与在轨对象覆盖', '商业数据分发的许可条款变化']),
        'indicators': ['共享协议签署方数量',
                       '联合演习的频次与科目数',
                       '共享编目对象数量与更新频率',
                       '商业数据再分发许可条款的变化条数'],

    },
    {
        'id': 'SP-T10',
        'title': '太空军力编制与预算走向',
        'question': ['太空军种的组织架构调整与人员规模如何变化',
                     '预算投向从平台采购向哪些方向倾斜',
                     '采办流程改革对项目周期的实际影响',
                     '国会审议中的争议点集中在哪些项目'],
        'node_ids': ['G1.1', 'G1.2', 'G3.1'],
        'keywords_zh': ['太空军', '编制', '预算', '采办', '太空司令部', '军费', '拨款',
                        '组织架构', '人员编制', '太空国民警卫队', '授权法案'],
        'keywords_en': ['Space Force', 'budget', 'appropriations', 'acquisition',
                        'Space Command', 'USSPACECOM', 'force design', 'personnel',
                        'authorization act', 'fiscal year', 'program funding', 'space budget'],
        'countries': ['美国'],
        'window_days': 180,
        'outline': _ol(
            ['预算总额继续向态势感知与韧性通信倾斜，平台大项目增速放缓',
             '编制扩张受人员招募与专业培训周期约束'],
            ['预算文件中的项目金额、增减幅度与审议结论',
             '组织调整的编制数、驻地与指挥关系'],
            ['采办改革把部分项目转入快速通道，代价是监督与需求稳定性',
             '人员结构决定运维与作战岗位的配比，短期内难以随预算同步扩张'],
            ['预算投向变化决定未来五年的能力结构，态势感知优先意味着防护与反制延后',
             '国会争议点往往集中在超支项目，影响后续批次'],
            ['年度预算请求与最终拨款差额', '采办项目里程碑的公开变动',
             '人员编制与招募完成率', '国会审议中的调整项目数量']),
        'indicators': ['年度预算请求与最终拨款的差额',
                       '采办项目里程碑变动数量',
                       '人员编制与招募完成率',
                       '国会审议中调整的项目数',
                       '天军预算占国防预算的比重'],

    },
    {
        'id': 'SP-T11',
        'title': '商业航天与军事需求耦合',
        'question': ['军方采购商业航天服务的品类与规模如何变化',
                     '商业公司在军事任务中的角色从供应商向什么方向演进',
                     '合同结构（服务采购、订阅、应急征用）的差异与约束',
                     '商业能力被纳入作战计划后暴露的脆弱性'],
        'node_ids': ['E2.1', 'E2.2', 'E2.3', 'G3.2'],
        'keywords_zh': ['商业航天', '军方采购', '商业发射', '商业卫星服务', '合同授予',
                        '商业遥感', '在轨服务合同', '军方客户', '商业服务采购', '航天产业'],
        'keywords_en': ['commercial space', 'defense contract', 'military customer',
                        'commercial launch', 'commercial imagery', 'contract award',
                        'commercial services', 'Space Force contract', 'Rocket Cargo',
                        'commercial reserve', 'commercial satellite', 'procurement'],
        'countries': [],
        'window_days': 120,
        'outline': _ol(
            ['采购重心从买平台转向买服务，合同期限与响应条款成为关键变量',
             '商业公司在任务规划中的参与深度超过传统供应商'],
            ['合同金额、期限、交付物与履约主体的公开信息',
             '公司融资、产能扩张与订单积压的公开数字'],
            ['服务采购把可用性风险转移给承包商，但战时优先级仍需合同条款保障',
             '商业公司的产能与发射节奏受资本市场约束，与军事需求节奏不同步'],
            ['耦合加深使商业公司成为冲突中的显性目标，保险与出口管制随之收紧',
             '军方获得弹性产能的同时失去部分技术控制权'],
            ['公开合同数量与金额', '服务采购占航天预算比重',
             '商业公司军事订单占比', '应急征用与优先权条款的公开表述']),
        'indicators': ['公开合同数量与金额',
                       '服务采购占航天预算比重',
                       '商业公司军事订单占营收比',
                       '应急征用与优先权条款出现次数',
                       '军事载荷占商业发射次数的比重'],

    },
    {
        'id': 'SP-T12',
        'title': '主要国家太空防护体系建设公开信息评估',
        'question': ['各主要国家太空防护的公开表述在防护层级上如何分布',
                     '防护手段的公开证据强度差异体现在哪里',
                     '体系建设与组织调整的先后关系',
                     '公开信息能支撑到什么程度的横向比较'],
        'node_ids': ['P1', 'P2', 'P3'],
        'keywords_zh': ['太空防护', '太空安全', '防护体系', '太空战略', '太空条令', '太空部队',
                        '太空威慑', '太空作战', '太空军演', '太空政策', '抗毁', '太空司令部'],
        'keywords_en': ['space protection', 'space security', 'space strategy', 'space doctrine',
                        'counterspace', 'space deterrence', 'space defense', 'space force',
                        'resilience', 'space operations', 'orbital warfare', 'space policy'],
        'countries': [],
        'window_days': 180,
        'outline': _ol(
            ['防护体系建设的公开信息集中在组织、条令与演习，能力细节披露有限',
             '各国披露强度的差异本身构成比较研究的偏差来源'],
            ['组织架构调整、条令文件发布与演习科目',
             '防护相关项目的公开名称、预算与承包商'],
            ['防护分被动（分散、加固、冗余）与主动（机动、规避、反制），公开证据后者更少',
             '体系建设的顺序受威胁判断与工业基础制约，横向比较需按同一层级对齐'],
            ['防护体系成熟度决定危机中的可用性，公开信息只能给出趋势而非结论',
             '组织调整先于能力形成，存在明显的时滞'],
            ['条令与战略文件发布数量', '防护类项目的预算占比',
             '演习频次与科目覆盖', '分散化与冗余设计的公开表述']),
        'indicators': ['条令与战略文件发布数量',
                       '防护类项目占航天预算比重',
                       '演习频次与科目覆盖数',
                       '分散化与冗余设计的公开表述条数',
                       '参与建设的国家与机构数量'],

    },
]

TOPIC_INDEX = {topic['id']: topic for topic in TOPICS}


# ------------------------------------------------------------------ taxonomy 适配

def _as_list(value):
    if isinstance(value, (list, tuple)):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        return [x.strip() for x in re.split(r'[,，;；/|\s]+', value) if x.strip()]
    return []


def _dict_rows(raw, code_keys=('code', 'id', 'key')):
    """DOMAINS/NODES 可能是 dict（code→条目）或 list（条目自带 code），统一成 list[dict]。"""
    rows = []
    if isinstance(raw, dict):
        for key, value in raw.items():
            row = dict(value) if isinstance(value, dict) else {'name': str(value)}
            for code_key in code_keys:
                row.setdefault(code_key, key)
            rows.append(row)
    elif isinstance(raw, (list, tuple)):
        for value in raw:
            if isinstance(value, dict):
                rows.append(dict(value))
    return rows


def _taxonomy():
    """归一后的域/节点视图；taxonomy 缺失时全部为空，调用方按节点编号兜底。"""
    module = _taxonomy_module
    if module is None:
        return {'domains': [], 'nodes': [], 'domain_of': {}, 'name_of': {}, 'keywords': {}}
    try:
        domains = []
        for row in _dict_rows(getattr(module, 'DOMAINS', None)):
            code = str(row.get('code') or '').strip()
            if code:
                domains.append({'code': code, 'name': str(row.get('name') or code).strip(),
                                'description': str(row.get('description') or '').strip()})
        nodes = []
        for row in _dict_rows(getattr(module, 'NODES', None), ('id', 'code', 'key')):
            ident = str(row.get('id') or '').strip()
            if not ident:
                continue
            nodes.append({
                'id': ident,
                'domain': str(row.get('domain') or '').strip(),
                'level2': str(row.get('level2') or '').strip(),
                'name': str(row.get('name') or ident).strip(),
                'boundary': str(row.get('boundary') or '').strip(),
                'keywords_zh': _as_list(row.get('keywords_zh')),
                'keywords_en': _as_list(row.get('keywords_en')),
                'systems': _as_list(row.get('systems')),
                'intel_types': _as_list(row.get('intel_types')),
                'confusions': _as_list(row.get('confusions')),
            })
    except Exception:                       # 半成品 taxonomy：宁可退化也不能连带本模块不可用
        return {'domains': [], 'nodes': [], 'domain_of': {}, 'name_of': {}, 'keywords': {}}
    return {
        'domains': domains,
        'nodes': nodes,
        'domain_of': {node['id']: node['domain'] for node in nodes if node['domain']},
        'name_of': {node['id']: node['name'] for node in nodes},
        'keywords': {node['id']: node['keywords_zh'] + node['keywords_en'] for node in nodes},
    }


def _node_name(node_id):
    return _taxonomy()['name_of'].get(node_id) or node_id


def _node_domain(node_id):
    node_id = str(node_id or '')
    known = _taxonomy()['domain_of'].get(node_id)
    if known:
        return known
    return PREFIX_DOMAIN.get(node_id[:1].upper(), '') if node_id else ''


def _domain_name(code):
    for row in _taxonomy()['domains']:
        if row['code'] == code:
            return row['name']
    return code


def _node_keywords(node_ids):
    table = _taxonomy()['keywords']
    words = []
    for node_id in node_ids:
        words += table.get(node_id, [])
    return words


def _topic_index(value):
    """topic_id 或 topic 字典 → topic 字典；未知编号抛 ValueError（主程序按 422 处理）。"""
    if isinstance(value, dict):
        ident = str(value.get('id') or '')
        if ident in TOPIC_INDEX:
            return TOPIC_INDEX[ident]
        raise ValueError('未知专题编号')
    topic = TOPIC_INDEX.get(str(value or '').strip())
    if topic is None:
        raise ValueError('未知专题编号：' + str(value))
    return topic


def _topic_domains(topic):
    return {_node_domain(node_id) for node_id in topic['node_ids']} - {''}


def _topic_words(topic):
    """专题词表 = 专题中英关键词 + 节点词表；去重保序，过短的词丢弃避免误命中。"""
    words = list(topic['keywords_zh']) + list(topic['keywords_en']) + _node_keywords(topic['node_ids'])
    seen, kept = set(), []
    for word in words:
        word = str(word or '').strip()
        if len(word) < 2 or word.casefold() in seen:
            continue
        seen.add(word.casefold())
        kept.append(word)
    return kept


def _outline(topic):
    return [{'title': str(section.get('title') or ''), 'points': _as_list(section.get('points'))}
            for section in topic.get('outline') or []]


# ------------------------------------------------------------------ 取证

def _to_time(value):
    text = str(value or '').strip()
    if not text:
        return None
    text = text[:-1] + '+00:00' if text.endswith(('Z', 'z')) else text
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d', '%Y/%m/%d'):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        else:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _meta(value):
    try:
        data = json.loads(value or '{}')
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _text(value):
    return str(value or '').strip()


def _countries(doc):
    names = _as_list(doc.get('meta_countries'))
    if not names:
        names = _as_list(doc['meta'].get('countries'))
    found = intel_geo.countries(doc['title'] + ' ' + doc['text'])
    return list(dict.fromkeys(names + found))


_SCAN_CACHE = {}
_SCAN_TTL = 60.0


def _scan(project_id, chars=EVIDENCE_CHARS):
    """一次取出项目的 intel/rss 文档，解析 metadata 与匹配用文本（按入库时间倒序）。"""
    sql = ('SELECT d.id id,d.title title,d.url url,d.kind kind,d.created_at created_at,'
           'v.content content,v.metadata metadata FROM documents d JOIN document_versions v ON '
           'v.id=COALESCE(d.current_version_id,(SELECT id FROM document_versions '
           'WHERE document_id=d.id ORDER BY rowid DESC LIMIT 1)) '
           'WHERE d.kind IN (?,?)')
    args = list(KINDS)
    if project_id:
        sql += ' AND d.project_id=?'
        args.append(project_id)
    cache_key = (str(getattr(core, 'DB', '')), project_id or '', chars)
    cached = _SCAN_CACHE.get(cache_key)
    if cached and time.time() - cached[0] < _SCAN_TTL:
        return cached[1]
    docs = []
    for row in core.rows(sql + ' ORDER BY d.created_at DESC', tuple(args)):
        meta = _meta(row['metadata'])
        title = _text(meta.get('title_zh')) or _text(row['title'])
        summary = _text(meta.get('desc_zh')) or _text(meta.get('summary')) or _text(meta.get('source_summary'))
        content = _text(row['content'])
        docs.append({
            'id': row['id'],
            'title': title,
            'title_raw': _text(row['title']),
            'url': _text(row['url']) or _text(meta.get('original_url')),
            'kind': row['kind'],
            'created_at': _text(row['created_at']),
            'summary': summary[:400],
            'text': ' '.join([_text(row['title']), title, summary, content[:chars]]),
            'space_domain': _text(meta.get('space_domain')).upper(),
            'space_nodes': _as_list(meta.get('space_nodes')),
            'meta': meta,
            'source': _text(meta.get('source')) or _text(meta.get('platform')),
            'published': _text(meta.get('published_at')),
            'ts': _to_time(meta.get('published_at')) or _to_time(row['created_at']),
        })
    _SCAN_CACHE[cache_key] = (time.time(), docs)
    return docs


def _broad(word):
    return word.casefold() in BROAD_TERMS


_WORD_PATTERN = {}


def _latin(word):
    return all(ord(char) < 128 for char in word)


def _word_in(text_low, word):
    """拉丁词按词边界匹配（RPO 不能命中 corporate），中日韩词按子串匹配。"""
    key = word.casefold()
    if not _latin(key):
        return key in text_low
    pattern = _WORD_PATTERN.get(key)
    if pattern is None:
        pattern = re.compile(r'(?<![0-9a-z])' + re.escape(key) + r'(?![0-9a-z])')
        _WORD_PATTERN[key] = pattern
    return bool(pattern.search(text_low))


_HIT_PATTERNS = {}


def _hit_bundle(words):
    """把一批词编译成一个 alternation：整篇正文逐词做子串比对太慢，一次扫描取全部命中。"""
    key = tuple(words)
    cached = _HIT_PATTERNS.get(key)
    if cached is not None:
        return cached
    entries = []
    for word in sorted(words, key=len, reverse=True):
        token = word.casefold()
        part = (r'(?<![0-9a-z])' + re.escape(token) + r'(?![0-9a-z])'
                if _latin(token) else re.escape(token))
        entries.append((token, word, part))
    if entries:
        pattern = re.compile('|'.join('(?:%s)' % part for _, _, part in entries), re.IGNORECASE)
    else:
        pattern = None
    original = {token: word for token, word, _ in entries}
    cached = (pattern, original)
    _HIT_PATTERNS[key] = cached
    return cached


def _hit_words(text, words):
    """命中词去掉被更长命中词包含的短词（"干扰" 被 "抗干扰" 吸收），避免同源词重复计分。"""
    low = text.casefold()
    pattern, original = _hit_bundle(words)
    found = []
    if pattern is not None:
        seen = set()
        for match in pattern.finditer(low):
            word = original.get(match.group(0).casefold())
            if word and word not in seen:
                seen.add(word)
                found.append(word)
    kept = []
    for word in sorted(found, key=len, reverse=True):
        if any(word.casefold() in other.casefold() for other in kept):
            continue
        kept.append(word)
    order = {word: index for index, word in enumerate(words)}
    return sorted(kept, key=lambda word: order.get(word, 0))


def _expand_nodes(wanted):
    """专题节点可能是前缀式（如 P1 覆盖 P1.1/P1.2），补全成 taxonomy 的实节点。"""
    table = _taxonomy()['keywords']
    ids = []
    for node_id in wanted:
        ids.append(node_id)
        if node_id in table:
            continue
        ids += [full for full in table if full.startswith(node_id + '.')]
    return list(dict.fromkeys(ids))


def _tag_hits(wanted, doc_nodes):
    """文档节点与专题节点的交集：允许专题给前缀（P1 命中 P1.2），返回文档侧的具体编号。"""
    hits = []
    for doc_node in doc_nodes:
        if any(doc_node == node_id or doc_node.startswith(node_id + '.') for node_id in wanted):
            hits.append(doc_node)
    return hits


def _match(doc, topic, words=None):
    """返回命中信息；节点优先（节点交集，或只有域时按域），无标签时回退关键词。"""
    wanted = list(topic['node_ids'])
    doc_nodes = list(doc['space_nodes'])
    tagged = _tag_hits(wanted, doc_nodes)
    domain = doc['space_domain']
    if not tagged and not doc_nodes and domain and domain in _topic_domains(topic):
        # 只有域标签、没有节点时才按域对齐，否则任一 SSA 稿都会漏进所有含 SSA 节点的专题。
        tagged = [node_id for node_id in wanted if _node_domain(node_id) == domain]
    words = _topic_words(topic) if words is None else words
    hits = [word for word in _hit_words(doc['text'], words) if not _broad(word)]
    specific = [word for word in hits if word.casefold() not in GENERIC_TERMS]
    if not tagged and not specific:
        # 只有通用词（maneuver、supply chain 一类）不算命中，避免陆战队训练稿混进太空专题。
        return None
    if not tagged:
        # 无标签稿件：专指词必须出现在标题或摘要里。仅正文提及（坦克稿复述卫星通信干扰）
        # 会把弱相关条目塞进证据清单，实测这类占 T04 证据的四成。
        head = (doc['title'] + ' ' + doc['summary']).casefold()
        if not any(word.casefold() in head for word in specific):
            return None
    if not tagged and not _anchored(doc) and len(specific) < 2:
        # 无标签、无锚词、又只有一个专指词：debris / timing / electronic warfare 这类跨领域
        # 命中一律不收。两个以上专指词共现时放宽（如 GPS jamming + GNSS spoofing 同时出现）。
        return None
    labelled = bool(tagged)
    if not tagged:
        # 无标签条目按节点词表反推节点，让节点分布不至于全空；basis 仍记 keyword 以示来源。
        table = _taxonomy()['keywords']
        tagged = [node_id for node_id in _expand_nodes(wanted)
                  if any(_hit_words(doc['text'], table.get(node_id, [])))]
    if not labelled and len(hits) < 2:
        low = doc['text'].casefold()
        if any(term.casefold() in low for term in VETO_TERMS):
            return None
    title_low = doc['title'].casefold()
    title_hits = [word for word in hits if word.casefold() in title_low]
    return {
        'matched_nodes': tagged,
        'matched_keywords': hits[:12],
        'basis': 'node' if labelled else 'keyword',
        'score': 3 * len(tagged) + 2 * len(title_hits) + len(hits),
    }


_PATTERN_CACHE = {}


def _pattern(words, key, skip_generic=True, skip_broad=True):
    """把词表编译成一个正则：整批文档逐条做 250 次子串比对太慢，一次扫描即可。

    锚词表是「题材判定」用的，宽泛词（卫星、太空、space）正是它的主力，故 skip_broad=False。
    """
    cached = _PATTERN_CACHE.get(key)
    if cached is None:
        terms = [word for word in words if not (skip_broad and _broad(word))
                 and not (skip_generic and word.casefold() in GENERIC_TERMS)]
        parts = []
        for term in sorted(terms, key=len, reverse=True):
            escaped = re.escape(term)
            parts.append(r'(?<![0-9a-z])' + escaped + r'(?![0-9a-z])'
                         if _latin(term) else escaped)
        cached = re.compile('(?:' + '|'.join(parts) + ')' if parts else '(?!)', re.IGNORECASE)
        _PATTERN_CACHE[key] = cached
    return cached


def _topic_pattern(topic):
    return _pattern(_topic_words(topic), 'topic:' + topic['id'])


def _space_pattern():
    return _pattern(_SPACE_WORDS, 'space')


def _anchor_pattern():
    return _pattern(list(ANCHOR_TERMS), 'anchor', skip_generic=False, skip_broad=False)


def _anchored(doc):
    """太空锚词命中即认为题材属于太空；与节点词表的匹配分开判。"""
    return bool(_anchor_pattern().search(doc['text']))


def _is_space(doc):
    if doc['space_domain'] or doc['space_nodes']:
        return True
    return _anchored(doc)


def _space_words():
    words = []
    for topic in TOPICS:
        words += _topic_words(topic)
    seen, kept = set(), []
    for word in words:
        key = word.casefold()
        if key in seen:
            continue
        seen.add(key)
        kept.append(word)
    return kept


_SPACE_WORDS = _space_words()


def resolve_evidence(project_id, topic, limit=50):
    """专题证据：节点优先、关键词兜底，按国家与时间窗过滤，发布时间倒序。"""
    topic = _topic_index(topic)
    limit = max(1, min(int(limit or 50), 500))
    window = max(1, int(topic.get('window_days') or 120))
    cutoff = datetime.now(timezone.utc) - timedelta(days=window)
    wanted_countries = set(topic.get('countries') or [])
    words = _topic_words(topic)
    pattern = _topic_pattern(topic)
    items = []
    for doc in _scan(project_id):
        if doc['ts'] is not None and doc['ts'] < cutoff:
            continue
        if not (doc['space_nodes'] or doc['space_domain'] or pattern.search(doc['text'])):
            continue
        hit = _match(doc, topic, words)
        if hit is None:
            continue
        countries = _countries(doc)
        if wanted_countries and not wanted_countries & set(countries):
            continue
        items.append({
            'document_id': doc['id'],
            'title': doc['title'],
            'source': doc['source'],
            'published': doc['published'],
            'space_domain': doc['space_domain'],
            'space_nodes': doc['space_nodes'],
            'summary': doc['summary'],
            'url': doc['url'],
            'countries': countries,
            'matched_nodes': hit['matched_nodes'],
            'matched_keywords': hit['matched_keywords'],
            'basis': hit['basis'],
            'score': hit['score'],
        })
    items.sort(key=lambda item: (item['published'] or '', item['score']), reverse=True)
    return items[:limit]


def _counts(items):
    """证据分布：按节点（taxonomy 名称，缺失用编号）、国家（元数据与标题词）、月份。"""
    by_node, by_country, by_month = {}, {}, {}
    for item in items:
        nodes = _as_list(item.get('space_nodes')) or _as_list(item.get('matched_nodes'))
        for node_id in nodes:
            name = _node_name(node_id)
            by_node[name] = by_node.get(name, 0) + 1
        for country in _as_list(item.get('countries')) or intel_geo.countries(
                _text(item.get('title')) + ' ' + _text(item.get('summary'))):
            by_country[country] = by_country.get(country, 0) + 1
        stamp = _text(item.get('published')) or _text(item.get('generated_at'))
        if len(stamp) >= 7:
            by_month[stamp[:7]] = by_month.get(stamp[:7], 0) + 1
    rank = lambda table: dict(sorted(table.items(), key=lambda kv: (-kv[1], kv[0])))
    return {'total': len(items), 'by_node': rank(by_node),
            'by_country': rank(by_country), 'by_month': rank(by_month)}


# ------------------------------------------------------------------ 成稿

def _materials(items):
    lines = []
    for index, item in enumerate(items[:MAX_MATERIALS], 1):
        lines.append('%d. %s（%s）\n要点：%s\n材料：%s'
                     % (index, item['title'], _text(item['published'])[:10] or '—',
                        item['summary'] or '—', _text(item['summary'])[:700] or '—'))
    return '\n\n'.join(lines)


def _ask(topic, items):
    questions = '\n'.join('（%d）%s' % (index, text)
                          for index, text in enumerate(topic['question'], 1))
    messages = [
        {'role': 'system', 'content': report_autogen.SYSTEM},
        {'role': 'user', 'content':
            '专题：' + topic['title'] + '\n研判问题：\n' + questions
            + '\n\n可用材料（共 %d 条）：\n' % len(items) + _materials(items)
            + '\n\n' + STRUCTURE + '\n只输出研判正文 Markdown，不要重复标题，不要附注与来源列表。'},
    ]
    text, meta = model_gateway.chat(messages, max_tokens=7000)
    return _text(text), _text((meta or {}).get('model'))


def _bar(count, total, width=12):
    return '#' * max(0, min(width, round(count * width / total))) if total else ''


def _distribution(counts):
    lines, total = [], counts['total'] or 1
    for label, table in (('节点', counts['by_node']), ('国家', counts['by_country']),
                         ('月份', counts['by_month'])):
        if not table:
            lines.append('- %s：本批证据未给出可用分布' % label)
            continue
        head = list(table.items())[:8]
        parts = ['%s %d 条（%.0f%%）%s' % (name, count, count * 100 / total, _bar(count, total))
                 for name, count in head]
        if len(table) > len(head):
            parts.append('其余 %d 项合并计 %d 条' % (len(table) - len(head),
                                                sum(count for _, count in list(table.items())[8:])))
        lines.append('- %s：%s' % (label, '；'.join(parts)))
    return '\n'.join(lines)


def _gaps(topic, items, counts):
    """待跟踪缺口：按证据缺口生成，不掺判断结论。"""
    gaps = []
    nodes = set(counts['by_node'])
    missing = [node_id for node_id in topic['node_ids']
               if _node_name(node_id) not in nodes]
    if missing:
        gaps.append('节点缺口：%s 在本批证据中没有落点，需补采对应领域的条目'
                    % '、'.join('%s（%s）' % (_node_name(node_id), node_id) for node_id in missing))
    countries = set(counts['by_country'])
    if topic.get('countries'):
        lacking = [name for name in topic['countries'] if name not in countries]
        if lacking:
            gaps.append('国家缺口：%s 无命中条目，专题在该国范围内的判断缺依据' % '、'.join(lacking))
    labelled = sum(1 for item in items if item.get('space_nodes'))
    gaps.append('标签覆盖：%d 条证据中仅 %d 条带 space_nodes 标签，其余靠关键词命中，'
                '机构名与人名同形词可能误收' % (len(items), labelled))
    if len(items) < 8:
        gaps.append('样本量：%d 条，低于单月多源交叉的最低要求，结论只宜作方向性参考' % len(items))
    gaps.append('时间覆盖：证据集中在 %s 个月份，缺连续时间序列，趋势判断需等下一批入库'
                % len(counts['by_month'] or {'—': 0}))
    return gaps


def _evidence_body(topic, items, counts, note='', advice=None):
    """证据卡正文：判断口径 → 证据分布 → 五节提纲骨架 → 观察指标 → 待跟踪缺口。"""
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    head = ['# %s · 证据卡（%s）' % (topic['title'], today), '',
            '产出模式：证据卡（model 不可用或未配置）。本节只汇总已入库公开情报的计数与清单，'
            '判断文字留待模型成稿环节补齐，不在此处生成。', '',
            '## 一、判断口径', '',
            '专题编号 %s，节点 %s，时间窗 %d 天，命中 %d 条。节点命中优先于关键词命中：'
            '带 space_domain／space_nodes 标签的条目按域与节点归位，无标签条目按节点词表与'
            '专题词表匹配，宽泛词（卫星、太空、launch 一类）不单独构成命中。'
            % (topic['id'], '、'.join(topic['node_ids']), int(topic['window_days']),
               len(items)), '']
    if note:
        head += ['产出说明：' + note, '']
    if advice:
        head += ['补采建议：' + advice, '']
    body = head + ['待研判问题：']
    for index, text in enumerate(topic['question'], 1):
        body.append('%d. %s' % (index, text))
    body += ['', '## 二、证据分布', '', _distribution(counts), '',
             '## 三、提纲骨架', '']
    for section in _outline(topic):
        body += ['### ' + section['title'], '']
        for point in section['points']:
            body.append('- ' + point)
        body += ['（本节待模型成稿，证据卡不生成判断文字）', '']
    body += ['## 四、观察指标', '']
    for index, text in enumerate(topic['indicators'], 1):
        body.append('%d. %s' % (index, text))
    body += ['', '## 五、待跟踪缺口', '']
    for text in _gaps(topic, items, counts):
        body.append('- ' + text)
    return '\n'.join(body)


def _advice(topic):
    return ('按节点 %s 对应的词表补采：中文侧优先「%s」，英文侧优先「%s」；'
            '同时把采集源的板块限定在航天类频道，避免通用防务频道稀释样本。'
            % ('、'.join(topic['node_ids']), '、'.join(topic['keywords_zh'][:4]),
               '、'.join(topic['keywords_en'][:4])))


def _summary(body):
    text = re.sub(r'[#>*\x60\-]+', ' ', body)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:240]


def _store(project_id, topic, body, items, mode, status, model='', publish=True):
    ident = core.uid('ms')
    title = '%s：%s 太空态势研判' % (topic['title'], datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    counts = _counts(items)
    primary = _node_domain(topic['node_ids'][0]) if topic['node_ids'] else ''
    meta = {
        'status': status,
        'mode': mode,
        'topic_id': topic['id'],
        'topic': topic['title'],
        'space_domain': primary,
        'space_nodes': list(topic['node_ids']),
        'evidence_ids': [item['document_id'] for item in items],
        'evidence_count': len(items),
        'source_document_ids': [item['document_id'] for item in items],
        'source_names': list(dict.fromkeys([item['source'] for item in items if item['source']]))[:12],
        'counts': counts,
        'generated_at': core.now(),
        'generated_by': 'space_research',
        'model': model,
        'auto': True,
    }
    now = core.now()
    with core.connect() as connection:
        connection.execute('BEGIN IMMEDIATE')
        connection.execute('INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)',
                           (ident, project_id, 'intelligence', title, body, 1, core.dump(meta),
                            now, now))
        connection.execute('INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)',
                           (core.uid('mv'), ident, 1, body, core.dump(meta), now))
        if publish:
            connection.execute('INSERT INTO portal_report_editions VALUES(?,?,?,?,?,1)',
                               (ident, 1, topic['title'], _summary(body), now))
    return ident, title


def generate(project_id='prj_default', topic_id='SP-T01', publish=True, min_documents=MIN_DOCUMENTS):
    """专题成稿：模型可用则成稿，未配置或失败降级证据卡，证据不足给补采建议。"""
    topic = _topic_index(topic_id)
    core.require_project(project_id)
    items = resolve_evidence(project_id, topic, limit=60)
    counts = _counts(items)
    result = {'status': '', 'mode': '', 'manuscript_id': None, 'title': '', 'body_preview': '',
              'evidence_count': len(items), 'error': ''}
    if len(items) < max(1, int(min_documents)):
        result.update(status='insufficient', mode='evidence_only',
                      title=topic['title'] + '：证据不足',
                      body_preview=_evidence_body(topic, items, counts,
                                                  note='命中条目少于 %d 条，不生成研判正文。'
                                                       % max(1, int(min_documents)),
                                                  advice=_advice(topic))[:1200])
        return result
    model = ''
    try:
        body, model = _ask(topic, items)
        if len(body) < 500:
            raise ValueError('模型返回正文过短（%d 字），已降级为证据卡' % len(body))
        mode, status, note = 'model', 'published' if publish else 'draft', ''
    except model_gateway.NeedsInput as exc:
        mode, status, body = 'evidence_only', 'evidence_only', ''
        note = '模型未配置（%s）' % _text(exc)
        result['error'] = _text(exc)
    except Exception as exc:                    # 调用失败、截断、协议异常都走证据卡
        mode, status, body = 'evidence_only', 'evidence_only', ''
        note = '模型调用失败（%s）' % _text(exc)
        result['error'] = _text(exc)
    if mode == 'evidence_only':
        body = _evidence_body(topic, items, counts, note=note)
    ident, title = _store(project_id, topic, body, items, mode, status, model, publish=publish)
    result.update(status=status, mode=mode, manuscript_id=ident, title=title,
                  body_preview=body[:1200])
    return result


# ------------------------------------------------------------------ 统计

def _feeds_path():
    root = Path(getattr(core, 'ROOT', Path(__file__).resolve().parents[1]))
    return root / 'engines' / 'sourcing' / 'config' / 'intel_feeds.json'


def _feed_stats():
    """航天板块信源数：section=='航天' 或 id 以 space 开头；文件缺失或格式异常返回 0。"""
    stats = {'space_feeds': 0, 'total': 0}
    try:
        data = json.loads(_feeds_path().read_text('utf-8'))
    except Exception:
        return stats
    feeds = data.get('feeds') if isinstance(data, dict) else data
    if not isinstance(feeds, list):
        return stats
    stats['total'] = len(feeds)
    for feed in feeds:
        if not isinstance(feed, dict):
            continue
        if _text(feed.get('section')) == '航天' or _text(feed.get('id')).startswith('space'):
            stats['space_feeds'] += 1
    return stats


def _space_tag(*values):
    """用 space_taxonomy 对标题＋摘要打域标签（与回填脚本同口径）；taxonomy 缺位返回空。"""
    module = _taxonomy_module
    if module is None:
        return {}
    text = '\n'.join([_text(value) for value in values if _text(value)])
    if not text:
        return {}
    try:
        result = module.tag(text) or {}
    except Exception:
        return {}
    return result if isinstance(result, dict) else {}


def _attribute(doc):
    """无标签文档按专题命中反推域与节点（只用于总览聚合，不改库）。"""
    best = None
    for topic in TOPICS:
        hit = _match(doc, topic, _topic_words(topic))
        if hit and (best is None or hit['score'] > best['score']):
            best = hit
    return best


_COUNT_CACHE = {}


def _topic_counts(project_id):
    """12 个专题的候选证据量：一遍扫库，候选稿才进 _match，避免 12 次全量匹配。"""
    key = (str(getattr(core, 'DB', '')), project_id or '')
    cached = _COUNT_CACHE.get(key)
    if cached and time.time() - cached[0] < _SCAN_TTL:
        return dict(cached[1])
    docs = _scan(project_id)
    now = datetime.now(timezone.utc)
    plans = []
    for topic in TOPICS:
        window = now - timedelta(days=max(1, int(topic.get('window_days') or 120)))
        plans.append((topic, set(topic['node_ids']), _topic_domains(topic),
                      _topic_pattern(topic), set(topic.get('countries') or []), window))
    counts = {topic['id']: 0 for topic in TOPICS}
    for doc in docs:
        head = doc['title'] + ' ' + doc['summary']
        for topic, wanted, domains, pattern, countries, window in plans:
            if doc['ts'] is not None and doc['ts'] < window:
                continue
            by_node = bool(wanted & set(doc['space_nodes'])) or (
                bool(doc['space_domain']) and doc['space_domain'] in domains)
            if not by_node and not pattern.search(head):
                continue
            if _match(doc, topic) is None:
                continue
            if countries and not countries & set(_countries(doc)):
                continue
            counts[topic['id']] += 1
    _COUNT_CACHE[key] = (time.time(), dict(counts))
    return counts


def _overview(project_id='prj_default', hours=720):
    core.require_project(project_id)
    hours = max(1, int(hours))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    total = core.one('SELECT COUNT(*) n FROM documents WHERE project_id=? AND created_at>=?',
                     (project_id, cutoff.isoformat(timespec='seconds'))) or {}
    docs = [doc for doc in _scan(project_id) if doc['ts'] is None or doc['ts'] >= cutoff]
    domain_counts, node_counts, space_total = {}, {}, 0
    for doc in docs:
        code = doc['space_domain']
        nodes = list(doc['space_nodes'])
        if not code:
            tagged = _space_tag(doc['title'], doc['summary'])
            code = _text(tagged.get('space_domain')).upper()
            if not nodes:
                nodes = _as_list(tagged.get('space_nodes'))
        if not code and not nodes:
            # 标签与词表都没定域：只有落进专题证据口径的稿件才计入，避免与域分布对不上账
            if not _is_space(doc):
                continue
            hit = _attribute(doc)
            if not hit:
                continue
            nodes = list(hit['matched_nodes'])
            code = _node_domain(nodes[0]) if nodes else ''
        if not code and nodes:
            code = _node_domain(nodes[0])
        if not code:
            continue
        space_total += 1
        domain_counts[code] = domain_counts.get(code, 0) + 1
        for node_id in nodes:
            node_counts[node_id] = node_counts.get(node_id, 0) + 1
    attributed = sum(domain_counts.values())
    share = (lambda code: round(domain_counts.get(code, 0) / attributed, 4) if attributed else 0.0)
    codes = list(DOMAIN_ORDER) + [row['code'] for row in _taxonomy()['domains']
                                  if row['code'] not in DOMAIN_ORDER]
    domains = [{'code': code, 'name': _domain_name(code),
                'count': domain_counts.get(code, 0), 'share': share(code)}
               for code in dict.fromkeys(codes)]
    nodes = [{'id': node_id, 'name': _node_name(node_id), 'domain': _node_domain(node_id),
              'domain_name': _domain_name(_node_domain(node_id)), 'count': count}
             for node_id, count in node_counts.items()]
    nodes.sort(key=lambda row: (-row['count'], row['id']))
    # 专题候选证据量与证据端点同一函数产出口径（含专题自己的时间窗、国别与边界否决），
    # 卡片上的数字与展开后的清单因此不会打架。
    counts = _topic_counts(project_id)
    topics = [{'id': topic['id'], 'title': topic['title'],
               'node_ids': list(topic['node_ids']),
               'evidence_count': counts.get(topic['id'], 0),
               'window_days': int(topic.get('window_days') or 120)} for topic in TOPICS]
    return {
        'generated_at': core.now(),
        'totals': {'documents': int(total.get('n') or 0), 'space_documents': space_total},
        'domains': domains,
        'nodes': nodes[:80],
        'sources': _feed_stats(),
        'topics': topics,
        'hours': hours,
    }


# ------------------------------------------------------------------ 接口

class RunInput(BaseModel):
    project_id: str = Field(default='prj_default', min_length=1, max_length=100)
    publish: bool = True


@router.get('/overview')
def space_overview(project_id: str = 'prj_default', hours: int = Query(720, ge=1, le=8760)):
    """太空域总览：文档量、域分布、节点分布、信源数与各专题证据量。"""
    return _overview(project_id, hours)


@router.get('/taxonomy')
def space_taxonomy_view():
    """域与节点表：域代码/名称/说明，节点边界、词表、系统、常见误判。"""
    table = _taxonomy()
    return {'domains': table['domains'], 'nodes': table['nodes']}


@router.get('/topics')
def space_topics():
    """12 个专题的完整定义。"""
    return {'topics': [{**topic, 'outline': _outline(topic)} for topic in TOPICS]}


@router.get('/topics/{topic_id}/evidence')
def space_evidence(topic_id: str, project_id: str = 'prj_default',
                   limit: int = Query(50, ge=1, le=500)):
    """专题证据抽样与分布计数。"""
    topic = _topic_index(topic_id)
    core.require_project(project_id)
    items = resolve_evidence(project_id, topic, limit=limit)
    return {'topic': {**topic, 'outline': _outline(topic)}, 'items': items,
            'counts': _counts(items)}


@router.post('/topics/{topic_id}/run')
def space_run(topic_id: str, payload: RunInput):
    """专题成稿：publish=True 时同步上架研报中心。"""
    return generate(payload.project_id, topic_id, publish=payload.publish)
