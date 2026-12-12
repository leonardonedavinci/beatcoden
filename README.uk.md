<div align="center">

<h1><a href="docs/branding/README.md"><img src="docs/branding/backgrounds/beatcoden-black-3840-compact.png" alt="beatcoden" width="384"></a></h1>

**Встав код — почуй його як трек.**

Кожна мова звучить у своєму жанрі. Будова коду пише мелодію,<br>
а його якість вирішує, наскільки чисто вона звучить.

### [▶ Спробувати на beatcoden.com](https://beatcoden.com)

[![CI](https://github.com/leonardonedavinci/beatcoden/actions/workflows/ci.yml/badge.svg)](https://github.com/leonardonedavinci/beatcoden/actions/workflows/ci.yml)
[![License: all rights reserved](https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab.svg)
![Languages: 42 + plain text](https://img.shields.io/badge/languages-42%20%2B%20plain%20text-orange.svg)

[English](README.md) · **Українська**

<br>

<img src="docs/images/studio.jpg" alt="Студія: ліворуч код на Python, праворуч аранжування, плеєр, кнопки експорту, таймлайн нот і вердикт коду" width="900">

</div>

## Готові треки

Ці повні MP3-треки створені з вбудованих прикладів студії. Щоб відредагувати код і зробити свою версію, відкрий той самий приклад у меню **Examples** на [beatcoden.com](https://beatcoden.com).

| Трек | Мова | Жанр | Слухати |
|---|---|---|---|
| Rainy cafe | Python | Lo-Fi Beats | [MP3 · 42 с](docs/tracks/rainy-cafe.mp3?raw=true) |
| Neon highway | C# | Outrun Synthwave | [MP3 · 33 с](docs/tracks/neon-highway.mp3?raw=true) |
| Reactor core | Rust | Industrial DarkSynth | [MP3 · 33 с](docs/tracks/reactor-core.mp3?raw=true) |

## Що воно робить

- **Будь-який код стає треком.** Встав його, відкрий файл, перетягни його в редактор або завантаж із публічного репозиторію чи gist на GitHub.
- **Кожна мова має свій звук.** Python грає Lo-Fi Beats, Rust — Cyberpunk DarkSynth, Assembly — 8-bit Chiptune, SQL — Berlin Ambient. [Усі мови й жанри.](#мови-й-жанри)
- **Той самий код — той самий трек.** Єдине джерело випадковості — SHA-256 вхідного тексту, тож файл завжди звучить однаково.
- **Якість коду змінює звук.** Чистий код грає рівно. Заплутані розгалуження, глибока вкладеність і синтаксичні помилки розстроюють інструменти, додають дисонансу й збивають ритм. Ще ти отримаєш вердикт в один рядок. Це жарт про код, а не про людину, яка його написала.
- **Маленька студія навколо.** Таймлайн нот: клікни ноту, щоб грати з її рядка. П'ять тем, повтор, експорт у **WAV**, **MIDI** і **PNG**-картку. Посилання Share відтворює той самий трек.
- **Мікшер під таймлайном.** Перетягуй ручки ударних, баса, мелодії й акордів. Shift дає точніше регулювання, подвійний клік повертає 100%. M вимикає канал, S залишає тільки вибрані канали. Перша зміна запитує доріжки для вже згенерованого коду. Далі браузер зводить їх локально. **Mix WAV** зберігає мікс, **Reset mix** повертає оригінал. MIDI й посилання Share зберігають початкове аранжування.
- **Code DNA.** Натисни обкладинку біля аналізу треку, щоб розгорнути її й завантажити PNG 1200×1200. Браузер малює її за структурою коду й нотами. Текст коду та назва файлу на неї не потрапляють.
- **Твій код лишається даними.** Він ніколи не виконується і ніде не зберігається. [Подробиці нижче.](#приватність)

## Як код стає музикою

Головна мелодія йде файлом рядок за рядком. Усе довкола неї береться з мови та хешу коду.

| Музичний елемент | Звідки береться |
|---|---|
| Жанр, набір звуків, діапазон темпу | Мова: її обираєш ти, або вона визначається автоматично |
| Тональність, лад, гармонія, грув | SHA-256 коду |
| Точний темп | Хеш і щільність символів у коді |
| Головна мелодія | Кожен непорожній рядок по черзі стає нотою |
| Висота ноти | Глибина вкладеності поверх акорду такту |
| Тривалість ноти | Довжина рядка |
| Акценти | Ключові слова й оголошення |
| Тихіші й нижчі ноти | Коментарі |
| Положення в стерео | Хеш рядка, ширше для розгалужень |
| Бас, перкусія | Словник ідентифікаторів коду |
| Тривалість треку, від 8 до 90 секунд | Кількість непорожніх рядків |
| Розстроєння, дисонанс, збитий ритм | Низька якість: когнітивна складність, гарячі точки, синтаксичні помилки |

Код розбирає [tree-sitter](https://tree-sitter.github.io/), і код ніколи не запускається. Оцінка якості поєднує когнітивну складність у стилі SonarSource, синтаксичні помилки та евристики щодо назв і code smells. Звук рендерить сервер синтезатором на NumPy і SciPy з наборами семплів для ударних і акустичних інструментів. На виході 44,1 кГц, 16 біт, стерео.

## Мови й жанри

42 мови і звичайний текст, згруповані за настроєм. Обери мову сам або дай студії визначити її.

<table>
<tr><th colspan="4" align="left">🌙 Чіл і ембієнт</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/python/FF7536" width="14" height="14" alt=""> Python</td><td>Lo-Fi Beats</td><td><img src="https://cdn.simpleicons.org/ruby/FF7536" width="14" height="14" alt=""> Ruby</td><td>Jazz-Hop / City Pop</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/markdown/FF7536" width="14" height="14" alt=""> Markdown</td><td>Vapor-Chill</td><td>SQL</td><td>Berlin Ambient</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/r/FF7536" width="14" height="14" alt=""> R</td><td>Generative Ambient</td><td><img src="https://cdn.simpleicons.org/json/FF7536" width="14" height="14" alt=""> JSON</td><td>Data Ambient</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/yaml/FF7536" width="14" height="14" alt=""> YAML</td><td>Data Ambient</td><td><img src="https://cdn.simpleicons.org/toml/FF7536" width="14" height="14" alt=""> TOML</td><td>Data Ambient</td></tr>
<tr><td>INI</td><td>Minimal Dub</td><td><img src="https://cdn.simpleicons.org/html5/FF7536" width="14" height="14" alt=""> HTML</td><td>Ambient Pulse</td></tr>
<tr><th colspan="4" align="left">🪩 Хаус, техно й диско</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/javascript/FF7536" width="14" height="14" alt=""> JavaScript</td><td>French House</td><td><img src="https://cdn.simpleicons.org/typescript/FF7536" width="14" height="14" alt=""> TypeScript</td><td>Melodic Techno</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/react/FF7536" width="14" height="14" alt=""> TSX</td><td>Melodic Techno</td><td><img src="https://cdn.simpleicons.org/go/FF7536" width="14" height="14" alt=""> Go</td><td>Minimal Techno</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/php/FF7536" width="14" height="14" alt=""> PHP</td><td>Italo-Disco</td><td><img src="https://cdn.simpleicons.org/css/FF7536" width="14" height="14" alt=""> CSS</td><td>Nu-Disco / Synth-Pop</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/sass/FF7536" width="14" height="14" alt=""> SCSS</td><td>Nu-Disco / Synthwave</td><td>Plain text</td><td>Melodic Techno</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/sap/FF7536" width="14" height="14" alt=""> ABAP</td><td>90s Eurodance</td><td></td><td></td></tr>
<tr><th colspan="4" align="left">🌆 Синтвейв і дарксинт</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/rust/FF7536" width="14" height="14" alt=""> Rust</td><td>Cyberpunk DarkSynth</td><td><img src="https://cdn.simpleicons.org/dotnet/FF7536" width="14" height="14" alt=""> C#</td><td>Outrun Synthwave</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/lua/FF7536" width="14" height="14" alt=""> Lua</td><td>16-bit Synthwave</td><td><img src="https://cdn.simpleicons.org/solidity/FF7536" width="14" height="14" alt=""> Solidity</td><td>Crypto DarkSynth</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/c/FF7536" width="14" height="14" alt=""> C</td><td>80s Electro</td><td><img src="https://cdn.simpleicons.org/zig/FF7536" width="14" height="14" alt=""> Zig</td><td>Industrial Electro</td></tr>
<tr><th colspan="4" align="left">🎻 Кіно й симфонія</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/openjdk/FF7536" width="14" height="14" alt=""> Java</td><td>Cinematic Synth</td><td><img src="https://cdn.simpleicons.org/cplusplus/FF7536" width="14" height="14" alt=""> C++</td><td>Symphonic Prog</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/scala/FF7536" width="14" height="14" alt=""> Scala</td><td>Symphonic Synth</td><td><img src="https://cdn.simpleicons.org/fortran/FF7536" width="14" height="14" alt=""> Fortran</td><td>Retro Sci-Fi Synth</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/julia/FF7536" width="14" height="14" alt=""> Julia</td><td>Cosmic Data Arp</td><td></td><td></td></tr>
<tr><th colspan="4" align="left">🕹️ Чіптюн</th></tr>
<tr><td>Assembly</td><td>8-bit Chiptune</td><td>COBOL</td><td>Mainframe Chiptune</td></tr>
<tr><th colspan="4" align="left">🥁 Брейкбіт і драм-н-бейс</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/gnubash/FF7536" width="14" height="14" alt=""> Bash / Shell</td><td>Liquid DnB</td><td><img src="https://cdn.simpleicons.org/docker/FF7536" width="14" height="14" alt=""> Dockerfile</td><td>Liquid DnB</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/terraform/FF7536" width="14" height="14" alt=""> Terraform / HCL</td><td>Atmospheric DnB</td><td>PowerShell</td><td>Tech Breakbeat</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/perl/FF7536" width="14" height="14" alt=""> Perl</td><td>90s Acid Breakbeat</td><td></td><td></td></tr>
<tr><th colspan="4" align="left">🧠 IDM і ф'ючер-гараж</th></tr>
<tr><td><img src="https://cdn.simpleicons.org/haskell/FF7536" width="14" height="14" alt=""> Haskell</td><td>IDM Counterpoint</td><td><img src="https://cdn.simpleicons.org/clojure/FF7536" width="14" height="14" alt=""> Clojure / Lisp</td><td>IDM Pluck</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/elixir/FF7536" width="14" height="14" alt=""> Elixir</td><td>IDM Crystal Pluck</td><td><img src="https://cdn.simpleicons.org/kotlin/FF7536" width="14" height="14" alt=""> Kotlin</td><td>Future Garage</td></tr>
<tr><td><img src="https://cdn.simpleicons.org/swift/FF7536" width="14" height="14" alt=""> Swift</td><td>Future Garage</td><td><img src="https://cdn.simpleicons.org/dart/FF7536" width="14" height="14" alt=""> Dart</td><td>Future Garage</td></tr>
</table>

## Приватність

- **Твій код ніколи не виконується.** Його не імпортують, не обчислюють і не передають у підпроцес. Він лише читається як текст.
- **Нічого не зберігається.** Бази даних немає, сервер не пише файлів. Код і трек існують лише під час обробки запиту. У журнали сервера потрапляють події й час, а не код.
- **Посилання Share тримає код у фрагменті URL** (після `#`). Браузери не надсилають цю частину на сервер.
- **Імпорт із GitHub працює в браузері.** Файл іде з GitHub прямо в браузер, а далі надсилається так само, як вставлений код.
- **Лічильник «Online»** використовує випадковий ID, що зберігається в браузері. Сервер тримає його в пам'яті 90 секунд.

## Розробка

Ці нотатки для мейнтейнерів і для тих, хто має письмовий дозвіл.

```bash
uv sync --locked --extra dev
uv run --locked --no-sync codemusic --warmup-grammars     # граматики завантажуються один раз
uv run --locked --no-sync uvicorn codemusic.api.app:app --no-access-log --reload
uv run --locked --no-sync pytest
uv run --locked --no-sync ruff check .
```

Для браузерних тестів потрібні Node 22 і Chrome. Щоб їх запустити, вкажи шлях до Chrome у змінній `CODEMUSIC_CHROME`.

Ядро в `src/codemusic/core/` перетворює текст на музику й нічого не знає про HTTP. API та CLI — тонкі адаптери навколо нього. Проєкт тримається кількох правил: код користувача — це дані, однаковий вхід дає однаковий трек, нічого не зберігається. Контракт HTTP описано в [`docs/openapi.yaml`](docs/openapi.yaml), розгортання — у [`deploy/README.md`](deploy/README.md). Нотатки про устрій проєкту лежать у [`docs/`](docs/):

- [`docs/architecture-map.md`](docs/architecture-map.md) — як побудовано репозиторій
- [`docs/roadmap.md`](docs/roadmap.md) — кроки й що далі
- [`docs/adr/`](docs/adr/) — архітектурні рішення
- [Основний логотип](docs/branding/README.md) — затверджені файли, кольори й поля

## Зворотний зв'язок

Повідомлення про помилки та ідеї чекаємо в [Issues](https://github.com/leonardonedavinci/beatcoden/issues). Про проблеми безпеки повідомляй приватно через [звіт про вразливість на GitHub](https://github.com/leonardonedavinci/beatcoden/security/advisories/new), а не в публічному issue.

Хочеш долучитися до beatcoden? Відкрий [заявку на співпрацю](https://github.com/leonardonedavinci/beatcoden/issues/new?template=collaboration_request.yml). Pull request'и можуть відкривати лише запрошені колаборатори.

Подобається beatcoden? [Купи йому синт на Ko-fi](https://ko-fi.com/beatcoden) 🎹 Це оплачує сервери.

## Ліцензія

Copyright (c) 2026 leonardonedavinci. **Усі права захищено.**

Код опубліковано, щоб його можна було читати. Щоб копіювати, встановлювати, запускати, розміщувати на сервері, змінювати чи поширювати його повністю або частково, потрібен письмовий дозвіл. Щоб користуватися beatcoden, відкрий [beatcoden.com](https://beatcoden.com).

Точні умови — у файлі [`LICENSE`](LICENSE). Сторонні компоненти мають власні ліцензії: семпли — [CC0 1.0](src/codemusic/core/samples/NOTICE.txt), шрифти (IBM Plex Sans, JetBrains Mono, Space Grotesk) — SIL Open Font License 1.1, Prism — MIT.
