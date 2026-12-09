# ЛР7 — evidence TeamCity и STAGE, 2026-12-09

Ветка `feature/lr7-app05-pytest` (merge `2834e26`), база `origin/dev`
(`94873eb`). Код, тесты и `TEST_MATRIX.md` подготовлены Р. Первухиным;
ниже — подтверждение прогонов в TeamCity и на STAGE.

## Настройка TeamCity

Порядок шагов `Build and push image`:

1. Ruff (quality);
2. Bandit (security);
3. detect-secrets (secrets);
4. **Pytest (unit and integration)** — `sh ci/testing/run.sh`;
5. Build image;
6. Push image;
7. Deploy STAGE.

JUnit XML публикуется как артефакт `lr7/pytest.xml`. Штатная вкладка Tests
в этой конфигурации не подхватывала XML, поэтому `ci/testing/teamcity_report.py`
дополнительно передаёт результаты в TeamCity через service messages.

## Сборки

| Сборка | Ветка | Результат | Что подтверждает |
|---|---|---|---|
| #19 | `feature/lr7-app05-pytest` | SUCCESS | 63 теста, публикация не требуется |
| #20 | `dev` | SUCCESS | 63 теста, push `dev`, деплой STAGE |
| #14 | `demo/lr7-broken-role` | FAILURE | 1 failed, 62 passed; Build/Push/Deploy пропущены |
| #21 | `prod` | SUCCESS | 63 теста, push `prod`, деплой STAGE не требуется |

## STAGE

- Backup до миграции: `/home/student/backup_pre_lr7.sql.gz` (gzip проверен).
- После деплоя: `alembic_version = 0002`, `GET /health` → 200.
- Страница «Пользователи» открывается, видны `admin` и `ivanov`.

## Файлы

| Файл | Что подтверждает |
|---|---|
| `01-feature-success.png`, `01-feature-success-tests.png` | Feature-сборка #19, 63 теста |
| `02-dev-success.png`, `02-dev-success-tests.png` | Dev-сборка #20, 63 теста |
| `03-demo-fail.png` | Падение #14 на тесте смены роли |
| `04-pr-merged.png` | PR #11 слит в dev |
| `05-stage-users.png` | Страница пользователей на STAGE |
| `06-prod-success.png`, `06-prod-success-tests.png` | Prod-сборка #21, 63 теста |
| `307-build-log.txt` | Лог feature-сборки, `63 passed` |
| `308-build-log.txt` | Лог dev-сборки, `63 passed`, push, деплой |
| `302-build-log.txt` | Лог падения, `1 failed, 62 passed`, шаги 5–7 skipped |
| `pytest.xml` | JUnit XML на 63 теста |
| `pr11.json` | PR #11: merged, merge commit |
| `309-build-log.txt` | Лог prod-сборки #21: pytest, push `prod`, деплой пропущен |
| `302/307/308/309-build.json` | Статусы сборок |

## Осталось

- Отчёт ЛР7 (DOCX/PDF) — за Р. Первухиным.
