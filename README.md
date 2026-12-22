# AI Business Desk

AI Business Desk — AI-помощник сотрудника для обработки клиентских обращений с учётом информации о компании. Система сохраняет исходные обращения, помогает классифицировать их и готовит черновики ответов. Это модульное приложение с FastAPI, PostgreSQL и веб-интерфейсом; Airflow используется для планового импорта CSV.

## Возможности

- Создание обращений через API и импорт из CSV.
- Получение списка и отдельного обращения.
- AI-анализ обращения: категория, приоритет, краткое содержание и черновик ответа.
- Передача в анализ заполненных сведений из профиля компании.
- Настройка одного профиля компании через API и веб-интерфейс.
- Сохранение оригинального сообщения клиента без изменений.
- Импорт CSV по расписанию или вручную через Apache Airflow.
- SHA-256 ledger для обнаружения повторно поступивших файлов.
- Размещение обработанных файлов в архиве, а файлов с ошибками CSV — в `failed`.

Черновик AI — рекомендация для сотрудника. Его следует проверить перед использованием. Автоматическая отправка ответов клиентам не реализована.

## Сценарии работы

### Обращение

```mermaid
flowchart LR
    User[Сотрудник] --> UI[Веб-интерфейс]
    UI --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Service[AI Analysis Service]
    Profile[(Профиль компании)] --> Service
    Service --> Groq[Groq API]
    Groq --> Service
    Service --> DB
    API --> UI
```

Исходный текст хранится в `Inquiry.message`; AI записывает отдельные поля анализа. Сотрудник видит оригинал и результат в карточке обращения и запускает анализ вручную.

### CSV через Airflow

Каждый час DAG `import_inquiries_csv` проверяет `airflow/data/incoming/`. Он передаёт каждый CSV существующему сервису импорта, проверяет SHA-256 по таблице `processed_csv_files` и перемещает файл в `archive/` или `failed/`. DAG можно запустить вручную в Airflow UI. Ошибки инфраструктуры оставляют файл во входящей папке для повторной попытки.

## Архитектура

Проект — модульный монолит. Основное FastAPI-приложение и Airflow работают в отдельных процессах; у Airflow отдельная база метаданных. Для обращений и профиля компании используется база PostgreSQL приложения.

| Компонент | Назначение |
| --- | --- |
| FastAPI | HTTP API и раздача веб-интерфейса |
| Pydantic | Валидация запросов и ответов |
| SQLAlchemy 2.x | Модели и синхронные сессии БД |
| PostgreSQL | Обращения, профиль компании и ledger CSV-файлов |
| Alembic | Миграции схемы приложения |
| Services | Импорт, чтение и изменение данных, AI-анализ |
| Groq SDK | Запрос анализа к LLM |
| Apache Airflow | Планирование и выполнение CSV-импорта |
| HTML, CSS, JavaScript | Интерфейс оператора, обслуживаемый FastAPI |

## Технологии

- Python 3.13+
- FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.x, psycopg 3, PostgreSQL
- Alembic
- Groq SDK
- Apache Airflow 3.4.1, LocalExecutor
- Docker Compose
- pytest, pytest-asyncio, httpx, Ruff
- HTML, CSS, JavaScript

## HTTP API

| Метод | Endpoint | Назначение |
| --- | --- | --- |
| `GET` | `/health` | Проверка состояния приложения |
| `POST` | `/api/v1/inquiries/` | Создать обращение |
| `GET` | `/api/v1/inquiries/` | Получить список обращений |
| `GET` | `/api/v1/inquiries/{inquiry_id}` | Получить обращение по ID |
| `POST` | `/api/v1/inquiries/{inquiry_id}/analyze` | Запустить AI-анализ обращения |
| `POST` | `/api/v1/inquiries/import-csv` | Импортировать CSV через API |
| `GET` | `/api/v1/business-profile` | Получить профиль компании |
| `PUT` | `/api/v1/business-profile` | Создать или обновить профиль компании |

Интерактивная документация FastAPI: `/docs`.

## Структура проекта

```text
app/
  api/routes/       HTTP-маршруты обращений и профиля компании
  core/             настройки приложения
  db/               Engine, сессии и декларативный Base
  integrations/llm/ клиент Groq
  models/           Inquiry, BusinessProfile, ProcessedCsvFile
  schemas/          схемы Pydantic
  services/         импорт CSV, работа с данными и AI-анализ
alembic/            миграции PostgreSQL
airflow/
  dags/             DAG импорта CSV
  data/             входящие, архивные и ошибочные CSV (локальные runtime-данные)
frontend/
  css/              стили интерфейса
  js/               логика интерфейса и HTTP-клиент
tests/
  unit/             unit-тесты
  integration/      интеграционные тесты
docker-compose.yaml
pyproject.toml
```

Логи, CSV-данные Airflow и локальные секреты исключены из Git через `.gitignore`.

## Локальная установка и запуск

Инструкции ниже рассчитаны на Windows PowerShell и Python 3.13. Нужен работающий PostgreSQL; создайте для приложения базу `ai_business_desk`.

### Получить проект и установить зависимости

```powershell
git clone <URL_репозитория>
Set-Location ai-business-desk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
python -m pip install pytest pytest-asyncio httpx httpx2 ruff
```

Замените `<URL_репозитория>` адресом репозитория. Если PowerShell запрещает запуск скрипта активации, используйте разрешённый в вашей среде способ активации окружения.

### Настроить приложение и базу

```powershell
Copy-Item .env.example .env
```

Отредактируйте `.env`: укажите рабочий `DATABASE_URL` для PostgreSQL на локальном компьютере. В шаблоне уже есть URL-пример с `CHANGE_ME`, который нужно заменить. Для AI-анализа заполните собственные `GROQ_API_KEY` и `GROQ_MODEL`; модель проектом не предписана. Не добавляйте `.env` в Git.

