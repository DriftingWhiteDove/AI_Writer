"""Write chapters with context injection and full memory support."""

import json
import logging
import re
from pathlib import Path

from src.utils.api import call
from src.utils.memory import MemoryManager
from src.utils.revision import RevisionTracker
from src.plot_brainstorm import BrainstormGenerator
from src.writing_plan import WritingPlan
from src.prompts.writing_enhanced_prompts import (
    ENHANCED_SYSTEM_PROMPT,
    PRE_WRITE_ANALYSIS_SYSTEM,
    PRE_WRITE_ANALYSIS_TEMPLATE,
)

logger = logging.getLogger(__name__)

# Keep original prompt for backward compatibility / fallback
ORIGINAL_SYSTEM_PROMPT = """你是一位专业网文写手，擅长写节奏明快、代入感强的小说章节。

【写作基本功·番茄小说标准】
- 每章控制在 2200~2800 字，保证故事完整的前提下精简
- 开头第1段就制造冲突或悬念，禁用环境描写开场
- 多用短句、短段落（每段不超过4行），对话占比60%以上
- 每500字至少一个小钩子，结尾必须留钩子
- 删除所有冗余描写，每句话都要推动情节
- 仅输出正文，使用中文简体，不要加任何废话

【防内容Bug】
- 章节衔接：本章开头与前一章结尾无缝对接，不跳跃时间地点
- 编号一致：专有名词、编号与前面章节完全一致，不重复编号
- 线索闭环：前文铺垫不能废弃，换方案先交代原因
- 时间合理：移动/传讯时间合理，不靠"刚好赶上"推动
- 角色一致：角色行为符合自身性格和利益，不OOC

【悬疑破案专项】
- 伏笔衔接：本章结尾悬念→下章开头先承接再展开，2章内必有回应
- 伏笔回响：前3章可疑物品/对话/细节，本章需提及或发挥作用
- 悬念递进：小悬念2章收，中悬念5章收，大悬念每10章推进一次"""


