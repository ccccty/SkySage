"""情报相关性闸门：只放行军事相关内容，压掉综合媒体的社会新闻。

三件事：
1. 强军事词（武器、部队、演习、军售…）命中即收；
2. 弱信号（冲突、边境、制裁、装备产业…）累计到阈值才收；
3. 噪声词（动物园、球赛、股市、天气…）在无强军事词时直接拒收；
   带装备型号标签（8700 打标结果）的条目默认召回，避免误杀。

专业防务源（defense/military/navy/janes/USNI/ISW 等）给免检通道，但仍过噪声闸。
"""
from __future__ import annotations

import re

STRONG = (
    '导弹', '弹道', '巡航导弹', '反舰', '防空', '反导', '拦截弹', '高超声速', '高超音速',
    '无人机', '无人艇', '战机', '战斗机', '轰炸机', '运输机', '教练机', '攻击机', '直升机',
    '预警机', '加油机', '航母', '航空母舰', '驱逐舰', '护卫舰', '潜艇', '舰艇', '军舰', '舰队',
    '雷达', '电子战', '坦克', '装甲车', '步兵战车', '火炮', '火箭炮', '榴弹炮', '迫击炮',
    '鱼雷', '水雷', '巡航', '弹头', '核武', '核弹', '核潜艇', '军事', '军方', '国防', '部队',
    '陆军', '海军', '空军', '火箭军', '演习', '军演', '军售', '军援', '军工', '武器', '装备',
    '弹药', '基地', '空袭', '作战', '战场', '前线', '交战', '停火', '兵力', '侦察', '反卫星',
    '五角大楼', '北约', '解放军', '台海', '军费', '征兵', '特种部队', '雇佣兵', '民兵',
    '导弹防御', '军工企业', '国防工业', '国防预算', '装备采购', '军贸',
    '击落', '阵亡', '伤亡', '炮击', '轰炸', '突袭', '空降', '反攻', '地面进攻',
    '战损', '战俘', '军事行动', '军事演习', '袭击', '交火', '前线',
    'missile', 'ballistic', 'air defense', 'air defence', 'interceptor', 'hypersonic',
    'drone', 'uav', 'fighter jet', 'fighter aircraft', 'bomber', 'aircraft carrier',
    'destroyer', 'frigate', 'submarine', 'warship', 'naval', 'radar', 'electronic warfare',
    'tank', 'artillery', 'torpedo', 'military', 'defence', 'defense', 'armed forces',
    'army', 'navy', 'air force', 'wargame', 'arms sale', 'arms transfer', 'weapon',
    'munition', 'warhead', 'airstrike', 'air strike', 'combat', 'ceasefire', 'troops',
    'battalion', 'brigade', 'deployment', 'reconnaissance', 'nuclear', 'pentagon', 'nato',
    'missile defense', 'defense budget', 'procurement', 'shipyard', 'pla',
    'shelling', 'air raid', 'casualties', 'offensive', 'incursion', 'drone strike',
    'missile strike', 'shot down', 'killed in action', 'attack',
    # 核与战略力量：此前只收 'nuclear'，导致“tactical nukes”“nuclear material”被当无关。
    'nuke', 'nukes', 'tactical nuclear', 'nuclear material', 'nuclear facility',
    'nuclear test', 'enrichment', 'uranium', 'plutonium', 'warhead', 'icbm', 'slbm',
    # 工程与勤务兵种：工兵拆桥、舟桥这类军事工程不应被“桥/道路”类噪声词杀掉。
    'sapper', 'engineer battalion', 'bridging', '工兵', '舟桥',
    'air base', 'airbase', 'airfield', '军事基地', '军港', '军工厂',
    'houthi', 'houthis', 'ukmto', 'counterattack', 'counteroffensive', 'troop carrier',
    'satellite', 'thruster', 'orbit', 'spacecraft', 'space sovereignty', 'electric propulsion',
    # 太空态势与防护：2026-12-08 加入。卫星/轨道一类词此前只在 STRONG 边缘，探测、编目、
    # 抗干扰、发射场一类稿件常因缺军语被 off_topic 杀掉；这里补的是太空域专指词。
    '太空态势', '太空军', '太空司令部', '太空武器', '太空对抗', '太空监视', '空间碎片',
    '轨道碎片', '在轨', '发射场', '运载火箭', '卫星导航', '卫星通信', '空间天气',
    '空间监视', '卫星干扰', '空间站', '卫星星座', '卫星编目', '反卫',
    'asat', 'anti-satellite', 'orbital debris', 'space debris', 'counterspace',
    'space domain', 'space force', 'space situational', 'space-based', 'launch vehicle',
    'rocket launch', 'satellite constellation', 'starlink', 'gnss', 'space agency',
    'spaceport', 'space tracking', 'space surveillance',
)

