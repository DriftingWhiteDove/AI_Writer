"""Generate chapter outline and character profiles from a logline."""

import json
import logging
from pathlib import Path
from datetime import datetime

from src.utils.api import call

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一位资深网文编辑，擅长帮作者构思小说大纲。
你的任务是：根据作者的一句话脑洞，生成完整的小说大纲。
要求：
- 结构清晰，节奏紧凑
- 每章 2000 字左右，给出章纲（本章核心情节+关键情绪+结尾钩子）
- 角色设定要有辨识度，人设不能雷同
- 对白/行动要符合角色性格
- 回复必须是 JSON 格式，不要加 markdown 或多余说明"""


def generate(logline: str, chapters: int = 50) -> dict:
    """Generate outline from a logline."""
    user_prompt = f"""请根据以下脑洞生成小说大纲：

脑洞：{logline}
章节数：{chapters} 章

输出 JSON 格式，字段如下：
{{
  "title": "书名",
  "genre": "题材分类",
  "logline": "一句话简介",
  "characters": [
    {{
      "name": "角色名",
      "gender": "男/女",
      "role": "主角/重要配角/配角",
      "age": "年龄",
      "personality": "性格特点",
      "appearance": "外貌特征",
      "background": "背景设定",
      "relationships": {{"与XX的关系": "描述"}}
    }}
  ],
  "chapters": [
    {{
      "number": 1,
      "title": "章节标题",
      "content": "本章核心情节 50-100 字",
      "emotion": "本章情绪基调",
      "hook": "结尾钩子"
    }}
  ]
}}

注意：
1. 角色至少 3 个，重要角色要有完整背景
2. 每章都要有进展，不要水字数
3. 前 3 章必须抓住读者
4. 每 10 章要有一个小高潮
5. 结尾钩子要让人想看下一章"""

    text = call(SYSTEM_PROMPT, user_prompt)

    # Extract JSON from response (handle potential markdown wrapping)
    text = text.strip()
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0].strip()
    elif "```" in text:
        text = text.split("```")[1].split("```")[0].strip()

    # 容错解析：AI 偶尔会返回不完整/格式错误的 JSON
    for attempt in range(3):
        try:
            result = json.loads(text)
            break
        except json.JSONDecodeError:
            if attempt < 2:
                logger.warning("JSON parse failed, retrying... (%d/3)", attempt + 2)
                text = call(SYSTEM_PROMPT, user_prompt)  # 重新生成
                text = text.strip()
                if "```json" in text:
                    text = text.split("```json")[1].split("```")[0].strip()
                elif "```" in text:
                    text = text.split("```")[1].split("```")[0].strip()
            else:
                raise

    logger.info("Generated outline: %s (%d chapters, %d characters)",
                result.get("title", "?"), len(result.get("chapters", [])), len(result.get("characters", [])))
    return result


def save(book_dir: str, outline: dict):
    """Save outline to book directory."""
    path = Path(book_dir) / "outline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Outline saved to %s", path)
