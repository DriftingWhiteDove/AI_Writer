# AI Novel Writer — AI 网文写作辅助工具

<p>
  <img src="https://img.shields.io/badge/Flask-3.0-000?logo=flask" alt="Flask">
  <img src="https://img.shields.io/badge/DeepSeek-API-4A90D9" alt="DeepSeek">
  <img src="https://img.shields.io/badge/license-MIT-yellow" alt="MIT">
</p>

基于 DeepSeek 的网络小说智能写作助手，支持章节生成、大纲规划、角色管理、情节脑暴等功能。

## 功能

- **章节写作**：基于大纲和记忆自动续写章节，保持情节连贯
- **大纲生成**：输入故事设定，AI 自动生成完整章节大纲
- **情节脑暴**：创意激发工具，帮助突破写作瓶颈
- **故事分析**：多框架分析（三幕剧、英雄之旅、Save the Cat 等）
- **写作计划**：制定和管理写作进度目标
- **质量检查**：自动检查章节连贯性与逻辑问题
- **多格式导出**：支持 TXT 等格式导出
- **Web 管理界面**：可视化项目管理、章节预览与编辑
- **成本追踪**：内置 API 调用费用统计

## 技术栈

| 层 | 技术 |
|------|------|
| 后端框架 | Flask |
| AI 引擎 | DeepSeek API |
| 前端 | Jinja2 + HTML/CSS |
| 工具 | Loguru, 记忆上下文管理 |

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API 密钥
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key

# 3. 启动 Web 服务
python web.py

# 4. 打开浏览器访问
# http://localhost:5000

# 命令行交互模式
python main.py
```

## 项目结构

```
├── web.py                 # Web 管理界面
├── main.py                # 命令行入口
├── config.json            # 配置
├── src/
│   ├── chapter_writer.py  # 章节写作引擎
│   ├── outline_gen.py     # 大纲生成
│   ├── plot_brainstorm.py # 情节脑暴
│   ├── story_analyzer.py  # 故事分析
│   ├── writing_plan.py    # 写作计划
│   ├── checker.py         # 质量检查
│   ├── optimizer.py       # 内容优化
│   ├── exporter.py        # 格式导出
│   ├── stats.py           # 数据统计
│   └── prompts/           # Prompt 模板
├── books/                 # 小说项目目录
└── templates/             # Jinja2 模板
```
