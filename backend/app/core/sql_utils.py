from __future__ import annotations

_MAX_INT64 = (1 << 63) - 1


def escape_like(value: str) -> str:
    """转义 SQL LIKE 通配符，配合 escape='\\\\' 使用。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def parse_positive_int64(value: str) -> int | None:
    """仅当输入为纯 ASCII 十进制数字且落在正 64 位有符号整数范围内时返回 int，否则 None。"""
    if not value or not value.isascii() or not value.isdigit() or len(value) > 19:
        return None
    num = int(value)
    return num if 0 < num <= _MAX_INT64 else None
