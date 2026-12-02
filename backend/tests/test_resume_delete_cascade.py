"""删除简历的级联清理契约。

无外键约束：删除简历必须显式清掉对话消息、会话与版本快照（删除确认
弹窗已向用户告知「对话记录一并删除」），PDF 缓存文件同步清理。
"""
import unittest
from unittest.mock import patch

from sqlalchemy import select

from app.core.exceptions import AppException
from app.models.ai_chat import AiChatMessage, AiChatSession
from app.models.resume import Resume, ResumeVersion
from app.services.resume_service import delete_resume
from tests.sqlite_support import sqlite_session


def _open_cascade_session():
    return sqlite_session(
        Resume.__table__,
        AiChatSession.__table__,
        AiChatMessage.__table__,
        ResumeVersion.__table__,
    )


def _seed_resume_bundle(db, *, resume_id: int, user_id: int, session_id: int, msg_id: int, version_id: int):
    db.add(
        Resume(
            id=resume_id,
            user_id=user_id,
            title=f"简历 {resume_id}",
            resume_data={"basics": {"name": f"用户{user_id}"}},
            template_config={},
        )
    )
    db.add(AiChatSession(id=session_id, user_id=user_id, resume_id=resume_id, title="默认会话"))
    db.add(
        AiChatMessage(
            id=msg_id,
            session_id=session_id,
            user_id=user_id,
            resume_id=resume_id,
            role="user",
            content="帮我润色",
        )
    )
    db.add(
        ResumeVersion(
            id=version_id,
            resume_id=resume_id,
            resume_title=f"简历 {resume_id}",
            resume_data={"basics": {"name": f"用户{user_id}"}},
            template_config={},
        )
    )
    db.commit()


class DeleteResumeCascadeTest(unittest.TestCase):
    def test_delete_cleans_target_resume_only_and_preserves_siblings(self):
        with _open_cascade_session() as db:
            _seed_resume_bundle(db, resume_id=3, user_id=7, session_id=30, msg_id=300, version_id=3000)
            _seed_resume_bundle(db, resume_id=4, user_id=7, session_id=40, msg_id=400, version_id=4000)

            with patch("app.services.resume_service.delete_cached_pdfs") as pdfs:
                delete_resume(db, 7, 3)

            pdfs.assert_called_once_with(3)
            # 简历 3 及其级联表必须清空
            self.assertIsNone(db.get(Resume, 3))
            self.assertEqual(db.scalars(select(AiChatSession).where(AiChatSession.resume_id == 3)).all(), [])
            self.assertEqual(db.scalars(select(AiChatMessage).where(AiChatMessage.resume_id == 3)).all(), [])
            self.assertEqual(db.scalars(select(ResumeVersion).where(ResumeVersion.resume_id == 3)).all(), [])

            # 同用户的另一份简历 4 及其会话、消息、版本必须完好无损
            self.assertIsNotNone(db.get(Resume, 4))
            self.assertEqual(len(db.scalars(select(AiChatSession).where(AiChatSession.resume_id == 4)).all()), 1)
            self.assertEqual(len(db.scalars(select(AiChatMessage).where(AiChatMessage.resume_id == 4)).all()), 1)
            self.assertEqual(len(db.scalars(select(ResumeVersion).where(ResumeVersion.resume_id == 4)).all()), 1)

    def test_delete_rejects_foreign_resume(self):
        with _open_cascade_session() as db:
            _seed_resume_bundle(db, resume_id=3, user_id=999, session_id=30, msg_id=300, version_id=3000)

            with patch("app.services.resume_service.delete_cached_pdfs") as pdfs:
                with self.assertRaises(AppException):
                    delete_resume(db, 7, 3)

            pdfs.assert_not_called()
            self.assertIsNotNone(db.get(Resume, 3))
            self.assertEqual(len(db.scalars(select(AiChatSession)).all()), 1)
            self.assertEqual(len(db.scalars(select(AiChatMessage)).all()), 1)
            self.assertEqual(len(db.scalars(select(ResumeVersion)).all()), 1)


if __name__ == "__main__":
    unittest.main()
