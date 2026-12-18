# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
s = io.open(p, encoding='utf-8').read()
old = """                <div v-for="p in detail.params" :key="p.name"><dt>{{ p.name }}</dt><dd>{{ p.value }}</dd></div>"""
new = """                <div v-for="p in detail.params" :key="p.name"><dt>{{ p.name }}</dt><dd>{{ p.value }}{{ p.unit ? ' ' + p.unit : '' }}</dd></div>"""
if old in s:
    s = s.replace(old, new)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('unit fixed')
else:
    print('anchor miss')
