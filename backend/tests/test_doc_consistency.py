"""文档里的「事实陈述」必须与代码一致。

`docs/` 里有一批可核对的断言式陈述：模块数、模板数、工具白名单、提示词章节、
简历字段表、z-index 档位、索引完整性。它们原来只能靠人肉读，改代码后静默漂走
——2026-12 审计时，`PROJECT-OVERVIEW` 的六处计数落后了半年（services 31 vs 35、
迁移 46 vs 52、`api/ai.py` 900 行 vs 1432 行）。

做法与 `test_cross_layer_contracts.py` 一致：**不检查文档写得漂不漂亮，只把文档
承诺的数字/集合解析出来，与源文件解析出来的值比对**。失败信息直接说「该改哪一句」，
省掉下一个人再翻代码确认的时间。

约定：
- 只校验有唯一事实源的陈述。行数、测试文件数这类每次提交都变的量**不进文档**
  （否则每加一个测试文件就要改一次文档，护栏会退化成噪声）——后两条断言就是
  用来挡住「又把它们写回来」的。
- 正则很脆：改文档措辞就要同步改这里的 pattern，这是这类护栏的固有成本。
"""
from __future__ import annotations

import re
from pathlib import Path

from app.core.resume_schema import SECTIONS, schema_compact

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS = REPO_ROOT / "docs"


def _read(relative: str) -> str:
    path = REPO_ROOT / relative
    assert path.exists(), f"文档 / 源文件不存在：{relative}"
    return path.read_text(encoding="utf-8")


def _count_py(directory: str) -> int:
    """目录下参与业务的模块数：不含 __init__.py 与子包。"""
    return len(
        [item for item in (REPO_ROOT / directory).glob("*.py") if item.name != "__init__.py"]
    )


def _claim(pattern: str, text: str, *, where: str, group: int = 1) -> str:
    match = re.search(pattern, text)
    assert match, f"在 {where} 里找不到这句陈述（正则：{pattern}）——改措辞就同步改断言"
    return match.group(group)


# ---------------------------------------------------------------------------
# PROJECT-OVERVIEW §4 仓库结构：模块数与迁移 head
# ---------------------------------------------------------------------------


class TestRepoStructureCounts:
    """这几个数字「看一眼目录就知道」，写完就没人复查，所以最该被钉住。"""

    def test_api_modules(self) -> None:
        overview = _read("docs/PROJECT-OVERVIEW.md")
        claimed = int(_claim(r"#\s*(\d+)\s*个路由模块", overview, where="§4 仓库结构"))
        actual = _count_py("backend/app/api")
        assert claimed == actual, f"PROJECT-OVERVIEW §4 写 {claimed} 个路由模块，实际 {actual} 个"

    def test_service_modules(self) -> None:
        overview = _read("docs/PROJECT-OVERVIEW.md")
        claimed = int(_claim(r"#\s*(\d+)\s*个业务服务", overview, where="§4 仓库结构"))
        actual = _count_py("backend/app/services")
        assert claimed == actual, f"PROJECT-OVERVIEW §4 写 {claimed} 个业务服务，实际 {actual} 个"

    def test_model_modules(self) -> None:
        overview = _read("docs/PROJECT-OVERVIEW.md")
        claimed = int(_claim(r"#\s*(\d+)\s*个 SQLAlchemy 模块", overview, where="§4 仓库结构"))
        actual = _count_py("backend/app/models")
        assert claimed == actual, f"PROJECT-OVERVIEW §4 写 {claimed} 个模型模块，实际 {actual} 个"

    def test_schema_modules(self) -> None:
        overview = _read("docs/PROJECT-OVERVIEW.md")
        claimed = int(_claim(r"#\s*(\d+)\s*个 Pydantic 模块", overview, where="§4 仓库结构"))
        actual = _count_py("backend/app/schemas")
        assert claimed == actual, f"PROJECT-OVERVIEW §4 写 {claimed} 个 schema 模块，实际 {actual} 个"

    def test_migration_count_and_head(self) -> None:
        overview = _read("docs/PROJECT-OVERVIEW.md")
        match = re.search(r"#\s*(\d+)\s*个迁移（head `?([a-z0-9_]+)`?）", overview)
        assert match, (
            "PROJECT-OVERVIEW §4 的迁移行格式变了（应形如「52 个迁移（head 0052_xxx）」）"
        )
        count_claim, head_claim = match.groups()
        files = sorted(p.stem for p in (REPO_ROOT / "backend/alembic/versions").glob("*.py"))
        assert int(count_claim) == len(files), (
            f"PROJECT-OVERVIEW §4 写 {count_claim} 个迁移，实际 {len(files)} 个"
        )
        assert head_claim == files[-1], (
            f"文档里的迁移 head 是 {head_claim}，实际最新是 {files[-1]}"
        )

    def test_test_file_count_is_not_hardcoded(self) -> None:
        """测试文件数每周都变，写死必然过期——护栏挡的是「又写回来」。"""
        assert not re.search(r"#\s*\d+\s*个测试文件", _read("docs/PROJECT-OVERVIEW.md")), (
            "PROJECT-OVERVIEW §4 又写死了测试文件数；改成「按域分文件，pytest -q 全量」"
        )

    def test_line_counts_are_not_hardcoded(self) -> None:
        assert not re.search(r"约\s*\d+(?:\.\d+)?k\s*行", _read("docs/PROJECT-OVERVIEW.md")), (
            "PROJECT-OVERVIEW §4 又写了代码行数；这类数字每次重构都失准，删掉"
        )


