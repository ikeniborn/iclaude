# iclaude — Руководство пользователя

> Версия: 4.0 | Дата: 2026-07

English version: [../README.md](../README.md)

[Локальный MCP-сервер и руководство по эксплуатации](../iclaude-mcp/README.md)

Используйте `/icodex-agent <задача>`, чтобы передать Codex любую разрешённую задачу через icodex-mcp. [Общий навык изолированной среды](../.claude-isolated/skills/icodex-agent/SKILL.md) учитывает права сервера. При доступном подключении Claude также запрашивает независимую оценку результатов задач, планов, тестов и аудита в режиме чтения.

---

## Что такое iclaude

**iclaude** — bash-обёртка для запуска [Claude Code](https://claude.ai/code) с расширенными возможностями: управлением прокси, изолированной средой, защитой персональных данных, поддержкой альтернативных LLM-провайдеров и мониторингом сессий.

Claude Code — официальный CLI от Anthropic для работы с ИИ-ассистентом напрямую из терминала. iclaude решает практические проблемы, которые возникают при его использовании в реальных условиях.

---

## Границы рабочих процессов

Новые задачи разработки по умолчанию запускают Flow. Для новой задачи можно явно выбрать `direct`, `chain` или LoEn.
При возобновлении сохраняются режим и этап из iWiki. Следующий этап запускается только по явной команде.

| Команда | Назначение |
|---|---|
| `/flow-01-task` | Проработка (`Lite`/`Full`), preflight `dev↔master`, реализация и PR/MR. |
| `/flow-02-review` | Итерационное ревью изменений и устранение блокирующих замечаний. |
| `/flow-03-dev` | Выкат и живая приёмка на DEV, Runbook (или автозакрытие для `DEV-only`). |
| `/flow-04-prod` | Выкат на PROD (`direct`/`backport`), безопасная приёмка и автозакрытие (или `Audit Pending`). |
| `/flow-05-audit` | *(Опционально)* Пострелизный аудит эффекта после окна наблюдения и закрытие. |

Для задач `DEV-only` закрытие (`Closed`) выполняется автоматически на `/flow-03-dev` после приёмки на DEV.
Для PROD-задач без отложенного окна наблюдения закрытие выполняется на `/flow-04-prod`.
Публикация, слияние, развёртывание, откат и необратимые операции требуют отдельного согласования.

Для `chain` требуется
согласование. В `chain/execute` результат сверяют с intent. В `chain/full`
после утверждения спецификации и плана результат сверяют с планом через `git-workflow`.
Глобальная загрузка Superpowers и LoEn отключена. Десять навыков Superpowers
доступны отдельно. Планирование доступно только в `chain/full`.

Общие правила [CLAUDE.md](../.claude-isolated/CLAUDE.md) согласованы с AGENTS.md из icodex
с адаптацией инструментов Claude. Рекомендаций по моделям, уровню reasoning и
подтверждений переключения модели в инструкциях нет. Страницы задач — единственный
постоянный источник статуса. Результаты проверок используются повторно, пока значимые
входные данные неизменны. Hosted iwiki получает настройки политики через `project_policy`.

## Какие проблемы решает

### 1. Корпоративная сеть и прокси

Claude Code не умеет работать через корпоративные HTTP/HTTPS прокси «из коробки». iclaude:
- Сохраняет настройки прокси между сессиями
- Поддерживает HTTPS-прокси с кастомными CA-сертификатами
- Настраивает git-прокси синхронно с Claude Code

### 2. Изоляция от системного окружения

Системная установка Claude Code (`npm install -g`) конкурирует с другими глобальными npm-пакетами, требует sudo, не позволяет контролировать версию. iclaude:
- Держит Claude Code в `.nvm-isolated/` — полностью изолированном каталоге
- Не требует системного npm или sudo для установки
- Позволяет воспроизводить точную версию через lockfile

### 3. Утечка секретов и персональных данных

При работе с реальными проектами в контекст Claude Code попадают: API-ключи, пароли, JWT-токены, персональные данные клиентов. iclaude:
- Блокирует доступ к файлам с секретами (`.env`, `.pem`, `.key`, `.ssh/`)
- Автоматически маскирует секреты в аргументах инструментов до отправки в API
- Опционально запускает NLP-прокси (Presidio) для маскирования PII в запросах

### 4. Стоимость API и альтернативные провайдеры

Anthropic API — дорого для фоновых агентов и массовой обработки. iclaude:
- Интегрируется с Claude Code Router для маршрутизации запросов на DeepSeek, OpenRouter, Ollama и другие провайдеры
- Позволяет запускать фоновые агенты через локальную Ollama (бесплатно)
- Отображает стоимость сессии в реальном времени в статуслайне

### 5. Отсутствие видимости сессии

Нет способа видеть, сколько токенов использовано, какая модель работает, есть ли кэш. iclaude:
- Добавляет статуслайн с метриками: токены, кэш, стоимость, модель, git-ветка
- Адаптирует отображение под ширину терминала
- Показывает кликабельные ссылки на историю сессии и память проекта

### 6. Безопасность выполнения кода

Claude Code может читать, изменять и выполнять файлы с широкими правами. iclaude:
- Предоставляет kernel-level изоляцию через Firecracker microVM
- Разделяет конфигурацию каждого проекта через `CLAUDE_CONFIG_DIR`
- Запрещает чтение и правку путей с учётными данными (`.ssh/`, `.aws/`, `*.pem`, файлы
  токенов и credentials) и запрашивает подтверждение перед разрушительными shell-командами
  (`rm`, `rmdir`, `truncate`, `shred`, `dd`, `mkfs`, `sudo`, `su`)

---

## Реализованные функции

### Управление прокси

| Флаг | Действие |
|------|----------|
| `--proxy <url>` | Установить HTTP/HTTPS прокси |
| `--proxy-ca <file>` | Задать CA-сертификат для HTTPS (безопасно) |
| `--proxy-insecure` | Отключить проверку TLS (не рекомендуется) |
| `--no-proxy` | Запустить без прокси |
| `--test` | Проверить подключение через прокси |
| `--clear` | Очистить сохранённые credentials |
| `--restore-git-proxy` | Восстановить git-прокси из резервной копии |

Настройки сохраняются в `.claude_config` (chmod 600, не попадает в git).

**Поддерживаемые протоколы:** HTTP, HTTPS. SOCKS5 не поддерживается — используйте Privoxy как переходник.

### Изолированная среда (NVM)

Все компоненты Claude Code устанавливаются в `.nvm-isolated/` — изолированный каталог внутри репозитория.

| Флаг | Действие |
|------|----------|
| `--isolated-install` | Первичная установка (без системного npm) |
| `--repair-isolated` | Восстановить симлинки после `git clone` |
| `--repair-plugins` | Починить пути плагинов после переноса проекта |
| `--check-isolated` | Статус изолированной среды и версия |
| `--isolated-update` | Обновить Claude Code (без sudo) |
| `--install-from-lockfile` | Установить точные версии из lockfile |
| `--create-symlink` | Создать пользовательский симлинк `iclaude` (`~/.local/bin`, override: `ICLAUDE_LINK_DIR`) |
| `--uninstall-symlink` | Удалить пользовательский симлинк `iclaude` |
| `--cleanup-isolated` | Удалить среду, сохранив lockfile |

**Пользовательский лаунчер.** `--isolated-install`, `--isolated-update` и `--install-from-lockfile` создают или чинят пользовательский лаунчер автоматически — sudo не требуется. Путь по умолчанию — `~/.local/bin/iclaude`; каталог переопределяется переменной `ICLAUDE_LINK_DIR`. Если каталога лаунчера нет в `PATH`, строка export дописывается в профиль шелла (bash/zsh/fish) — после этого перезапустите шелл или выполните source профиля. Чужие файлы (не-симлинки) на месте лаунчера не трогаются; битые симлинки чинятся.

**Порядок поиска бинарного файла Claude Code:**
1. `$npm_prefix/bin/claude` (симлинк npm)
2. `bin/claude.exe` (нативный бинарник, v2.1.114+)
3. `cli.js` через `node` (legacy)

### Безопасность: хуки PreToolUse

Двухуровневая защита активна всегда, без дополнительных настроек.

**Слой 1 — `block-secrets.py`**: блокирует доступ к файлам по пути (exit code 2).

| Паттерн | Действие |
|---------|----------|
| `.env`, `.pem`, `.key`, `.p12`, `.pfx` | Заблокировано |
| `.ssh/`, `.gnupg/` | Заблокировано |
| `.env.example`, `.env.sample` | Разрешено (шаблоны) |
| `.claude-isolated/hooks/` | Разрешено (самоисключение) |

**Слой 2 — `redact-secrets.py`**: маскирует содержимое через `toolInputOverride`.

| Паттерн | Замена |
|---------|--------|
| `sk-ant-...`, `sk-proj-...` | `[ANTHROPIC_API_KEY]` |
| `AKIA{16}` (AWS) | `[AWS_ACCESS_KEY_ID]` |
| `ghp_`, `github_pat_` | `[GITHUB_TOKEN]` |
| `eyJ...` (JWT) | `[JWT_REDACTED]` |
| `scheme://user:pass@host` | `[CREDENTIALS_REDACTED]` |
| `.env` переменные (`KEY=значение{20+}`) | `[ENV_VAR_REDACTED]` |
| PEM приватные ключи | `[PRIVATE_KEY_REDACTED]` |

> `Edit.old_string` не маскируется — это поисковый паттерн, маскирование сломает инструмент Edit.

### PII-прокси (Presidio NLP)

Локальный HTTP-прокси между Claude Code и Anthropic API. Перехватывает запросы и маскирует персональные данные с помощью Microsoft Presidio (NLP) и regex.

```bash
./iclaude.sh --install-pii-proxy   # Установка (Python venv + Presidio, ~587MB)
./iclaude.sh --pii-proxy           # Запустить с PII-маскированием
```

**Уровни маскирования** (задаются в `.claude_config`):

| Уровень | Что делает |
|---------|-----------|
| `standard` | Presidio NLP + regex (по умолчанию) |
| `secrets` | Только regex: ключи, токены, пароли |
| `off` | Трафик проходит насквозь (отладка) |

В статуслайне при активном PII-прокси появляется иконка `🛡42` — счётчик замаскированных элементов.

### Claude Code Router (альтернативные LLM)

Маршрутизирует запросы Claude Code на альтернативные LLM-провайдеры.

```bash
./iclaude.sh --install-router   # Установка CCR
./iclaude.sh --router           # Запуск через router
./iclaude.sh --check-router     # Статус
```

**Поддерживаемые провайдеры:** DeepSeek, OpenRouter, Ollama, Gemini, OpenAI, Volcengine, SiliconFlow.

**Слоты маршрутизации** (настраиваются в `router.json`):

| Слот | Назначение |
|------|-----------|
| `default` | Основные запросы |
| `background` | Фоновые агенты (рекомендуется Ollama) |
| `think` | Plan Mode, reasoning-задачи |
| `longContext` | Запросы >60K токенов |
| `webSearch` | Запросы с веб-поиском |

Динамическое переключение модели прямо в сессии: `/model deepseek,deepseek-chat`.

### Статуслайн

Отображает метрики Claude Code в строке состояния терминала в реальном времени.

```bash
./iclaude.sh --install-statusline   # Установка
./iclaude.sh --install-posh         # Установка oh-my-posh (опционально)
```

**Пример вывода (полный режим, ≥130 колонок):**
```
💳 113K | 📊 51K (26%) | 📦 79K | Sonnet 4.5 | $1.06 🌐 | 🔀 deepseek | 🛡42 | ⛏ | 📄 | 🧠 | main +2
```

| Компонент | Значение |
|-----------|----------|
| `💳 113K` | Суммарные токены сессии (для биллинга) |
| `📊 51K (26%)` | Активный контекст (только новые токены, без кэша) |
| `📦 79K` | Токены в кэше (prompt cache) |
| `Sonnet 4.5` | Текущая модель |
| `$1.06` | Стоимость сессии |
| `🔀 deepseek` | Активный router-провайдер |
| `🛡42` | PII-прокси: 42 замаскированных элемента |
| `⛏` | Caveman активен. Счётчик сэкономленных токенов (`⛏ 5.2k`) автоматически обновляется каждый ход Stop-хуком `caveman-stats-stop.js` |
| `📄` | Ссылка на читаемую историю сессии |
| `🧠` | Ссылка на MEMORY.md проекта |
| `main +2` | Git-ветка и количество незафиксированных изменений |

**Адаптивные режимы:**
- **Полный** (≥130 колонок): все компоненты
- **Компактный** (110–129): сокращения, скрыт router/git
- **Минимальный** (<110): только токены, модель, стоимость

### Телеметрия (OpenTelemetry + Langfuse)

Опциональна, по умолчанию выключена. `--no-telemetry` (или `ICLAUDE_NO_TELEMETRY=1` в `.claude_config`) — глобальный выключатель, перекрывает всё остальное.

**OTEL-метрики и логи.** При `ICLAUDE_USE_OTEL=true` iclaude включает OpenTelemetry-экспорт Claude Code (`CLAUDE_CODE_ENABLE_TELEMETRY=1`) и настраивает OTLP-экспортёры метрик и логов (http/protobuf, интервал экспорта 10 с):

| Переменная (`.claude_config`, префикс `ICLAUDE_`) | По умолчанию | Описание |
|---------------------------------------------------|--------------|----------|
| `USE_OTEL` | `false` | Включить OTEL-экспорт (opt-in) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://127.0.0.1:4318` | Endpoint OTLP-коллектора |
| `OTEL_EXPORTER_OTLP_CREDENTIALS` | — | `user:password` — заголовок BasicAuth генерируется автоматически |
| `OTEL_LOG_USER_PROMPTS` | `0` | Тексты промптов не экспортируются (безопасный по умолчанию) |

Resource-атрибуты идентифицируют сессию: `service.name=claude-code`, `iclaude.project` (из git remote или имени каталога), host, версия обёртки, профиль прокси. Хост OTLP автоматически добавляется в `NO_PROXY`, чтобы телеметрия шла мимо корпоративного прокси. При включении в выводе запуска печатается строка `Telemetry: enabled → <endpoint>`.

**Langfuse-захват (через PII-прокси).** При `ICLAUDE_USE_LANGFUSE_CAPTURE=true` PII-прокси разбирает каждую пару запрос/ответ Anthropic, вычищает секреты из обеих копий и отправляет батчи trace + generation в ingestion-API Langfuse. Требуются `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (в `.claude_config` с префиксом `ICLAUDE_`); несовместимо с `--router` и `--system`. Отправка fail-soft (daemon-поток) — недоступность Langfuse не ломает сессию.

Подробнее: [functions/TELEMETRY.md](functions/TELEMETRY.md).

### microVM-изоляция (Firecracker)

Запуск Claude Code внутри изолированной виртуальной машины Firecracker с отдельным Linux-ядром.

```bash
./iclaude.sh --install-microvm    # Установка (~1.4 GB)
./iclaude.sh --sandbox-microvm    # Запуск с kernel-изоляцией
```

**Уровни изоляции:**

| Уровень | Механизм | Активен |
|---------|----------|---------|
| Security hooks | block-secrets.py + redact-secrets.py | Всегда |
| Config isolation | CLAUDE_CONFIG_DIR в `.nvm-isolated/` | Всегда |
| microVM | Firecracker KVM (отдельный Linux kernel) | `--sandbox-microvm` |

### OAuth и токены

```bash
./iclaude.sh --refresh-token   # Обновить OAuth-токен (~1 год lifetime)
```

Токен сохраняется в `CLAUDE_CONFIG_DIR` и автоматически используется при запуске.

### Chrome-интеграция

Автоматизация браузерных задач через расширение "Claude in Chrome".

```bash
./iclaude.sh --chrome      # Включить Chrome-интеграцию
./iclaude.sh --no-chrome   # Отключить явно
```

**Требования:** Google Chrome, расширение v1.0.36+, Claude Code CLI v2.0.73+, платный план.

**По умолчанию отключена** — включение без выполненных требований вызывает ошибки при старте.

### Управление конфигурацией

```bash
./iclaude.sh --check-config          # Статус конфигурации
./iclaude.sh --export-config <path>  # Резервная копия
./iclaude.sh --import-config <path>  # Восстановление
./iclaude.sh --isolated-config       # Использовать изолированный конфиг
./iclaude.sh --shared-config         # Использовать системный ~/.claude/
./iclaude.sh --per-project-home      # Отдельный конфиг-дом на проект (см. ниже)
./iclaude.sh --list-homes            # Список домов: id, корень, размер, last-used, метка orphan
./iclaude.sh --clean-homes           # Удалить дома-сироты (с подтверждением)
./iclaude.sh --clean-home <id>       # Удалить один дом по id (с подтверждением)
```

**Per-project конфиг-дома (режим по умолчанию).** iclaude хранит состояние Claude Code
в два слоя, зеркаля архитектуру icodex:

- **Общий стор** — `.claude-isolated/`: ассеты, которые переиспользуют
  все проекты — skills, hooks, commands, agents, plugins, MCP-регистрации, scripts,
  глобальный `CLAUDE.md`, один логин (`.credentials.json`), `router.json`, шаблон
  `settings.json`. Это сосед `.nvm-isolated/`, а не его потомок: `--isolated-clean` и
  полная переустановка Node.js больше не уносят логин, транскрипты и плагины.
  Установка, где стор всё ещё лежит внутри дерева nvm, переезжает один раз обычным
  переименованием при следующем запуске.
- **Дом проекта** — каждый запуск вычисляет стабильный
  `.claude-homes/<project>-<sha256(git-root)[0:12]>/` и направляет `CLAUDE_CONFIG_DIR`
  в него: сессии, история и состояние проекта раздельны по репозиториям (git worktree
  получает собственный дом). Маркер `home.json` хранит корень проекта.

Внутри дома общие ассеты — самовосстанавливающиеся симлинки на стор (неверная ссылка
или реальная копия на месте ссылки заменяется с предупреждением; устаревшая —
удаляется). `settings.json` сидируется один раз, далее из стора зеркалируются только
машинные ключи (`hooks`, `enabledPlugins`, `statusLine`, `extraKnownMarketplaces`), а
пользовательские (`model`, `language`, `permissions`, …) — свои в каждом доме. При
первом запуске срез прежнего общего состояния проекта мигрирует чистым копированием
(`.claude.json` с глобальными ключами + только своей записью и только теми
репозиториями `githubRepoPaths`, чекауты которых лежат внутри корня проекта,
транскрипты `projects/`, строки `history.jsonl`) — общий каталог не изменяется,
удаление дома запускает миграцию заново. В домах, мигрированных до этого сокращения
карты репозиториев, остаются все прочие проекты; `scripts/clean-home-repo-paths.sh`
применяет сокращение повторно (по умолчанию dry run, запись — `--apply`) — сначала
закройте Claude Code, иначе активная сессия перезапишет `.claude.json` при выходе.

Операционные гарантии: сборка мусора `session-env` ограничена активным домом;
наполнение дома и записи в стор сериализуются fail-soft `flock` (занятый лок —
предупреждение и продолжение, запуск не блокируется); после установки/обновления
Claude Code локфайл пинит нативный бинарь по sha256 (`claudeBinarySha256`), при старте
несовпадение даёт предупреждение с подсказкой (`--install-from-lockfile` /
`--update`). Управление домами: `--list-homes` / `--clean-homes` /
`--clean-home <id>`. `ICLAUDE_HOME_MODE=shared` (env или `.claude_config`) возвращает
прежний единый каталог в точности; `--per-project-home` остаётся явной формой.

**Ключевые переменные** (в `.claude_config`). Все переменные в файле записываются с префиксом `ICLAUDE_` и без `export` (например, `ICLAUDE_CLAUDE_CODE_MAX_OUTPUT_TOKENS=64000`); при запуске iclaude снимает префикс и экспортирует канонические имена из таблицы:

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `CLAUDE_CODE_MAX_OUTPUT_TOKENS` | 32000 | Лимит output-токенов (макс. 128000) |
| `CLAUDE_CODE_ENABLE_TASKS` | true | Tasks-система |
| `CLAUDE_CODE_NO_CHROME` | false | Отключить Chrome |
| `CLAUDE_CODE_MODEL` | claude-4-5-sonnet | Модель |
| `IWIKI_SYSTEM1_SHADOW` | выключено | Включить только оценочное наблюдение типа страницы в локальном iwiki-сервере |
| `IWIKI_SYSTEM1_BASE_URL` | пусто | Корень API отдельного локального GPU System One, оканчивающийся на `/v1`; обязателен при включённом shadow |
| `IWIKI_SYSTEM1_KEY` | пусто | Отдельный bearer key; хранить только в `.claude_config` как `ICLAUDE_IWIKI_SYSTEM1_KEY` |
| `IWIKI_SYSTEM1_MODEL` | пусто | Необязательный алиас модели System One, например `laya-iwiki` (Laya, дообученная на типах страниц iwiki); пусто — автоматическая маршрутизация |
| `IWIKI_SYSTEM1_GUIDANCE` | выключено | Рекомендательное предупреждение при записи, если System One расходится с явным `type`; страницу не меняет |
| `IWIKI_SYSTEM1_SEARCH_BOOST` | `0` | Вес буста поиска по типу запроса; оставляйте `0` (выигрыша не измерено) |
| `IWIKI_SYSTEM1_MIN_CONFIDENCE` | `0.5` | Минимальная вероятность System One, при которой guidance или boost действуют |
| `IWIKI_SYSTEM1_ASSIGN_TYPE` | выключено | System One назначает тип страницам без `type` (явный тип не заменяется) |
| `IWIKI_SYSTEM1_DECISION_LOG` | пусто | Абсолютный путь приватного журнала решений для оценки предупреждений и будущих обучающих меток |

Настройки System One передаются только локальному stdio-серверу в local или dual iwiki
mode. Hosted inference настраивается на сервере. Подробнее: [режимы iwiki MCP](iwiki-mcp-modes.md#system-one-shadow).

### Сжатие токенов (Caveman)

Сокращает использование output-токенов на ~65–75% через [caveman](https://github.com/JuliusBrussee/caveman) — компрессивный стиль ответов модели (drop articles/filler/pleasantries). Не затрагивает код, коммиты, security warnings, error quotes.

```bash
./iclaude.sh --install-caveman      # Скачать 4 хука + патчить settings.json
./iclaude.sh --check-caveman        # Статус: установка, версия, режим
./iclaude.sh --uninstall-caveman    # Удалить
```

**Конфигурация (`.claude_config`, переменные хранятся с префиксом `ICLAUDE_` — например, `ICLAUDE_CAVEMAN_DEFAULT_MODE`):**

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `CAVEMAN_DEFAULT_MODE` | `full` | `off` / `lite` / `full` / `ultra` / `wenyan-*` / `commit` / `review` / `compress` |
| `CAVEMAN_STATUSLINE` | `false` | Badge экономии токенов в статусной строке |

В сессии: `/caveman lite|full|ultra` для переключения, `stop caveman` для выхода.

**Изоляция:** хуки ставятся только в `$CLAUDE_CONFIG_DIR/hooks/` — `~/.claude/` не затрагивается.

Подробнее: [functions/CAVEMAN.md](functions/CAVEMAN.md).

### Loop Engineering (loen)

Плагин `loen` (`plugin/loen/`, маркетплейс `iclaude`) выполняет одну ограниченную инженерную задачу как stage-ориентированную петлю с долговечной темой: состояние живёт в семи нумерованных артефактах в `docs/loen/<topic>/` (никогда в чате), единственные человеческие ворота одобрения армируют контракт `loop.yaml`, автономный оркестратор `loop-run` ведёт `Act → Check → Reflect`, а независимый subagent `verifier` судит каждую итерацию.

Вызовите `/loop-start` и укажите тему и операцию. Для продолжения запросите
`loop-status` или `loop-run`. При повторном запуске автоматически возобновляются
только проверки. Сохраните доказательства до закрытия цикла.

**Артефакты:** `docs/loen/<topic>/` — `1_goal.md … 7_result.md`, `loop.yaml` (контракт), `attempts.jsonl` (журнал итераций), `audit.html`, `evidence/`, плюс файл-указатель `docs/loen/current`. Нет файла = нет состояния: возобновление читает диск, а не разговор. Шесть специализированных хуков (`loop-gate`, `scope-guard`, `tool-guard`, `permission-guard`, `audit-writer`, `evidence-gate`), градуированных `LOEN_MODE`, следят за контрактом; без `loop.yaml` (или когда `status` больше не `active`) они инертны.

**Изоляция верификатора (opt-in):** `verifier_isolation: microvm` в `loop.yaml` — верификатор выполняется headless внутри Firecracker microVM над одноразовым снапшотом дерева (канала записи на хост нет). Требует установленный microVM (`./iclaude.sh --install-microvm`); по умолчанию `subagent`. См. [functions/MICROVM.md](functions/MICROVM.md).

**Governance (кросс-run):** процедура `governance` строит дашборд `docs/loen/governance.html` детерминированным офлайн-агрегатором `loen_stats.py` (success rate, keep/revert, причины остановок, таксономия ошибок из REJECT-вердиктов, алерты protected-путей, дрейф раскладки; cost/tokens и latency/VRAM — явно n/a, без выдумывания). Всё локально: без сети и без LLM в агрегации; `--triage` только предлагает следующие действия — запускает их человек.

Подробнее: [functions/LOEN.md](functions/LOEN.md).

### Обновление и диагностика

```bash
./iclaude.sh --update           # Обновить Claude Code
./iclaude.sh --check-update     # Проверить доступные обновления
./iclaude.sh --check-isolated   # Статус изолированной среды
./iclaude.sh --check-router     # Статус Claude Code Router
./iclaude.sh --check-statusline # Статус статуслайна
```

**Версия Node.js.** `--update` держит Node.js изолированной среды не ниже `engines.node` Claude Code. Перед `npm install` он читает требование пакета и, если активный мажор устарел (например, v20 при требуемом v22), **предлагает** (prompt, по умолчанию «да») поставить нужный мажор внутри изолированной среды. Глобальные пакеты лежат в общем префиксе `npm-global`, поэтому переживают смену Node без миграции. Если отказаться или все способы скачивания провалились, обновление **прерывается** — иначе установился бы Claude Code, который выдаёт `EBADENGINE` или не запустится. Проверка срабатывает даже когда Claude Code уже последней версии. Новые установки используют Node 22 по умолчанию.

Скачивание Node идёт двумя путями. Сначала `nvm install <major>` (системный `curl`). Если он падает — системный OpenSSL не может завершить TLS-хендшейк к `nodejs.org` (`x509 unsupported algorithm`: GOST-патченный OpenSSL в AltLinux или TLS-перехватывающий прокси; падает даже с `-k` и даже мимо прокси) — включается fallback `fetch_node_via_node_tls`: `scripts/fetch-node.js` качает tarball **через собственный TLS-стек Node** (по той же причине, по которой `npm` работает, а `curl` нет), сверяет `SHASUMS256.txt` (sha256) и распаковывает в `versions/node/`. Тот же fallback используют `install_isolated_nodejs` и `install_from_lockfile`, поэтому `--update`, `--isolated-install` и `--install-from-lockfile` чинятся сами; fetcher может стартовать на системном Node, если в изоляторе Node ещё нет.

---

## Быстрый старт

### Первая установка

```bash
git clone <repo>
cd iclaude

# Установить изолированную среду (без системного npm и без sudo).
# Пользовательский лаунчер ~/.local/bin/iclaude создаётся автоматически.
./iclaude.sh --isolated-install

# После git clone с существующим lockfile — воспроизвести точные версии:
./iclaude.sh --install-from-lockfile

# Настроить прокси (если нужно)
./iclaude.sh --proxy https://proxy.example.com:8118

# Проверить подключение
./iclaude.sh --test

# Запустить (или просто `iclaude` из любого каталога, когда лаунчер в PATH)
./iclaude.sh
```

### Запуск с альтернативным провайдером (DeepSeek + Ollama)

```bash
# Установить router
./iclaude.sh --install-router

# Добавить ключ в .claude_config (префикс ICLAUDE_, без `export`)
echo "ICLAUDE_DEEPSEEK_API_KEY=sk-..." >> .claude_config

# Запустить через router
./iclaude.sh --router
```

### Запуск с максимальной защитой данных

```bash
# Установить PII-прокси
./iclaude.sh --install-pii-proxy

# Запустить с PII-маскированием и microVM
./iclaude.sh --pii-proxy --sandbox-microvm
```

---

## Архитектура

```
iclaude.sh
├── lib/core/        — инициализация, глобальные переменные
├── lib/command/     — текст справки (разбор аргументов — инлайн в iclaude.sh)
├── lib/proxy/       — HTTP/HTTPS прокси
├── lib/nvm/         — изолированная NVM-среда
├── lib/symlink/     — пользовательский лаунчер iclaude (~/.local/bin)
├── lib/lockfile/    — воспроизводимые установки
├── lib/oauth/       — OAuth-токены
├── lib/router/      — Claude Code Router
├── lib/pii-proxy/   — PII NLP-прокси (Presidio)
├── lib/sandbox/     — Firecracker microVM
├── lib/statusline/  — метрики в статуслайне
├── lib/telemetry/   — OpenTelemetry-экспорт (OTLP)
├── lib/caveman/     — хуки сжатия токенов
├── lib/launcher/    — запуск Claude Code (финальный вызов)
├── plugin/loen/     — плагин loop engineering
└── plugin/iwiki/    — iwiki плагин (архивный/отключён; документация идёт через MCP-сервер iwiki)
```

Хуки безопасности: `.claude-isolated/hooks/`
Скрипты статуслайна: `.claude-isolated/scripts/`

---

## Документация по разделам

| Тема | Файл |
|------|------|
| Прокси | `functions/PROXY.md` |
| Router и провайдеры | `functions/ROUTER.md` |
| PII-маскирование | `functions/PII_MASKING.md` |
| Статуслайн | `functions/STATUSLINE.md` |
| microVM | `functions/MICROVM.md` |
| Сжатие токенов (Caveman) | `functions/CAVEMAN.md` |
| Loop Engineering (loen) | `functions/LOEN.md` |
| Все команды | `functions/CONFIGURATION.md` |
| Примеры сценариев | `functions/USE_CASES.md` |
| Телеметрия | `functions/TELEMETRY.md` |
