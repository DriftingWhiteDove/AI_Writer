"""三层记忆系统：角色记忆、章节记忆、世界状态记忆。"""

import json
import logging
import re
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

# ─── 角色记忆卡 ───────────────────────────────────────────────

DEFAULT_CARD = {
    "name": "",
    "gender": "unknown",
    "role": "配角",
    "age": "",
    "personality": "",
    "appearance": "",
    "background": "",
    "relationships": {},
    "current_status": "尚未出场",
    "recent_events": [],
    "last_updated": "",
}


class CharacterMemory:
    """角色记忆卡管理"""

    def __init__(self, book_dir: Path):
        self.path = book_dir / "characters.json"
        self.cards: dict[str, dict] = {}
        self._load()

    def _load(self):
        if self.path.exists():
            self.cards = json.loads(self.path.read_text(encoding="utf-8"))
            logger.info("Loaded %d character cards", len(self.cards))
        else:
            self.cards = {}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.cards, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def init_from_outline(self, characters: list[dict]):
        self.cards = {}
        for ch in characters:
            card = {**DEFAULT_CARD, **ch}
            card["last_updated"] = datetime.now().isoformat()
            self.cards[ch["name"]] = card
        self.save()

    def update(self, name: str, **kwargs):
        if name not in self.cards:
            self.cards[name] = {**DEFAULT_CARD, "name": name}
        card = self.cards[name]
        for k, v in kwargs.items():
            if k == "event":
                card["recent_events"].append(v)
                if len(card["recent_events"]) > 5:
                    card["recent_events"].pop(0)
            else:
                card[k] = v
        card["last_updated"] = datetime.now().isoformat()
        self.save()

    def build_prompt(self, chapter_outline: str = "") -> str:
        """生成角色状态上下文，注入写作提示词"""
        if not self.cards:
            return ""
        lines = ["【角色当前状态】"]
        for name, card in self.cards.items():
            if card.get("current_status") == "尚未出场" and "出场" not in chapter_outline:
                continue
            lines.append(f"  {name}（{card.get('role','')}）")
            lines.append(f"    状态：{card.get('current_status','')}")
            if card["recent_events"]:
                events = "；".join(card["recent_events"][-3:])
                lines.append(f"    近期事件：{events}")
        lines.append("")
        return "\n".join(lines)


# ─── 章节记忆 ───────────────────────────────────────────────────

class ChapterMemory:
    """每章写完后自动生成结构化记忆"""

    def __init__(self, book_dir: Path):
        self.path = book_dir / "chapter_memory.json"
        self.chapters: dict[str, dict] = {}
        self._load()

    def _load(self):
        if self.path.exists():
            self.chapters = json.loads(self.path.read_text(encoding="utf-8"))
            logger.info("Loaded %d chapter memories", len(self.chapters))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.chapters, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def store(self, chapter_num: int, summary: str, key_events: list[str],
              locations: list[str], new_threads: list[str],
              character_states: dict[str, str]):
        key = f"chapter_{chapter_num}"
        self.chapters[key] = {
            "chapter": chapter_num,
            "summary": summary,
            "key_events": key_events,
            "locations": locations,
            "new_threads": new_threads,
            "character_states": character_states,
            "timestamp": datetime.now().isoformat(),
        }
        self.save()

    def get_recent(self, n: int = 5) -> list[dict]:
        """获取最近 n 章的记忆"""
        keys = sorted(self.chapters.keys(), key=lambda k: self.chapters[k]["chapter"])
        return [self.chapters[k] for k in keys[-n:]]

    def get_all_threads(self) -> list[tuple[int, str]]:
        """收集所有未明确的线索（按章节排序）"""
        threads = []
        for key in sorted(self.chapters.keys(), key=lambda k: self.chapters[k]["chapter"]):
            ch = self.chapters[key]
            for t in ch.get("new_threads", []):
                threads.append((ch["chapter"], t))
        return threads

    def build_prompt(self, current_chapter: int, n: int = 5) -> str:
        """生成前情提要上下文"""
        recent = self.get_recent(n)
        if not recent:
            return ""

        lines = ["【前情提要】"]

        # 最近 5 章摘要
        for ch in recent:
            if ch["chapter"] >= current_chapter:
                continue
            lines.append(f"  第{ch['chapter']}章：{ch['summary']}")
            if ch.get("key_events"):
                for ev in ch["key_events"][:2]:
                    lines.append(f"    · {ev}")
        lines.append("")

        # 活跃线索提醒
        all_threads = self.get_all_threads()
        active = [(c, t) for c, t in all_threads if c < current_chapter]
        if active:
            lines.append("【待回收的线索】")
            seen = set()
            for c, t in active[-5:]:
                if t not in seen:
                    lines.append(f"  · 第{c}章埋下：{t}")
                    seen.add(t)
            lines.append("")

        return "\n".join(lines)