class ChapterWriter:
    def __init__(self, book_dir: str, enable_enhancements: bool = True):
        self.book_dir = Path(book_dir)
        self.memory = MemoryManager(book_dir)
        self.revisions = RevisionTracker(book_dir)
        self._version_counter: dict[int, int] = {}
        self.enable_enhancements = enable_enhancements
        self.brainstorm = BrainstormGenerator(book_dir)
        self.plan = WritingPlan(book_dir)

    def pre_write_analysis(self, outline: dict, chapter_num: int) -> dict:
        """Analyze chapter before writing, suggesting narrative approaches."""
        context = self.memory.build_full_context(outline, chapter_num)
        chapters = outline.get("chapters", [])
        ch_info = chapters[chapter_num - 1] if chapter_num <= len(chapters) else {}

        user_prompt = PRE_WRITE_ANALYSIS_TEMPLATE.format(
            context=context,
            chapter_num=ch_info.get("number", chapter_num),
            chapter_title=ch_info.get("title", ""),
        )

        raw = call(PRE_WRITE_ANALYSIS_SYSTEM, user_prompt, max_tokens=1500, temperature=0.4)
        raw = raw.strip()
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()

        try:
            return json.loads(raw)
        except Exception as e:
            logger.warning("Pre-write analysis JSON parse failed: %s", e)
            return {}

    def _build_brainstorm_context(self, chapter_num: int) -> str:
        """Check for adopted brainstorming ideas and format as writing context."""
        adopted = self.brainstorm.get_adopted_ideas(max_sessions=5)
        if not adopted:
            return ""

        lines = ["【已采纳的脑暴创意】"]
        for session in adopted:
            idx = session["selected_index"]
            idea = session["ideas"][idx]
            lines.append(f"  · {idea['title']}（{session['type_label']}）")
            lines.append(f"    {idea.get('description', '')[:120]}")
        lines.append("请将上述已采纳的脑暴创意融入本章写作。\n")
        return "\n".join(lines)

    def write_chapter(self, outline: dict, chapter_num: int, extra_instruction: str = "",
                       enable_pre_analysis: bool = True) -> str:
        """Write a single chapter with full memory context and enhanced writing support."""
        chapters = outline.get("chapters", [])
        ch_info = chapters[chapter_num - 1] if chapter_num <= len(chapters) else {}

        # 1. Base context from memory
        context = self.memory.build_full_context(outline, chapter_num)

        # 2. Pre-write analysis (if enabled)
        analysis_section = ""
        if self.enable_enhancements and enable_pre_analysis:
            try:
                analysis = self.pre_write_analysis(outline, chapter_num)
                if analysis:
                    analysis_section = (
                        f"\n【写前分析建议】\n"
                        f"叙事功能：{analysis.get('narrative_function', '')}\n"
                        f"开头策略：{analysis.get('opening_strategy', {}).get('suggestion', '')}\n"
                        f"结尾钩子：{analysis.get('cliffhanger_suggestion', {}).get('description', '')}\n"
                    )
            except Exception as e:
                logger.warning("Pre-write analysis skipped: %s", e)

        # 3. Brainstorm context (adopted ideas)
        brainstorm_context = ""
        if self.enable_enhancements:
            brainstorm_context = self._build_brainstorm_context(chapter_num)

        # 4. Build enhanced user prompt
        retag = f"\n\n【额外要求】\n{extra_instruction}" if extra_instruction else ""
        user_prompt = f"""{context}
{analysis_section}
{brainstorm_context}

请开始写第 {ch_info.get('number', chapter_num)} 章「{ch_info.get('title', '')}」。{retag}"""

        # 5. Use enhanced or original system prompt
        if self.enable_enhancements:
            from main import load_config
            cfg = load_config()
            platform = cfg.get("platform", {}).get("name", "fanqie")

            system = ENHANCED_SYSTEM_PROMPT.format(
                platform=platform,
                platform_rules="\n".join([
                    "- 每章控制在 2200~2800 字，保证故事完整的前提下精简",
                    "- 开头第1段就制造冲突或悬念，禁用环境描写开场",
                    "- 多用短句、短段落（每段不超过4行），对话占比60%以上",
                    "- 每500字至少一个小钩子，结尾必须留钩子",
                    "- 删除所有冗余描写，每句话都要推动情节",
                    "- 仅输出正文，使用中文简体，不要加任何废话",
                ]),
                anti_bug_rules="\n".join([
                    "- 章节衔接：本章开头与前一章结尾无缝对接，不跳跃时间地点",
                    "- 编号一致：专有名词、编号与前面章节完全一致，不重复编号",
                    "- 线索闭环：前文铺垫不能废弃，换方案先交代原因",
                    "- 时间合理：移动/传讯时间合理，不靠\"刚好赶上\"推动",
                    "- 角色一致：角色行为符合自身性格和利益，不OOC",
                ]),
            )
        else:
            system = ORIGINAL_SYSTEM_PROMPT

        text = call(system, user_prompt, max_tokens=3500)

        # Strip any markdown heading wrapping
        text = re.sub(r"^#+\s*第.*?章.*?\n", "", text).strip()

        # Log length for monitoring — never truncate
        logger.info("Chapter %d: %d chars", chapter_num, len(text))

        # Save revision (track version for copyright trail)
        version = self._version_counter.get(chapter_num, 0) + 1
        self._version_counter[chapter_num] = version
        source = "human" if extra_instruction else "ai"
        self.revisions.save_revision(chapter_num, text, version, instruction=extra_instruction, source=source)

        # Save raw chapter (latest version only)
        self._save_raw(chapter_num, text)

        # Full memory update (chapter summary + character updates + plot arcs + world state)
        self.memory.after_chapter(chapter_num, text)

        # Update writing plan progress
        if self.enable_enhancements:
            try:
                self.plan.update_after_chapter(chapter_num)
            except Exception as e:
                logger.warning("Writing plan progress update failed: %s", e)

        return text

    def rewrite_chapter(self, outline: dict, chapter_num: int,
                        issues: list[dict] | None = None,
                        extra_instruction: str = "") -> str:
        """Rewrite a chapter to fix specific issues while preserving continuity.

        - issues: structured issues from checker.py (auto-fix mode)
        - extra_instruction: free-form user instruction (fallback / supplement)
        """
        chapters = outline.get("chapters", [])
        ch_info = chapters[chapter_num - 1] if chapter_num <= len(chapters) else {}

        # Full context from memory (same as write_chapter)
        context = self.memory.build_full_context(outline, chapter_num)

        # Read existing chapter text
        raw_path = self.book_dir / "chapters" / "raw" / f"第{chapter_num:03d}章.txt"
        original_text = raw_path.read_text(encoding="utf-8") if raw_path.exists() else ""

        # Build fix instructions
        from src.checker import format_issues_for_rewrite
        fix_part = format_issues_for_rewrite(issues) if issues else ""

        extra_part = f"\n【额外要求】\n{extra_instruction}" if extra_instruction else ""

        rewrite_prompt = f"""{context}

请重写第 {ch_info.get('number', chapter_num)} 章「{ch_info.get('title', '')}」。

【原文】
{original_text[:6000]}

{fix_part}
{extra_part}

【重写规范】
- 以上下文设定和前文情节为准，不偏离已有设定
- 只修复列出的问题，没有问题的部分尽量保留原文
- 确保重写后仍与前后章节无缝衔接
- 字数与原文相近，不低于原文的80%
- 保持角色性格、对话风格一致"""

        REWRITE_SYSTEM = """你是一位资深网文修订编辑，专门负责修复小说章节中的逻辑问题。

【核心原则】
- 严格遵循前文已建立的设定、情节、角色性格，绝不改动
- 只修改存在问题的具体语句/段落，不重写整章
- 修复后必须与前后章节完全衔接，不产生新的矛盾
- 保持章节原有的叙事节奏、风格和字数
- 如果原文没有问题描述得不够清楚，以维持原文为优先

【防误改规则】
- 角色名字、关系、性别以前文设定为准
- 时间线以前文事件顺序为准
- 情节走向以前文伏笔和大纲为准
- 不擅自添加新设定、新角色、新情节
- 不删除前文铺垫过的内容"""

        text = call(REWRITE_SYSTEM, rewrite_prompt, max_tokens=3500)
        text = re.sub(r"^#+\s*第.*?章.*?\n", "", text).strip()

        logger.info("Rewrite chapter %d: %d chars (issues: %d, instruction: %s)",
                     chapter_num, len(text), len(issues) if issues else 0,
                     extra_instruction or "none")

        # Save revision
        version = self._version_counter.get(chapter_num, 0) + 1
        self._version_counter[chapter_num] = version
        source = "ai_check" if issues else "human"
        instruction = extra_instruction or (format_issues_for_rewrite(issues) if issues else "")
        self.revisions.save_revision(chapter_num, text, version,
                                     instruction=instruction, source=source)

        # Overwrite raw
        self._save_raw(chapter_num, text)

        # Full memory update
        self.memory.after_chapter(chapter_num, text)

        return text

    def _save_raw(self, chapter_num: int, text: str):
        raw_dir = self.book_dir / "chapters" / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        path = raw_dir / f"第{chapter_num:03d}章.txt"
        path.write_text(text, encoding="utf-8")
        logger.info("Saved raw chapter %d", chapter_num)
