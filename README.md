# WhatsApp-бот: сообщения и звонки, ответы из PDF

## Что нужно
- Python 3.11+
- Ключ Google AI Studio (есть бесплатный уровень с лимитами)
- Meta Developer: приложение WhatsApp, номер WhatsApp Business, токен, App Secret
- Проект LiveKit Cloud (коннектор WhatsApp не работает на своём сервере)

## Запуск
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env             # заполните значения

Три терминала (в каждом активируйте .venv):

    streamlit run ui.py              # 1. загрузите PDF
    uvicorn main:app --port 8000     # 2. вебхук
    python agent.py dev              # 3. голосовой агент

## Подключение WhatsApp
1. Дайте порту 8000 публичный HTTPS-адрес: `cloudflared tunnel --url http://localhost:8000`
2. Meta → WhatsApp → Configuration: Callback URL `https://ваш-адрес/webhook`, Verify token из .env.
3. Подпишитесь на поля `messages` и `calls`.
4. Включите Calling в настройках номера.
