# Первоначальная настройка STO.Flow booking на Windows 11

## 1. Файл настроек
Скопируйте `.env.example` в файл `.env`:
```powershell
Copy-Item .env.example .env
```

Получите токен бота у @BotFather в Telegram. Вставьте его только в `.env` в значение `BOT_TOKEN`.

Для `ADMIN_API_KEY` создайте длинный уникальный секрет:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Вставьте результат в `.env`. Не отправляйте его никому.

Для локального запуска оставьте базу данных SQLite:
```env
DATABASE_URL=sqlite:///./sto_flow.db
```
База создастся автоматически. Устанавливать PostgreSQL не нужно.

## 2. Установить Python
Установите Python 3.12 для Windows с https://www.python.org/downloads/windows/. В установщике отметьте **Add python.exe to PATH**.

Проверьте установку в PowerShell:
```powershell
py -3.12 --version
```

## 3. Установить библиотеки
Откройте PowerShell в папке проекта и выполните по очереди:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```
Если PowerShell запрещает активацию окружения, выполните для текущего окна:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 4. Запустить API и бота
В первом окне PowerShell (из папки проекта, с активным `.venv`) запустите:
```powershell
uvicorn app.main:app --reload
```
Проверка API: откройте http://127.0.0.1:8000/health. Ожидаемый ответ: `{"status":"ok"}`.

Оставьте первое окно работающим. Откройте второе окно PowerShell, перейдите в папку проекта, активируйте окружение и запустите:
```powershell
.\.venv\Scripts\Activate.ps1
python -m app.bot
```

Затем откройте Telegram-бота и отправьте `/start`.

## 5. Добавить услугу
Создайте автосервис и услуги через API. Откройте http://127.0.0.1:8000/docs. Для защищённых методов используйте HTTP-заголовок `X-Admin-Api-Key` со значением вашего `ADMIN_API_KEY`.

Пример PowerShell (подставьте собственный ключ):
```powershell
$headers = @{ "X-Admin-Api-Key" = "ВАШ_ADMIN_API_KEY" }
$shop = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/admin/shops -Headers $headers -ContentType "application/json" -Body '{"name":"Мой автосервис"}'
$shop
$body = @{ shop_id = $shop.id; name = "Диагностика"; duration_minutes = 60; price_text = "от 30 €" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/admin/services -Headers $headers -ContentType "application/json" -Body $body
```

## Ограничения первой версии
- Бронирование создаёт заявку, а не гарантированно подтверждённый слот: календарь занятости и защита от двойной записи ещё не реализованы.
- Даты в этой версии интерпретируются как UTC.
- Диалоговое состояние бота хранится в памяти и сбрасывается при перезапуске.
- Это стартовый прототип. Не используйте для реальных клиентов до внедрения расписаний, часовых поясов, согласий на обработку данных, уведомлений, ролей, rate limiting, резервных копий и проверки безопасности.
