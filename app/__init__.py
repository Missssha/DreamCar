"""Создание приложения FastAPI и настройка постоянного хранилища."""
import os
import secrets
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from starlette.exceptions import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware
from werkzeug.security import generate_password_hash

from .demo import demo
from .domain import ValidationError
from .repository import Repository, encode

ROOT = Path(__file__).resolve().parent


class SecurityMiddleware(BaseHTTPMiddleware):
    """Проверяет CSRF-токен и добавляет защитные HTTP-заголовки."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        if 'csrf' not in request.session:
            request.session['csrf'] = secrets.token_hex(24)
        size = request.headers.get('content-length')
        if size and (not size.isdigit() or int(size) > 1024 * 1024):
            return JSONResponse({'error': 'Размер запроса превышает 1 МБ'}, status_code=413)
        if request.method in ('POST', 'PUT', 'DELETE'):
            token = request.headers.get('X-CSRF-Token', '')
            if not secrets.compare_digest(token, request.session['csrf']):
                return JSONResponse({'error': 'Обновите страницу: недействительный защитный токен'}, status_code=403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        return response


def create_app(config: dict[str, Any] | None = None) -> FastAPI:
    """Создаёт приложение, подключает базу и регистрирует маршруты."""
    config = config or {}
    instance = Path(os.environ.get('DREAMCAR_DATA_DIR', ROOT.parent / 'instance'))
    instance.mkdir(parents=True, exist_ok=True)
    key_path = instance / 'secret.key'
    secret = config.get('SECRET_KEY') or os.environ.get('SECRET_KEY')
    if not secret:
        try:
            with key_path.open('x', encoding='utf-8') as file:
                file.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        secret = key_path.read_text(encoding='utf-8')
    database = config.get('DATABASE') or os.environ.get('DATABASE') or str(instance / 'dreamcar.sqlite3')
    repository = Repository(database)
    # Заполняем только новую базу; существующие записи и пароли не перезаписываем.
    with repository.transaction() as db:
        if not db.execute("SELECT 1 FROM settings WHERE key='seeded_accounts'").fetchone():
            password = os.environ.get('DREAMCAR_ADMIN_PASSWORD', 'admin')
            db.execute("INSERT INTO users(username,password,is_admin) VALUES(?,?,1) ON CONFLICT(username) DO UPDATE SET password=excluded.password,is_admin=1", ('admin', generate_password_hash(password)))
            if os.environ.get('DREAMCAR_DEMO_USERS', '1') == '1':
                for name in ('anna_demo', 'mikhail_demo', 'dmitry_demo'):
                    db.execute('INSERT OR IGNORE INTO users(username,password) VALUES(?,?)', (name, generate_password_hash('dreamcar123')))
            db.execute("INSERT INTO settings(key,value) VALUES('seeded_accounts','1')")
        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('catalog',?)", (encode(demo()['cars']),))
    app = FastAPI(title='DreamCar API', version='1.0.0')
    app.state.repository = repository
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(SessionMiddleware, secret_key=secret, same_site='lax', https_only=os.environ.get('COOKIE_SECURE') == '1')
    app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')

    @app.exception_handler(ValidationError)
    async def invalid(_: Request, error: ValidationError) -> JSONResponse:
        return JSONResponse({'error': str(error)}, status_code=400)

    @app.exception_handler(LookupError)
    async def missing(_: Request, error: LookupError) -> JSONResponse:
        return JSONResponse({'error': str(error)}, status_code=404)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        return JSONResponse({'error': error.detail}, status_code=error.status_code, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse({'error': 'Некорректные данные запроса'}, status_code=400)

    from .controllers import router
    app.include_router(router)
    from .ai import router as ai_router
    app.include_router(ai_router)
    return app