# ---------------------------------------------------------------------------
# 模板数量：常量表 / 模板文件 / 文档三处一致
# ---------------------------------------------------------------------------


class TestTemplateCount:
    def test_templates_match_files_and_docs(self) -> None:
        from app.services.template_service import TEMPLATES

        files = len(list((REPO_ROOT / "backend/app/templates/resume").glob("*.html")))
        assert len(TEMPLATES) == files, (
            f"TEMPLATES 有 {len(TEMPLATES)} 条，templates/resume/ 有 {files} 个 .html"
        )
        overview = _read("docs/PROJECT-OVERVIEW.md")
        for pattern in (r"#\s*(\d+) 套 Jinja2 简历模板", r"(\d+) 套模板：`classic`"):
            claimed = int(_claim(pattern, overview, where="PROJECT-OVERVIEW"))
            assert claimed == files, f"PROJECT-OVERVIEW 写 {claimed} 套模板，实际 {files} 套"


# ---------------------------------------------------------------------------
# AI 工具白名单：文档表 == agent.ts 的 tools 数组
# ---------------------------------------------------------------------------


class TestToolWhitelist:
    def test_doc_table_matches_agent_tools(self) -> None:
        agent = _read("ai-service/src/agent.ts")
        block = re.search(r"tools:\s*\[(.*?)\n\s*\],", agent, re.S)
        assert block, "没在 agent.ts 里找到 tools: [...] 数组——改写法就同步改这条断言"
        declared = set(re.findall(r'"([a-z_]+)"', block.group(1)))

        doc = _read("docs/ai/resume-agent.md")
        table = doc.split("## 4. 工具契约", 1)[1].split("\n## ", 1)[0]
        documented = set(re.findall(r"^\|\s*`([a-z_]+)`\s*\|", table, re.M))

        assert documented == declared, (
            "resume-agent.md §4 的工具表与 agent.ts 白名单不一致："
            f"只在文档 {sorted(documented - declared)}，只在代码 {sorted(declared - documented)}"
        )

    def test_overview_heading_matches_optional_search(self) -> None:
        """总览 §7.6 标题写「N 个常驻 + M 个可选」，两个数字必须与代码注册的工具数一致。"""
        overview = _read("docs/PROJECT-OVERVIEW.md")
        match = re.search(r"### 7\.6 工具清单（白名单：(\d+) 个常驻 \+ (\d+) 个可选）", overview)
        assert match, (
            "§7.6 标题格式变了（应形如「工具清单（白名单：5 个常驻 + 1 个可选）」）"
        )
        doc_always, doc_optional = int(match.group(1)), int(match.group(2))

        agent = _read("ai-service/src/agent.ts")
        block = re.search(r"tools:\s*\[(.*?)\n\s*\],", agent, re.S)
        assert block, "没在 agent.ts 里找到 tools: [...] 数组"
        declared = set(re.findall(r'"([a-z_]+)"', block.group(1)))
        optional = {"web_search"} if "web_search" in declared else set()
        always_on = declared - optional

        assert doc_always == len(always_on), (
            f"§7.6 常驻工具数写了 {doc_always}，但 agent.ts 里实际为 {len(always_on)}（{sorted(always_on)}）"
        )
        assert doc_optional == len(optional), (
            f"§7.6 可选工具数写了 {doc_optional}，但 agent.ts 里实际为 {len(optional)}（{sorted(optional)}）"
        )
        assert "web_search" in declared and "SEARCH_PROVIDER" in _read("ai-service/src/config.ts"), (
            "§7.6 声称有可选工具 web_search，但 agent.ts / config.ts 里找不到它"
        )


