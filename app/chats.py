"""One chat per agent call, stored locally for review and evaluation.

The default product rule is strict: every call to the agent creates its own
chat with the user's question and the assistant's answer.  A chat can be
continued explicitly (``chat_id``) for follow-up questions, but nothing is
merged silently.
"""
from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

MAX_CHATS = 1_000
MAX_MESSAGES = 40
MAX_TEXT = 8_000


def _clean(value, limit: int = MAX_TEXT) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _preview(text: str, limit: int = 160) -> str:
    clean = _clean(text, limit + 1)
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def _safe_meta(meta) -> dict:
    if not isinstance(meta, dict):
        return {}
    clean: dict = {}
    for key, value in meta.items():
        if not isinstance(key, str) or len(key) > 40:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            clean[key] = value if not isinstance(value, str) else value[:500]
        elif isinstance(value, (list, tuple)):
            clean[key] = [
                item if isinstance(item, (str, int, float, bool)) else str(item)[:200]
                for item in value[:20]
            ]
    return clean


@dataclass
class Chat:
    id: str
    created_at: float
    updated_at: float
    title: str
    source: str
    action: str
    status: str
    messages: list[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def summary(self) -> dict:
        last = self.messages[-1]["content"] if self.messages else ""
        return {
            "id": self.id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "title": self.title,
            "source": self.source,
            "action": self.action,
            "status": self.status,
            "preview": _preview(last),
            "message_count": len(self.messages),
            "meta": dict(self.meta),
        }

    def as_dict(self) -> dict:
        return {**self.summary(), "messages": [dict(item) for item in self.messages]}


class ChatStore:
    """JSON-backed store with atomic writes and a bounded history."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._chats: list[Chat] = []
        self._load()

    def create(
        self,
        user_text: str,
        answer: str,
        *,
        action: str = "none",
        source: str = "text",
        status: str = "ok",
        meta: dict | None = None,
        now: float | None = None,
    ) -> Chat:
        now = time.time() if now is None else now
        chat = Chat(
            id=uuid.uuid4().hex[:12],
            created_at=now,
            updated_at=now,
            title=_preview(user_text, 90) or "Llamada",
            source=_clean(source, 40) or "text",
            action=_clean(action, 60) or "none",
            status=_clean(status, 20) or "ok",
            messages=[
                {"role": "user", "content": _clean(user_text), "at": now},
                {"role": "assistant", "content": _clean(answer), "at": now},
            ],
            meta=_safe_meta(meta),
        )
        with self._lock:
            self._chats.append(chat)
            if len(self._chats) > MAX_CHATS:
                self._chats = self._chats[-MAX_CHATS:]
            self._save_locked()
        return chat

    def append(
        self,
        chat_id: str | None,
        user_text: str,
        answer: str,
        *,
        action: str = "none",
        source: str = "text",
        status: str = "ok",
        meta: dict | None = None,
        now: float | None = None,
    ) -> Chat:
        if not chat_id:
            return self.create(
                user_text,
                answer,
                action=action,
                source=source,
                status=status,
                meta=meta,
                now=now,
            )
        now = time.time() if now is None else now
        with self._lock:
            chat = next((item for item in self._chats if item.id == chat_id), None)
            if chat is None:
                return self.create(
                    user_text,
                    answer,
                    action=action,
                    source=source,
                    status=status,
                    meta=meta,
                    now=now,
                )
            chat.messages.extend(
                [
                    {"role": "user", "content": _clean(user_text), "at": now},
                    {"role": "assistant", "content": _clean(answer), "at": now},
                ]
            )
            if len(chat.messages) > MAX_MESSAGES:
                chat.messages = chat.messages[-MAX_MESSAGES:]
            chat.updated_at = now
            chat.action = _clean(action, 60) or chat.action
            chat.status = _clean(status, 20) or chat.status
            chat.meta.update(_safe_meta(meta))
            self._save_locked()
            return chat

    def list(self, query: str = "", limit: int = 100, offset: int = 0) -> list[dict]:
        needle = " ".join(str(query or "").lower().split())
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        with self._lock:
            items = list(reversed(self._chats))
        if needle:
            items = [
                chat
                for chat in items
                if needle in chat.title.lower()
                or needle in " ".join(message["content"] for message in chat.messages).lower()
            ]
        return [chat.summary() for chat in items[offset : offset + limit]]

    def get(self, chat_id: str) -> dict | None:
        with self._lock:
            chat = next((item for item in self._chats if item.id == chat_id), None)
            return chat.as_dict() if chat else None

    def messages(self, chat_id: str) -> list[dict]:
        with self._lock:
            chat = next((item for item in self._chats if item.id == chat_id), None)
            return [dict(item) for item in chat.messages] if chat else []

    def delete(self, chat_id: str) -> bool:
        with self._lock:
            before = len(self._chats)
            self._chats = [item for item in self._chats if item.id != chat_id]
            removed = len(self._chats) != before
            if removed:
                self._save_locked()
            return removed

    def clear(self) -> int:
        with self._lock:
            count = len(self._chats)
            self._chats = []
            self._save_locked()
            return count

    def stats(self) -> dict:
        with self._lock:
            chats = list(self._chats)
        by_source: dict[str, int] = {}
        by_action: dict[str, int] = {}
        by_status: dict[str, int] = {}
        for chat in chats:
            by_source[chat.source] = by_source.get(chat.source, 0) + 1
            by_action[chat.action] = by_action.get(chat.action, 0) + 1
            by_status[chat.status] = by_status.get(chat.status, 0) + 1
        return {
            "total": len(chats),
            "by_source": by_source,
            "by_action": by_action,
            "by_status": by_status,
        }

    def export_markdown(self) -> str:
        with self._lock:
            chats = list(reversed(self._chats))
        lines = ["# Acompaña · chats", ""]
        for chat in chats:
            stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(chat.created_at))
            lines.append(f"## {chat.title}")
            lines.append("")
            lines.append(
                f"- Fecha: {stamp}\n- Fuente: {chat.source}\n- Acción: {chat.action}\n"
                f"- Estado: {chat.status}\n- ID: {chat.id}"
            )
            if chat.meta:
                lines.append(f"- Meta: `{json.dumps(chat.meta, ensure_ascii=False)}`")
            lines.append("")
            for message in chat.messages:
                role = "Tú" if message.get("role") == "user" else "Acompaña"
                lines.append(f"**{role}:** {message.get('content', '')}")
                lines.append("")
        return "\n".join(lines).strip() + "\n"

    def export_json(self) -> str:
        with self._lock:
            chats = [chat.as_dict() for chat in reversed(self._chats)]
        return json.dumps({"chats": chats}, ensure_ascii=False, indent=2) + "\n"

    def export_csv(self) -> str:
        with self._lock:
            chats = list(reversed(self._chats))
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "id",
                "created_at",
                "source",
                "action",
                "status",
                "title",
                "user_text",
                "assistant_text",
                "latency_ms",
                "confidence",
                "denomination",
            ]
        )
        for chat in chats:
            user = next(
                (item["content"] for item in chat.messages if item.get("role") == "user"), ""
            )
            answer = next(
                (item["content"] for item in chat.messages if item.get("role") == "assistant"),
                "",
            )
            writer.writerow(
                [
                    chat.id,
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(chat.created_at)),
                    chat.source,
                    chat.action,
                    chat.status,
                    chat.title,
                    user,
                    answer,
                    chat.meta.get("latency_ms", ""),
                    chat.meta.get("confidence", ""),
                    chat.meta.get("denomination", ""),
                ]
            )
        return buffer.getvalue()

    def _load(self) -> None:
        if not self.path or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            chats = []
            for item in payload.get("chats", []):
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                messages = [
                    {
                        "role": message.get("role")
                        if message.get("role") in {"user", "assistant"}
                        else "assistant",
                        "content": _clean(message.get("content", "")),
                        "at": float(message.get("at", item.get("created_at", time.time()))),
                    }
                    for message in item.get("messages", [])
                    if isinstance(message, dict)
                ][-MAX_MESSAGES:]
                if not messages:
                    continue
                chats.append(
                    Chat(
                        id=str(item["id"])[:40],
                        created_at=float(item.get("created_at", time.time())),
                        updated_at=float(item.get("updated_at", item.get("created_at", time.time()))),
                        title=_clean(item.get("title", "Llamada"), 120),
                        source=_clean(item.get("source", "text"), 40),
                        action=_clean(item.get("action", "none"), 60),
                        status=_clean(item.get("status", "ok"), 20),
                        messages=messages,
                        meta=_safe_meta(item.get("meta")),
                    )
                )
            self._chats = chats[-MAX_CHATS:]
        except (OSError, ValueError, TypeError, KeyError):
            self._chats = []

    def _save_locked(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            )
            with handle:
                json.dump(
                    {
                        "chats": [chat.as_dict() for chat in self._chats],
                        "updated_at": time.time(),
                    },
                    handle,
                    ensure_ascii=False,
                    indent=2,
                )
                handle.write("\n")
            os.replace(handle.name, self.path)
        except OSError:
            pass
