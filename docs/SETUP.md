# Первоначальная настройка STO.Flow booking

## 1. Подготовить файл настроек
Скопируйте `.env.example` в `.env`. В Windows можно выполнить в PowerShell:
```powershell
Copy-Item .env.example .env
```

Получите токен бота у @BotFather в Telegram. Вставьте его только в `.env` в значение `BOT_TOKEN`.

Для `ADMIN_API_KEY` создайте длинный уникальный пароль. Например, в PowerShell:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Вставьте результат в `.env`. Не отправляйте его никому.

Узнать свой Telegram ID можно через доверенного бота, например @userinfobot. Впишите числовой ID в `TELEGRAM_ADMIN_IDS` (в этой стартовой версии он нужен для будущих уведомлений; API защищается отдельным ключом).

## 2. Запустить
Откройте PowerShell в папке проекта:
```powershell
docker compose up --build
```
При первом запуске Docker загрузит образы и установит зависимости. Дождитесь сообщений о старте API и бота.

## 3. Проверить API
Откройте http://localhost:8000/health — ожидаемый ответ: `{"status":"ok"}`.
Затем откройте http://localhost:8000/docs.

В Swagger нажмите Authorize не требуется: для защищённых методов используйте **Try it out** и добавьте HTTP-заголовок `X-Admin-Api-Key` со значением вашего `ADMIN_API_KEY`. В Swagger удобнее использовать curl или API-клиент для защищённых запросов.

Пример PowerShell (замените значение ключа на свой):
```powershell
$headers = @{ "X-Admin-Api-Key" = "ВАШ_ADMIN_API_KEY" }
$shop = Invoke-RestMethod -Method Post -Uri http://localhost:8000/admin/shops -Headers $headers -ContentType "application/json" -Body '{"name":"Мой автосервис"}'
$shop
$body = @{ shop_id = $shop.id; name = "Диагностика"; duration_minutes = 60; price_text = "от 30 €" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/admin/services -Headers $headers -ContentType "application/json" -Body $body
```

После добавления услуги откройте Telegram-бота и отправьте `/start`, затем «Записаться».

## Ограничения первой версии
- Бронирование создаёт заявку, а не гарантированно подтверждённый слот: календарь занятости и защита от двойной записи ещё не реализованы.
- Даты в этой версии интерпретируются как UTC.
- Диалоговое состояние бота хранится в памяти и сбрасывается при перезапуске.
- Это стартовый прототип. Не используйте для реальных клиентов до внедрения расписаний, часовых поясов, согласий на обработку данных, уведомлений, ролей, rate limiting, резервных копий и проверки безопасности.
