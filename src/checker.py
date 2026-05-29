"""Consistency checker — validates chapter content for issues."""

import json
import logging
import re

from src.utils.api import call

logger = logging.getLogger(__name__)

CHECKER_SYSTEM = """你是一位网文校对编辑，检查小说正文中的一致性问题。
检查以下问题：
1. 角色名字是否写错（同一个人出现了不同的名字）
2. 角色性别是否前后矛盾
3. 时间线是否混乱（比如天亮了又亮、季节突变）
4. 关键情节是否自相矛盾
5. 是否有明显的设定不一致

只输出 JSON 格式：
{"has_issues": true/false, "issues": [{"type": "类型", "desc": "问题描述", "fix": "修复建议"}]}
没有问题时 issues 为空数组。"""


def check_chapter(text: str, chapter_num: int) -> list[dict]:
    """Check a single chapter. Returns list of issues."""
    try:
        result = call(
            CHECKER_SYSTEM,
            f"请检查第 {chapter_num} 章的正文：\n\n{text[:4000]}",
            max_tokens=1500,
            temperature=0.1,
        )
        result = result.strip()
        if "```json" in result:
            result = result.split("```json")[1].split("```")[0].strip()
        elif "```" in result:
            result = result.split("```")[1].split("```")[0].strip()
        data = json.loads(result)
        issues = data.get("issues", [])
        if issues:
            logger.info("Chapter %d: %d issue(s) found", chapter_num, len(issues))
        else:
            logger.info("Chapter %d: no issues", chapter_num)
        return issues
    except Exception as e:
        logger.warning("Checker failed for chapter %d: %s", chapter_num, e)
        return []


def format_issues_for_rewrite(issues: list[dict]) -> str:
    """将检查器返回的 issues 格式化为重写用的修复指令文本。"""
    if not issues:
        return ""
    lines = ["【需要修复的问题】"]
    for i, issue in enumerate(issues, 1):
        lines.append(f"  {i}. 类型：{issue.get('type', '未知')}")
        lines.append(f"     问题描述：{issue.get('desc', '')}")
        if issue.get("fix"):
            lines.append(f"     修复建议：{issue.get('fix', '')}")
    lines.append("")
    lines.append("【重写要求】")
    lines.append("  - 精确修复上述每个问题，不要遗漏")
    lines.append("  - 不影响前文已建立的设定、情节、角色关系")
    lines.append("  - 保持章节原有的叙事节奏、风格和字数")
    lines.append("  - 不引入新的矛盾或逻辑漏洞")
    lines.append("  - 只修改有问题的部分，保持其他内容不变")
    return "\n".join(lines)