# ─── 情节弧记忆 ───────────────────────────────────────────────────

class PlotArcMemory:
    """跟踪情节弧的开启/进展/完结"""

    def __init__(self, book_dir: Path):
        self.path = book_dir / "plot_arcs.json"
        self.arcs: list[dict] = []
        self._load()

    def _load(self):
        if self.path.exists():
            self.arcs = json.loads(self.path.read_text(encoding="utf-8"))
            logger.info("Loaded %d plot arcs", len(self.arcs))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.arcs, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add_or_update(self, name: str, status: str, chapter: int, description: str = ""):
        """新增或更新情节弧"""
        for arc in self.arcs:
            if arc["name"] == name:
                arc["status"] = status
                arc["last_chapter"] = chapter
                if chapter not in arc["chapters"]:
                    arc["chapters"].append(chapter)
                if description:
                    arc.setdefault("events", []).append(f"第{chapter}章：{description}")
                arc["updated"] = datetime.now().isoformat()
                self.save()
                return

        self.arcs.append({
            "name": name,
            "status": status,
            "start_chapter": chapter,
            "last_chapter": chapter,
            "chapters": [chapter],
            "events": [f"第{chapter}章：{description}"] if description else [],
            "created": datetime.now().isoformat(),
            "updated": datetime.now().isoformat(),
        })
        self.save()

    def get_active(self) -> list[dict]:
        return [a for a in self.arcs if a["status"] in ("active", "proposed")]

    def get_resolved(self) -> list[dict]:
        return [a for a in self.arcs if a["status"] == "resolved"]

    def build_prompt(self) -> str:
        """生成情节弧上下文"""
        active = self.get_active()
        if not active:
            return ""
        lines = ["【进行中的情节】"]
        for arc in active:
            lines.append(f"  · {arc['name']}（{arc['status']}）")
            if arc.get("events"):
                lines.append(f"    进展：{arc['events'][-1]}")
        lines.append("")
        return "\n".join(lines)


# ─── 世界状态记忆 ─────────────────────────────────────────────────

