"""日志脱敏：避免密码、令牌、密钥等敏感信息写入日志。"""
import logging
import re

SENSITIVE_RE = re.compile(
    r"(password|new_password|old_password|token|authorization|cookie|api_key|secret)([\"']?\s*[:=]\s*[\"']?)([^\s\"',}]+)",
    re.I,
)


def mask_secrets(text: str) -> str:
    return SENSITIVE_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


class SecretFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = mask_secrets(str(record.msg))
            if record.args:
                if isinstance(record.args, dict):
                    record.args = {
                        k: "***" if re.search(r"password|token|secret|key", str(k), re.I) else (mask_secrets(v) if isinstance(v, str) else v)
                        for k, v in record.args.items()
                    }
                else:
                    # 仅对字符串参数脱敏，保留数字等类型以兼容 %d 等日志格式
                    record.args = tuple(mask_secrets(a) if isinstance(a, str) else a for a in record.args)
        except Exception:
            pass
        return True
