# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\shot_weapons.mjs'
s = io.open(p, encoding='utf-8').read()
s = s.replace("const md5=(s)=>{const c=require('crypto');return c.createHash('md5').update(s).digest('hex').slice(0,12)};\n", "")
io.open(p, 'w', encoding='utf-8').write(s)
print('cleaned', 'require(' in s)