class WorldStateMemory:
    """跟踪世界观状态：地点、势力关系、关键物品"""

    def __init__(self, book_dir: Path):
        self.path = book_dir / "world_state.json"
        self.data: dict = {"locations": {}, "factions": {}, "items": [], "timeline": []}
        self._load()

    def _load(self):
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add_location(self, name: str, description: str, status: str = "未知"):
        self.data["locations"][name] = {"description": description, "status": status}
        self.save()

    def update_location(self, name: str, **kwargs):
        if name in self.data["locations"]:
            self.data["locations"][name].update(kwargs)
            self.save()

    def add_faction(self, name: str, desc: str = ""):
        if name not in self.data["factions"]:
            self.data["factions"][name] = {"description": desc, "relations": {}}
            self.save()

    def set_relation(self, faction_a: str, faction_b: str, relation: str):
        key = f"{faction_a}-{faction_b}"
        rev_key = f"{faction_b}-{faction_a}"
        self.data["factions"].setdefault(faction_a, {"description": "", "relations": {}})
        self.data["factions"].setdefault(faction_b, {"description": "", "relations": {}})
        self.data["factions"][faction_a]["relations"][key] = relation
        self.data["factions"][faction_b]["relations"][rev_key] = relation
        self.save()

    def add_item(self, name: str, owner: str, significance: str):
        self.data["items"].append({
            "name": name, "owner": owner,
            "significance": significance,
            "added": datetime.now().isoformat(),
        })
        self.save()

    def add_event(self, chapter: int, event: str):
        self.data["timeline"].append({"chapter": chapter, "event": event})
        self.save()

    def build_prompt(self) -> str:
        """生成世界观上下文"""
        lines = []
        if self.data["locations"]:
            lines.append("【已知地点】")
            for name, loc in self.data["locations"].items():
                lines.append(f"  {name}：{loc.get('description','')}（{loc.get('status','')}）")
            lines.append("")
        if self.data["items"]:
            lines.append("【关键物品】")
            for item in self.data["items"]:
                lines.append(f"  {item['name']} — {item['owner']}持有，{item['significance']}")
            lines.append("")
        return "\n".join(lines)


# ─── 统一记忆管理器 ──────────────────────────────────────────────

