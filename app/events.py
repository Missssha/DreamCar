"""Typed application events and an in-process synchronous message bus.

Handlers run inside the use-case transaction. Adding a local projection handler
does not require changing the domain algorithm or the HTTP controller.
"""
from dataclasses import dataclass, asdict
import sqlite3
from .repository import encode


@dataclass(frozen=True)
class ScenarioSaved:
    scenario_id: int


@dataclass(frozen=True)
class CalculationCompleted:
    run_id: int
    status: str


def persist_event(event: ScenarioSaved | CalculationCompleted, db: sqlite3.Connection, user_id: int) -> None:
    """Сохраняет событие в той же транзакции, что и пользовательское действие."""
    db.execute('INSERT INTO events(user_id,kind,payload) VALUES(?,?,?)',
               (user_id, type(event).__name__, encode(asdict(event))))


class MessageBus:
    def __init__(self) -> None:
        self.handlers = {ScenarioSaved: [persist_event], CalculationCompleted: [persist_event]}

    def publish(self, event: ScenarioSaved | CalculationCompleted, db: sqlite3.Connection, user_id: int) -> None:
        """Вызывает обработчики события до завершения транзакции."""
        for handler in self.handlers[type(event)]:
            handler(event, db, user_id)
