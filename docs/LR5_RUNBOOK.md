# LR5_RUNBOOK — непрерывная доставка StudentLedger на STAGE

Инструкция для ЛР5: feature-ветка → сборка → PR → review другого участника →
merge в dev → сборка dev → автоматический деплой на STAGE → smoke-check.

## 1. Предпосылки

- ЛР4 выполнена: TeamCity Server на TEST, агент `test-agent`, Docker Hub.
- STAGE: Ubuntu 24.04.5, IP `192.168.56.12`, Docker 29.x, SSH `student`.
- На TEST есть ключ `/home/student/.ssh/lr5_deploy`, его публичная часть
  добавлена в `~/.ssh/authorized_keys` пользователя `student` на STAGE.
- Агент TeamCity запущен с томами:
  `-v /home/student/.ssh/lr5_deploy:/root/.ssh/lr5_deploy:ro`
  и `-v /home/student/lr5-deploy:/opt/lr5:ro`.
- На STAGE создан каталог `/home/student/studentledger-stage` с `.env`
  (`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `JWT_SECRET`).

## 2. Шаг деплоя в TeamCity

Шаг `Deploy STAGE` добавлен в конфигурацию `Build and push image` скриптом:

```bash
TEAMCITY_URL=http://192.168.56.11:8111 \
TEAMCITY_TOKEN=<access token> \
python3 ci/teamcity/add_deploy_step.py
```

Логика шага:

1. Для веток, отличных от `dev`, шаг завершается без действий.
2. `docker compose pull app` на STAGE скачивает образ
   `<login>/studentledger:dev`.
3. `docker compose up -d --remove-orphans` обновляет приложение и БД.
4. Проверка `curl /health` до 10 попыток; при неудаче шаг падает.

Compose-файл берётся из `/opt/lr5/docker-compose.stage.yml` на агенте;
исходник — `deploy/docker-compose.stage.yml`.

## 3. Функциональное изменение (APP-04)

В ветке `feature/lr5-student-editing` добавлено редактирование студента:
`GET/POST /students/{id}/edit`, форма, валидация, аудит `student.update`,
защита от устаревшей формы (`edit_version`, ответ 409) и тесты.
48 тестов проходят локально.

## 4. Порядок выполнения ЛР5

1. Создать feature-ветку с изменением (уже создана).
2. Запушить ветку в GitHub.
3. Убедиться, что TeamCity собрал feature-ветку (push пропущен).
4. Создать PR в `dev` **с требованием согласования другого участника**.
5. Другой участник открывает PR, проверяет изменение и нажимает
   Review → Approve.
6. Выполнить merge PR в `dev`.
7. TeamCity собирает `dev`, публикует образ `:dev` и выполняет шаг
   `Deploy STAGE`.
8. Проверить `http://192.168.56.12:8000/students`: изменение доступно,
   данные сохраняются.

## 5. Evidence

- feature-сборка в TeamCity (успешная, push пропущен);
- PR с видимым review/approval другого участника;
- merge-коммит в `dev`;
- dev-сборка со шагами Build, Push, Deploy STAGE;
- скриншот/лог деплоя и `GET /health` на STAGE;
- UI STAGE с изменёнными данными студента.

## 6. Ограничения

- Review обязан сделать другой человек; агент не может подменять его.
- STAGE использует отдельный compose-файл и том `pgdata_stage`.
- Секреты STAGE хранятся в `.env` на ВМ, не в Git.
- Для production нужен отдельный агент без root и внешняя СУБД TeamCity.
