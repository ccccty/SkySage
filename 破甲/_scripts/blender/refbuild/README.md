# refbuild — 参考图驱动重建（F-35A / M1A2 / 伯克 Flight III）

按「量测 → 放样 → 对比 → 迭代」重建三个型号，替代原先凭经验摆几何体的做法。

## 文件

| 文件 | 作用 |
|---|---|
| refetch.py | Commons 抓取（经代理 127.0.0.1:7897，写 _ref/<code>/manifest.json 与 _ref/_sources.md） |
| grab.py / fetch_patient.py | 按确切文件名抓单张 / 限流时长间隔重试 |
| measure.py | **量测**：二值化 → 填实线图 → 连通域 → 取目标视图 → 以实际米长归一化(px_per_m) → 沿主轴每 2% 采截面 → measure.json + <view>_mask.png / <view>_ref.png |
| refdata.py | 量测数据访问层（prof/sample/smooth/monotone_aft + M1A2 格点读数表） |
| grid.py | 人工读格点工具（裁切 + 2% 网格），用于照片类参考（m1a2） |
| ref_f35a.py / ref_m1a2.py / ref_ab.py | 三个型号构建器（截面放样 + 特征件取量测坐标） |
| refrender.py | 与参考图同视角的正交侧视/俯视渲染（side / top / top_h） |
| build_ref.py | Blender 入口：注册构建器 → vehiclelib.main（合体+爆炸+GLB+JSON+标注）→ 正交渲染 |
| compare.py | 对比图（参考/渲染/叠加 + IoU）；无三视图的型号走 photo 并置模式 |
| verify.py | 逐站轮廓偏差表（米 / % 全长） |
| _pipe.py | 总管道：建模 → 对比 → 同步 apps/web/public/models → 刷新 index.json |

## 复跑

```
# 全量（三个型号，含标注与 web 同步）
D:\work\天穹谋断\.venv\Scripts\python.exe D:\work\天穹谋断\破甲\_scripts\blender\refbuild\_pipe.py

# 单个型号 + 预览质量
...\_pipe.py f35a --preview --no-annotate

# 只重算量测
...\measure.py f35a m1a2 ab_flight3
```

单型号建模+渲染（3200×1800 / 128 采样 / 合体+爆炸 + 标注 + 两张正交图）实测 22–27 s；
全流程（含对比与同步）≈ 2 min，远低于 8 min 上限。

## 量测口径

* 侧视：逐列取上/下缘，z 以轮廓最低点为 0；px_per_m = 轮廓像素长 / 实际全长
* 俯视（飞机）：逐行取左右缘，半宽 = 到中线距离；机头朝上
* 平面（舰船）：逐列取上下缘，半宽 =（下-上）/2；舰首朝右
* 线图（burke.gif）先 fill_shape() 把闭合轮廓内部填实，避免只取到轮廓线导致剪影退化
