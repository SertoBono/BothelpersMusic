# SoundCloud Telegram bot

Команда: `/m название песни` → 10 результатов кнопками → нажимаешь → получаешь mp3.

## Переменные окружения (Railway → Variables)
- `BOT_TOKEN` (обязательно): токен от @BotFather
- `ALLOWED_USERS` (необязательно): Telegram ID через запятую, кому можно пользоваться ботом. Свой ID можно узнать у @userinfobot. Если пусто, бот открыт для всех.

## Деплой
1. Загрузить все файлы в репозиторий на GitHub.
2. railway.app → New Project → Deploy from GitHub repo → выбрать репозиторий.
3. Variables → добавить `BOT_TOKEN` (и `ALLOWED_USERS`).
4. Railway сам соберёт Dockerfile и запустит бота. Если SoundCloud перестанет отдавать треки, передеплой проекта: подтянется свежая версия yt-dlp.

## Локальный запуск
    pip install -r requirements.txt   # + установленный ffmpeg
    BOT_TOKEN=... python bot.py