WEAK = (
    '冲突', '袭击', '打击', '边境', '边界', '安全', '联盟', '制裁', '出口管制', '军控',
    '情报', '监视', '侦察机', '交火', '撤离', '动员', '战备', '封锁', '海峡', '港口',
    '兵棋', '推演', '军工产业', '国防开支', '动员令', '空域', '禁飞区', '军事合作',
    '火箭', '卫星', '运载火箭', '航天', '导弹预警', '太空', 'tanker', 'shipping',
    'conflict', 'attack', 'strike', 'border', 'security', 'sanction', 'alliance',
    'escalation', 'intelligence', 'surveillance', 'blockade', 'strait', 'mobilization',
    'readiness', 'defense industry', 'defence industry', 'airspace', 'no-fly zone',
    'rocket', 'space launch', 'launch vehicle',
)

NOISE = (
    '动物园', '物种', '鹦鹉', '濒危', '保护区', '企鹅', '大熊猫', '鲸鱼', '海龟',
    '球赛', '联赛', '足球', '篮球', '棒球', '网球', '奥运会', '世界杯', '冠军赛',
    '明星', '演唱会', '票房', '电影', '综艺', '选秀', '时装', '时尚', '红毯',
    '食谱', '美食', '餐厅', '旅游', '景点', '酒店', '星座', '彩票', '婚礼', '离婚',
    '天气', '台风', '暴雨', '高温', '寒潮', '地震', '洪水', '山火', '车祸', '坠楼',
    '加密货币', '比特币', '上市首日', '股价', '股市', '财报', '招聘', '裁员', '房价',
    'zone', 'species', 'parrot', 'endangered', 'penguin', 'panda', 'whale',
    'football', 'soccer', 'basketball', 'baseball', 'tennis', 'olympic', 'world cup',
    'celebrity', 'concert', 'box office', 'movie', 'festival', 'fashion', 'recipe',
    'restaurant', 'travel', 'horoscope', 'lottery', 'weather', 'typhoon', 'earthquake',
    'flood', 'wildfire', 'car crash', 'wedding', 'crypto', 'bitcoin', 'ipo',
    'stock market', 'shares', 'earnings', 'hiring', 'layoff',
    # 2026-11-26 实测漏网：体育、娱乐、事故、财经、人事、环保船与政党内斗。
    'rugby', 'cricket', 'golf', 'nations championship', 'premier league',
    'formula 1', 'grand prix', 'nba', 'nfl', 'world series',
    'guitarist', 'dies aged', 'album', 'grammy', 'oscar', 'music festival',
    'plane crash', 'air crash', 'tanker crash', 'fuel tanker', 'highway',
    'ferry ', 'capsized', 'derailed', 'chemical plant',
    'bond auction', 'gdp growth', 'inflation rate', 'consumer prices', 'central bank',
    'senate majority leader', 'politics live', 'election campaign', 'election result',
    'named head of content', 'appointed head', 'steps down', 'resigns as',
    'family heirloom', 'greenpeace', 'cruise liner', 'cruise ship',
    'supplier program', 'mentor-protégé', 'mentor-protege',
    'separatist leader', 'new country in europe',
)

# 硬噪声：即便沾到一两个军语词（shipyard、army、military），这类稿件也不是情报。
HARD_NOISE = (
    'greenpeace', 'nations championship', 'plane crash', 'air crash',
    'tanker crash', 'fuel tanker', 'senate majority leader', 'politics live',
    'election campaign', 'named head of content', 'family heirloom',
    'bond auction', 'cruise liner', 'cruise ship', 'supplier program',
    'mentor-protégé', 'mentor-protege', 'separatyst', '老虎机', '赌注', '博彩',
)

DEDICATED = (
    'defense', 'defence', 'military', 'navy', 'naval', 'army', 'airforce', 'air-force',
    'air force', 'warzone', 'twz', 'janes', 'usni', 'breakingdefense', 'c4isr',
    'defensescoop', 'isw', 'rusi', 'iiss', 'csis', 'rand', 'sipri', 'oryx', 'militarnyi',
    'mil.in.ua', 'idrw', 'quwa', 'hartpunkt', 'soldat', 'defensa', 'opex360',
    'forcesoperations', 'zonamiliar', 'army-recognition', 'defence-blog', 'armadainternational',
    'liveuamap', 'intelslava',
    'defence-industry', 'bulgarianmilitary', 'militaryland', 'militarnyi',
    'spacedaily', 'space.com', 'spacenews', 'nasa', 'spaceforce', 'space-force',
    # 太空域垂类源：商业 SSA、各国航天机构与太空政策媒体，标题常不含通用军语。
    'leolabs', 'spacewatch', 'spacepolicyonline', 'umbra', 'exoanalytic', 'slingshot',
    'spacefoundation', 'space-track', 'celestrak', 'comspoc', 'euspa', 'isro', 'roscosmos',
    'cnsa', 'spacechina', 'casic', 'spaceflightfans', 'spaceref', 'via_satellite', 'cnes',
    'navaltoday', 'airforce-technology', 'naval-technology', 'defense-news', 'dsca',
    'weapon', 'missile', '军情', '防务', '军事', '兵器', '国防',
)

