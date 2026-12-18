
import fs from 'node:fs/promises';
const d='D:/work/天穹谋断/破甲/api/';
const m=JSON.parse(await fs.readFile(d+'_server_api_api_auth_jwt_app_menus.json','utf8'));
const o=m.object;
console.log('TYPE', Array.isArray(o)?'array':typeof o, Array.isArray(o)?o.length:Object.keys(o||{}));
console.log(JSON.stringify(o).slice(0,3000));
