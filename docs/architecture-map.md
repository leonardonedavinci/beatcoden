---
status: current
mode: brownfield
updated_at: "2026-12-06"
language: "Python 3.11+"
build_cmd: "uv sync --locked --extra dev"
test_cmd: "uv run --locked --no-sync pytest"
lint_cmd: "uv run --locked --no-sync ruff check ."
frontend: "static HTML + JavaScript"
---

# Architecture map — beatcoden

## Stack

- FastAPI й Uvicorn обслуговують HTTP і статичну студію з однієї адреси.
- Tree-sitter будує AST для 40 мов і форматів. Pygments доповнює евристики автовизначення мови. COBOL, ABAP і звичайний текст використовують аналіз за рядками: для ABAP у пакеті граматик немає граматики. Для COBOL і ABAP також працюють автовизначення мови й окремий музичний профіль; ABAP розпізнає власні коментарі (`*` у першій колонці й `"`).
- NumPy та SciPy використовуються у власному синтезі та мікшуванні. MIDI експортує партитуру й розклад ударних через General MIDI.
- Залежності для локального запуску, CI й образу зафіксовані в `uv.lock`. Граматики готуються через `codemusic --warmup-grammars` і читаються з локального кешу під час аналізу.

## C4 — system as it is

```mermaid
C4Container
    title beatcoden
    Person(dev, "Розробник", "Вставляє код або відкриває файл і слухає трек")
    Person(cli_user, "Користувач командного рядка", "Генерує WAV та MIDI з локального файла")
    System_Boundary(sys, "beatcoden") {
        Container(web, "Вебстудія", "HTML, CSS, JavaScript", "Редактор, карта рядків, плеєр та експорт")
        Container(api, "HTTP API", "Python, FastAPI", "Валідує ввід і викликає ядро")
        Container(cli, "CLI", "Python, argparse", "Викликає ядро у локальному процесі")
    }
    Rel(dev, web, "Відкриває у браузері")
    Rel(web, api, "Надсилає код як UTF-8 text/plain", "HTTP(S)")
    Rel(api, web, "Повертає WAV, MIDI або JSON-аналіз", "HTTP(S)")
    Rel(cli_user, cli, "Запускає codemusic")
```

Ядро є Python-пакетом у процесі API або CLI. Обидва адаптери імпортують ядро напряму. Межі модулів визначає [ADR 0002](adr/0002-keep-a-pure-core-behind-thin-api-and-cli-adapters.md).

## Module inventory

| Layer | Path | Responsibility |
|---|---|---|
| Core | `src/codemusic/core/source.py` | Межі розміру й рядків, декодування та перевірка вмісту |
| Core | `src/codemusic/core/analyze.py`, `ast_parse.py` | Визначення мови, AST, ознаки структури й оцінка якості |
| Core | `src/codemusic/core/compose.py`, `drums.py` | Жанр, партитура, розклад і таймінг ударних |
| Core | `src/codemusic/core/render.py`, `synth.py`, `midi.py` | Синтез, стереомікс WAV і серіалізація MIDI |
| API | `src/codemusic/api/` | Маршрути, потокове читання вводу, ліміт рендерів і відповіді |
| Web | `src/codemusic/web/static/` | Одна статична сторінка зі шрифтами з тієї самої адреси |
| CLI | `src/codemusic/cli.py` | Читання локального файла, виклик ядра й запис результату |

## Runtime constraints

- API приймає до 100 000 байтів UTF-8 і 2 000 рядків. Ввід проходить потокову перевірку до аналізу. Код користувача обробляється як текст.
- WAV і MIDI використовують два спільні слоти рендеру на процес. Запит до зайнятих слотів отримує `429`. Розрив HTTP-з’єднання під час рендеру WAV вмикає кооперативне скасування.
- Для `/api/v1/analyze` процес має два окремі слоти. Коли обидва зайняті, API повертає `429` із `Retry-After`.
- Хеш точного вводу й параметри генерації визначають партитуру. Побайтовий збіг WAV очікується в однаковому середовищі з тими самими залежностями.
- Сервер тримає ввід і результат у межах запиту. Браузер тримає згенерований WAV у пам’яті вкладки. Баз даних і міграцій немає. [ADR 0003](adr/0003-run-stateless-without-a-datastore.md)
- Єдине, що переживає перезапуск, — кількість згенерованих треків: одне число у файлі з `CODEMUSIC_COUNTER_FILE` на томі `counter`. Шапка показує його ліворуч від Online. [ADR 0004](adr/0004-keep-one-aggregate-track-counter.md)
- Сторінка посилається на свої файли з хешем вмісту, наприклад `/examples.js?v=<hash>`. Браузер і CDN кешують такі адреси на рік, а будь-який інший запит до статики перевіряють наново. Тому після деплою кеш Cloudflare чистити не треба.
- Статус API показує зайняті слоти та частоту дискретизації. Ім’я вихідного файла передається в заголовку `X-Source-Filename`. [OpenAPI](openapi.yaml)

## Verification

Тести ядра, HTTP та вебстудії лежать у `tests/core/`, `tests/api/` і `tests/web/`.
Перевірки живого HTTP та споживання ресурсів лежать у `tests/acceptance/`.