Если база ещё не создана, пример команды для PostgreSQL с пользователем `postgres`:

```powershell
psql -U postgres -d postgres -c "CREATE DATABASE ai_business_desk;"
```

Примените миграции и запустите API:

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

Откройте веб-интерфейс на `http://127.0.0.1:8000/`, документацию API — на `http://127.0.0.1:8000/docs`.

## Apache Airflow и CSV

Compose-файл запускает Airflow 3.4.1 с LocalExecutor, отдельной PostgreSQL для метаданных, API Server, Scheduler и DAG Processor. Эта PostgreSQL не заменяет базу приложения: Airflow-задача подключается к PostgreSQL приложения через `host.docker.internal:5432`.

Перед запуском:

1. Создайте локальный `.env` на основе `.env.example`.
2. Заполните `AIRFLOW_POSTGRES_PASSWORD`, `AIRFLOW_FERNET_KEY`, `AIRFLOW_API_SECRET_KEY` и `AIRFLOW_JWT_SECRET` собственными секретами.
3. Установите `AIRFLOW_APP_DATABASE_URL` для подключения контейнеров к PostgreSQL приложения на Windows-хосте. Используйте `host.docker.internal:5432`; при специальных символах в пароле URL-кодируйте его.
4. Убедитесь, что PostgreSQL приложения принимает подключение из Docker Desktop.

Запустите dev Compose из корня проекта:

```powershell
docker compose up --build -d
```

Остановите их, сохранив named volume метаданных Airflow:

```powershell
docker compose down
```

Airflow UI доступен на `http://127.0.0.1:8080/`. DAG создаются приостановленными; включите `import_inquiries_csv` в UI, чтобы он выполнялся по расписанию, либо запустите его вручную. Положите CSV в `airflow/data/incoming/`. В CSV обязательна колонка `message`, а `customer_name` необязательна; поддерживаются UTF-8-sig и разделители запятая или точка с запятой. Максимум — 5 МБ и 1000 строк данных.

При успешной обработке файл попадёт в `airflow/data/archive/`; некорректный CSV — в `airflow/data/failed/`. Ledger сохраняет SHA-256 содержимого и не допускает повторного импорта того же файла, даже если его имя изменилось. Файл, оставшийся во `incoming` после ошибки инфраструктуры или перемещения, проверяется при следующем запуске.

## Production deployment

Production Compose находится в `docker-compose.prod.yaml`. Он использует отдельную PostgreSQL приложения и отдельную PostgreSQL metadata для Airflow. Ни одна база не публикует порт на хост. Production Compose **не использует `host.docker.internal`** для подключения Airflow к PostgreSQL приложения: сервисы подключаются друг к другу по имени `app-db` во внутренней Docker-сети.

Создайте `.env` на основе `.env.example`. Сгенерируйте пароль приложения локально:

```bash
openssl rand -hex 32
```

Внесите полученное значение в `APP_POSTGRES_PASSWORD`; не добавляйте его в репозиторий. Также задайте обязательные переменные `APP_POSTGRES_DB`, `APP_POSTGRES_USER`, `AIRFLOW_POSTGRES_PASSWORD`, `AIRFLOW_FERNET_KEY`, `AIRFLOW_API_SECRET_KEY` и `AIRFLOW_JWT_SECRET`. Укажите свои `GROQ_API_KEY` и `GROQ_MODEL`, если нужен AI-анализ. В production Compose `DEBUG` задаётся как `false`. Пароли, входящие в PostgreSQL URL, должны быть URL-безопасными.

Из корня проекта сначала запустите одноразовую миграцию приложения, затем профиль FastAPI:

```bash
docker compose -f docker-compose.prod.yaml --profile migration run --build --rm migrate
docker compose -f docker-compose.prod.yaml --profile app up -d
```

API публикуется только на loopback, по умолчанию `127.0.0.1:8001`; Nginx на хосте может проксировать к нему запросы. Airflow запускается отдельно и не поднимает FastAPI:

```bash
docker compose -f docker-compose.prod.yaml --profile airflow up --build -d
```

По умолчанию Airflow UI доступен на `127.0.0.1:8081`. Его API Server, Scheduler и DAG Processor подключаются к PostgreSQL приложения по имени `app-db`; Airflow metadata хранится в отдельной PostgreSQL. Существующие DAG, логи, конфигурация, плагины и CSV-каталоги сохраняются через bind mounts, базы — через named volumes.

Остановить production-сервисы можно командой:

```bash
docker compose -f docker-compose.prod.yaml --profile app --profile airflow down
```

## Тесты и проверка стиля

Локальные unit- и integration-тесты используют pytest; integration-тесты API изолируют данные на SQLite in-memory и не требуют PostgreSQL приложения:

```powershell
python -m pytest tests/unit -v
python -m pytest tests/integration -v
python -m pytest -v
python -m ruff check .
```

Тест `tests/integration/test_airflow_csv_dag.py` требует `airflow.sdk`; при отсутствии Airflow SDK он пропускается. Текущий Compose-образ не устанавливает pytest и не монтирует каталог `tests`, поэтому отдельная команда запуска Airflow-теста внутри Compose не настроена.

Эти команды приведены как инструкция; README не фиксирует результат их выполнения.

## Ограничения MVP

- Ответы клиентам автоматически не отправляются.
- Нет интеграций с внешними CRM.
- Нет RAG, embeddings и векторной базы.
- Нет сложной системы ролей и прав доступа.
- Приложение не разделено на микросервисы.
- Профиль компании один на всё приложение.
