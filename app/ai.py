"""Потоковое объяснение сохранённого рейтинга через OpenAI-совместимый vLLM."""
import json
import logging
import os
from typing import Any, AsyncIterator

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI, OpenAIError

from .controllers import current_user, repo
from .domain import CRITERIA

router = APIRouter()
log = logging.getLogger(__name__)


def result_context(payload: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Готовит ровно первые десять строк рейтинга и условия подбора."""
    cars = {car['name']: car for car in payload['cars']}
    ranking = []
    for row in result['ranking'][:10]:
        car = cars[row['name']]
        ranking.append({'место': row['rank'], 'автомобиль': row['name'],
                        'приоритеты': dict(zip([f'P{p}' for p in result['levels']], row['vector'])),
                        'характеристики': car['values'], 'кузов': car['body'], 'коробка': car['transmission']})
    return {'год_сценария': payload['reference_year'], 'критерии': [dict(key=c[0], название=c[1], единицы=c[2]) for c in CRITERIA],
            'цели': payload['goals'], 'ранжирование': ranking, 'победители': [name for name in result['winners'] if name in {row['автомобиль'] for row in ranking}]} 


@router.post('/api/ai/chat')
def chat(request: Request, data: Any = Body(), user_id: int = Depends(current_user)) -> StreamingResponse:
    """Получает личный расчёт из базы и передаёт поток ответа в браузер."""
    if not isinstance(data, dict) or type(data.get('run_id')) is not int:
        raise HTTPException(400, 'Укажите расчёт')
    messages = data.get('messages')
    if not isinstance(messages, list) or not 1 <= len(messages) <= 12:
        raise HTTPException(400, 'Добавьте от 1 до 12 сообщений')
    clean = []
    for message in messages:
        if not isinstance(message, dict) or message.get('role') not in ('user', 'assistant') or not isinstance(message.get('content'), str):
            raise HTTPException(400, 'Некорректное сообщение чата')
        content = message['content'].strip()
        limit = 2000 if message['role'] == 'user' else 12000
        if not 1 <= len(content) <= limit:
            raise HTTPException(400, 'Сообщение слишком длинное или пустое')
        clean.append({'role': message['role'], 'content': content})
    if clean[-1]['role'] != 'user':
        raise HTTPException(400, 'Последнее сообщение должно быть вопросом пользователя')
    # Контекст модели ограничен 4096 токенами: сохраняем последние сообщения,
    # а длинные прошлые ответы сокращаем, оставляя место для нового ответа.
    recent = [clean[-1]]
    budget = 3600 - len(clean[-1]['content'])
    for message in reversed(clean[:-1]):
        if budget <= 0 or len(recent) >= 5:
            break
        snippet = message['content'][:min(1200, budget)]
        if snippet:
            recent.append({'role': message['role'], 'content': snippet})
            budget -= len(snippet)
    clean = list(reversed(recent))
    if len(clean) > 1 and clean[0]['role'] == 'assistant':
        clean.pop(0)
    with repo(request).transaction() as db:
        row = db.execute('SELECT payload,result FROM runs WHERE id=? AND user_id=?', (data['run_id'], user_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Расчёт не найден')
    payload, result = json.loads(row['payload']), json.loads(row['result'])
    if not result['ranking']:
        raise HTTPException(400, 'В расчёте нет допустимых автомобилей')
    context = result_context(payload, result)
    system = ('Ты консультант автосалона DreamCar. Отвечай по-русски живым и понятным языком, как продавец, помогающий выбрать машину. '
              + ('Перечисли все автомобили из поля ранжирование, включая автомобили не на первом месте. Напиши нумерованный список: одна краткая строка на каждый автомобиль с названием, типом кузова, одной известной особенностью и тем, кому он подойдёт. ' if len(clean) == 1 else 'Ответь именно на последний вопрос пользователя. Не повторяй обзор всех автомобилей, если он об этом не просит. ')
              + 'Не перечисляй все критерии, формулы, математические знаки и проверки соответствия. Используй только данные из расчёта; не утверждай надёжность, состояние, комплектацию, историю и другие неизвестные факты. '
              'Меньший вектор приоритетов лучше, сравнение лексикографическое слева направо. '
              'Равные векторы означают равные места; не объявляй одного победителя без дополнительного основания. '
              'Поясняй выбор относительно запроса и целей. Данные учебные, фотографии иллюстрируют модель.\n'
              'Данные расчёта: ' + json.dumps(context, ensure_ascii=False))

    async def stream() -> AsyncIterator[str]:
        client = AsyncOpenAI(base_url=os.getenv('LLM_BASE_URL', 'http://vllm:8000/v1'), api_key=os.getenv('LLM_API_KEY', 'local'), timeout=120, max_retries=0)
        try:
            completion = await client.chat.completions.create(model=os.getenv('LLM_MODEL', 'google/gemma-4-E2B-it'), messages=[{'role': 'system', 'content': system}, *clean], stream=True, max_tokens=1024, temperature=0.4)
            async for chunk in completion:
                content = chunk.choices[0].delta.content if chunk.choices else None
                if content:
                    yield 'data: ' + json.dumps({'text': content}, ensure_ascii=False) + '\n\n'
            yield 'data: {"done":true}\n\n'
        except (OpenAIError, OSError):
            log.exception('Ошибка обращения к локальной модели')
            yield 'data: ' + json.dumps({'error': 'Модель недоступна или ещё загружается. Попробуйте чуть позже.'}, ensure_ascii=False) + '\n\n'
        finally:
            await client.close()
    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})
