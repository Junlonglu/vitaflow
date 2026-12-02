"""基本信息字段级修改校验单测（经统一入口 validate_propose_change）。"""
import unittest

from app.services.ai_chat_service import validate_propose_change


CURRENT = {
    "basics": {
        "name": "张三",
        "title": "后端工程师",
        "location": "广州",
        "phone": "13800138000",
    },
    "summary": {"content": "五年前端经验"},
    "education": [{"school": "某大学"}],
    "skills": [{"name": "Python"}],
}


def _history():
    return [
        {"role": "user", "content": "帮我把地点从广州改成深圳"},
        {"role": "assistant", "content": "好的，我已准备好修改方案。"},
    ]


class ValidateBasicsFieldUpdateTest(unittest.TestCase):
    def test_valid_field_level_location_change(self):
        optimized, suggestions, issue = validate_propose_change(
            CURRENT,
            [{"section": "basics", "proposed": {"location": "深圳"}}],
            _history(),
            "帮我把地点从广州改成深圳",
        )
        self.assertEqual(issue, "")
        self.assertIsNotNone(optimized)
        self.assertEqual(optimized["basics"]["location"], "深圳")
        self.assertEqual(optimized["basics"]["name"], "张三")
        self.assertEqual(optimized["basics"]["phone"], "13800138000")
        self.assertIn("所在城市", suggestions[0])
        self.assertIn("基本信息", suggestions[0])

    def test_hallucinated_quantified_result_is_blocked(self):
        optimized, suggestions, issue = validate_propose_change(
            CURRENT,
            [{"section": "basics", "proposed": {"phone": "13999999999"}}],
            _history(),
            "帮我把地点从广州改成深圳",
        )
        self.assertIsNone(optimized)
        self.assertEqual(suggestions, [])
        self.assertIn("量化", issue)

    def test_no_actual_change_is_reported(self):
        optimized, suggestions, issue = validate_propose_change(
            CURRENT,
            [{"section": "basics", "proposed": {"location": "广州"}}],
            _history(),
            "保持地点不变",
        )
        self.assertIsNone(optimized)
        self.assertEqual(suggestions, [])
        self.assertIn("变化", issue)

    def test_empty_or_missing_basics_is_rejected(self):
        for basics in (None, {}, {"location": ""}):
            with self.subTest(basics=basics):
                optimized, suggestions, issue = validate_propose_change(
                    CURRENT,
                    [{"section": "basics", "proposed": basics}],
                    _history(),
                )
                self.assertIsNone(optimized)
                self.assertEqual(suggestions, [])
                self.assertTrue(issue)


if __name__ == "__main__":
    unittest.main()
