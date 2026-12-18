"""Точка входа ASGI-приложения для Uvicorn."""
from app import create_app

app = create_app()
