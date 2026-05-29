"""Prompt templates for writing plan generation."""

PLAN_SYSTEM = """你是一位网文创作策划师，擅长将小说大纲转化为可执行的章节写作计划。
你的目标是：根据大纲中的每一章，拆解出该章的具体写作目标、必要元素、叙事功能和字数预估。
输出必须是 JSON 格式。"""

PLAN_TEMPLATE = """请根据以下大纲，生成详细的章节写作计划。

【大纲数据】
{outline_data}

请按以下格式输出 JSON：
{{
  "plan": [
    {{
      "chapter": 1,
      "title": "章节标题",
      "goals": ["本章需要完成的2-3个具体目标"],
      "required_elements": ["必须包含的元素（冲突点/悬念/反转等）"],
      "narrative_function": "本章在整个故事中的作用（铺陈/推进/高潮/转折/收束）",
      "expected_length": 2500,
      "difficulty": "简单/中等/困难",
      "prerequisites": ["写本章前需要完成的铺垫章节"],
      "success_criteria": ["判断本章是否写好的标准"]
    }}
  ],
  "phase_summary": [
    {{"phase": "开局篇（1-10章）", "purpose": "阶段目的", "key_milestones": ["里程碑事件"]}}
  ],
  "overall_pacing": "整体节奏建议"
}}

要求：
- 每章的目标要具体可衡量
- 必需元素要基于大纲中该章的 content/emotion/hook 字段
- 叙事功能要符合该章在整体结构中的位置
- 难度评估要客观"""
