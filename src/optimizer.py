"""Style optimizer — adapts chapters for target platform."""

import logging
from src.utils.api import call

logger = logging.getLogger(__name__)

PLATFORM_STYLES = {
    "fanqie": """目标平台：番茄小说（免费阅读+广告分成）
风格要求：
- 开篇第 1 段就必须有冲突或悬念
- 多用短句、短段落（不超过 4 行一段）
- 对话占比 60% 以上
- 情绪波动大（甜→虐→甜快速切换）
- 每 500 字至少一个小钩子
- 删除所有冗余描写，每句话都要推动情节
- 结尾必须留钩子""",

    "qidian": """目标平台：起点中文网（付费订阅）
风格要求：
- 前 3 章建立世界观和核心矛盾
- 段落适中（3-6 行），可以有一些描写
- 节奏比番茄稍慢，但每章仍需有进展
- 升级/打脸节奏明确
- 留悬念但可以稍含蓄""",
}


def optimize(text: str, platform: str = "fanqie") -> str:
    """Optimize chapter content for target platform."""
    style = PLATFORM_STYLES.get(platform, PLATFORM_STYLES["fanqie"])

    prompt = f"""{style}

请优化以下正文，保持核心情节不变，只调整行文节奏、段落结构、对话比例、情绪张力：

{text}"""

    result = call(
        "你是一位网文资深编辑，专门帮作者打磨稿件以适应不同平台。只输出优化后的正文，不要加额外说明。",
        prompt,
        temperature=0.6,
    )
    logger.info("Optimized chapter for %s", platform)
    return result
