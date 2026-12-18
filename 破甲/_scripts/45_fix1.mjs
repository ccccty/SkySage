import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
async function t1(name,path,opts){ const r=await api(path,opts); console.log('== '+name, r.code, r.msg, 'KEYS', Object.keys(r).join(',')  , 'SIZE', JSON.stringify(r).length); if(r.object!==undefined) console.log('   OBJ', typeof r.object, Array.isArray(r.object)?('array['+r.object.length+']'):JSON.stringify(r.object).slice(0,300)); await sleep(500); return r; }
await t1('source/query p1','/server-api/api/search/intelligence/source/query',{method:'POST',data:{page:1,size:16,key:'',sourceIds:[null]}});
await t1('source/query p1b','/server-api/api/search/intelligence/source/query',{method:'POST',data:{page:1,size:16,key:'',sourceIds:[]}});
await t1('military-video','/server-api/api/search/intelligence/military-video-query',{method:'POST',data:{page:1,size:100,sourceIds:null,key:'',plateName:''}});
await t1('pipelines','/server-api/api/search/mts/api/pipelines',{method:'GET'});
await t1('pizza','/server-api/api/search/mts/api/pizza',{method:'GET'});