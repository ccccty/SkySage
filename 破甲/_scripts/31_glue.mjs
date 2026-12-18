import fs from 'node:fs/promises';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
for(const kw of ['__wbindgen_add_to_stack_pointer','index-BrKEq8Fh.wasm','getStringFromWasm0','wasm-bindgen','__wbg_getRandomValues','encode_str']){
  let i=t.indexOf(kw);
  console.log('\n===== '+kw+' @'+i+' =====');
  if(i>0) console.log(t.slice(Math.max(0,i-1500), i+1500));
}