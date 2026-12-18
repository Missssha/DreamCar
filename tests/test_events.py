import pytest
from app import create_app
from app.demo import demo
from app.services import DecisionService
from app.events import ScenarioSaved


def test_handler_failure_rolls_back_use_case(tmp_path):
    app = create_app(dict(TESTING=True, SECRET_KEY='test', DATABASE=str(tmp_path/'events.sqlite3')))
    repository = app.state.repository
    with repository.transaction() as db:
        user_id = db.execute("INSERT INTO users(username,password) VALUES('test','unused')").lastrowid
    service = DecisionService(repository)
    def fail(event, db, uid):
        raise RuntimeError('handler failed')
    service.bus.handlers[ScenarioSaved].append(fail)
    with pytest.raises(RuntimeError):
        service.save(user_id, demo())
    with repository.transaction() as db:
        assert db.execute('SELECT count(*) FROM scenarios').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM events').fetchone()[0] == 0
