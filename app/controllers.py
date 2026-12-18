"""HTTP-маршруты DreamCar: авторизация, каталог и расчёты."""
import csv
import io
import json
import secrets
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from werkzeug.security import check_password_hash, generate_password_hash

from .demo import demo
from .domain import BODY_TYPES, CRITERIA, TRANSMISSIONS, ValidationError, text, validate
from .repository import Repository, encode
from .services import DecisionService

router = APIRouter()


def repo(request: Request) -> Repository:
    """Возвращает хранилище, принадлежащее текущему приложению."""
    return request.app.state.repository


def current_user(request: Request) -> int:
    """Требует входа и возвращает идентификатор пользователя."""
    user_id = request.session.get('user_id')
    if user_id is None:
        raise HTTPException(status_code=401, detail='Войдите в аккаунт')
    return int(user_id)


def admin_user(request: Request, user_id: int = Depends(current_user)) -> int:
    """Проверяет актуальную роль в базе, а не только данные сессии."""
    with repo(request).transaction() as db:
        user = db.execute('SELECT is_admin FROM users WHERE id=?', (user_id,)).fetchone()
    if not user or not user['is_admin']:
        raise HTTPException(status_code=403, detail='Доступ разрешён только администратору')
    return user_id


@router.get('/', response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    """Отдаёт сайт с токеном текущей сессии."""
    template = (Path(__file__).parent / 'templates' / 'index.html').read_text(encoding='utf-8')
    return HTMLResponse(template.replace('{{ csrf }}', request.session['csrf']))


@router.get('/api/bootstrap')
def bootstrap(request: Request) -> dict[str, Any]:
    """Передаёт интерфейсу критерии, общий каталог и состояние входа."""
    data = demo()
    with repo(request).transaction() as db:
        data['cars'] = json.loads(db.execute("SELECT value FROM settings WHERE key='catalog'").fetchone()['value'])
    return dict(csrf=request.session['csrf'], username=request.session.get('username'), is_admin=request.session.get('is_admin', False), body_types=BODY_TYPES, transmissions=TRANSMISSIONS, criteria=[dict(key=c[0], label=c[1], unit=c[2], min=c[3], max=c[4]) for c in CRITERIA], demo=data)


@router.post('/api/auth/{action}')
def auth(request: Request, action: str, data: Any = Body(default=None)) -> dict[str, Any]:
    """Регистрирует пользователя, выполняет вход или закрывает сессию."""
    if action == 'logout':
        request.session.clear()
        request.session['csrf'] = secrets.token_hex(24)
        return {'csrf': request.session['csrf']}
    if action not in ('login', 'register'):
        raise LookupError('Неизвестное действие')
    if not isinstance(data, dict):
        raise ValidationError('Ожидается объект')
    username = text(data.get('username'), 'Логин', 40).casefold()
    password = data.get('password')
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        raise ValidationError('Введите пароль длиной от 1 до 128 символов')
    if action == 'register' and len(password) < 8:
        raise ValidationError('При регистрации пароль должен содержать не менее 8 символов')
    with repo(request).transaction() as db:
        if action == 'register':
            try:
                user_id = db.execute('INSERT INTO users(username,password) VALUES(?,?)', (username, generate_password_hash(password))).lastrowid
            except sqlite3.IntegrityError:
                raise ValidationError('Этот логин уже занят')
        else:
            user = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
            if not user or not check_password_hash(user['password'], password):
                raise HTTPException(status_code=401, detail='Неверный логин или пароль')
            user_id = user['id']
        is_admin = bool(db.execute('SELECT is_admin FROM users WHERE id=?', (user_id,)).fetchone()['is_admin'])
    request.session.clear()
    request.session.update(user_id=user_id, username=username, is_admin=is_admin, csrf=secrets.token_hex(24))
    return dict(username=username, is_admin=is_admin, csrf=request.session['csrf'])


@router.get('/api/admin/users')
def admin_users(request: Request, _: int = Depends(admin_user)) -> list[dict[str, Any]]:
    """Возвращает список аккаунтов без паролей."""
    with repo(request).transaction() as db:
        return [dict(row) for row in db.execute('SELECT id, username, is_admin FROM users ORDER BY id')]


@router.put('/api/admin/catalog')
def admin_catalog(request: Request, data: Any = Body(), _: int = Depends(admin_user)) -> dict[str, Any]:
    """Проверяет и сохраняет общий каталог автомобилей."""
    if not isinstance(data, dict):
        raise ValidationError('Ожидается каталог автомобилей')
    candidate = demo()
    candidate['cars'] = data.get('cars')
    cars = validate(candidate)['cars']
    for car in cars:
        car['selected'] = True
    with repo(request).transaction() as db:
        db.execute("UPDATE settings SET value=? WHERE key='catalog'", (encode(cars),))
    return {'cars': cars}


@router.get('/api/scenarios')
def scenarios(request: Request, user_id: int = Depends(current_user)) -> list[dict[str, Any]]:
    """Возвращает только сценарии текущего пользователя."""
    with repo(request).transaction() as db:
        return [dict(row) for row in db.execute('SELECT id,title,updated FROM scenarios WHERE user_id=? ORDER BY id DESC', (user_id,))]


@router.post('/api/scenarios')
def create_scenario(request: Request, data: Any = Body(), user_id: int = Depends(current_user)) -> dict[str, int]:
    return {'id': DecisionService(repo(request)).save(user_id, data)}


@router.put('/api/scenarios/{scenario_id}')
def update_scenario(request: Request, scenario_id: int, data: Any = Body(), user_id: int = Depends(current_user)) -> dict[str, int]:
    return {'id': DecisionService(repo(request)).save(user_id, data, scenario_id)}


@router.api_route('/api/scenarios/{scenario_id}', methods=['GET', 'DELETE'])
def scenario(request: Request, scenario_id: int, user_id: int = Depends(current_user)) -> dict[str, Any]:
    with repo(request).transaction() as db:
        row = db.execute('SELECT * FROM scenarios WHERE id=? AND user_id=?', (scenario_id, user_id)).fetchone()
        if not row:
            raise LookupError('Сценарий не найден')
        if request.method == 'DELETE':
            db.execute('DELETE FROM scenarios WHERE id=? AND user_id=?', (scenario_id, user_id))
            return {'ok': True}
        return {'id': row['id'], 'data': json.loads(row['payload'])}


@router.post('/api/calculate')
def calculate(request: Request, data: Any = Body(), user_id: int = Depends(current_user)) -> dict[str, Any]:
    """Передаёт введённые пользователем критерии и веса в алгоритм."""
    if not isinstance(data, dict):
        raise ValidationError('Ожидается объект')
    scenario_id = data.get('scenario_id')
    if scenario_id is not None and (type(scenario_id) is not int or scenario_id < 1):
        raise ValidationError('Некорректный номер сценария')
    return DecisionService(repo(request)).calculate(user_id, data.get('scenario'), scenario_id)


@router.get('/api/runs')
def runs(request: Request, user_id: int = Depends(current_user)) -> list[dict[str, Any]]:
    with repo(request).transaction() as db:
        rows = db.execute('SELECT id,created,payload,result FROM runs WHERE user_id=? ORDER BY id DESC LIMIT 50', (user_id,)).fetchall()
    return [dict(id=row['id'], created=row['created'], title=json.loads(row['payload'])['title'], status=json.loads(row['result'])['status']) for row in rows]


@router.get('/api/runs/{run_id}')
def run(request: Request, run_id: int, format: str | None = None, user_id: int = Depends(current_user)) -> Any:
    """Возвращает снимок расчёта или его таблицу в формате CSV."""
    with repo(request).transaction() as db:
        row = db.execute('SELECT * FROM runs WHERE id=? AND user_id=?', (run_id, user_id)).fetchone()
    if not row:
        raise LookupError('Расчёт не найден')
    result, payload = json.loads(row['result']), json.loads(row['payload'])
    if format == 'csv':
        output = io.StringIO(newline='')
        writer = csv.writer(output, delimiter=';')
        writer.writerow(['Место', 'Автомобиль'] + [f'P{p}' for p in result['levels']])
        for item in result['ranking']:
            name = item['name']
            if name.startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
                name = "'" + name
            writer.writerow([item['rank'], name] + item['vector'])
        return Response('\ufeff' + output.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': f'attachment; filename=run-{run_id}.csv'})
    return dict(scenario=payload, result=dict(run_id=run_id, **result))
