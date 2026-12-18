import fs from 'node:fs/promises';
const recs=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/api/_capture_full_headers.json','utf8'));
const r=recs.find(x=>x.url.includes('intelligence/query'));
const sign=r.headers.sign, rid=r.headers.requestId, body=r.postData;
const buf=Buffer.from(sign,'base64');
console.log('SIGN LEN', sign.length, 'DECODED LEN', buf.length);
console.log('DECODED HEX HEAD', buf.slice(0,16).toString('hex'));
console.log('AS LATIN1', JSON.stringify(buf.toString('latin1')));
console.log('RID', rid, 'BODY LEN', body.length, 'RID+BODY', rid.length+body.length);
const mine=Buffer.from(rid+body,'utf8');
console.log('MINE LEN', mine.length);
console.log('MATCH', buf.equals(mine));
// try hex of md5
import crypto from 'node:crypto';
console.log('md5', crypto.createHash('md5').update(rid+body).digest('hex'));
console.log('sha256b64', crypto.createHash('sha256').update(rid+body).digest('base64'));