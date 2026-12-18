"""Операции со сценариями и расчётами; события сохраняются в той же транзакции."""
from .domain import validate, solve, ValidationError
from typing import Any
from .repository import Repository, encode
from .events import MessageBus, ScenarioSaved, CalculationCompleted


class DecisionService:
    def __init__(self, repository: Repository) -> None:
        self.repository = repository
        self.bus = MessageBus()

    def save(self, user_id: int, payload: Any, scenario_id: int | None = None) -> int:
        """Проверяет и сохраняет личный сценарий пользователя."""
        payload = validate(payload)
        with self.repository.transaction() as db:
            if scenario_id is None:
                scenario_id = db.execute('INSERT INTO scenarios(user_id,title,payload) VALUES(?,?,?)',
                    (user_id, payload['title'], encode(payload))).lastrowid
            else:
                changed = db.execute('UPDATE scenarios SET title=?,payload=?,updated=CURRENT_TIMESTAMP WHERE id=? AND user_id=?',
                    (payload['title'], encode(payload), scenario_id, user_id)).rowcount
                if not changed:
                    raise LookupError('Сценарий не найден')
            self.bus.publish(ScenarioSaved(scenario_id), db, user_id)
        return scenario_id

    def calculate(self, user_id: int, payload: Any, scenario_id: int | None = None) -> dict[str, Any]:
        """Запускает алгоритм и сохраняет снимок данных и результата."""
        payload = validate(payload)
        result = solve(payload)
        with self.repository.transaction() as db:
            if scenario_id is not None and not db.execute('SELECT id FROM scenarios WHERE id=? AND user_id=?', (scenario_id, user_id)).fetchone():
                raise LookupError('Сценарий не найден')
            run_id = db.execute('INSERT INTO runs(user_id,scenario_id,payload,result) VALUES(?,?,?,?)',
                (user_id, scenario_id, encode(payload), encode(result))).lastrowid
            self.bus.publish(CalculationCompleted(run_id, result['status']), db, user_id)
        return dict(run_id=run_id, **result)
