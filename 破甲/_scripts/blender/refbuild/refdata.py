# -*- coding: utf-8 -*-
"""refdata.py — 量测数据访问层：把 measure.json 变成建模可直接用的曲线

约定：
  * 所有 x 沿型号主轴（+X，艏/艏/机头 -> 尾），单位 m
  * z 以量测图的轮廓最低点为 0（侧视图中最低像素），单位 m
  * half 为半宽（俯视图轮廓到中线），单位 m
"""
import json, os
import numpy as np

REF = r"D:\work\天穹谋断\破甲\_ref"
_CACHE = {}


def load(code):
    if code in _CACHE:
        return _CACHE[code]
    p = os.path.join(REF, code, "measure.json")
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    _CACHE[code] = d
    return d


def prof(code, view):
    """返回 (xs, lo, hi) 三个等长数组"""
    v = load(code)["views"][view]
    s = v["sections"]
    return (np.array([q["x"] for q in s]),
            np.array([q.get("z_lo", q.get("half_y_lo")) for q in s]),
            np.array([q.get("z_hi", q.get("half_y_hi")) for q in s]))


def smooth(a, k=3, passes=1):
    k = max(3, int(k) | 1)          # 只接受奇数核，否则长度会变
    a = np.asarray(a, dtype=float).copy()
    for _ in range(passes):
        if len(a) < k:
            return a
        pad = np.r_[np.repeat(a[0], k // 2), a, np.repeat(a[-1], k // 2)]
        a = np.convolve(pad, np.ones(k) / k, mode="valid")
    return a


def sample(code, view, xs, which="lo", smooth_k=0, clamp=None):
    """在任意 x 处取样；which='lo'/'hi'"""
    X, lo, hi = prof(code, view)
    arr = lo if which == "lo" else hi
    if smooth_k:
        arr = smooth(arr, smooth_k)
    v = np.interp(np.asarray(xs, dtype=float), X, arr)
    if clamp is not None:
        v = np.clip(v, clamp[0], clamp[1])
    return v


def sample_plan(code, view, xs, key="half_y"):
    v = load(code)["views"][view]["sections"]
    X = np.array([q["x"] for q in v])
    Y = np.array([q[key] for q in v])
    return np.interp(np.asarray(xs, dtype=float), X, Y)


def monotone_aft(x, x0, x1, v0, v1, p=2.0):
    """x0..x1 之间从 v0 平滑过渡到 v1（幂曲线）"""
    t = np.clip((np.asarray(x, float) - x0) / max(x1 - x0, 1e-6), 0, 1)
    return v0 + (v1 - v0) * (t ** p)


# ================================================================ M1A2 人工读格点
# 参考图：m1a2_2_side_view_of_australian_m1a1_abrams_turret_d.jpg（澳军演习侧视照）
# 读数方法：refbuild/grid.py 叠加 2% 网格 -> 读像素后按"炮盾->炮塔尾板"锚定比例
# 说明：照片下缘被草丛遮挡、炮口出画，故**竖向轮廓**取公开尺寸，**横向特征位**取读数。
M1A2 = {
    # 归一化：0 = 炮口端（出画），1 = 车体尾板；由 车体长 7.93 m / 全长 9.83 m 反推
    "L_total": 9.83, "L_hull": 7.93, "W": 3.66, "H": 2.44,
    "x_mantlet": 4.06,          # 炮盾前面
    "x_turret_face": 4.35,      # 炮塔前斜面起点
    "x_turret_rear": 8.05,      # 炮塔尾板（不含尾篮）
    "x_basket_rear": 8.95,      # 尾篮后缘
    "x_hull_front": 0.00,
    "x_hull_rear": 7.93,
    "z_deck": 1.62,             # 车体顶甲板
    "z_turret_roof": 2.44,      # 炮塔顶
    "z_turret_base": 1.62,
    "z_gun": 2.02,              # 炮管轴线
    "z_glacis_bot": 1.05,       # 首上装甲下缘
    "gun_len_exposed": 4.06,    # 炮口到炮盾
    "n_wheel": 7,
    "wheel_d": 0.673,
    "wheel_x0": 0.98,           # 第一负重轮中心
    "wheel_dx": 1.03,           # 轮距
    "track_w": 0.635,
}
