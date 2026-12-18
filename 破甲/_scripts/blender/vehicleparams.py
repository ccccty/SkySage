# -*- coding: utf-8 -*-
"""vehicleparams.py — 天穹谋断 / 破甲：非导弹装备参数库（数据层，纯常量）

与 partparams.py 完全同一结构 / 同一取值纪律：
  * 只写公开可查 / 文献可支撑的值；source_type 取 "public"（公开通识）或 "doc"（库内文献）。
  * 拿不准的不写（缺字段胜过错值）；确属未公开的写 value="未公开" 并在 NULL_FIELDS 单列。
  * 数值保持数字类型，每条带 unit；纯定性条目 unit 为空串；confidence 0–1 人工校准。
  * 单价只给公开报道的概略口径（含批次/币值说明），无稳定口径一律留空。

被 vehiclelib.py（建模渲染写入 parts.json / model.json / anno.json）与 annotate.py
（经 partparams 同名 API 回退）引用。
"""
from partparams import format_value   # 行文本格式化口径与导弹完全一致

PUB = "公开资料（厂商与军方公开条目、公开年鉴与展会资料等公开通识）"
DOC = "库内文献"

MODEL_PARAMS = {}
PART_PARAMS = {}
CARD_TEXT = {}
SPEC_KEYS = {}
NULL_FIELDS = {}


