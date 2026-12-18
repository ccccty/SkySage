"""模型网关：思考型模型的空正文/截断重试、多段内容解析与 thinking 兼容回退。"""
import json
import httpx
import pytest
from test_platform import client
from backend import core, model_gateway

def configure():
    core.save_settings({"llm_mode": "provider", "model_base_url": "https://model.example/v1",
                        "model": "mock-thinking", "api_key": "test-key"})

def use_transport(handler, monkeypatch):
    real = httpx.Client
    monkeypatch.setattr(model_gateway.httpx, "Client", lambda **kwargs: real(transport=httpx.MockTransport(handler), **kwargs))

def reply(content, finish="stop", reasoning=None, usage=None):
    message = {"content": content}
    if reasoning is not None:
        message["reasoning_content"] = reasoning
    return httpx.Response(200, json={"choices": [{"index": 0, "message": message, "finish_reason": finish}],
                                     "usage": usage or {"completion_tokens": 20}})

def test_empty_content_retries_without_thinking(client, monkeypatch):
    configure()
    seen = []
    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        if len(seen) == 1:
            return reply("", finish="length", reasoning="思考占满预算",
                         usage={"completion_tokens": 6000, "completion_tokens_details": {"reasoning_tokens": 6000}})
        return reply("## 阶段正文\n完整内容")
    use_transport(handler, monkeypatch)
    text, meta = model_gateway.chat([{"role": "user", "content": "写一段"}])
    assert text == "## 阶段正文\n完整内容"
    assert meta["attempts"] == 2 and meta["thinking_disabled"] is True
    assert seen[0]["max_tokens"] == 6000 and "thinking" not in seen[0]
    assert seen[1]["max_tokens"] == 6000 and seen[1]["thinking"] == {"type": "disabled"}

def test_content_parts_are_joined(client, monkeypatch):
    configure()
    def handler(request):
        return reply([{"type": "text", "text": "甲"}, {"type": "text", "text": "乙"}])
    use_transport(handler, monkeypatch)
    text, meta = model_gateway.chat([{"role": "user", "content": "写"}])
    assert text == "甲乙" and meta["attempts"] == 1

def test_truncated_content_retries_with_larger_budget(client, monkeypatch):
    configure()
    seen = []
    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        if len(seen) == 1:
            return reply("半截正文", finish="length", usage={"completion_tokens": 6000})
        return reply("完整正文")
    use_transport(handler, monkeypatch)
    text, meta = model_gateway.chat([{"role": "user", "content": "写"}])
    assert text == "完整正文" and meta["attempts"] == 2
    # 截断时先关闭思考（预算不变），仍失败才加倍预算。
    assert seen[1]["thinking"] == {"type": "disabled"} and seen[1]["max_tokens"] == 6000

def test_thinking_rejection_falls_back_to_plain_request(client, monkeypatch):
    configure()
    seen = []
    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        if body.get("thinking"):
            return httpx.Response(400, json={"error": {"message": "unknown field thinking"}})
        if len(seen) == 1:
            return reply("")
        return reply("回退成功")
    use_transport(handler, monkeypatch)
    text, meta = model_gateway.chat([{"role": "user", "content": "写"}])
    assert text == "回退成功"
    assert seen[1]["thinking"] == {"type": "disabled"}
    assert seen[2].get("thinking") is None and seen[2]["max_tokens"] == 12000
    assert meta["attempts"] == 3

def test_persistent_truncation_reports_length_with_usage(client, monkeypatch):
    configure()
    def handler(request):
        return reply("只有半截", finish="length", usage={"completion_tokens": 6000,
                                                          "completion_tokens_details": {"reasoning_tokens": 5000}})
    use_transport(handler, monkeypatch)
    with pytest.raises(ValueError) as err:
        model_gateway.chat([{"role": "user", "content": "写"}])
    assert "模型回复被截断" in str(err.value) and "reasoning_tokens" in str(err.value)

def test_empty_reasoning_only_reports_actionable_error(client, monkeypatch):
    configure()
    def handler(request):
        return reply("", finish="stop", reasoning="只有思考没有正文")
    use_transport(handler, monkeypatch)
    with pytest.raises(ValueError) as err:
        model_gateway.chat([{"role": "user", "content": "写"}])
    assert "模型没有返回有效正文" in str(err.value)
    assert "思考" in str(err.value)
