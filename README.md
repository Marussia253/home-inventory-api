# Домашние запасы | Курсовая работа

Python 3.12, FastAPI, Pydantic и SQLite. Сервис учитывает продукты и вычисляет список покупок. Данные хранятся в файле DB_PATH (по умолчанию inventory.db, в контейнере /data/inventory.db).

## Запуск API

Образ сервера в GHCR — `ghcr.io/marussia253/home-inventory-api:latest`. Требуются Docker Desktop и свободный порт 8000.

```sh
docker pull ghcr.io/marussia253/home-inventory-api:latest
docker run --rm -p 127.0.0.1:8000:8000 -v home-inventory:/data ghcr.io/marussia253/home-inventory-api:latest
```

Оставьте терминал открытым. Проверьте http://localhost:8000/products. Остановка через Ctrl+C. Повторный запуск с тем же томом сохраняет базу. Без параметра -v приложение тоже работает, но новый контейнер получит другую базу. API без авторизации, используйте локальный порт.

Страницы проекта — [сайт](https://marussia253.github.io/home-inventory-web/) и [Swagger UI](https://marussia253.github.io/home-inventory-api/). Для сборки из исходников выполните в корне home-inventory-api следующие команды.

```sh
docker build -t home-inventory-api:course .
docker run --rm -p 127.0.0.1:8000:8000 -v home-inventory:/data home-inventory-api:course
```

## Разработка без Docker

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
pytest -q
python export.py
uvicorn main:app --reload
```

Тесты подменяют путь к базе и текущую дату. После изменения схемы включите docs/openapi.json в коммит. Из корня можно запустить `python -m http.server 5173 -d docs` и открыть http://localhost:5173 даже при остановленном API. Для загрузки Swagger UI нужен доступ к jsDelivr. Живая документация сервера доступна на http://localhost:8000/docs.

## Пример

```sh
api=http://localhost:8000/products
curl -X POST "$api" -H 'Content-Type: application/json' -d '{"name":"Рис","unit":"кг","quantity":0.5,"minimum":2,"category":"Крупы","expiry":null}'
curl "$api"
# Замените 1 на полученный id
curl "$api/1"
curl -X PATCH "$api/1/quantity" -H 'Content-Type: application/json' -d '{"delta":1.5}'
```

GET /products возвращает items, shopping и stats. PUT /products/{id} принимает те же поля, что POST. DELETE /products/{id} удаляет запись. Ошибки 404 и 422 означают отсутствие записи и неверные данные. Диапазон остатков 0…1 000 000, до трёх знаков после запятой. Дата в формате ГГГГ-ММ-ДД включительна по UTC. Сегодня и следующие три дня дают признак soon. Просрочка и дефицит независимы. В покупки попадает только недостающее до минимума количество.

В main.py CORSMiddleware разрешает https://marussia253.github.io и HTTP для localhost и 127.0.0.1 на портах 4173 и 5173. Браузер сверяет источник страницы (схема, домен, порт) с ответом API. Путь репозитория в источник не входит.

## Доставка

.github/workflows/ci.yml проверяет PR и push в main через pytest и сравнение OpenAPI. В main после проверок Buildx собирает linux/arm64 и linux/amd64, отправляет теги latest и SHA в GHCR, затем Pages получает docs. Нужны Settings → Pages → GitHub Actions, публичная видимость пакета и адрес документации в About.

## Проверка результата

После запуска откройте [список продуктов](http://localhost:8000/products). Для пустой базы ожидаются пустые массивы items и shopping и нулевые значения в stats. В [интерфейсе](https://marussia253.github.io/home-inventory-web/) добавьте продукт и обновите JSON в браузере.