# ---------------------------------------------------------------------------
# 提示词：章节名与体量
# ---------------------------------------------------------------------------


def _default_system_prompt() -> str:
    source = _read("ai-service/src/prompt.ts")
    match = re.search(r"DEFAULT_SYSTEM_PROMPT\s*=\s*`(.*?)`", source, re.S)
    assert match, "没在 prompt.ts 里找到 DEFAULT_SYSTEM_PROMPT 模板字符串"
    return match.group(1)


class TestSystemPrompt:
    def test_sections_match_doc(self) -> None:
        actual = set(re.findall(r"^# (.+)$", _default_system_prompt(), re.M))
        row = next(
            line
            for line in _read("docs/ai/resume-agent.md").splitlines()
            if line.startswith("| 常驻 |")
        )
        claimed = set(re.findall(r"`# ([^`]+)`", row))
        assert claimed, "resume-agent.md 的「常驻」行里没列出系统提示词章节名"
        assert actual == claimed, (
            "resume-agent.md 列的提示词章节与 prompt.ts 不一致："
            f"文档 {sorted(claimed)}，代码 {sorted(actual)}"
        )

    def test_length_close_to_doc(self) -> None:
        claimed = int(_claim(r"约 (\d+) 字符", _read("docs/ai/resume-agent.md"), where="resume-agent.md"))
        actual = len(_default_system_prompt())
        assert abs(actual - claimed) / claimed <= 0.05, (
            f"resume-agent.md 写「约 {claimed} 字符」，实际 {actual}；改了提示词就更新这个数字"
        )

    def test_schema_compact_length_exact(self) -> None:
        """字段清单随上下文下发，长度直接进 prompt 成本，必须与文档一致。"""
        claimed = int(_claim(r"全量 (\d+) 字符", _read("docs/ai/resume-agent.md"), where="resume-agent.md"))
        actual = len(schema_compact())
        assert claimed == actual, (
            f"resume-agent.md 写 schema_compact 全量 {claimed} 字符，实际 {actual}——"
            "字段表变了就把数字改掉（它同时是「模型每轮要背多少」的度量）"
        )


# ---------------------------------------------------------------------------
# 简历字段表：文档 §5 表格 == SECTIONS
# ---------------------------------------------------------------------------


def _schema_doc_table() -> dict[str, str]:
    """只取「模块 | 标题字段 | 字段」那张三列表，避开 §6.1 的分类表。"""
    lines = _read("docs/data/resume-schema.md").splitlines()
    start = next(
        (
            i
            for i, line in enumerate(lines)
            if line.startswith("| 模块 |") and "字段" in line
        ),
        None,
    )
    assert start is not None, "resume-schema.md 里找不到「| 模块 | 标题字段 | 字段 |」表头"

    table: dict[str, str] = {}
    for line in lines[start + 2:]:  # 跳过表头与分隔行
        if not line.startswith("|"):
            break
        module_match = re.match(r"\|\s*`([a-z_]+)`(?:（对象）)?\s*\|", line)
        if not module_match:
            continue
        table[module_match.group(1)] = line
    assert table, "resume-schema.md 里没解析到字段表行"
    return table


class TestResumeSchemaDoc:
    def test_module_set_matches(self) -> None:
        documented = set(_schema_doc_table())
        assert documented == set(SECTIONS), (
            "resume-schema.md 的模块集合与 SECTIONS 不一致："
            f"只在文档 {sorted(documented - set(SECTIONS))}，"
            f"只在代码 {sorted(set(SECTIONS) - documented)}"
        )

    def test_each_field_documented(self) -> None:
        table = _schema_doc_table()
        for module, section in SECTIONS.items():
            fields = getattr(section, "fields", None) or section.get("fields")
            expected = set(fields.keys()) if hasattr(fields, "keys") else {
                getattr(field, "key", field) for field in fields
            }
            documented = set(re.findall(r"`([a-z_]+)`", table[module]))
            missing = expected - documented
            assert not missing, (
                f"resume-schema.md 的 `{module}` 行缺字段 {sorted(missing)}；"
                "加了字段就同步文档（前端表单与 AI 写入共用这份契约）"
            )


