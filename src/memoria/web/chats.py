"""Conversaciones de Botín guardadas en disco (``data/chats/<chat_id>.json``).

Se guardan en el servidor, no en el navegador, para abrirlas desde cualquier navegador.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from memoria.config import Settings
from memoria.contracts import Chat, ChatSummary
from memoria.contracts.catalog import normalize_text

CHAT_ID_RE = re.compile(r"^[0-9a-f]{12}$")
TITLE_CHARS = 60
NEW_CHAT_TITLE = "Nueva conversación"


class ChatNotFoundError(LookupError):
    """No hay ninguna conversación con ese id."""


def _now() -> datetime:
    return datetime.now(UTC)


class ChatStore:
    """Lee y escribe conversaciones como JSON, una por archivo."""

    def __init__(self, settings: Settings) -> None:
        self.dir = settings.paths.chats

    def _path(self, chat_id: str):
        if not CHAT_ID_RE.match(chat_id):
            raise ChatNotFoundError(f"Id de conversación no válido: {chat_id}")
        return self.dir / f"{chat_id}.json"

    def create(self, model_id: str) -> Chat:
        now = _now()
        chat = Chat(
            chat_id=uuid.uuid4().hex[:12],
            title=NEW_CHAT_TITLE,
            created_at=now,
            updated_at=now,
            model_id=model_id,
        )
        return self.save(chat)

    def get(self, chat_id: str) -> Chat:
        path = self._path(chat_id)
        if not path.is_file():
            raise ChatNotFoundError(f"No hay ninguna conversación con id {chat_id}")
        return Chat.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, chat: Chat) -> Chat:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self._path(chat.chat_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(chat.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)
        return chat

    def delete(self, chat_id: str) -> None:
        path = self._path(chat_id)
        if not path.is_file():
            raise ChatNotFoundError(f"No hay ninguna conversación con id {chat_id}")
        path.unlink()

    def list(self, query: str = "") -> list[ChatSummary]:
        if not self.dir.is_dir():
            return []
        term = normalize_text(query)
        chats = [
            Chat.model_validate_json(p.read_text(encoding="utf-8")) for p in self.dir.glob("*.json")
        ]
        return [
            ChatSummary(
                chat_id=c.chat_id, title=c.title, updated_at=c.updated_at, model_id=c.model_id
            )
            for c in sorted(chats, key=lambda c: c.updated_at, reverse=True)
            if not term
            or term in normalize_text(c.title)
            or any(term in normalize_text(msg.content) for msg in c.messages)
        ]


def title_from(text: str) -> str:
    """Título a partir de la primera pregunta."""
    text = " ".join(text.split())
    return text if len(text) <= TITLE_CHARS else text[: TITLE_CHARS - 1].rstrip() + "…"
