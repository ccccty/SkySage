import httpx
from .core import settings
from .security import bounded_json,service_url

class NeedsInput(Exception):
    pass

# 各提供方对文本字段的封装不同：DeepSeek/OpenAI 为字符串，部分兼容服务返回
# 多段内容（[{"type":"text","text":"..."}]）。这里统一收敛成字符串。
def _text(value):
    if isinstance(value,str):return value
    if isinstance(value,list):
        chunks=[]
        for part in value:
            if isinstance(part,str):chunks.append(part)
            elif isinstance(part,dict):
                if isinstance(part.get('text'),str):chunks.append(part['text'])
                elif isinstance(part.get('content'),str):chunks.append(part['content'])
        return ''.join(chunks)
    if isinstance(value,dict) and isinstance(value.get('text'),str):return value['text']
    return ''

def _detail(finish,content,reasoning,usage):
    reasoning_tokens=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
    return ('finish_reason='+str(finish)+'，正文 '+str(len(content))+' 字，思考 '+str(len(reasoning))+' 字，'
            'completion_tokens='+str(usage.get('completion_tokens'))+'，reasoning_tokens='+str(reasoning_tokens))

def model_config():
    cfg=settings(True)
    local=cfg.get("llm_mode")=="local"
    base=cfg.get("local_model_base_url","") if local else cfg["model_base_url"]
    model=cfg.get("local_model_name","") if local else cfg["model"]
    key=cfg.get("local_api_key","") if local else cfg["api_key"]
    if not base or not model:
        raise NeedsInput("本地 DeepSeek V4 尚未部署，请在系统设置中填写服务地址和模型名，或切换为模型提供商 API")
    if not local and not key:
        raise NeedsInput("模型提供商 API Key 未配置，请在系统设置填写后恢复任务")
    return service_url(base),model,key,local

def chat(messages, max_tokens=6000):
    if not isinstance(messages,list) or sum(len(str(m.get('content',''))) for m in messages)>160000:raise ValueError('模型上下文超过本地版大小限制（16 万字符），请缩小本次材料范围')
    base,model,key,local=model_config()
    headers={"Authorization":f"Bearer {key}"} if key else {}
    endpoint=base+("/chat/completions" if base.endswith("/v1") else "/chat/completions")
    # Both modes use an OpenAI-compatible protocol; the URL is entered explicitly.
    budget=max(64,int(max_tokens));disabled=False;thinking_ok=True;last=''
    # 推理型模型（如带 reasoning_content 的服务）会把预算先花在思考上，可能出现
    # 「正文为空 / 只有半截正文」。此时先关闭 thinking，再逐次加倍预算重试；
    # 只有重试后仍失败才报错，并且错误里带上 finish_reason 与 token 用量便于排查。
    for attempt in range(4):
        payload={"model":model,"messages":messages,"temperature":0.25,"max_tokens":budget}
        if disabled and thinking_ok:payload["thinking"]={"type":"disabled"}
        with httpx.Client(timeout=httpx.Timeout(300,connect=15)) as client:
            try:data=bounded_json(client,'POST',endpoint,headers=headers,json=payload)
            except httpx.HTTPStatusError as e:
                status=e.response.status_code
                if disabled and thinking_ok and status in {400,415,422}:
                    # 该兼容服务不认识 thinking 参数：回退为普通请求并加大预算。
                    thinking_ok=False;disabled=False;budget=min(max(budget*2,8000),32000)
                    last='服务不支持 thinking 参数（HTTP '+str(status)+'）'
                    continue
                raise ValueError(f"模型服务返回 HTTP {status}，请检查地址、模型名、权限和额度") from None
        try:choice=data["choices"][0];message=choice.get("message") or {}
        except (KeyError,IndexError,TypeError):
            raise ValueError("模型接口响应不符合 Chat Completions 协议")
        content=_text(message.get("content"));reasoning=_text(message.get("reasoning_content"))
        finish=choice.get("finish_reason");usage=data.get("usage",{}) or {}
        meta={"mode":"local" if local else "provider","model":model,"usage":usage,"base_url":base,
              "finish_reason":finish,"attempts":attempt+1,"thinking_disabled":bool(disabled),"max_tokens":budget}
        if content.strip() and finish not in {'length','max_tokens'}:
            return content,meta
        last=_detail(finish,content,reasoning,usage)
        # 正文为空或只有半截：下一步优先关闭思考；已经关闭过就加倍预算。
        if not disabled and thinking_ok:disabled=True
        else:budget=min(max(budget*2,8000),32000)
    if 'finish_reason=length' in last or 'finish_reason=max_tokens' in last:
        raise ValueError('模型回复被截断，请缩小写作范围或分章生成；未覆盖当前草稿（'+last+'）')
    raise ValueError('模型没有返回有效正文（'+last+'）')

def test_connection():
    text,meta=chat([{"role":"user","content":"请只回复 OK"}],max_tokens=64)
    return {"status":"success","reply":text[:200],"model":meta["model"],"mode":meta["mode"]}
