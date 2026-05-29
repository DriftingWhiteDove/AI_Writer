"""Writing plan — chapter-by-chapter plan from outline with progress tracking."""

import json
import logging
import re
from datetime import datetime
from pathlib import Path

from src.utils.api import call
from src.prompts.writing_plan_prompts import PLAN_SYSTEM, PLAN_TEMPLATE

logger = logging.getLogger(__name__)


class WritingPlan:
    """Generate and track a chapter-by-chapter writing plan."""

    def __init__(self, book_dir: str):
        self.book_dir = Path(book_dir)
        self.plan_path = self.book_dir / "writing_plan.json"
        self._plan: dict = {}
        self._load()

    def generate(self, outline: dict) -> dict:
        """Generate writing plan from outline.

        Args:
            outline: full book outline dict

        Returns:
            The generated plan dict
        """
        outline_data = {
            "title": outline.get("title", ""),
            "genre": outline.get("genre", ""),
            "logline": outline.get("logline", ""),
            "chapters": [
                {
                    "number": c.get("number", i + 1),
                    "title": c.get("title", ""),
                    "content": c.get("content", ""),
                    "emotion": c.get("emotion", ""),
                    "hook": c.get("hook", ""),
                }
                for i, c in enumerate(outline.get("chapters", []))
            ],
            "characters": [
                {
                    "name": c["name"],
                    "role": c.get("role", ""),
                    "personality": c.get("personality", "")[:100],
                }
                for c in outline.get("characters", [])
            ],
        }

        user_prompt = PLAN_TEMPLATE.format(
            outline_data=json.dumps(outline_data, ensure_ascii=False, indent=2)
        )

        raw = call(PLAN_SYSTEM, user_prompt, max_tokens=4000, temperature=0.5)
        raw = self._extract_json(raw)
        plan_data = json.loads(raw)

        plan_data["generated_at"] = datetime.now().isoformat()
        plan_data["outline_title"] = outline.get("title", "")
        plan_data["progress"] = self._compute_progress()

        self._plan = plan_data
        self._save()
        return self._plan

    def get_progress(self) -> dict:
        """Get current writing progress against the plan."""
        if not self._plan:
            return {"has_plan": False, "message": "尚未生成写作计划"}

        progress = self._compute_progress()
        self._plan["progress"] = progress
        self._save()
        return progress

    def update_after_chapter(self, chapter_num: int):
        """Call after writing a chapter to automatically update progress."""
        plan_chapters = self._plan.get("plan", [])
        for pc in plan_chapters:
            if pc["chapter"] == chapter_num:
                pc["status"] = "completed"

        progress = self._compute_progress()
        self._plan["progress"] = progress
        self._save()

    def export_markdown(self) -> str:
        """Export the plan as readable Markdown."""
        if not self._plan:
            return "（尚未生成写作计划）"

        lines = [
            f"# 写作计划：《{self._plan.get('outline_title', '')}》",
            f"生成时间：{self._plan.get('generated_at', '')}",
            "",
        ]

        progress = self._plan.get("progress", {})
        if progress:
            total = progress.get("total_chapters", 0)
            done = progress.get("written_chapters", 0)
            pct = progress.get("progress_pct", 0)
            lines.append(f"**进度：{done}/{total} ({pct}%)**")
            lines.append("")

        for phase in self._plan.get("phase_summary", []):
            lines.append(f"## {phase.get('phase', '')}")
            lines.append(f"目的：{phase.get('purpose', '')}")
            for m in phase.get("key_milestones", []):
                lines.append(f"- 里程碑：{m}")
            lines.append("")

        lines.append("## 章节详情")
        lines.append("")
        for pc in self._plan.get("plan", []):
            status_icon = "✓" if pc.get("status") == "completed" else " "
            lines.append(f"### [{status_icon}] 第{pc['chapter']}章「{pc.get('title', '')}」")
            lines.append(f"- 叙事功能：{pc.get('narrative_function', '')}")
            lines.append(f"- 难度：{pc.get('difficulty', '')} | 预估字数：{pc.get('expected_length', '')}")
            if pc.get("goals"):
                lines.append("- 目标：")
                for g in pc["goals"]:
                    lines.append(f"  - {g}")
            if pc.get("required_elements"):
                lines.append("- 必需元素：")
                for e in pc["required_elements"]:
                    lines.append(f"  - {e}")
            if pc.get("success_criteria"):
                lines.append("- 完成标准：")
                for sc in pc["success_criteria"]:
                    lines.append(f"  - {sc}")
            lines.append("")

        return "\n".join(lines)

    def _compute_progress(self) -> dict:
        """Calculate progress from actual written files vs plan."""
        raw_dir = self.book_dir / "chapters" / "raw"
        written_files = set()
        if raw_dir.exists():
            for f in raw_dir.glob("第*.txt"):
                m = re.search(r"(\d+)", f.stem)
                if m:
                    written_files.add(int(m.group(1)))

        plan_chapters = self._plan.get("plan", [])
        total = len(plan_chapters)
        done = sum(1 for pc in plan_chapters if pc["chapter"] in written_files)
        detailed = []

        for pc in plan_chapters:
            ch = pc["chapter"]
            is_done = ch in written_files
            detailed.append({
                "chapter": ch,
                "title": pc.get("title", ""),
                "status": "completed" if is_done else "pending",
                "difficulty": pc.get("difficulty", ""),
            })

        return {
            "has_plan": True,
            "total_chapters": total,
            "written_chapters": done,
            "progress_pct": round(done / total * 100) if total else 0,
            "detailed": detailed,
        }

    def _load(self):
        if self.plan_path.exists():
            try:
                self._plan = json.loads(self.plan_path.read_text(encoding="utf-8"))
            except Exception:
                self._plan = {}

    def _save(self):
        self.plan_path.parent.mkdir(parents=True, exist_ok=True)
        self.plan_path.write_text(
            json.dumps(self._plan, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

    @staticmethod
    def _extract_json(text: str) -> str:
        text = text.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        return text
