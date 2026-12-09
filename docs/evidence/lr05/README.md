# Evidence — ЛР5 (непрерывная доставка на STAGE)

Дата: 26.11.2026 — 04.12.2026. Стенды: TEST `192.168.56.11`,
STAGE `192.168.56.12`; TeamCity 2026.2.2, Docker 29.10.1.

## Сценарий

1. В ветке `feature/lr5-student-editing` добавлено редактирование студента.
2. TeamCity собрал feature-ветку: сборка #5, успешно, публикация не требуется.
3. Создан PR #8 в `dev`; PR проверен и слит участником команды
   (merge commit `bd968a6`).
4. TeamCity собрал `dev`: сборка #6, шаги Build image, Push image, Deploy STAGE.
5. Образ `ahdyshba/studentledger:dev` обновлён, STAGE развёрнут автоматически.
6. На STAGE проверено редактирование: Иванов Иван, 2024/очная/241-3211 →
   2025/очно-заочная/241-9999, запись сохранена, аудит `student.update`.

## Скриншоты

| Файл | Что подтверждает |
|---|---|
| `01-stage-student-created.png` | Студент добавлен на STAGE через веб-интерфейс |
| `02-stage-edit-form.png` | Форма редактирования с данными студента |
| `03-stage-edited.png` | Изменения сохранены и видны в списке |
| `04-feature-build.png` | Feature-сборка #5: Success, push пропущен |
| `05-dev-deploy.png` | Dev-сборка #6: Success, шаги Build/Push/Deploy STAGE |
| `06-pr-merged.png` | PR #8 слит в dev, merge commit |

## Текстовые подтверждения

| Файл | Что подтверждает |
|---|---|
| `101-build.json`, `101-build-log.txt` | Feature-сборка #5 и пропуск публикации |
| `102-build.json`, `102-build-log.txt` | Dev-сборка #6, `docker push`, деплой и `STAGE health: OK` |
| `pr8.json` | PR #8: merged=true, merged_by=Ahdyshba, merge commit `bd968a6` |
| `dockerhub-tags.json` | Теги `dev` и `6` обновлены после dev-сборки |
| `stage-state.txt` | Контейнеры STAGE healthy, `GET /health` 200, строка студента и аудит |

## Ограничения

- Review в GitHub оформлен слиянием PR другим участником; отдельная кнопка
  Approve не использовалась.
- STAGE использует отдельный compose-файл и том `pgdata_stage`.
- Секреты STAGE хранятся в `.env` на ВМ и не входят в Git.
