"""创作修订追踪 — 记录每章每次修改，生成著作权证明审计线索。"""

import json
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class RevisionTracker:
    """跟踪每章的所有修改版本，保存创作过程记录。"""

    def __init__(self, book_dir: str):
        self.book_dir = Path(book_dir)
        self.revisions_dir = self.book_dir / "revisions"
        self.revisions_dir.mkdir(parents=True, exist_ok=True)

    def save_revision(self, chapter_num: int, text: str, version: int,
                      instruction: str = "", source: str = "ai") -> None:
        """保存一个修订版本，记录元数据。"""
        filename = f"第{chapter_num:03d}章_v{version}.txt"
        filepath = self.revisions_dir / filename
        filepath.write_text(text, encoding="utf-8")

        self._append_log({
            "chapter": chapter_num,
            "version": version,
            "timestamp": datetime.now().isoformat(),
            "chars": len(text),
            "source": source,
            "instruction": instruction,
        })

        logger.info("Revision saved: ch%s v%s (%d chars)", chapter_num, version, len(text))

    def get_history(self, chapter_num: int) -> list[dict]:
        """获取指定章节的修订历史。"""
        records = self._load_log()
        return [r for r in records if r["chapter"] == chapter_num]

    def get_all_history(self) -> list[dict]:
        """获取全部修订历史，按章节和版本排序。"""
        return sorted(
            self._load_log(),
            key=lambda r: (r["chapter"], r["version"]),
        )

    def export_audit(self, output_path: str | None = None) -> str:
        """导出完整的创作过程审计报告（Markdown）。"""
        records = self.get_all_history()
        if not records:
            return "（暂无创作记录）"

        lines = [
            "# 创作过程审计报告",
            f"生成时间：{datetime.now().isoformat()}",
            f"总修订次数：{len(records)}",
            "",
            "---",
            "",
        ]

        by_chapter: dict[int, list[dict]] = {}
        for r in records:
            by_chapter.setdefault(r["chapter"], []).append(r)

        for ch_num in sorted(by_chapter):
            versions = by_chapter[ch_num]
            lines.append(f"## 第{ch_num}章")
            lines.append(f"| 版本 | 时间 | 字数 | 来源 | 用户指令 |")
            lines.append(f"|------|------|------|------|----------|")
            for v in versions:
                instruction = v.get("instruction", "") or "—"
                lines.append(
                    f"| v{v['version']} | {v['timestamp'][:19]} | {v['chars']} | "
                    f"{v['source']} | {instruction[:40]} |"
                )
            lines.append("")

        md = "\n".join(lines)

        if output_path:
            Path(output_path).write_text(md, encoding="utf-8")
            logger.info("Audit report exported to %s", output_path)

        return md

    # ── 内部方法 ──────────────────────────────────────────────

    def _log_path(self) -> Path:
        return self.revisions_dir / "audit_log.jsonl"

    def _append_log(self, record: dict) -> None:
        path = self._log_path()
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _load_log(self) -> list[dict]:
        path = self._log_path()
        if not path.exists():
            return []
        records = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records
