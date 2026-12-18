import {marked,Renderer} from 'marked';
import DOMPurify from 'dompurify';
import katex from 'katex';
import 'katex/dist/katex.min.css';
const esc=(s:string)=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]!));
export function manuscriptPreview(content:string){
 const formulas:string[]=[];
 const source=content.replace(/\$\$([\s\S]+?)\$\$\s*(?:\((\d+)\))?|\\\[([\s\S]+?)\\\]|\\\((.+?)\\\)|(?<!\$)\$(?!\$)([^$\n]+)\$(?!\$)/g,(whole,display,number,bracket,paren,inline)=>{
  const block=display!==undefined||bracket!==undefined,expr=display??bracket??paren??inline;
  let html='';
  try{html=katex.renderToString(expr.trim(),{displayMode:block,throwOnError:true,trust:false,maxExpand:1000,maxSize:16,output:'htmlAndMathml'});}catch{html=`<code class="math-error">公式格式需修正：${esc(expr)}</code>`;}
  formulas.push(`<span class="${block?'math-block':'math-inline'}">${html}${number?`<span class="equation-number">(${number})</span>`:''}</span>`);
  return `TQMATHPLACEHOLDER${formulas.length-1}END`;
 });
 const renderer=new Renderer();
 const researchAsset=(href:string)=>{const m=/^(?:\/research-assets\/|(?:\.\/)?assets\/)([A-Za-z0-9._-]+)$/.exec(href||'');return m?m[1]:''};
 renderer.image=({href,text})=>{
  if(/^artifact:\/\/art_[a-f0-9]{16}$/.test(href))return `<figure><img src="/api/v1/artifacts/${href.slice(11)}/download?inline=true" alt="${esc(text)}" loading="lazy"><figcaption>${esc(text)}</figcaption></figure>`;
  const asset=researchAsset(href);
  return asset?`<figure><img src="/research-assets/${esc(asset)}" alt="${esc(text)}" loading="lazy"><figcaption>${esc(text)}</figcaption></figure>`:'';
 };
 renderer.html=()=>'';
 let html=marked.parse(source,{renderer,async:false}) as string;
 html=html.replace(/TQMATHPLACEHOLDER(\d+)END/g,(_,index)=>formulas[Number(index)]||'');
 return DOMPurify.sanitize(html,{FORBID_TAGS:['iframe','object','embed','form','input','video','audio','source','style','link'],FORBID_ATTR:['onerror','onload']});
}
