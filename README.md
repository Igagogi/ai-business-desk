# AI Business Desk

**AI Business Desk** --- учебный backend-проект на Python для обработки
клиентских обращений.

Приложение позволяет сохранять обращения, просматривать их в
веб-интерфейсе и получать с помощью AI краткий анализ и черновик ответа.
Также реализован импорт обращений из CSV по расписанию с помощью Apache
Airflow.

-   **Демо:** https://deskivo.online
-   **GitHub:** https://github.com/Igagogi/ai-business-desk
-   **API / Swagger UI:** https://deskivo.online/docs

### Доступ к демо

-   **Логин:** `deskivo`
-   **Пароль:** `admintest`

> Эти учётные данные предназначены только для демонстрационного доступа.
> Не используйте их для других сервисов или важных аккаунтов.

## Скриншот

![Главная страница AI Business Desk](docs/images/dashboard.png)

## Возможности

-   Создание и просмотр клиентских обращений.
-   Хранение исходного текста обращения.
-   AI-анализ: категория, приоритет, краткое содержание и черновик
    ответа.
-   Использование информации о компании при подготовке анализа.
-   Импорт обращений из CSV вручную и по расписанию.
-   Проверка CSV-файлов на повторную обработку.

AI формирует только черновик ответа. Сотрудник должен проверить его
самостоятельно. Автоматическая отправка ответов клиентам не реализована.

## Технологии

-   **Python 3.13**
-   **FastAPI** --- HTTP API и запуск приложения.
-   **Pydantic** --- проверка входных и выходных данных.
-   **SQLAlchemy 2.x** --- работа с базой данных.
-   **PostgreSQL** --- хранение данных приложения.
-   **Alembic** --- миграции базы данных.
-   **Cloud.ru Foundation Models** --- AI-анализ через OpenAI-compatible API.
-   **OpenAI Python SDK** --- клиент для обращения к Cloud.ru API.
-   **Apache Airflow** --- запуск импорта CSV по расписанию.
-   **Docker Compose** --- запуск сервисов в контейнерах.
-   **Nginx и HTTPS** --- настройка доступа к production-сайту.
-   **pytest** и **Ruff** --- тестирование и проверка кода.
-   **HTML, CSS, JavaScript** --- веб-интерфейс.

## Как устроен проект

Проект сделан как модульное FastAPI-приложение. Основные части:

``` text
app/
  api/routes/       HTTP-маршруты
  core/             настройки приложения
  db/               подключение и сессии базы данных
  integrations/     интеграции с AI-провайдером
  models/           модели базы данных
  schemas/          схемы Pydantic
  services/         основная логика приложения

alembic/            миграции базы данных
airflow/dags/       DAG для импорта CSV
frontend/           HTML, CSS и JavaScript
tests/              тесты
```

Упрощённо обработка обращения выглядит так:

``` text
Веб-интерфейс → FastAPI API → Service анализа обращений → CloudRuClient
                                      ↓                         ↓
                                 PostgreSQL       OpenAI-compatible SDK
                                                               ↓
                                                Cloud.ru Foundation Models
```

Для AI-анализа используется модель `GigaChat/GigaChat-4-708B-A41`.
Клиент передаёт запрос в формате Structured Output `json_schema`, а ответ
дополнительно проверяется существующей Pydantic-схемой `AIAnalysisResult`.

## Основные API endpoints

  ------------------------------------------------------------------------------------------
  Метод                   Endpoint                                   Назначение
  ----------------------- ------------------------------------------ -----------------------
  `GET`                   `/health`                                  Проверка состояния
                                                                     приложения

  `POST`                  `/api/v1/inquiries/`                       Создать обращение

  `GET`                   `/api/v1/inquiries/`                       Получить список
                                                                     обращений

  `GET`                   `/api/v1/inquiries/{inquiry_id}`           Получить обращение

  `POST`                  `/api/v1/inquiries/{inquiry_id}/analyze`   Запустить AI-анализ

  `POST`                  `/api/v1/inquiries/import-csv`             Импортировать CSV

  `GET`                   `/api/v1/business-profile`                 Получить профиль
                                                                     компании

  `PUT`                   `/api/v1/business-profile`                 Создать или обновить
                                                                     профиль
  ------------------------------------------------------------------------------------------

Документация API доступна по адресу https://deskivo.online/docs после
авторизации.

## Локальный запуск

Для локального запуска понадобятся:

-   Python 3.13;
-   PostgreSQL;
-   API-ключ Cloud.ru для использования AI-анализа.

### 1. Скачать проект и создать виртуальное окружение

``` powershell
git clone https://github.com/Igagogi/ai-business-desk.git
cd ai-business-desk

python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -e .
python -m pip install pytest pytest-asyncio httpx httpx2 ruff
```

### 2. Настроить переменные окружения

Создайте файл `.env` на основе примера:

``` powershell
Copy-Item .env.example .env
```

В `.env` укажите параметры подключения к своей PostgreSQL и настройки
Cloud.ru:

-   `CLOUDRU_API_KEY` --- API-ключ Cloud.ru;
-   `CLOUDRU_MODEL` --- `GigaChat/GigaChat-4-708B-A41`;
-   `CLOUDRU_BASE_URL` --- `https://foundation-models.api.cloud.ru/v1`.

Не публикуйте `.env` и секретные ключи в Git.

Создайте базу данных приложения, если её ещё нет:

``` powershell
psql -U postgres -d postgres -c "CREATE DATABASE ai_business_desk;"
```

### 3. Применить миграции и запустить приложение

``` powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

После запуска:

-   Веб-интерфейс: `http://127.0.0.1:8000/`
-   Документация API: `http://127.0.0.1:8000/docs`

## Импорт CSV через Airflow

Для импорта CSV по расписанию используется Apache Airflow.

DAG `import_inquiries_csv` проверяет папку `airflow/data/incoming/`,
обрабатывает CSV и переносит файлы в `archive/`. Файлы с некорректными
данными помещаются в `failed/`. Повторная обработка одного и того же
содержимого отслеживается по SHA-256.

Airflow запускается отдельно через Docker Compose. Его веб-интерфейс не
опубликован в интернете и доступен локально на сервере.

## Проверки

Запуск тестов и проверка стиля кода:

``` powershell
python -m pytest
python -m ruff check .
```

## Ограничения проекта

-   AI готовит черновик ответа, но не отправляет его клиенту.
-   Интеграции с внешними CRM не реализованы.
-   Используется один общий профиль компании.
-   Нет сложной системы ролей и прав доступа.
-   Проект реализован как модульное приложение, а не набор
    микросервисов.
