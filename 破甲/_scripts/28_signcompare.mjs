import fs from 'node:fs/promises';
import crypto from 'node:crypto';
const log=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/api/_tour_requests.json','utf8'));
const rec=log.find(r=>r.url.includes('intelligence/query'));
console.log('RID', rec.requestIdH);
console.log('SIGN', rec.sign);
console.log('SIGNLEN', (rec.sign||'').length);
console.log('BODY', rec.postData);
const rid=rec.requestIdH, body=rec.postData||'';
const variants={
  b64_rid_body: Buffer.from(rid+body,'utf8').toString('base64'),
  b64_rid: Buffer.from(rid,'utf8').toString('base64'),
  b64_body: Buffer.from(body,'utf8').toString('base64'),
  md5_rid_body: crypto.createHash('md5').update(rid+body).digest('hex'),
  sha256_rid_body: crypto.createHash('sha256').update(rid+body).digest('hex'),
};
for(const [k,v] of Object.entries(variants)) console.log(k, v===rec.sign?'*** MATCH ***':v.slice(0,80));
// try base64 of various concatenations
const cands=[rid+body, body+rid, rid, body, rid+'&'+body];
for(const c of cands){
  const b=Buffer.from(c,'utf8').toString('base64');
  const u=Buffer.from(c,'utf8').toString('base64url');
  if(b===rec.sign||u===rec.sign) console.log('MATCH plain', JSON.stringify(c.slice(0,40)));
}