# 通讯社与综合新闻社：发防务稿也发财经、民调与人物稿，不能给免检通道。
AGENCIES = (
    'kyivindependent', 'ukrinform', 'noelreports', 'exilenova', 'ukrinform_ua',
    'reuters', 'apnews', 'afp', 'yonhap', 'sputnik', 'anadolu', 'dpa', 'efe',
)

TAG_SECTIONS = ('武器动态', '军机', '舰船', '航天', '专题')

# 社媒回复串、转发前缀这类标题即使带军事词也没有信息量；
# 栏目稿、站内聚合页与人事任免同理：有军事词也不是情报。
JUNK_TITLE = re.compile(
    r'^\s*(re|fw|fwd|回复|转发)\s*[:：]'
    r'|^\s*(potd|tfb review|bunker talk|open thread|letters to the editor)\b'
    r'|top stories and breaking updates'
    r'|named head of content|appointed (head|editor|chief)',
    re.I)

_ASCII = re.compile(r'^[a-z0-9][a-z0-9 .\-/&]*$')


def _pattern(word):
    """英文词按词边界匹配，避免 pla 命中 plane/politics、tank 命中 tanker；
    同时容许 -s/-es 复数，避免 drone 认不出 drones、satellite 认不出 satellites。"""
    token = str(word or '').strip()
    escaped = re.escape(token)
    if _ASCII.match(token.casefold()):
        return r'(?<![a-z0-9])' + escaped + r'(?:es|s)?(?![a-z0-9])'
    return escaped


def _hits(text, words):
    found = []
    for word in words:
        if not word:
            continue
        if re.search(_pattern(word), text):
            found.append(word)
    return found


def source_tier(source):
    value = str(source or '').casefold().strip()
    if not value:
        return 'unknown'
    base = value.split('@', 1)[0]
    # 通讯社按源名前缀判定：'efe'/'dpa' 这类三字母 token 用子串会把 defence 也送进 agency。
    if any(base == token or base.startswith(token) for token in AGENCIES):
        return 'agency'
    if any(token in base for token in DEDICATED):
        return 'dedicated'
    return 'general'


def verdict(title='', summary='', source='', section='', models=None):
    """返回 {keep, score, reason, matched}；只判相关性，不做政治或价值判断。"""
    text = (str(title or '') + '\n' + str(summary or '')).casefold()
    strong = _hits(text, STRONG)
    weak = _hits(text, WEAK)
    noise = _hits(text, NOISE)
    hard = _hits(text, HARD_NOISE)
    tier = source_tier(source)
    tags = [str(item) for item in (models or []) if str(item).strip()]
    score = len(strong) * 2 + len(weak) - len(noise) * 2
    if section in TAG_SECTIONS:
        score += 1
    matched = {'strong': strong[:6], 'weak': weak[:6], 'noise': noise[:6], 'tier': tier}
    if JUNK_TITLE.search(str(title or '')):
        matched['noise'] = (noise + ['reply_prefix'])[:6]
        return {'keep': False, 'score': score, 'reason': 'junk', 'matched': matched}
    if hard and len(strong) < 2:
        matched['noise'] = (hard + noise)[:6]
        return {'keep': False, 'score': score, 'reason': 'noise', 'matched': matched}
    if tags and not noise and not hard:
        return {'keep': True, 'score': score, 'reason': 'model_tag', 'matched': matched}
    if noise and not strong:
        return {'keep': False, 'score': score, 'reason': 'noise', 'matched': matched}
    if strong:
        return {'keep': True, 'score': score, 'reason': 'military', 'matched': matched}
    if len(weak) >= 3 or score >= 3:
        return {'keep': True, 'score': score, 'reason': 'context', 'matched': matched}
    # 垂类防务站点保留免检（非英语稿的军语词表覆盖不全）；
    # 通讯社已在 source_tier 单列为 agency，不发免检通行证。
    if tier == 'dedicated' and not noise:
        return {'keep': True, 'score': score, 'reason': 'defense_source', 'matched': matched}
    return {'keep': False, 'score': score, 'reason': 'off_topic', 'matched': matched}


def relevant(title='', summary='', source='', section='', models=None):
    return verdict(title, summary, source, section, models)['keep']
