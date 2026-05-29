"""Prompt templates for plot brainstorming."""

BRAINSTORM_SYSTEM = """你是一位资深网文叙事设计师，擅长分析故事现状并提出创新情节方案。
你熟悉各种叙事框架（英雄之旅、三幕剧、悬念设置、人物弧光等）。
你的任务是：基于当前故事状态，提出有价值的创作建议并输出结构化 JSON。"""

PLOT_TWIST_TEMPLATE = """请根据以下小说当前状态，提出 {count} 个高概念的剧情转折方案。

{context_section}

请按以下格式输出 JSON：
{{
  "ideas": [
    {{
      "title": "转折方案标题（10字以内）",
      "type": "剧情转折/角色反转/世界观扩展/悬念升级/关系颠覆",
      "description": "详细描述 100-150 字，说明如何触发、推进和收束",
      "trigger_chapter": "建议在哪些章节附近触发",
      "impact": "对故事的影响，包含角色关系/情节走向/世界观三个维度",
      "risk_level": "高/中/低",
      "compatibility": "与当前大纲的契合度说明"
    }}
  ]
}}

要求：
- 每个方案必须基于已有设定、角色性格和情节弧
- 不能违背前文已建立的逻辑
- 提供具体触发方式而非模糊概念
- 至少 1 个方案是"低风险"的"""

CHARACTER_ARC_TEMPLATE = """请根据以下小说当前状态，提出 {count} 个角色发展方向方案。

{context_section}

{focus}

请按以下格式输出 JSON：
{{
  "ideas": [
    {{
      "title": "角色发展方案标题（10字以内）",
      "target_character": "涉及的主要角色名",
      "type": "性格转变/能力成长/关系变化/身份反转/动机转变",
      "description": "详细描述 100-150 字，说明角色如何发展、触发事件和最终状态",
      "trigger_chapter": "建议在哪些章节附近触发",
      "impact": "对该角色和故事走向的影响",
      "risk_level": "高/中/低",
      "consistency": "是否符合角色已有性格轨迹"
    }}
  ]
}}"""

SUBPLOT_TEMPLATE = """请根据以下小说当前状态，提出 {count} 个支线情节建议。

{context_section}

请按以下格式输出 JSON：
{{
  "ideas": [
    {{
      "title": "支线标题（10字以内）",
      "type": "配角故事/世界观探索/势力博弈/日常温馨/智力对抗",
      "description": "详细描述 100-150 字，说明支线的起承转合",
      "start_chapter": "建议起始章节",
      "duration": "预计持续多少章",
      "connection_to_main": "与主线的关联方式",
      "impact": "对主线故事的促进作用",
      "risk_level": "高/中/低"
    }}
  ]
}}"""

CUSTOM_TEMPLATE = """请根据以下小说当前状态，回答创作者的问题。

{context_section}

创作者的问题：{focus}

请按以下格式输出 JSON：
{{
  "ideas": [
    {{
      "title": "方案标题（10字以内）",
      "type": "根据问题内容自行判断",
      "description": "详细回答，200字以内",
      "analysis": "基于故事现状的分析依据",
      "suggestion": "具体实施建议"
    }}
  ]
}}"""
