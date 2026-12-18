# -*- coding: utf-8 -*-
import io
# 1) 短写法改完整
p1 = r'D:\work\天穹谋断\破甲\_scripts\blender\partparams.py'
s1 = io.open(p1, encoding='utf-8').read()
s1 = s1.replace('"launch_method": "8 联装垂发",', '"launch_method": "8 联装发射车垂直热发射",')
s1 = s1.replace('"launch_method": "4 联装垂直冷发射",', '"launch_method": "4 联装发射车垂直冷发射",')
s1 = s1.replace('"launch_method": "9P78-1 倾斜/垂直",', '"launch_method": "9P78-1 发射车倾斜/垂直",')
io.open(p1, 'w', encoding='utf-8').write(s1)
print('card text widened')

# 2) 清单：有参数时 note 只留 1 行，参数行下移
p2 = r'D:\work\天穹谋断\破甲\_scripts\blender\annotate.py'
s2 = io.open(p2, encoding='utf-8').read()
old = """        nl = wrap(d, p["note"], font("reg", note_sz), TW)
        lead = note_sz * 1.18
        for j, ln in enumerate(nl[:2]):
            text(d, (TXX, yy + 44 + j * lead), ln, font("reg", note_sz), DIM)
        # 部件参数：小一号字、#8fa3bf、紧凑排列（最多 2 行）
        plines = pack_runs(d, param_segments(P, i), font("mono", par_sz),
                           font("reg", par_sz), TW, 2)
        par_y = y + step - 36
        for j, ln in enumerate(plines):
            draw_runs(d, (TXX, par_y + j * (par_sz * 1.26)), ln,
                      font("mono", par_sz), font("reg", par_sz), PARAM)"""
new = """        nl = wrap(d, p["note"], font("reg", note_sz), TW)
        lead = note_sz * 1.18
        has_par = bool(P[i].get("params"))
        note_lines = 1 if has_par else 2
        for j, ln in enumerate(nl[:note_lines]):
            text(d, (TXX, yy + 44 + j * lead), ln, font("reg", note_sz), DIM)
        # 部件参数：小一号字、#8fa3bf、紧凑排列（最多 2 行），起点随 note 行数下移
        plines = pack_runs(d, param_segments(P, i), font("mono", par_sz),
                           font("reg", par_sz), TW, 2)
        par_y = yy + 44 + note_lines * lead + 8
        for j, ln in enumerate(plines):
            draw_runs(d, (TXX, par_y + j * (par_sz * 1.30)), ln,
                      font("mono", par_sz), font("reg", par_sz), PARAM)"""
if old in s2:
    s2 = s2.replace(old, new)
    io.open(p2, 'w', encoding='utf-8').write(s2)
    print('list layout fixed')
else:
    print('annotate anchor miss')
