# -*- coding: utf-8 -*-
"""partparams.py — 天穹谋断 / 破甲：四个型号的型号级 + 部件级参数库（数据层，纯常量）

取值纪律：
  * 只写公开可查 / 文献可支撑的值；source_type 取 "public"（公开通识）或 "doc"（库内文献）。
  * 拿不准的一律不写（缺字段胜过错值），交付报告里单列留空项。
  * 数值保持数字类型（200 而非 "200"），qualitative 描述才用字符串。
  * 每条带 unit；纯定性条目 unit 为空串。
  * confidence 为人工校准的置信度（0–1），meta 记录口径来源（如 model_geometry = 本模型几何量测）。

被 missilelib.py（建模渲染时写入 parts.json / model.json / anno.json）
与 apply_params.py（写 DB + 同步前端）共同引用。
"""

PUB = "公开资料（CSIS Missile Threat / 厂商与官方公开条目等公开通识）"

# ---------------------------------------------------------------- 型号级参数
MODEL_PARAMS = {
    "thaad": [
        {"key": "range_km", "name": "最大射程", "value": 200, "unit": "km",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "intercept_altitude_km", "name": "拦截高度", "value": "40–150", "unit": "km",
         "source_type": "public", "source_ref": PUB + "；拦截高度区间", "confidence": 0.75,
         "meta": {"min": 40, "max": 150}},
        {"key": "max_speed_mach", "name": "最大速度", "value": 8.24, "unit": "马赫",
         "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        {"key": "launch_method", "name": "发射方式", "value": "8 联装发射车垂直热发射", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "warhead", "name": "战斗部", "value": "动能碰撞 KKV（无爆炸性战斗部）", "unit": "",
         "source_type": "public", "source_ref": PUB + "；动能杀伤飞行器", "confidence": 0.85},
        {"key": "guidance", "name": "制导体制", "value": "惯导 + 红外成像末制导（直接碰撞）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "service_year", "name": "服役年份", "value": 2008, "unit": "年",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
    ],
    "tomahawk": [
        {"key": "range_km", "name": "最大射程", "value": 1600, "unit": "km",
         "source_type": "public", "source_ref": PUB + "；Block IV 射程", "confidence": 0.80},
        {"key": "max_speed_mach", "name": "巡航速度", "value": 0.72, "unit": "马赫",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "launch_method", "name": "发射方式", "value": "MK-41 垂直发射系统 / 潜艇鱼雷管水下发射", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        {"key": "warhead", "name": "战斗部", "value": "常规单一式爆破杀伤（WDU-36，约 454 kg）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "guidance", "name": "制导体制", "value": "惯导 + GPS + DSMAC 景象匹配 / TERCOM 地形匹配", "unit": "",
         "source_type": "doc", "source_ref": "A02828（Block III 集成双通道 GPS 接收机，与既有巡航导航系统组合）",
         "confidence": 0.80},
        {"key": "service_year", "name": "服役年份", "value": 1983, "unit": "年",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "length_m", "name": "弹长", "value": 5.56, "unit": "m",
         "source_type": "public", "source_ref": PUB, "confidence": 0.85},
    ],
    "s400_48n6": [
        {"key": "range_km", "name": "最大射程", "value": 250, "unit": "km",
         "source_type": "public", "source_ref": PUB + "；48N6 系列远界", "confidence": 0.80},
        {"key": "intercept_altitude_km", "name": "拦截高度", "value": "0.01–30", "unit": "km",
         "source_type": "public", "source_ref": PUB + "；射高区间", "confidence": 0.70,
         "meta": {"min": 0.01, "max": 30}},
        {"key": "max_speed_mach", "name": "最大速度", "value": 6.2, "unit": "马赫",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
        {"key": "launch_method", "name": "发射方式", "value": "4 联装发射车垂直冷发射", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        {"key": "warhead", "name": "战斗部", "value": "高爆破片杀伤 180 kg", "unit": "kg",
         "source_type": "public", "source_ref": PUB, "confidence": 0.75},
        {"key": "guidance", "name": "制导体制", "value": "无线电指令 + 半主动雷达末制导（TVM）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "service_year", "name": "服役年份", "value": 2007, "unit": "年",
         "source_type": "public", "source_ref": PUB + "；S-400 系统服役年份", "confidence": 0.70},
    ],
    "iskander": [
        {"key": "range_km", "name": "最大射程", "value": 500, "unit": "km",
         "source_type": "public", "source_ref": "公开条目 missilethreat.csis.org/missile/ss-26-2（9K720 Iskander 射程 up to 500 km）",
         "confidence": 0.85},
        {"key": "apogee_km", "name": "弹道顶点", "value": 50, "unit": "km",
         "source_type": "public", "source_ref": PUB + "；准弹道飞行顶点（概略）", "confidence": 0.50},
        {"key": "max_speed_mach", "name": "最大速度", "value": 6.5, "unit": "马赫",
         "source_type": "public", "source_ref": PUB, "confidence": 0.55},
        {"key": "launch_method", "name": "发射方式", "value": "9P78-1 发射车倾斜/垂直发射（2 联装）", "unit": "",
         "source_type": "public", "source_ref": PUB + "；TEL 运输起竖发射车", "confidence": 0.75},
        {"key": "warhead", "name": "战斗部", "value": "高爆 / 集束 / 侵彻 480 kg", "unit": "kg",
         "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        {"key": "guidance", "name": "制导体制", "value": "惯导 + 光学/雷达复合末制导（全程机动）", "unit": "",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        {"key": "service_year", "name": "服役年份", "value": 2006, "unit": "年",
         "source_type": "public", "source_ref": PUB, "confidence": 0.65},
    ],
}

GEOM = {"derived": "model_geometry", "note": "由本模型几何量测换算（非文献值）"}


def _g(key, name, value, unit, conf=0.5, ref=PUB):
    return {"key": key, "name": name, "value": value, "unit": unit,
            "source_type": "public", "source_ref": ref, "confidence": conf, "meta": dict(GEOM)}


# ---------------------------------------------------------------- 部件级参数
PART_PARAMS = {
    "thaad": {
        "seeker": [
            {"key": "seeker_type", "name": "体制", "value": "红外成像（InSb 焦平面阵列）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.75},
            {"key": "band", "name": "工作波段", "value": "中波红外 3–5 μm", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.55},
            {"key": "cooling", "name": "探测器冷却", "value": "制冷型焦平面（杜瓦制冷）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.50},
        ],
        "nose_cone": [
            {"key": "shape", "name": "气动外形", "value": "尖拱（切面卵形）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "material", "name": "材料", "value": "碳-酚醛 / 石英酚醛耐烧蚀复合材料", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.55},
            {"key": "thermal", "name": "防热方式", "value": "烧蚀防热", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "body": [
            {"key": "length_m", "name": "弹长", "value": 6.17, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.85},
            {"key": "diameter_m", "name": "弹径", "value": 0.37, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.85},
            {"key": "launch_mass_kg", "name": "发射重量", "value": 900, "unit": "kg",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "stages", "name": "级数", "value": 1, "unit": "级",
             "source_type": "public", "source_ref": PUB + "；单级固体", "confidence": 0.80},
        ],
        "control_section": [
            {"key": "actuator", "name": "执行机构", "value": "姿控推力器 + 气动舵机（复合控制）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.55},
            {"key": "control_mode", "name": "控制方式", "value": "直接力/气动复合，末段姿态修正", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "layout", "name": "布局", "value": "四片十字形小展弦比安定面", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        ],
        "fin_set": [
            {"key": "count", "name": "片数", "value": 4, "unit": "片",
             "source_type": "public", "source_ref": PUB + "；十字形布局", "confidence": 0.80},
            _g("span_m", "翼展", 0.98, "m", 0.50),
            {"key": "control_mode", "name": "控制方式", "value": "固定气动稳定面", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        ],
        "motor": [
            {"key": "propellant", "name": "推进剂", "value": "HTPB/AP/Al 复合固体推进剂", "unit": "",
             "source_type": "public", "source_ref": PUB + "；单级固体火箭发动机通用配方", "confidence": 0.70},
            {"key": "isp_s", "name": "比冲", "value": 260, "unit": "s",
             "source_type": "public", "source_ref": PUB + "；同级复合固体发动机典型真空比冲量级", "confidence": 0.45},
            {"key": "stages", "name": "级数", "value": 1, "unit": "级",
             "source_type": "public", "source_ref": PUB, "confidence": 0.80},
        ],
        "nozzle": [
            {"key": "nozzle_type", "name": "类型", "value": "固定锥形喷管", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.55},
            {"key": "material", "name": "材料", "value": "铜合金壳体 + 石墨/碳-碳喉衬", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.45},
            _g("exit_diameter_m", "出口直径", 0.30, "m", 0.50),
        ],
    },

    "tomahawk": {
        "nose_cone": [
            {"key": "shape", "name": "气动外形", "value": "钝头卵形整流罩", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "material", "name": "材料", "value": "复合材料（含导引头/引信窗口段）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.55},
            {"key": "function", "name": "功能", "value": "容纳末制导与战斗部前端，降低超声速阻力", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        ],
        "guidance_section": [
            {"key": "guidance", "name": "制导体制", "value": "惯导 + GPS + DSMAC 景象匹配 / TERCOM 地形匹配", "unit": "",
             "source_type": "doc", "source_ref": "A02828（Block III 将双通道 GPS 接收机与既有巡航导航系统集成）",
             "confidence": 0.80},
            {"key": "retarget", "name": "在飞重定目标", "value": "Block IV 双向卫星数据链支持在飞重定目标与航路更新", "unit": "",
             "source_type": "doc", "source_ref": "A02950（Tactical Tomahawk 支持在飞重定目标）", "confidence": 0.75},
            {"key": "gps_receiver", "name": "GPS 接收机", "value": "双通道（Block III 起集成）", "unit": "",
             "source_type": "doc", "source_ref": "A02828", "confidence": 0.70},
        ],
        "body": [
            {"key": "length_m", "name": "弹长", "value": 5.56, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.90},
            {"key": "diameter_m", "name": "弹径", "value": 0.52, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.90},
            {"key": "launch_mass_kg", "name": "发射重量", "value": 1600, "unit": "kg",
             "source_type": "public", "source_ref": PUB + "；含助推器", "confidence": 0.60},
            {"key": "warhead", "name": "战斗部", "value": "常规单一式爆破杀伤 454 kg（WDU-36）", "unit": "kg",
             "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        ],
        "wing_set": [
            {"key": "count", "name": "片数", "value": 2, "unit": "片",
             "source_type": "public", "source_ref": PUB + "；平直折叠弹翼", "confidence": 0.80},
            {"key": "span_m", "name": "翼展", "value": 2.67, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.85},
            {"key": "control_mode", "name": "控制方式", "value": "发射后展开，气动升力维持平飞", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "intake": [
            {"key": "intake_type", "name": "类型", "value": "涡扇发动机进气口（腹部埋入式）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "function", "name": "功能", "value": "巡航段为涡扇发动机持续供气", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "position", "name": "位置", "value": "弹体腹部，进气整流罩凸出", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        ],
        "booster": [
            {"key": "booster_type", "name": "类型", "value": "固体火箭助推器", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "function", "name": "功能", "value": "舰射/潜射型初始加速与水下出水", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "separation", "name": "分离方式", "value": "助推结束后轴向分离，转入涡扇巡航", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        ],
        "nozzle": [
            {"key": "nozzle_type", "name": "类型", "value": "涡扇发动机收敛喷管", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "material", "name": "材料", "value": "高温合金", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.50},
            _g("exit_diameter_m", "出口直径", 0.40, "m", 0.50),
        ],
    },

    "s400_48n6": {
        "seeker": [
            {"key": "seeker_type", "name": "体制", "value": "半主动雷达（TVM 末制导）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "function", "name": "功能", "value": "接收地面照射回波，跟踪目标并输出制导指令", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "antenna", "name": "天线形式", "value": "雷达天线罩内平板/抛物面天线", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.50},
        ],
        "nose_cone": [
            {"key": "material", "name": "材料", "value": "石英陶瓷 / 复合材料雷达罩", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.50},
            {"key": "thermal", "name": "防热方式", "value": "烧蚀防热", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "function", "name": "功能", "value": "保护导引头天线并降低超声速激波阻力", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "control_section": [
            {"key": "actuator", "name": "执行机构", "value": "伺服舵机（4 片前置舵）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "control_mode", "name": "控制方式", "value": "气动前置舵，初始段快速姿态响应", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "response_s", "name": "响应时间", "value": None, "unit": "s",
             "source_type": "public", "source_ref": "未公开", "confidence": 0.0},
        ],
        "body": [
            {"key": "length_m", "name": "弹长", "value": 7.50, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.85},
            {"key": "diameter_m", "name": "弹径", "value": 0.515, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.80},
            {"key": "launch_mass_kg", "name": "发射重量", "value": 1800, "unit": "kg",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "stages", "name": "级数", "value": 1, "unit": "级",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "interstage": [
            {"key": "function", "name": "功能", "value": "前后舱段过渡，内含分离与点火装置", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.65},
            {"key": "structure", "name": "结构形式", "value": "锥形过渡承力段", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        ],
        "motor": [
            {"key": "propellant", "name": "推进剂", "value": "AP/Al/HTPB 复合固体", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.65},
            {"key": "isp_s", "name": "比冲", "value": 250, "unit": "s",
             "source_type": "public", "source_ref": PUB + "；同级固体发动机典型量级", "confidence": 0.45},
            {"key": "stages", "name": "级数", "value": 1, "unit": "级",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "fin_set": [
            {"key": "count", "name": "片数", "value": 4, "unit": "片",
             "source_type": "public", "source_ref": PUB, "confidence": 0.80},
            _g("span_m", "翼展", 1.06, "m", 0.50),
            {"key": "control_mode", "name": "控制方式", "value": "气动稳定面", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        ],
        "nozzle": [
            {"key": "nozzle_type", "name": "类型", "value": "固定喷管", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "material", "name": "材料", "value": "铜合金壳体 / 碳-碳喉衬", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.45},
            _g("exit_diameter_m", "出口直径", 0.35, "m", 0.50),
        ],
    },

    "iskander": {
        "seeker": [
            {"key": "seeker_type", "name": "体制", "value": "光学（电视/红外成像）+ 雷达复合末制导", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "function", "name": "功能", "value": "末段成像匹配，修正落点并打击机动目标", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "ecm", "name": "抗干扰", "value": "复合体制 + 末段机动", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.55},
        ],
        "nose_cone": [
            {"key": "shape", "name": "气动外形", "value": "钝锥（兼顾再入防热与低可探测）", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "material", "name": "材料", "value": "碳-酚醛烧蚀材料", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.50},
            {"key": "thermal", "name": "防热方式", "value": "烧蚀防热", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.65},
        ],
        "body": [
            _g("length_m", "弹长", 7.2, "m", 0.60, PUB + "；公开值 7.2–7.3 m，取本模型几何值"),
            {"key": "diameter_m", "name": "弹径", "value": 0.92, "unit": "m",
             "source_type": "public", "source_ref": PUB, "confidence": 0.80},
            {"key": "launch_mass_kg", "name": "发射重量", "value": 3800, "unit": "kg",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
            {"key": "stages", "name": "级数", "value": 1, "unit": "级",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "control_section": [
            {"key": "actuator", "name": "执行机构", "value": "燃气舵 + 气动舵", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "control_mode", "name": "控制方式", "value": "气动/直接力复合，全程机动变轨", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "fin_set": [
            {"key": "count", "name": "片数", "value": 4, "unit": "片",
             "source_type": "public", "source_ref": PUB, "confidence": 0.80},
            _g("span_m", "翼展", 1.89, "m", 0.50),
            {"key": "control_mode", "name": "控制方式", "value": "气动 + 推力矢量复合", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
        ],
        "motor": [
            {"key": "propellant", "name": "推进剂", "value": "AP/Al/HTPB 复合固体", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "isp_s", "name": "比冲", "value": 245, "unit": "s",
             "source_type": "public", "source_ref": PUB + "；大直径固体发动机典型量级", "confidence": 0.40},
            {"key": "stages", "name": "级数", "value": 1, "unit": "级",
             "source_type": "public", "source_ref": PUB, "confidence": 0.70},
        ],
        "nozzle": [
            {"key": "nozzle_type", "name": "类型", "value": "大扩张比固定喷管", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.60},
            {"key": "material", "name": "材料", "value": "碳-碳喉衬 / 铜合金壳体", "unit": "",
             "source_type": "public", "source_ref": PUB, "confidence": 0.45},
            _g("exit_diameter_m", "出口直径", 0.66, "m", 0.50),
        ],
    },
}

# 明确留空（无法用公开资料确认，绝不编）：(part_key|'__model__', 字段, 口径说明)
NULL_FIELDS = {
    "thaad": [
        ("__model__", "典型单价", "未见稳定可信的公开单价口径，留空"),
        ("seeker", "作用距离", "末段捕获距离未公开"),
        ("seeker", "框架角/视场", "导引头视场未公开"),
        ("motor", "工作时间", "单级固体发动机燃烧时间未公开"),
        ("motor", "推力", "推力级未公开"),
        ("nozzle", "扩张比", "喷管几何未公开"),
    ],
    "tomahawk": [
        ("__model__", "典型单价", "批次差价大，公开数值不稳定，留空"),
        ("guidance_section", "导航精度(CEP)", "Block IV 精度未公开定量"),
        ("booster", "分离高度", "助推分离高度未公开"),
        ("intake", "进气流量", "发动机进气参数未公开"),
    ],
    "s400_48n6": [
        ("__model__", "典型单价", "出口合同价差异极大，留空"),
        ("seeker", "工作频段", "导引头频段未公开"),
        ("control_section", "响应时间", "舵机响应时间未公开"),
        ("nozzle", "扩张比", "喷管几何未公开"),
        ("motor", "工作时间", "燃烧时间未公开"),
    ],
    "iskander": [
        ("__model__", "典型单价", "无稳定公开单价，留空"),
        ("seeker", "作用距离", "末制导作用距离未公开"),
        ("nose_cone", "头锥长度", "再入体尺寸未公开定量"),
        ("motor", "推力", "推力级未公开"),
    ],
}


# SPEC 卡片展示的型号级条目（顺序即版面顺序）
SPEC_KEYS = ["range_km", "intercept_altitude_km", "max_speed_mach", "launch_method",
             "warhead", "guidance", "length_m"]


def model_params(code):
    return [p for p in MODEL_PARAMS.get(code, []) if p.get("value") is not None]


def part_params(code, key):
    rows = PART_PARAMS.get(code, {}).get(key, [])
    return [p for p in rows if p.get("value") is not None]


# SPEC 卡片上的短写法（小卡片放得下长值，也避免中文长句挤成一片）
CARD_TEXT = {
    "thaad": {
        "intercept_altitude_km": "40~150 km",
        "launch_method": "8 联装发射车垂直热发射",
        "warhead": "动能碰撞 KKV",
        "guidance": "惯导 + 红外成像",
    },
    "tomahawk": {
        "launch_method": "MK-41 垂发 / 鱼雷管",
        "warhead": "单一爆破 454 kg",
        "guidance": "惯导 + GPS + DSMAC/TERCOM",
    },
    "s400_48n6": {
        "intercept_altitude_km": "0.01~30 km",
        "launch_method": "4 联装发射车垂直冷发射",
        "warhead": "高爆破片 180 kg",
        "guidance": "指令 + 半主动雷达 TVM",
    },
    "iskander": {
        "launch_method": "9P78-1 发射车倾斜/垂直",
        "warhead": "高爆/集束/侵彻 480 kg",
        "guidance": "惯导 + 光学/雷达末制导",
    },
}


def spec_rows(code, limit=6):
    """型号级参数按 SPEC_KEYS 排序，返回前 limit 条（附 card_text 短写法）。"""
    by = {p["key"]: p for p in model_params(code)}
    rows = [dict(by[k]) for k in SPEC_KEYS if k in by]
    for p in model_params(code):
        if p["key"] not in SPEC_KEYS:
            rows.append(dict(p))
    out = rows[:limit]
    short = CARD_TEXT.get(code, {})
    for p in out:
        p["card_text"] = short.get(p["key"]) or format_value(p)
    return out


def format_value(p):
    """把参数值 + 单位格式化为一行紧凑文本。"""
    v = p.get("value")
    u = p.get("unit") or ""
    if isinstance(v, float):
        s = ("%.2f" % v).rstrip("0").rstrip(".")
    else:
        s = str(v)
    if u and u not in s:
        return "%s %s" % (s, u)
    return s


def compact(code, key, n=3, sep=" · "):
    """部件参数压成一行：「体制 红外成像 · 作用距离 12 km」。"""
    rows = part_params(code, key)[:n]
    return sep.join("%s %s" % (p["name"], format_value(p)) for p in rows)
