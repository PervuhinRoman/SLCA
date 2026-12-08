# Evidence — ЛР6 (статический анализ)

Дата: 08.12.2026. Стенд TEST `192.168.56.11`; TeamCity 2026.2.2,
агент `test-agent`; анализ выполняется в Docker-образах
`ci/analysis/Dockerfile`.

## Инструменты

| Тип | Инструмент | Критерий падения |
|---|---|---|
| Качество | Ruff 0.17.6 | BLOCKER-правила `E9`, `F63`, `F7`, `F82`; полный отчёт `ruff check app` |
| Безопасность | Bandit 1.9.4 | HIGH (`-lll`) — аналог CRITICAL |
| Секреты | detect-secrets 1.5.0 | любой найденный секрет |

## Сборки

| Сборка | Ветка | Результат | Что подтверждает |
|---|---|---|---|
| #8 | `feature/lr6-static-analysis` | SUCCESS | Все три проверки прошли, `No secrets found` |
| #9 | `demo/lr6-ruff-blocker` | FAILURE | Ruff: `F821 Undefined name undefined_value` |
| #10 | `demo/lr6-bandit-critical` | FAILURE | Bandit: `B602 subprocess with shell=True`, High |
| #12 | `demo/lr6-secret-leak` | FAILURE | detect-secrets: `SECRET app/_lr6_bad_secret.py:1 AWS Access Key` |

## Файлы

| Файл | Что подтверждает |
|---|---|
| `07-build-steps.png` | Порядок шагов: Ruff → Bandit → detect-secrets → Build → Push → Deploy |
| `08-clean-success.png` | Успешная сборка чистой ветки |
| `09-ruff-fail.png` | Падение на BLOCKER-правиле Ruff |
| `10-bandit-fail.png` | Падение на HIGH-находке Bandit |
| `12-secrets-fail.png` | Падение на найденном секрете |
| `202-build-log.txt` | Лог успешной сборки: `All checks passed!`, `No secrets found` |
| `203-build-log.txt` | Лог Ruff: `F821 Undefined name` |
| `204-build-log.txt` | Лог Bandit: `B602`, `Severity: High` |
| `206-build-log.txt` | Лог secrets: `SECRET ... AWS Access Key` |

## Примечания

- Шаги `Build image`, `Push image`, `Deploy STAGE` на время демонстрации
  падений были переведены в режим `skip`, чтобы проверять только анализ;
  после демонстрации возвращены в `default`.
- Для чистого прохождения анализа из скриптов создания ВМ убран
  захардкоженный пароль: теперь он берётся из `VM_PASSWORD`.