# ---------------------------------------------------------------------------
# 设计系统：z-index 档位表 == wb-theme.css 的 @utility
# ---------------------------------------------------------------------------


class TestDesignTokens:
    def test_z_index_table_matches_css(self) -> None:
        css = _read("frontend/src/styles/wb-theme.css")
        declared = {
            name: int(value)
            for name, value in re.findall(
                r"@utility z-([a-z-]+)\s*\{\s*z-index:\s*(\d+);\s*\}", css
            )
        }
        assert declared, "没在 wb-theme.css 里解析出 @utility z-* 档位"

        documented = {
            name: int(value)
            for name, value in re.findall(
                r"^\|\s*[^|]+\|\s*`z-([a-z-]+)`\s*\|\s*(\d+)\s*\|",
                _read("docs/design-system.md"),
                re.M,
            )
        }
        assert documented == declared, (
            "design-system.md 的 z-index 表与 wb-theme.css 不一致："
            f"只在文档 {sorted(set(documented) - set(declared))}，"
            f"只在代码 {sorted(set(declared) - set(documented))}，"
            f"值不同 {[(k, documented[k], declared[k]) for k in documented.keys() & declared.keys() if documented[k] != declared[k]]}"
        )

    def test_no_bare_z_index_in_overview(self) -> None:
        """总览里写裸 `z-[数字]` 会让人绕过 token 体系。"""
        bare = re.findall(r"z-\[\d+\]", _read("docs/PROJECT-OVERVIEW.md"))
        assert not bare, f"PROJECT-OVERVIEW 里还有裸 z-index {bare}，改成对应的语义 token"

    def test_small_font_exemptions_are_known_files(self) -> None:
        """<12px 只允许出现在已知例外文件里，防止新代码扩散。"""
        allowed = {
            "HeroSection.vue",     # 首页微缩 A4 纸插画
            "BrandLogo.vue",       # 品牌副标
            "ResumeCard.vue",      # 徽标 / 时间戳，待改
            "AiLoading.vue",       # 待改
            "DateTimePicker.vue",  # 待改
        }
        offenders = {
            path.name
            for path in (REPO_ROOT / "frontend/src").rglob("*")
            if path.suffix in {".vue", ".ts"}
            and re.search(
                r"text-\[(?:10|10\.5|11)px\]",
                path.read_text(encoding="utf-8", errors="ignore"),
            )
        }
        assert offenders <= allowed, (
            "以下文件用了 <12px 字号，但不在 design-system §1 的例外清单里："
            f"{sorted(offenders - allowed)}——要么改成 text-xs，要么补进清单并说明理由"
        )


# ---------------------------------------------------------------------------
# 文档引用：不写行号、索引完整
# ---------------------------------------------------------------------------


class TestDocHygiene:
    def test_ai_docs_have_no_line_numbers(self) -> None:
        """行号三个月就漂到无关代码；这两篇已改为按符号名定位。"""
        for name in ("docs/ai/ai-call-flows.md", "docs/ai/ai-chat-pending-change.md"):
            hits = re.findall(r"[A-Za-z0-9_/]+\.(?:py|ts|vue):\d+", _read(name))
            assert not hits, f"{name} 里又出现了行号引用 {hits[:3]}，改用函数名定位"

    def test_every_doc_is_indexed(self) -> None:
        """没进索引的文档等于不存在（docs/README.md 的约定）。"""
        index = _read("docs/README.md")
        missing = [
            path.relative_to(DOCS).as_posix()
            for path in DOCS.rglob("*.md")
            if path.name != "README.md" and path.name not in index
        ]
        assert not missing, f"这些文档没进 docs/README.md 索引：{missing}"

    def test_index_links_resolve(self) -> None:
        broken = [
            target
            for target in re.findall(r"\]\((\./[^)#]+)\)", _read("docs/README.md"))
            if not (DOCS / target[2:]).exists()
        ]
        assert not broken, f"docs/README.md 里这些链接指向不存在的文件：{broken}"

    def test_agents_doc_navigation_paths_exist(self) -> None:
        paths = set(re.findall(r"`(docs/[^`]+\.md)`", _read("AGENTS.md")))
        missing = sorted(path for path in paths if not (REPO_ROOT / path).exists())
        assert not missing, f"AGENTS.md 文档导航里的路径已失效：{missing}"