# ================================================================ f35a
MODEL_PARAMS["f35a"] = [
    {"key": "length_m", "name": "机长", "value": 15.7, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "span_m", "name": "翼展", "value": 10.7, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "height_m", "name": "机高", "value": 4.38, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    {"key": "power", "name": "动力",
     "value": "1 × F135-PW-100 涡扇发动机，加力推力 191 kN", "unit": "",
     "source_type": "public", "source_ref": PUB + "；普·惠 F135 公开参数", "confidence": 0.85},
    {"key": "max_speed_mach", "name": "最大速度", "value": 1.6, "unit": "马赫",
     "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    {"key": "payload", "name": "武备/载荷",
     "value": "内置弹舱 8,160 kg；内置 AIM-120 ×4 + GBU-31 ×2；1 × 25 mm GAU-22/A", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    {"key": "service_year", "name": "服役年份", "value": 2016, "unit": "年",
     "source_type": "public", "source_ref": PUB + "；美空军 2016 年 8 月宣布初始作战能力", "confidence": 0.85},
    {"key": "crew", "name": "乘员", "value": 1, "unit": "人",
     "source_type": "public", "source_ref": PUB, "confidence": 0.95},
    {"key": "unit_price", "name": "单价",
     "value": "约 8,250 万美元（Lot 15 批次公开合同均价，含机体与发动机）", "unit": "",
     "source_type": "public", "source_ref": PUB + "；批次合同均价，非单机报价", "confidence": 0.55},
]

PART_PARAMS["f35a"] = {
    "fuselage": [
        {"key": "empty_weight_kg", "name": "空重", "value": 13290, "unit": "kg",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "structure", "name": "结构",
         "value": "复合材料 + 铝锂合金混合承力结构", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "g_limit", "name": "限制过载", "value": 9.0, "unit": "g",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "canopy": [
        {"key": "type", "name": "构型",
         "value": "整体式单块座舱盖（前风挡与舱盖一体，带框）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "coating", "name": "镀膜",
         "value": "透明导电镀膜，抑制座舱腔体雷达回波", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
    ],
    "main_wing": [
        {"key": "wing_area_m2", "name": "翼面积", "value": 42.7, "unit": "m²",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "sweep_deg", "name": "前缘后掠", "value": 35, "unit": "°",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        {"key": "span_m", "name": "翼展", "value": 10.7, "unit": "m",
         "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    ],
    "vertical_tail": [
        {"key": "count", "name": "数量", "value": 2, "unit": "片",
         "source_type": "public", "source_ref": PUB, "confidence": 0.95},
        {"key": "cant_deg", "name": "外倾角", "value": 25, "unit": "°",
         "source_type": "public", "source_ref": PUB + "；双垂尾外倾以兼顾侧向隐身", "confidence": 0.60},
    ],
    "horizontal_tail": [
        {"key": "type", "name": "类型", "value": "全动平尾", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "count", "name": "数量", "value": 2, "unit": "片",
         "source_type": "public", "source_ref": PUB, "confidence": 0.95},
    ],
    "intake": [
        {"key": "type", "name": "类型",
         "value": "DSI 无附面层隔道超音速进气道", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        {"key": "count", "name": "数量", "value": 2, "unit": "侧",
         "source_type": "public", "source_ref": PUB, "confidence": 0.95},
    ],
    "nozzle_f135": [
        {"key": "engine", "name": "发动机", "value": "F135-PW-100", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.90},
        {"key": "thrust_ab_kn", "name": "加力推力", "value": 191, "unit": "kN",
         "source_type": "public", "source_ref": PUB + "；43,000 lbf 量级", "confidence": 0.80},
        {"key": "bypass_ratio", "name": "涵道比", "value": 0.57, "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
    ],
    "weapon_bay": [
        {"key": "bay_count", "name": "弹舱数", "value": 2, "unit": "个",
         "source_type": "public", "source_ref": PUB, "confidence": 0.90},
        {"key": "internal_kg", "name": "内置载荷", "value": 8160, "unit": "kg",
         "source_type": "public", "source_ref": PUB + "；18,000 lb", "confidence": 0.75},
        {"key": "typical_load", "name": "典型挂载",
         "value": "AIM-120 ×4 + GBU-31 JDAM ×2", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
}
CARD_TEXT["f35a"] = {
    "power": "1 × F135，191 kN 加力",
    "payload": "内置 8,160 kg",
}
SPEC_KEYS["f35a"] = ["length_m", "span_m", "height_m", "power",
                     "max_speed_mach", "payload"]
NULL_FIELDS["f35a"] = [
    ("fuselage", "雷达反射面积(RCS)", "公开渠道无定量口径，留空"),
    ("nozzle_f135", "红外抑制措施", "公开资料仅定性描述，未给量化参数"),
]


# ================================================================ m1a2
MODEL_PARAMS["m1a2"] = [
    {"key": "length_m", "name": "全长（含炮）", "value": 9.8, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    {"key": "width_m", "name": "车宽", "value": 3.7, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    {"key": "height_m", "name": "车高（至炮塔顶）", "value": 2.44, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    {"key": "power", "name": "动力",
     "value": "AGT1500 燃气轮机 1,500 hp + 液力机械传动", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "max_speed_kmh", "name": "最大速度", "value": 67, "unit": "km/h",
     "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    {"key": "armament", "name": "武备",
     "value": "1 × M256 120 mm 滑膛炮；1 × 12.7 mm M2；2 × 7.62 mm M240", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "service_year", "name": "服役年份", "value": 1992, "unit": "年",
     "source_type": "public", "source_ref": PUB + "；M1A2 1992 年服役，SEPv3 批次 2017 年起交付",
     "confidence": 0.75},
    {"key": "crew", "name": "乘员", "value": 4, "unit": "人",
     "source_type": "public", "source_ref": PUB, "confidence": 0.95},
]

PART_PARAMS["m1a2"] = {
    "hull": [
        {"key": "combat_weight_t", "name": "战斗全重", "value": 73.6, "unit": "t",
         "source_type": "public", "source_ref": PUB + "；SEPv3 增重后量级", "confidence": 0.70},
        {"key": "armor", "name": "装甲",
         "value": "贫铀复合装甲（车体首上 + 炮塔正面）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        {"key": "hull_length_m", "name": "车体长", "value": 7.93, "unit": "m",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    ],
    "turret": [
        {"key": "bustle", "name": "尾舱",
         "value": "尾舱弹架（隔舱化弹药存储，顶部泄压板）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "fire_control", "name": "火控",
         "value": "数字化火控 + 车长独立热像仪（猎-歼）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    ],
    "gun_120": [
        {"key": "model", "name": "型号", "value": "M256 120 mm 滑膛炮", "unit": "",
         "source_type": "public", "source_ref": PUB + "；Rh-120 L/44 许可生产型", "confidence": 0.85},
        {"key": "caliber_mm", "name": "口径", "value": 120, "unit": "mm",
         "source_type": "public", "source_ref": PUB, "confidence": 0.95},
        {"key": "barrel_length_m", "name": "身管长", "value": 5.28, "unit": "m",
         "source_type": "public", "source_ref": PUB + "；L/44 换算", "confidence": 0.65},
        {"key": "ammo", "name": "弹药",
         "value": "M829A4 尾翼稳定脱壳穿甲弹 / M830A1 多用途破甲弹", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    ],
    "track": [
        {"key": "width_m", "name": "履带宽度", "value": 0.635, "unit": "m",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "type", "name": "类型", "value": "双销挂胶履带（T158 型）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
    ],
    "road_wheel": [
        {"key": "count", "name": "负重轮", "value": 7, "unit": "对",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
        {"key": "suspension", "name": "悬挂", "value": "扭杆悬挂 + 旋转减振器", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "cupola": [
        {"key": "sight", "name": "观瞄",
         "value": "车长独立热像仪 CITV（第二代前视红外）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "mg", "name": "机枪", "value": "12.7 mm M2 重机枪（车长塔）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    ],
    "era_blocks": [
        {"key": "type", "name": "类型",
         "value": "附加爆炸反应装甲瓦片（TUSK/ARAT 系列）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "coverage", "name": "覆盖",
         "value": "炮塔侧面 + 车体首上 + 侧裙", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
    ],
}
CARD_TEXT["m1a2"] = {
    "power": "AGT1500 燃气轮机 1,500 hp",
    "armament": "120 mm 滑膛炮 + 12.7 mm",
}
SPEC_KEYS["m1a2"] = ["length_m", "width_m", "height_m", "power",
                     "max_speed_kmh", "armament"]
NULL_FIELDS["m1a2"] = [
    ("__model__", "典型单价", "批次与配置差异大，无稳定公开单价口径，留空"),
    ("hull", "装甲等效厚度", "未公开"),
    ("gun_120", "炮口初速", "随弹种变化且未逐弹公开，留空"),
]


# ================================================================ t90m
MODEL_PARAMS["t90m"] = [
    {"key": "length_m", "name": "全长（含炮）", "value": 9.5, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    {"key": "width_m", "name": "车宽", "value": 3.78, "unit": "m",
     "source_type": "public", "source_ref": PUB + "；含侧裙", "confidence": 0.75},
    {"key": "height_m", "name": "车高（至炮塔顶）", "value": 2.22, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    {"key": "power", "name": "动力",
     "value": "V-92S2F 柴油机 1,130 hp", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    {"key": "max_speed_kmh", "name": "最大速度", "value": 60, "unit": "km/h",
     "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    {"key": "armament", "name": "武备",
     "value": "1 × 2A46M-5 125 mm 滑膛炮；1 × 12.7 mm 科尔德；1 × 7.62 mm PKTM", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    {"key": "service_year", "name": "服役年份", "value": 2020, "unit": "年",
     "source_type": "public", "source_ref": PUB + "；2020 年起批量交付", "confidence": 0.70},
    {"key": "crew", "name": "乘员", "value": 3, "unit": "人",
     "source_type": "public", "source_ref": PUB, "confidence": 0.95},
]

PART_PARAMS["t90m"] = {
    "hull": [
        {"key": "combat_weight_t", "name": "战斗全重", "value": 46, "unit": "t",
         "source_type": "public", "source_ref": PUB + "；T-90M 量级", "confidence": 0.65},
        {"key": "armor", "name": "装甲",
         "value": "复合装甲 + Relikt 爆炸反应装甲（首上）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "turret": [
        {"key": "autoloader", "name": "装弹机",
         "value": "转盘式自动装弹机（125 mm 分装弹）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "stabilizer", "name": "稳定器", "value": "双向稳定器（行进间射击）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "ring_m", "name": "座圈直径", "value": 2.2, "unit": "m",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
    ],
    "gun_125": [
        {"key": "model", "name": "型号", "value": "2A46M-5 125 mm 滑膛炮", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "caliber_mm", "name": "口径", "value": 125, "unit": "mm",
         "source_type": "public", "source_ref": PUB, "confidence": 0.95},
        {"key": "ammo", "name": "弹药",
         "value": "3BM59/3BM60 尾翼稳定脱壳穿甲弹；9M119M 炮射导弹", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "era_relikt": [
        {"key": "type", "name": "类型", "value": "Relikt 爆炸反应装甲", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "coverage", "name": "覆盖",
         "value": "炮塔正面楔形 + 炮塔侧面 + 车体首上", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "track": [
        {"key": "width_m", "name": "履带宽度", "value": 0.58, "unit": "m",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        {"key": "type", "name": "类型", "value": "双销履带（附橡胶衬垫）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
    ],
    "road_wheel": [
        {"key": "count", "name": "负重轮", "value": 6, "unit": "对",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
        {"key": "suspension", "name": "悬挂", "value": "扭杆悬挂 + 液压减振器", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
    ],
    "rws": [
        {"key": "mg", "name": "武器", "value": "12.7 mm 科尔德重机枪（遥控）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "sight", "name": "观瞄", "value": "独立热像观瞄通道", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
    ],
}
CARD_TEXT["t90m"] = {
    "power": "V-92S2F 柴油机 1,130 hp",
    "armament": "125 mm 滑膛炮 + 12.7 mm",
}
SPEC_KEYS["t90m"] = ["length_m", "width_m", "height_m", "power",
                     "max_speed_kmh", "armament"]
NULL_FIELDS["t90m"] = [
    ("__model__", "典型单价", "无稳定可信公开单价口径，留空"),
    ("hull", "装甲等效厚度", "未公开"),
    ("gun_125", "炮口初速", "随弹种变化且未逐弹公开，留空"),
]


# ================================================================ ab_flight3
MODEL_PARAMS["ab_flight3"] = [
    {"key": "length_m", "name": "舰长", "value": 155, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "beam_m", "name": "舰宽", "value": 20, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "draft_m", "name": "吃水", "value": 9.4, "unit": "m",
     "source_type": "public", "source_ref": PUB + "；Flight III 量级", "confidence": 0.60},
    {"key": "power", "name": "动力",
     "value": "4 × GE LM2500 燃气轮机（COGAG），总功率约 75 MW", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    {"key": "max_speed_kn", "name": "最大速度", "value": 30, "unit": "kn",
     "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    {"key": "armament", "name": "武备/载荷",
     "value": "96 单元 MK-41 垂发；1 × 127 mm Mk 45；SPY-6(V)1 四面阵", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    {"key": "service_year", "name": "服役年份", "value": 2023, "unit": "年",
     "source_type": "public", "source_ref": PUB + "；首舰 DDG-125 2023 年服役", "confidence": 0.80},
    {"key": "crew", "name": "乘员", "value": 300, "unit": "人",
     "source_type": "public", "source_ref": PUB + "；舰员编制约 300 人（不含航空分队）",
     "confidence": 0.55},
    {"key": "unit_price", "name": "单价",
     "value": "约 22 亿美元（首舰含研发摊销）", "unit": "",
     "source_type": "public", "source_ref": PUB + "；首舰口径，非批产单价", "confidence": 0.45},
]

PART_PARAMS["ab_flight3"] = {
    "hull": [
        {"key": "displacement_t", "name": "满载排水量", "value": 9700, "unit": "t",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "material", "name": "舰体材料",
         "value": "高强度低合金钢（HSLA 系列）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
    ],
    "superstructure": [
        {"key": "material", "name": "结构",
         "value": "钢质封闭式上层建筑（Flight III 强化生存性）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
        {"key": "mast_h_m", "name": "桅高", "value": 22.6, "unit": "m",
         "source_type": "public", "source_ref": "本模型几何量测（自甲板起算）", "confidence": 0.35},
    ],
    "spy6_array": [
        {"key": "array_m", "name": "阵面尺寸", "value": 4.27, "unit": "m",
         "source_type": "public", "source_ref": PUB + "；14 ft 见方（37 个 RMA 组成）", "confidence": 0.65},
        {"key": "rma_count", "name": "阵元模块", "value": 37, "unit": "个 RMA/面",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "sensitivity", "name": "灵敏度",
         "value": "约为 SPY-1D 的 30 倍（厂商公开口径）", "unit": "",
         "source_type": "public", "source_ref": PUB + "；雷神公开宣传口径", "confidence": 0.55},
    ],
    "mk41_vls": [
        {"key": "cells", "name": "单元数", "value": 96, "unit": "单元",
         "source_type": "public", "source_ref": PUB + "；前 32 + 后 64", "confidence": 0.85},
        {"key": "cell_size_m", "name": "单元尺寸", "value": "0.635 × 0.635 × 7.7", "unit": "m",
         "source_type": "public", "source_ref": PUB + "；打击型（Strike-length）模块", "confidence": 0.65},
        {"key": "launch", "name": "发射方式", "value": "热发射（箱式垂直发射）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    ],
    "main_gun": [
        {"key": "model", "name": "型号", "value": "Mk 45 Mod 4 127 mm 舰炮", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
        {"key": "caliber_mm", "name": "口径", "value": 127, "unit": "mm",
         "source_type": "public", "source_ref": PUB, "confidence": 0.95},
        {"key": "range_km", "name": "射程", "value": 23, "unit": "km",
         "source_type": "public", "source_ref": PUB + "；常规弹，增程弹另计", "confidence": 0.55},
    ],
    "funnel": [
        {"key": "count", "name": "数量", "value": 2, "unit": "座",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
        {"key": "note", "name": "排气",
         "value": "燃气轮机排气，设红外抑制与排气冷却", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
    ],
    "helo_deck": [
        {"key": "hangar", "name": "机库", "value": "双机库", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
        {"key": "helo", "name": "搭载", "value": "2 × MH-60R 反潜直升机", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    ],
}
CARD_TEXT["ab_flight3"] = {
    "power": "4 × LM2500 燃气轮机（COGAG）",
    "armament": "96 单元 MK-41 + 127 mm 舰炮",
    "draft_m": "9.4 m",
}
SPEC_KEYS["ab_flight3"] = ["length_m", "beam_m", "draft_m", "power",
                           "max_speed_kn", "armament"]
NULL_FIELDS["ab_flight3"] = [
    ("spy6_array", "探测距离", "官方仅给相对灵敏度，绝对探测距离未公开，留空"),
    ("hull", "声呐型号", "Flight III 舰壳声呐配置未逐舰公开，留空"),
]


# ================================================================ ford_cvn
MODEL_PARAMS["ford_cvn"] = [
    {"key": "length_m", "name": "舰长", "value": 337, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.90},
    {"key": "beam_m", "name": "飞行甲板宽", "value": 78, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    {"key": "draft_m", "name": "吃水", "value": 12, "unit": "m",
     "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    {"key": "power", "name": "动力",
     "value": "2 × A1B 核反应堆（4 轴推进）", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    {"key": "max_speed_kn", "name": "最大速度", "value": 30, "unit": "kn",
     "source_type": "public", "source_ref": PUB + "；30 节以上", "confidence": 0.65},
    {"key": "airwing", "name": "武备/载荷",
     "value": "各型舰载机 75 架以上；EMALS 电磁弹射 4 条；RIM-162 等自卫武器", "unit": "",
     "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    {"key": "service_year", "name": "服役年份", "value": 2017, "unit": "年",
     "source_type": "public", "source_ref": PUB + "；CVN-78 2017 年服役", "confidence": 0.90},
    {"key": "crew", "name": "乘员", "value": 4500, "unit": "人",
     "source_type": "public", "source_ref": PUB + "；舰员 + 航空联队合计约 4,500 人",
     "confidence": 0.55},
    {"key": "unit_price", "name": "单价",
     "value": "约 133 亿美元（首舰 CVN-78 含研发摊销）", "unit": "",
     "source_type": "public", "source_ref": PUB + "；首舰口径", "confidence": 0.50},
]

PART_PARAMS["ford_cvn"] = {
    "hull": [
        {"key": "displacement_t", "name": "满载排水量", "value": 100000, "unit": "t",
         "source_type": "public", "source_ref": PUB + "；约 10 万吨级", "confidence": 0.75},
        {"key": "hull_beam_m", "name": "舰体宽", "value": 41, "unit": "m",
         "source_type": "public", "source_ref": PUB + "；水线宽", "confidence": 0.70},
    ],
    "flight_deck": [
        {"key": "deck_area_m2", "name": "甲板面积", "value": 18000, "unit": "m²",
         "source_type": "public", "source_ref": PUB + "；量级口径", "confidence": 0.45},
        {"key": "arrestor", "name": "阻拦装置", "value": "4 道阻拦索 + 先进阻拦装置 AAG", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "island": [
        {"key": "radar", "name": "雷达", "value": "双波段雷达（DBR）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "position", "name": "位置", "value": "右舷后置舰岛（缩小体积、增大甲板面积）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
    ],
    "catapult_emals": [
        {"key": "count", "name": "数量", "value": 4, "unit": "条",
         "source_type": "public", "source_ref": PUB + "；艏部 2 条 + 斜角甲板 2 条", "confidence": 0.85},
        {"key": "type", "name": "类型", "value": "EMALS 电磁弹射器", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.90},
        {"key": "energy_mj", "name": "弹射能量", "value": 122, "unit": "MJ",
         "source_type": "public", "source_ref": PUB + "；公开指标量级", "confidence": 0.55},
    ],
    "deck_elevator": [
        {"key": "count", "name": "数量", "value": 3, "unit": "部",
         "source_type": "public", "source_ref": PUB + "；右舷 2 + 左舷 1", "confidence": 0.80},
        {"key": "type", "name": "类型", "value": "先进武器升降机（AWE）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
    ],
    "bulbous_bow": [
        {"key": "sonar", "name": "用途", "value": "容纳舰壳声呐导流罩，改善阻力", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
    ],
}
CARD_TEXT["ford_cvn"] = {
    "power": "2 × A1B 核反应堆",
    "airwing": "舰载机 75 架以上",
}
SPEC_KEYS["ford_cvn"] = ["length_m", "beam_m", "draft_m", "power",
                         "max_speed_kn", "airwing"]
NULL_FIELDS["ford_cvn"] = [
    ("flight_deck", "甲板面积", "公开口径为约数（约 4.5 英亩），精确值未公开"),
    ("hull", "舰壳声呐型号", "未公开"),
]


# ================================================================ b21
MODEL_PARAMS["b21"] = [
    {"key": "span_m", "name": "翼展", "value": 40, "unit": "m",
     "source_type": "public", "source_ref": PUB + "；公开估计值（约 132 ft），官方未公布精确值",
     "confidence": 0.50},
    {"key": "length_m", "name": "机长", "value": "约 15–17", "unit": "m",
     "source_type": "public", "source_ref": PUB + "；公开估计区间，官方未公布", "confidence": 0.35},
    {"key": "power", "name": "动力", "value": "未公开", "unit": "",
     "source_type": "public", "source_ref": "官方未公开发动机型号与推力，留空避免推测", "confidence": 0.20},
    {"key": "max_speed_mach", "name": "最大速度", "value": "亚声速（具体未公开）", "unit": "",
     "source_type": "public", "source_ref": PUB + "；公开表述为亚声速隐身平台", "confidence": 0.40},
    {"key": "payload", "name": "武备/载荷",
     "value": "未公开（公开表述：常规与核打击能力）", "unit": "",
     "source_type": "public", "source_ref": "官方仅给能力表述，未公布弹药型号与挂载量", "confidence": 0.30},
    {"key": "service_year", "name": "服役年份", "value": "2027（计划）", "unit": "",
     "source_type": "public", "source_ref": PUB + "；计划形成初始作战能力的时间，非既成事实",
     "confidence": 0.45},
    {"key": "crew", "name": "乘员", "value": 2, "unit": "人",
     "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    {"key": "unit_price", "name": "单价",
     "value": "约 6.92 亿美元（2022 币值，公开采购均价口径）", "unit": "",
     "source_type": "public", "source_ref": PUB + "；平均采购单价口径，非单机报价", "confidence": 0.50},
]

PART_PARAMS["b21"] = {
    "flying_wing": [
        {"key": "layout", "name": "布局", "value": "飞翼（翼身融合、无垂尾）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
        {"key": "stealth", "name": "隐身", "value": "全向宽带低可探测外形与吸波结构", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
    ],
    "cockpit": [
        {"key": "crew", "name": "乘员", "value": 2, "unit": "人",
         "source_type": "public", "source_ref": PUB + "；纵列双座", "confidence": 0.70},
        {"key": "glass", "name": "风挡", "value": "与机体共形的低反射座舱盖", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
    ],
    "intake": [
        {"key": "type", "name": "类型", "value": "背负式埋入进气道", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "count", "name": "数量", "value": 2, "unit": "侧",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    ],
    "weapon_bay": [
        {"key": "position", "name": "位置", "value": "机腹主弹舱", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        {"key": "load", "name": "挂载量", "value": "未公开", "unit": "",
         "source_type": "public", "source_ref": "官方未公布载弹量与弹药型号", "confidence": 0.20},
    ],
    "landing_gear": [
        {"key": "count", "name": "数量", "value": 3, "unit": "组",
         "source_type": "public", "source_ref": PUB + "；前起落架 1 + 主起落架 2", "confidence": 0.60},
    ],
    "nozzle": [
        {"key": "type", "name": "类型", "value": "背部埋入式矩形喷口", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        {"key": "treat", "name": "红外处理", "value": "喷口上置 + 遮蔽式排气降低红外特征", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
    ],
    "control_surface": [
        {"key": "type", "name": "类型", "value": "升降副翼 + 阻力方向舵", "unit": "",
         "source_type": "public", "source_ref": PUB + "；无垂尾布局的偏航控制手段", "confidence": 0.55},
        {"key": "count", "name": "数量", "value": 4, "unit": "片",
         "source_type": "public", "source_ref": "本模型几何设定（左右各 2 组）", "confidence": 0.35},
    ],
}
CARD_TEXT["b21"] = {
    "span_m": "40 m（公开估计）",
    "payload": "常规 + 核打击能力",
    "power": "未公开",
}
SPEC_KEYS["b21"] = ["span_m", "length_m", "power", "max_speed_mach",
                    "payload", "service_year"]
NULL_FIELDS["b21"] = [
    ("__model__", "动力/推力", "官方未公开发动机型号与推力，留空"),
    ("__model__", "载弹量与弹药型号", "官方未公开，留空"),
    ("weapon_bay", "挂载量", "未公开"),
    ("flying_wing", "RCS", "未公开"),
]


# ================================================================ 统计
def summary():
    out = {}
    for code in MODEL_PARAMS:
        keys = PART_PARAMS.get(code, {})
        out[code] = {
            "model_params": len(model_params(code)),
            "parts_with_params": len(keys),
            "part_params": sum(len(part_params(code, k)) for k in keys),
            "null_fields": len(NULL_FIELDS.get(code, [])),
        }
    return out


# ================================================================ 通用 API（与 partparams 一致）
def model_params(code):
    return [p for p in MODEL_PARAMS.get(code, []) if p.get("value") is not None]


def part_params(code, key):
    rows = PART_PARAMS.get(code, {}).get(key, [])
    return [p for p in rows if p.get("value") is not None]


def spec_rows(code, limit=6):
    by = {p["key"]: p for p in model_params(code)}
    keys = SPEC_KEYS.get(code) or list(by.keys())
    rows = [dict(by[k]) for k in keys if k in by]
    for p in model_params(code):
        if p["key"] not in keys:
            rows.append(dict(p))
    out = rows[:limit]
    short = CARD_TEXT.get(code, {})
    for p in out:
        p["card_text"] = short.get(p["key"]) or format_value(p)
    return out


def compact(code, key, n=3, sep=" · "):
    rows = part_params(code, key)[:n]
    return sep.join("%s %s" % (p["name"], format_value(p)) for p in rows)


def stats(code):
    return {"model": len(model_params(code)),
            "parts": sum(len(part_params(code, k)) for k in PART_PARAMS.get(code, {})),
            "part_keys": len(PART_PARAMS.get(code, {})),
            "null_fields": len(NULL_FIELDS.get(code, []))}