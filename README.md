# Публикатор релизов GitHub в Telegram-канал (GitHub Actions)

Раз в 10 минут GitHub Actions проверяет релизы `nurvad/fuel-log-apk` и
публикует новые в канал **@Nurv_ad-Pril** через бота **@nurvadpril_bot**:
название, краткое описание, ссылка.

## Что внутри

- `relay.py` — скрипт проверки и отправки.
- `.github/workflows/relay.yml` — расписание и запуск.
- `state.json` — появится сам после первого запуска (список уже обработанных релизов).

## Установка (5 минут)

1. Создайте на GitHub репозиторий (можно публичный или приватный, например
   `github-telegram-relay`). Ничего секретного в файлах нет.

2. Загрузите в него папку целиком: `relay.py` и `.github/workflows/relay.yml`.
   Через веб-интерфейс: **Add file → Upload files**, `.github/workflows`
   создаётся, если загружать папку целиком или создать файл вручную через
   **Add file → Create new file** с путём `.github/workflows/relay.yml`.

3. **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `TELEGRAM_BOT_TOKEN`
   - Secret: токен от @BotFather.

4. По желанию **Variables** (Settings → Secrets and variables → Actions →
   Variables): `TELEGRAM_CHAT_ID` и `GITHUB_REPO` — если нужно
   отслеживать другой канал/репозиторий. По умолчанию уже
   `@Nurv_ad-Pril` и `nurvad/fuel-log-apk`.

5. **Actions** → воркфлоу **GitHub releases -> Telegram** → **Run workflow**
   для первого запуска. Он запомнит текущие релизы в `state.json` и ничего
   не отправит. Следующие новые релизы придут автоматически.

6. Убедитесь, что бот **@nurvadpril_bot** — администратор канала
   **Nurv_ad-Pril** с правом публикации.

## Проверка, что работает

- Вкладка **Actions** → последний запуск зелёный, в логе «state.json не изменился»
  или «Отправлено новых релизов: N».
- Опубликуйте новый релиз в `nurvad/fuel-log-apk` — через 10–20 минут он
  появится в канале.

## Ограничения GitHub Actions

- Расписание может запаздывать на 5–15 минут и иногда пропускать запуски —
  это нормально.
- GitHub отключает расписание после 60 дней без активности в репозитории.
  Раз в месяц зайдите и нажмите **Enable workflow** (или сделайте любой коммит).
- Если поменяете `.env`/переменные, токен храните только в Secrets, не в коде.
