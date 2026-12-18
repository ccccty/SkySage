"""异常体系：与契约的错误码、HTTP 状态码一一对应。

契约错误体：{"detail": {"code": "...", "message": "...", "request_id": "..."}}
"""

from __future__ import annotations

from typing import Any


class SourcingError(Exception):
    """所有业务异常的基类；to_dict() 负责拼契约错误体。"""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str | None = None, *, extra: dict[str, Any] | None = None) -> None:
        self.message = message or self.code
        self.extra = extra or {}
        super().__init__(self.message)

    def to_dict(self, request_id: str | None = None) -> dict[str, Any]:
        detail: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.extra:
            detail.update(self.extra)
        if request_id:
            detail["request_id"] = request_id
        return {"detail": detail}


class PlatformNotSupported(SourcingError):
    """平台未接入 / 该平台不支持此能力 -> 501。"""

    status_code = 501
    code = "platform_not_supported"


class FetchFailed(SourcingError):
    """上游抓取失败（网络、超时、代理、页面无数据）-> 502。"""

    status_code = 502
    code = "fetch_failed"


class ParseFailed(SourcingError):
    """拿到了响应但解析不出契约字段 -> 502。"""

    status_code = 502
    code = "parse_failed"


class LoginRequired(SourcingError):
    """需要登录态（cookie）才能做的操作 -> 400，带可读提示。"""

    status_code = 400
    code = "login_required"


class NotFound(SourcingError):
    """资源不存在 -> 404。"""

    status_code = 404
    code = "not_found"


class BadRequest(SourcingError):
    """参数错误 -> 400。"""

    status_code = 400
    code = "bad_request"


class RateLimited(SourcingError):
    """并发/频率超限 -> 429。"""

    status_code = 429
    code = "rate_limited"
