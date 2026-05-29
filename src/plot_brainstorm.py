"""Plot brainstorming — generate plot twists, character arcs, subplot ideas from current story state."""

import json
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path

from src.utils.api import call
from src.utils.memory import MemoryManager
from src.prompts.brainstorm_prompts import (
    BRAINSTORM_SYSTEM,
    PLOT_TWIST_TEMPLATE,
    CHARACTER_ARC_TEMPLATE,
    SUBPLOT_TEMPLATE,
    CUSTOM_TEMPLATE,
)

logger = logging.getLogger(__name__)


class BrainstormGenerator:
    """Interactive plot brainstorming powered by LLM + story memory."""

    TYPES = {
        "plot_twist": "剧情转折",
        "character_arc": "角色发展",
        "subplot": "支线建议",
        "custom": "自定义提问",
    }

    def __init__(self, book_dir: str):
        self.book_dir = Path(book_dir)
        self.memory = MemoryManager(book_dir)
        self.results_path = self.book_dir / "brainstorm_results.json"
        self._results: list[dict] = []
        self._load()

    def generate(
        self,
        brainstorm_type: str,
        outline: dict,
        chapter_num: int,
        count: int = 5,
        focus: str = "",
    ) -> list[dict]:
        """Generate brainstorming ideas based on current story state.

        Args:
            brainstorm_type: "plot_twist", "character_arc", "subplot", "custom"
            outline: book outline dict
            chapter_num: current/latest chapter number for context freshness
            count: number of ideas to generate
            focus: additional focus/question for custom type

        Returns:
            List of idea dicts as returned by the LLM
        """
        context = self.memory.build_full_context(outline, chapter_num)

        if brainstorm_type == "plot_twist":
            user_prompt = PLOT_TWIST_TEMPLATE.format(count=count, context_section=context)
        elif brainstorm_type == "character_arc":
            focus_section = f"请特别关注以下角色：{focus}" if focus else ""
            user_prompt = CHARACTER_ARC_TEMPLATE.format(count=count, context_section=context, focus=focus_section)
        elif brainstorm_type == "subplot":
            user_prompt = SUBPLOT_TEMPLATE.format(count=count, context_section=context)
        elif brainstorm_type == "custom":
            user_prompt = CUSTOM_TEMPLATE.format(context_section=context, focus=focus)
        else:
            raise ValueError(f"Unknown brainstorm type: {brainstorm_type}")

        raw = call(BRAINSTORM_SYSTEM, user_prompt, max_tokens=3000, temperature=0.8)

        raw = self._extract_json(raw)
        data = json.loads(raw)
        ideas = data.get("ideas", [])

        session = {
            "id": str(uuid.uuid4())[:8],
            "timestamp": datetime.now().isoformat(),
            "type": brainstorm_type,
            "type_label": self.TYPES.get(brainstorm_type, brainstorm_type),
            "focus": focus,
            "chapter_context": chapter_num,
            "ideas": ideas,
            "selected_index": None,
        }
        self._results.append(session)
        self._save()

        return ideas

    def select_idea(self, session_id: str, idea_index: int, create_arc: bool = True) -> dict:
        """Mark an idea as selected; optionally persist it as a plot arc.

        Args:
            session_id: UUID of the brainstorming session
            idea_index: index into that session's ideas list
            create_arc: if True, also save as a plot arc in MemoryManager

        Returns:
            The selected idea dict
        """
        session = next((s for s in self._results if s["id"] == session_id), None)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        idea = session["ideas"][idea_index]
        session["selected_index"] = idea_index
        self._save()

        if create_arc:
            self.memory.plot_arcs.add_or_update(
                name=f"[脑暴] {idea['title']}",
                status="proposed",
                chapter=session["chapter_context"],
                description=idea.get("description", "")[:200],
            )

        return idea

    def get_history(self) -> list[dict]:
        """Return all brainstorming sessions for this book."""
        return list(self._results)

    def get_session(self, session_id: str) -> dict | None:
        """Return a specific brainstorming session."""
        return next((s for s in self._results if s["id"] == session_id), None)

    def get_adopted_ideas(self, max_sessions: int = 5) -> list[dict]:
        """Return recently adopted ideas for writing context injection."""
        adopted = [s for s in self._results if s.get("selected_index") is not None]
        return adopted[-max_sessions:]

    def _load(self):
        if self.results_path.exists():
            try:
                self._results = json.loads(self.results_path.read_text(encoding="utf-8"))
            except Exception:
                self._results = []

    def _save(self):
        self.results_path.parent.mkdir(parents=True, exist_ok=True)
        self.results_path.write_text(
            json.dumps(self._results, ensure_ascii=False, indent=2),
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
