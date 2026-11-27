"""上传入口与文件代理的加固点。

代理的鉴权边界已有 ``test_chat_attachment_ownership`` 覆盖，这里补两块原来完全
没有断言的部分：

1. 上传入口只收白名单图片类型、各自的大小上限，并且对象名强制带业务前缀 +
   用户 id（对象名是后面「是不是你的」唯一凭据）；
2. 代理响应头：「对话图片」是鉴权后才返回的，不能带 public 缓存出门，否则共享
   缓存会把一份已鉴权响应发给下一个请求；同时禁止浏览器嗅探。
"""
from __future__ import annotations

import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi import UploadFile

from app.services.storage import storage_service as svc


class _Db:
    """只够 upload_* 用的桩：记录 add/commit，并回答头像数量（上传前的配额检查）。"""

    def __init__(self, avatar_count: int = 0):
        self.added = []
        self.committed = False
        self.avatar_count = avatar_count

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True

    def query(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def count(self):
        return self.avatar_count


_PNG_HEADER = b"\x89PNG\r\n\x1a\n"
_JPEG_HEADER = b"\xff\xd8\xff\xe0"
_WEBP_HEADER = b"RIFF\x00\x00\x00\x00WEBP"


def _sample_bytes(content_type: str | None) -> bytes:
    if content_type == "image/jpeg":
        return _JPEG_HEADER + b"jpegdata"
    if content_type == "image/webp":
        return _WEBP_HEADER + b"webpdata"
    return _PNG_HEADER + b"pngdata"


def _upload(content: bytes, content_type: str | None, filename: str = "a.png") -> UploadFile:
    return UploadFile(
        filename=filename,
        file=BytesIO(content),
        headers={"content-type": content_type or ""},
    )


class _FakeStorage:
    """拦住真实 MinIO/OSS 写入，只记录对象名。"""

    def __init__(self):
        self.puts: list[str] = []

    def __call__(self, object_name, content, content_type):
        self.puts.append(object_name)


def _patched_storage() -> tuple:
    fake = _FakeStorage()
    return (
        patch.object(svc, "_provider", return_value="minio"),
        patch.object(svc, "_upload_minio", side_effect=fake),
        patch.object(svc, "_file_url", side_effect=lambda name: f"/api/files/{name}"),
    )


class AllowedTypesTest(unittest.TestCase):
    def test_rejects_non_image_content_types(self):
        for content_type in ("text/html", "image/svg+xml", "application/pdf", "", None):
            with self.subTest(content_type=content_type):
                with self.assertRaises(Exception) as ctx:
                    svc.upload_avatar(_Db(), 7, _upload(b"x", content_type))
                self.assertEqual(getattr(ctx.exception, "code", None), 400)

    def test_rejects_oversized_avatar(self):
        with self.assertRaises(Exception) as ctx:
            svc.upload_avatar(_Db(), 7, _upload(b"x" * (svc.MAX_SIZE + 1), "image/png"))
        self.assertEqual(getattr(ctx.exception, "code", None), 400)

    def test_all_image_upload_entries_share_one_limit(self):
        # 三个上传口共用 MAX_SIZE：恰好到上限能过，多 1 字节在任何一个口都被挡。
        patches = _patched_storage()
        at_limit = _PNG_HEADER + b"x" * (svc.MAX_SIZE - len(_PNG_HEADER))
        oversize = _PNG_HEADER + b"x" * (svc.MAX_SIZE + 1 - len(_PNG_HEADER))
        with patches[0], patches[1], patches[2]:
            for upload in (svc.upload_avatar, svc.upload_announcement_image, svc.upload_ai_chat_image):
                with self.subTest(upload=upload.__name__):
                    upload(_Db(), 7, _upload(at_limit, "image/png"))
                    with self.assertRaises(Exception) as ctx:
                        upload(_Db(), 7, _upload(oversize, "image/png"))
                    self.assertEqual(getattr(ctx.exception, "code", None), 400)

    def test_rejects_mismatched_magic_bytes(self):
        # 伪装成 image/png 的 HTML/脚本必须被魔数校验拒绝
        patches = _patched_storage()
        with patches[0], patches[1], patches[2]:
            with self.assertRaises(Exception) as ctx:
                svc.upload_avatar(_Db(), 7, _upload(b"<html><script>alert(1)</script></html>", "image/png"))
            self.assertEqual(getattr(ctx.exception, "code", None), 400)


class _CountingStream:
    """按请求的大小产出字节，并记录被读走多少；用来证明「边读边判」。"""

    def __init__(self, total: int):
        self.total = total
        self.read_bytes = 0

    def read(self, size: int = -1) -> bytes:
        remaining = max(self.total - self.read_bytes, 0)
        take = remaining if size is None or size < 0 else min(size, remaining)
        self.read_bytes += take
        return b"x" * take


class StreamingLimitTest(unittest.TestCase):
    """先读后判 = 上传者决定进程分配多少内存，这里固定「边读边判」的行为。"""

    def test_oversized_upload_is_cut_off_before_being_buffered(self):
        stream = _CountingStream(svc.MAX_SIZE * 8)
        file = UploadFile(filename="big.png", file=stream, headers={"content-type": "image/png"})

        with self.assertRaises(Exception) as ctx:
            svc.upload_avatar(_Db(), 1, file)

        self.assertEqual(getattr(ctx.exception, "code", None), 400)
        self.assertLessEqual(stream.read_bytes, svc.MAX_SIZE + svc.CHUNK_SIZE)
        self.assertLess(stream.read_bytes, stream.total, "超限后不该继续把剩余内容读进内存")

    def test_declared_size_rejects_without_reading_anything(self):
        stream = _CountingStream(svc.MAX_SIZE * 8)
        file = UploadFile(
            filename="big.png",
            file=stream,
            size=svc.MAX_SIZE + 1,
            headers={"content-type": "image/png"},
        )

        with self.assertRaises(Exception) as ctx:
            svc.upload_avatar(_Db(), 1, file)

        self.assertEqual(getattr(ctx.exception, "code", None), 400)
        self.assertEqual(stream.read_bytes, 0)


class ObjectNameTest(unittest.TestCase):
    def test_avatar_object_name_carries_owner_and_suffix(self):
        db = _Db()
        first, second, third = _patched_storage()
        with first, second, third:
            result = svc.upload_avatar(db, 42, _upload(_sample_bytes("image/png"), "image/png"))

        self.assertTrue(result["object_name"].startswith("avatar/42_"), result["object_name"])
        self.assertTrue(result["object_name"].endswith(".png"))
        self.assertEqual(db.added[0].user_id, 42)
        self.assertEqual(db.added[0].object_name, result["object_name"])
        self.assertEqual(db.added[0].file_type, "avatar")
        self.assertTrue(db.committed)

    def test_ai_chat_object_name_carries_owner(self):
        db = _Db()
        first, second, third = _patched_storage()
        with first, second, third:
            result = svc.upload_ai_chat_image(db, 9, _upload(_sample_bytes("image/webp"), "image/webp"))

        self.assertTrue(result["object_name"].startswith("ai-chat/9_"))
        self.assertTrue(result["object_name"].endswith(".webp"))

    def test_announcement_object_name_has_no_owner(self):
        # 公告图对外公开，对象名里不带 user id。
        db = _Db()
        first, second, third = _patched_storage()
        with first, second, third:
            result = svc.upload_announcement_image(db, 3, _upload(_sample_bytes("image/png"), "image/png"))
        tail = result["object_name"].split("announcement/", 1)[1]
        self.assertFalse(tail.startswith("3_"), tail)

    def test_every_uploaded_object_passes_the_proxy_allowlist(self):
        # 写进去的对象名必须能过代理的白名单，否则上传成功但页面读不出来。
        for fn, content_type in (
            (svc.upload_avatar, "image/png"),
            (svc.upload_ai_chat_image, "image/jpeg"),
            (svc.upload_announcement_image, "image/webp"),
        ):
            with self.subTest(fn.__name__):
                first, second, third = _patched_storage()
                with first, second, third:
                    result = fn(_Db(), 5, _upload(_sample_bytes(content_type), content_type))
                self.assertTrue(svc.is_allowed_object_name(result["object_name"]), result["object_name"])


class StreamHeaderTest(unittest.TestCase):
    def test_private_object_is_not_publicly_cacheable(self):
        headers = svc._stream_cache_headers("ai-chat/7_ab.png")
        self.assertIn("private", headers["Cache-Control"])
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertNotIn("public", headers["Cache-Control"])

    def test_public_object_keeps_long_cache(self):
        headers = svc._stream_cache_headers("avatar/7_ab.png")
        self.assertIn("public", headers["Cache-Control"])

    def test_both_disable_sniffing(self):
        for name in ("avatar/7_ab.png", "ai-chat/7_ab.png"):
            with self.subTest(name=name):
                self.assertEqual(svc._stream_cache_headers(name)["X-Content-Type-Options"], "nosniff")


if __name__ == "__main__":
    unittest.main()
