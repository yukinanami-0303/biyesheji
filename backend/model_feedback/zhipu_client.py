"""通过智谱标准 API 发送单次判分请求。"""

from dataclasses import dataclass
from http.client import HTTPException
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


API_KEY_ENV = "ZHIPU_API_KEY"
CHAT_COMPLETIONS_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
MODEL = "glm-4.7-flash"
FREE_MODELS = (MODEL, "glm-4-flash-250414")
MAX_OUTPUT_TOKENS = 2048
HTTP_ERROR_HINTS = {
    "1113": "账号处于欠费状态，请查看控制台账单。",
    "1302": "账号达到请求速率限制，请降低请求频率。",
    "1305": "模型当前繁忙，请稍后再试。",
    "1308": "已达到使用上限，请查看控制台的额度与重置时间。",
    "1310": "已达到周或月使用上限，请查看额度与重置时间。",
    "1311": "当前订阅未开放所选模型，请核对模型访问权限。",
    "1315": "密钥仅限企业编程套餐，请使用模型标准 API 密钥。",
}


class ModelRequestError(RuntimeError):
    """模型请求失败或平台没有返回完整的文本。"""


@dataclass(frozen=True)
class ModelReply:
    content: str
    usage: dict[str, int]


def _http_error_message(error: HTTPError) -> str:
    fallback = f"智谱 API 请求失败（HTTP {error.code}）"
    try:
        with error:
            data = json.loads(error.read(4096))
        code = str(data["error"]["code"])
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return fallback
    if len(code) != 4 or not code.isascii() or not code.isdecimal():
        return fallback
    # 只显示数字错误码和本地提示，避免输出远端响应原文。
    return f"智谱 API 请求失败（HTTP {error.code}，业务码 {code}）{HTTP_ERROR_HINTS.get(code, '')}"


def request_grade(
    prompt: str, *, api_key: str, model: str = MODEL, timeout: float = 30
) -> ModelReply:
    """发送一次非流式请求，返回正文和平台报告的 Token 用量。"""
    if model not in FREE_MODELS:
        raise ModelRequestError("请选择已配置的智谱免费模型")

    key = api_key.strip()
    if not key:
        raise ModelRequestError(f"缺少 {API_KEY_ENV} 环境变量")
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ModelRequestError(f"{API_KEY_ENV} 格式无效")
    request = Request(
        CHAT_COMPLETIONS_URL,
        data=json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "max_tokens": MAX_OUTPUT_TOKENS,
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request.add_unredirected_header("Authorization", f"Bearer {key}")

    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    except HTTPError as error:
        raise ModelRequestError(_http_error_message(error)) from error
    except (OSError, HTTPException) as error:
        raise ModelRequestError("智谱 API 连接失败或响应超时") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ModelRequestError("智谱 API 的 HTTP 响应不是可读取的 JSON") from error

    try:
        choice = data["choices"][0]
        finish_reason = choice["finish_reason"]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise ModelRequestError("智谱 API 响应缺少模型回复") from error
    if finish_reason == "length":
        raise ModelRequestError("模型输出达到长度限制，回复不完整")
    if finish_reason != "stop" or not isinstance(content, str) or not content.strip():
        raise ModelRequestError("智谱 API 未正常返回完整的模型正文")

    usage_data = data.get("usage")
    usage = {}
    if isinstance(usage_data, dict):
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            count = usage_data.get(field)
            if type(count) is int and count >= 0:
                usage[field] = count

    # 兼容模型将整个 JSON 对象放在一个代码块中的情况。
    lines = content.strip().splitlines()
    if len(lines) >= 3 and lines[0].lower() in {"```json", "```"} and lines[-1] == "```":
        content = "\n".join(lines[1:-1])
    return ModelReply(content=content, usage=usage)
