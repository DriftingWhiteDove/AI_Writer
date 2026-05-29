"""Story analysis — structural analysis against narrative frameworks."""

import json
import logging
import re
from datetime import datetime
from pathlib import Path

from src.utils.api import call
from src.utils.memory import MemoryManager
from src.stats import analyze as analyze_stats, batch_analyze_book
from src.prompts.analysis_prompts import (
    ANALYSIS_SYSTEM,
    CHAPTER_ANALYSIS_TEMPLATE,
    TENSION_CURVE_TEMPLATE,
    BOOK_ANALYSIS_TEMPLATE,
)

logger = logging.getLogger(__name__)


FRAMEWORKS = {
    "hero_journey": "英雄之旅（Hero's Journey）",
    "storybrand": "StoryBrand 七步框架",
    "three_act": "三幕剧结构",
}


class StoryAnalyzer:
    """Analyze chapters against narrative frameworks for structural insights."""

    def __init__(self, book_dir: str):
        self.book_dir = Path(book_dir)
        self.memory = MemoryManager(book_dir)
        self.cache_path = self.book_dir / "story_analysis.json"
        self._cache: dict = {}
        self._load_cache()

    def analyze_chapter(self, outline: dict, chapter_num: int, framework: str = "auto") -> dict:
        """Analyze a single chapter against a narrative framework.

        Args:
            outline: book outline dict
            chapter_num: chapter number to analyze
            framework: framework name or "auto"

        Returns:
            Dict with scores, strengths, weaknesses, structural issues, suggestions
        """
        raw_path = self.book_dir / "chapters" / "raw" / f"第{chapter_num:03d}章.txt"
        if not raw_path.exists():
            final_path = self.book_dir / "chapters" / "final" / f"第{chapter_num:03d}章.txt"
            if not final_path.exists():
                raise FileNotFoundError(f"Chapter {chapter_num} not found")
            text = final_path.read_text(encoding="utf-8")
        else:
            text = raw_path.read_text(encoding="utf-8")

        # Quantitative stats from existing stats module
        stats = analyze_stats(text)

        # Memory context for qualitative analysis
        context = self.memory.build_full_context(outline, chapter_num)

        user_prompt = CHAPTER_ANALYSIS_TEMPLATE.format(
            chapter_num=chapter_num,
            chapter_text=text[:4000],
            memory_context=context,
        )

        raw = call(ANALYSIS_SYSTEM, user_prompt, max_tokens=2500, temperature=0.3)
        raw = self._extract_json(raw)
        analysis = json.loads(raw)

        analysis["chapter"] = chapter_num
        analysis["quantitative_stats"] = stats

        self._cache[f"ch{chapter_num}"] = analysis
        self._save_cache()

        return analysis

    def analyze_book(self, outline: dict, framework: str = "auto") -> dict:
        """Analyze all written chapters in the book.

        Returns an aggregate analysis with tension curve, pacing report, and suggestions.
        """
        raw_dir = self.book_dir / "chapters" / "raw"
        if not raw_dir.exists() or not list(raw_dir.glob("第*.txt")):
            raise FileNotFoundError("No written chapters found")

        chapter_analyses = {}
        for fpath in sorted(raw_dir.glob("第*.txt")):
            m = re.search(r"(\d+)", fpath.stem)
            if not m:
                continue
            ch_num = int(m.group(1))
            cache_key = f"ch{ch_num}"
            if cache_key in self._cache:
                chapter_analyses[ch_num] = self._cache[cache_key]
            else:
                try:
                    chapter_analyses[ch_num] = self.analyze_chapter(outline, ch_num, framework)
                except Exception as e:
                    logger.warning("Analysis failed for chapter %d: %s", ch_num, e)

        all_stats = batch_analyze_book(str(self.book_dir))
        summary = {
            "total_chapters": len(chapter_analyses),
            "avg_tension": self._avg_score(chapter_analyses, "tension"),
            "avg_pacing": self._avg_score(chapter_analyses, "pacing"),
            "avg_dialogue": self._avg_stat(all_stats, "dialogue_ratio") if all_stats else 0,
        }

        tension_data = self._build_tension_curve(chapter_analyses)

        all_suggestions = []
        for ch_num, analysis in chapter_analyses.items():
            for s in analysis.get("suggestions", []):
                s["chapter"] = ch_num
                all_suggestions.append(s)

        all_issues = []
        for ch_num, analysis in chapter_analyses.items():
            for iss in analysis.get("structural_issues", []):
                iss["chapter"] = ch_num
                all_issues.append(iss)

        priority_order = {"高": 0, "中": 1, "低": 2}
        all_suggestions.sort(key=lambda x: priority_order.get(x.get("priority", "中"), 1))

        result = {
            "framework": framework,
            "summary": summary,
            "tension_curve": tension_data,
            "chapter_analyses": {str(k): v for k, v in chapter_analyses.items()},
            "structural_issues": all_issues,
            "suggestions": all_suggestions,
            "generated_at": datetime.now().isoformat(),
        }

        self._cache["_full_analysis"] = result
        self._save_cache()

        return result

    def get_tension_curve(self, outline: dict) -> dict:
        """Generate tension curve across chapters from memory + LLM analysis."""
        raw_dir = self.book_dir / "chapters" / "raw"
        chapters_data = []
        max_ch = 0
        for fpath in sorted(raw_dir.glob("第*.txt")):
            m = re.search(r"(\d+)", fpath.stem)
            if m:
                text = fpath.read_text(encoding="utf-8")
                chapters_data.append({"chapter": int(m.group(1)), "text_preview": text[:500]})
                max_ch = max(max_ch, int(m.group(1)))

        if not chapters_data:
            return {"tension_points": [], "overall_shape": "无数据", "analysis": "尚无已写章节"}

        context = self.memory.build_full_context(outline, max_ch)
        user_prompt = TENSION_CURVE_TEMPLATE.format(
            chapters_data=json.dumps(chapters_data, ensure_ascii=False, indent=2),
            memory_context=context,
        )

        raw = call(ANALYSIS_SYSTEM, user_prompt, max_tokens=2000, temperature=0.3)
        raw = self._extract_json(raw)
        return json.loads(raw)

    @staticmethod
    def _avg_score(analyses: dict, key: str) -> float:
        scores = []
        for a in analyses.values():
            if "overall_score" in a and key in a["overall_score"]:
                try:
                    scores.append(float(a["overall_score"][key]))
                except (ValueError, TypeError):
                    pass
        return round(sum(scores) / len(scores), 1) if scores else 0.0

    @staticmethod
    def _avg_stat(stats: dict, key: str) -> float:
        vals = [s[key] for s in stats.values() if key in s]
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    @staticmethod
    def _build_tension_curve(analyses: dict) -> list[dict]:
        points = []
        for ch_num in sorted(analyses):
            a = analyses[ch_num]
            score = a.get("overall_score", {}).get("tension", 5)
            event = ""
            if "quantitative_stats" in a:
                event = f"{a['quantitative_stats']['total_chars']}字"
            points.append({"chapter": ch_num, "tension_level": int(score), "event": event})
        return points

    def _extract_json(self, text: str) -> str:
        text = text.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        return text

    def _load_cache(self):
        if self.cache_path.exists():
            try:
                self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    def _save_cache(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self._cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