class MemoryManager:
    """统一入口，管理所有记忆子系统"""

    def __init__(self, book_dir: str):
        self.book_dir = Path(book_dir)
        self.characters = CharacterMemory(self.book_dir)
        self.chapters = ChapterMemory(self.book_dir)
        self.plot_arcs = PlotArcMemory(self.book_dir)
        self.world = WorldStateMemory(self.book_dir)

    def init_from_outline(self, characters: list[dict]):
        self.characters.init_from_outline(characters)

    def context_prompt(self, chapter_outline: str) -> str:
        return self.characters.build_prompt(chapter_outline)

    def after_chapter(self, chapter_num: int, full_text: str):
        """写完整章后，自动提取记忆并存储"""
        from src.utils.api import call

        summary_prompt = f"""分析以下第{chapter_num}章的小说正文，提取结构化信息。
        只输出 JSON，格式如下：
        {{
          "summary": "本章剧情一句话概括（20字以内）",
          "key_events": ["事件1", "事件2", "事件3"],
          "locations": ["出现的地点"],
          "new_threads": ["本章新埋下的伏笔/悬念/未解之谜"],
          "character_states": {{"角色名": "本章结束时该角色的状态"}},
          "plot_arcs": [{{"name": "情节弧名称", "status": "active/resolved/proposed", "event": "本章进展"}}],
          "world_updates": {{"locations": {{"地点名": "最新状态"}}, "faction_relations": {{"势力A-势力B": "关系描述"}}, "items": [{{"name": "物品", "owner": "持有者", "significance": "意义"}}]}}
        }}
        注意：
        - summary 要包含最核心的剧情推进
        - new_threads 只收本章新出现的线索，不要重复前面章节已有的
        - plot_arcs 只输出本章有进展的
        - world_updates 只输出本章有变化的
        正文：
        {full_text[:4000]}"""

        try:
            result = call(
                "你是一个小说智能分析系统，精确提取结构化信息。只输出 JSON，不要多余内容。",
                summary_prompt,
                max_tokens=2000,
                temperature=0.1,
            )

            result = result.strip()
            if "```json" in result:
                result = result.split("```json")[1].split("```")[0].strip()
            elif "```" in result:
                result = result.split("```")[1].split("```")[0].strip()

            data = json.loads(result)

            # 存储章节记忆
            self.chapters.store(
                chapter_num=chapter_num,
                summary=data.get("summary", ""),
                key_events=data.get("key_events", []),
                locations=data.get("locations", []),
                new_threads=data.get("new_threads", []),
                character_states=data.get("character_states", {}),
            )

            # 更新角色状态
            for name, state in data.get("character_states", {}).items():
                self.characters.update(name, current_status=state, event=data.get("summary", ""))

            # 更新情节弧
            for arc in data.get("plot_arcs", []):
                self.plot_arcs.add_or_update(
                    name=arc["name"],
                    status=arc.get("status", "active"),
                    chapter=chapter_num,
                    description=arc.get("event", ""),
                )

            # 更新世界状态
            wu = data.get("world_updates", {})
            for loc_name, loc_status in wu.get("locations", {}).items():
                self.world.update_location(loc_name, status=loc_status)
            for rel_key, rel_desc in wu.get("faction_relations", {}).items():
                parts = rel_key.split("-")
                if len(parts) == 2:
                    self.world.set_relation(parts[0], parts[1], rel_desc)
            for item in wu.get("items", []):
                self.world.add_item(item["name"], item.get("owner", "未知"), item.get("significance", ""))

            # 添加到时间线
            self.world.add_event(chapter_num, data.get("summary", ""))

            logger.info("Memory updated after chapter %d: %s", chapter_num, data.get("summary", ""))

        except Exception as e:
            logger.warning("Memory extraction failed for chapter %d: %s", chapter_num, e)

    def build_full_context(self, outline: dict, chapter_num: int) -> str:
        """构建完整的写作上下文"""
        chapters = outline.get("chapters", [])
        ch_info = chapters[chapter_num - 1] if chapter_num <= len(chapters) else {}

        parts = []

        # 1. 本书基础设定
        parts.append("【本书设定】")
        parts.append(f"  书名：{outline.get('title','')}")
        parts.append(f"  题材：{outline.get('genre','')}")
        parts.append(f"  简介：{outline.get('logline','')}")
        parts.append("")

        # 2. 前情提要（记忆系统）
        mem_context = self.chapters.build_prompt(current_chapter=chapter_num)
        if mem_context:
            parts.append(mem_context)

        # 3. 情节弧进展
        arc_context = self.plot_arcs.build_prompt()
        if arc_context:
            parts.append(arc_context)

        # 4. 世界观状态
        world_context = self.world.build_prompt()
        if world_context:
            parts.append(world_context)

        # 5. 角色当前状态
        char_context = self.characters.build_prompt(ch_info.get("content", ""))
        if char_context:
            parts.append(char_context)

        # 5.5 重要角色关系提醒（从角色卡提取关键关系）
        rel_lines = ["【关键人际关系】"]
        count = 0
        for name, card in self.characters.cards.items():
            for other, desc in card.get("relationships", {}).items():
                if other in self.characters.cards:
                    rel_lines.append(f"  {name} → {other}：{desc}")
                    count += 1
        if count > 0:
            rel_lines.append("")
            parts.append("\n".join(rel_lines))

        # 6. 本章要求
        parts.append("【本章要求】")
        parts.append(f"  第{ch_info.get('number', chapter_num)}章 {ch_info.get('title','')}")
        parts.append(f"  情节要点：{ch_info.get('content','')}")
        parts.append(f"  情绪基调：{ch_info.get('emotion','')}")
        parts.append(f"  结尾要求：{ch_info.get('hook','')}")
        parts.append("")

        # 7. 关键一致性提醒
        parts.append("【写作注意事项】")
        parts.append("  - 角色行为一致，时间线连续，不出现前后矛盾")
        parts.append("  - 本章开头衔接上一章结尾的悬念，先回应再推进")
        parts.append("  - 前文可疑物品/对话/细节需在本章提及或发挥作用")
        parts.append("  - 专有名词/条款编号与前面章节保持一致")
        parts.append("  - 前文铺垫的冲突不能废弃，换方案先交代原因")
        if ch_info.get("emotion"):
            parts.append(f"  - 本章情绪基调：{ch_info.get('emotion','')}")

        return "\n".join(parts)
