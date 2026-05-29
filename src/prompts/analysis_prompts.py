"""Prompt templates for story analysis."""

ANALYSIS_SYSTEM = """你是一位专业的叙事结构分析师，精通多种故事框架理论。
你可以用以下框架分析小说：
1. 英雄之旅（Hero's Journey）- 12阶段模型
2. StoryBrand 七步框架 - 角色→问题→指引→方案→行动→避免失败→成功
3. 三幕剧结构 - 建置→对抗→结局

你的任务是：选择最适合的分析框架，对小说内容进行结构化分析，
找出优点、问题点，并给出改进建议。
输出必须是 JSON 格式。"""

CHAPTER_ANALYSIS_TEMPLATE = """请对第 {chapter_num} 章进行叙事结构分析。

【章节内容】
{chapter_text}

【故事上下文】
{memory_context}

请分析并输出 JSON：
{{
  "framework_used": "所选框架名称",
  "overall_score": {{
    "tension": "0-10之间的整数",
    "pacing": "0-10之间的整数",
    "dialogue_effectiveness": "0-10之间的整数",
    "hook_strength": "0-10之间的整数"
  }},
  "strengths": ["优点1", "优点2"],
  "weaknesses": ["弱点1", "弱点2"],
  "structural_issues": [
    {{"type": "节奏/对话/衔接/钩子/一致性", "desc": "描述", "severity": "严重/中等/轻微"}}
  ],
  "suggestions": [
    {{"priority": "高/中/低", "action": "具体改进建议", "expected_impact": "预期效果"}}
  ]
}}"""

TENSION_CURVE_TEMPLATE = """请分析以下各章节的张力曲线。

{chapters_data}

{memory_context}

请输出 JSON：
{{
  "tension_points": [
    {{"chapter": 1, "tension_level": 0-10之间的整数, "event": "关键事件"}}
  ],
  "overall_shape": "上升/波浪/平缓/V型/多峰",
  "analysis": "50字以内总体评价",
  "flat_zones": [{{"chapters": "x-y", "reason": "张力不足原因"}}],
  "peak_zones": [{{"chapters": "x-y", "reason": "高潮成功原因"}}],
  "adjustment_suggestions": [{{"chapters": "x-y", "suggestion": "调整建议"}}]
}}"""

BOOK_ANALYSIS_TEMPLATE = """请对以下已写章节进行全书级别的叙事结构分析。

已写章节数：{chapter_count}

【各章节张力数据】
{tension_data}

【各章节分析摘要】
{chapter_summaries}

【故事记忆上下文】
{memory_context}

请输出 JSON：
{{
  "overall_assessment": "全书总体评价（100字以内）",
  "structural_pattern": "整体叙事结构模式",
  "strengths": ["全书级优点"],
  "weaknesses": ["全书级问题"],
  "critical_issues": [
    {{"type": "结构/节奏/角色/伏笔", "description": "问题描述", "severity": "严重/中等"}}
  ],
  "strategic_suggestions": [
    {{"priority": "高/中/低", "action": "策略性建议", "target_chapters": "建议调整的章节范围"}}
  ]
}}"""
