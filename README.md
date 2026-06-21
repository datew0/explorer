# Explorer

Вспомогательный HTTP-сервис, предоставляющий LLM-агенту [ReChecker](https://github.com/datew0/rechecker) REST API для навигации по ФС и AST-поиску по кодовой базе анализируемого проекта.

## Установка и запуск

```bash
uv sync
uv run uvicorn explorer.api.app:create_app --factory --host 0.0.0.0 --port 8000
```

## API

### Навигация по ФС

| Метод | Путь           | Описание                                                 |
| ----- | -------------- | -------------------------------------------------------- |
| GET   | `/files`       | Чтение файла с постраничной разбивкой (`start`, `limit`) |
| GET   | `/directories` | Листинг директории                                       |
| GET   | `/grep`        | Поиск по регулярному выражению в файлах                  |
| GET   | `/glob`        | Поиск файлов по glob-шаблону                             |

### AST-поиск

| Метод | Путь                  | Описание                                 |
| ----- | --------------------- | ---------------------------------------- |
| GET   | `/definitions`        | Определения символа в файле              |
| GET   | `/references`         | Все места обращения к символу по проекту |
| GET   | `/call-sites`         | Места вызова функции                     |
| GET   | `/enclosing-function` | Функция, содержащая указанную строку     |

## Конфигурация

Сервис конфигурируется через переменные окружения.

```env
EXPLORER_EXPLORER__PROJECT_PATH=/usr/src/httpd-2.4.63
EXPLORER_EXPLORER__ALLOWED_PATHS=["/usr/src/httpd-2.4.63", "/usr/include"]
EXPLORER_EXPLORER__LIBCLANG_PATH=/usr/lib/llvm-20/lib/libclang-20.so.1

...
```

## Структура репозитория

```
explorer/
├── api/
│   ├── app.py                # FastAPI-сервис
│   ├── router.py             # маршрутизаторы сервиса
│   ├── dependencies.py       # зависимости сервиса
│   ├── exception_handlers.py # обработчики исключений
│   └── routes/
│       ├── files.py          # маршруты навигации по ФС
│       └── symbols.py        # маршруты AST-поиска
├── core/
│   ├── config.py             # конфигурация сервиса
│   ├── explorer.py           # модуль, реализующий инструментарий для LLM-агента
│   └── logging.py            # настройки логгирования
├── cparser/
│   ├── cparser.py            # модуль поиска по AST проекта
│   └── schemas.py            # схемы данных CParser
└── fsnavigator/
    ├── fsnavigator.py        # модуль, реализующий операции ФС
    └── schemas.py            # схемы данных FSNavigator
```
