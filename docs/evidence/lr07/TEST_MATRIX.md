# Сценарии тестирования для отчёта ЛР7

Каталог охватывает 42 тестовые функции и 63 случая из [JUnit XML](pytest.xml).
В строках с параметризацией перечислены варианты входных данных и результаты.
Итоги четырёх прогонов TeamCity и отчёт доступны в [README](README.md).

## Модульные и изолированные проверки — 14 случаев

| Тест | Модуль | Входные данные | Ожидаемый результат |
|---|---|---|---|
| `test_health_without_database` | `app.main`, `app.security` | Среда без БД, запросы к health, документации, пользователям и аудиту | HTTP 200 и JSON `status: ok` для health, 404 для документации, 303 на вход для закрытых разделов |
| `test_invalid_configuration_is_redacted` (3) | `app.config` | Некорректная строка, SQLite URL, PostgreSQL URL без нужного драйвера | Каждый URL отклоняется; значение и секрет скрыты в ошибке |
| `test_environment_overrides_dotenv` | `app.config` | `.env` со значением stage, окружение test, URL с паролем | Среда test имеет приоритет; URL доступен приложению, пароль скрыт в диагностическом представлении |
| `test_missing_database_configuration` | `app.config` | Настройки без URL БД | Контролируемая ошибка конфигурации при запросе URL |
| `test_errors_do_not_leak` (2) | `app.main`, `app.logging` | Искусственные OperationalError и ValueError с чувствительными данными | Соответственно 503 и 500; ответ и записи журнала не содержат подставленного секрета |
| `test_invalid_environment_safe_message` | `app.config` | Недопустимое имя окружения | Ошибка конфигурации без вывода исходного значения |
| `test_password_validation_respects_bcrypt_byte_limit` (5) | `app.security` | 7 и 8 ASCII-символов, 36 и 37 двухбайтовых символов, пароль с NUL | Отклонить 7 ASCII, принять 8 ASCII, принять 72 байта, отклонить 74 байта, отклонить NUL |

## Интеграция PostgreSQL — 20 случаев

| Тест | Модуль | Входные данные | Ожидаемый результат |
|---|---|---|---|
| `test_schema_matches_models_and_roundtrip` | Alembic, `app.db.models` | Свежая БД, откат до base и повторное обновление | Схема соответствует моделям; откат оставляет служебную таблицу Alembic; схема восстанавливается |
| `test_app05_upgrade_preserves_legacy_accounts_and_backfills_teachers` | Миграция `0002` | Преподаватель и студент в БД ревизии `0001` | Профиль Teacher добавлен преподавателю; логины, хеши и активность сохранены; новые поля получают исходные значения |
| `test_committed_data_survives_new_connection` | `app.db.session`, `app.db.models` | Пользователь, студент и аудит; новое подключение | Записи студента и аудита сохраняются |
| `test_failure_rolls_back_data_and_audit` | `app.db.session`, `app.db.models` | Два профиля на одну учётную запись в транзакции с аудитом | Транзакция полностью откатывается; последующая запись разрешена |
| `test_foreign_keys_reject_missing_users` (3) | `app.db.models` | Student, AuditLog и RefreshSession со ссылкой на отсутствующего пользователя | Внешний ключ отклоняет каждый вариант |
| `test_user_delete_is_restricted` | `app.db.models` | Удаление учётной записи, на которую ссылается Student | Внешний ключ запрещает удаление |
| `test_user_constraints` (3) | `app.db.models` | Роль root, пробел в логине, пустой хеш | БД отклоняет каждое недопустимое значение |
| `test_duplicate_login_rejected` | `app.db.models` | Второй пользователь с тем же логином | БД отклоняет дубликат |
| `test_refresh_revocation_persists` | `app.db.models` | Запись сессии по хешу и установка времени отзыва | Отзыв сохранён; колонки для открытого токена нет |
| `test_refresh_constraints` (2) | `app.db.models` | Открытый токен вместо хеша, срок истечения до создания | БД отклоняет оба варианта |
| `test_student_constraints` (4) | `app.db.models` | Нулевой год, пробел вместо имени, пустая группа, фамилия из 101 символа | БД отклоняет каждое значение |
| `test_sql_characters_are_stored_as_data` | `app.db.session`, `app.db.models` | Логин с SQL-символами и ключевыми словами | Строка сохраняется и читается как значение |

## Учётные записи, сессии и студенты — 29 случаев

| Тест | Модуль | Входные данные | Ожидаемый результат |
|---|---|---|---|
| `test_login_sets_cookies_and_logout_revokes_refresh` | `app.auth`, `app.security` | Верные данные администратора, вход, выход и повторное предъявление старого refresh | Вход выдаёт обе cookie; при выходе refresh отзывается и повторный запрос отправляется на вход |
| `test_wrong_password_is_rejected_without_cookies` | `app.auth` | Известный логин и неверный пароль | 401, общее сообщение об ошибке, access-cookie отсутствует |
| `test_unknown_login_is_rejected` | `app.auth` | Отсутствующий логин | 401 с тем же сообщением, что для неверного пароля |
| `test_inactive_account_cannot_login` | `app.auth` | Правильный пароль заблокированной записи | 403; access-cookie отсутствует |
| `test_protected_page_redirects_to_login` | `app.students`, `app.security` | Без сессии открыть список студентов | 303 на вход |
| `test_admin_creates_student_with_account_and_audit` | `app.students` | Администратор и заполненная форма студента | Запись видна в списке; профиль, учётная запись с хешем и аудит сохранены |
| `test_student_form_validation` (6) | `app.students` | Пустая фамилия; год из 2 цифр; 1800 год; неизвестная форма обучения; кириллический логин; короткий пароль | Для каждого варианта 400 с ошибкой поля; профиль и аудит отсутствуют |
| `test_duplicate_login_is_rejected` | `app.students` | Форма с занятым логином | 400 с ошибкой логина; новая запись студента не создаётся |
| `test_student_sees_only_own_record` | `app.students` | Сессия студента и две записи в БД | В списке только собственная запись |
| `test_teacher_sees_all_but_cannot_create` | `app.students` | Преподаватель и две записи в БД | Видны обе записи; форма и запрос создания получают 403 |
| `test_refresh_rotates_token` | `app.auth`, `app.security` | Активная сессия и повторное предъявление старого refresh | Выданы access и новый refresh, прежний refresh отозван и отклоняется |
| `test_admin_edits_student_and_writes_audit` | `app.students` | Администратор и актуальная форма карточки | Группа, год и форма обучения обновлены, есть аудит изменения и сообщение об успехе |
| `test_edit_validation_keeps_old_values` | `app.students` | Форма редактирования с недопустимым годом | 400; в БД сохранены прежние значения |
| `test_stale_edit_preserves_newer_values_and_does_not_write_audit` | `app.students` | Две версии формы, повторная отправка старой версии, затем актуальной | 409 не перезаписывает данные и не пишет аудит; актуальная форма сохраняется |
| `test_teacher_and_student_cannot_edit` | `app.students` | Преподаватель читает и отправляет форму, студент открывает собственную форму редактирования | 403 для обоих запросов преподавателя и запроса студента |
| `test_edit_unknown_student_returns_404` | `app.students` | UUID отсутствующего студента | 404 при открытии формы |
| `test_admin_creates_teacher_who_can_sign_in` | `app.users`, `app.auth` | Создание преподавателя администратором | Учётная запись и профиль Teacher созданы, пароль захеширован, есть аудит, вход успешен |
| `test_role_change_applies_to_the_next_request` | `app.users`, `app.security` | Студента повышают до администратора и затем назначают преподавателем | С прежним access-токеном права меняются при следующем запросе: 403 → 200 → 403 |
| `test_block_revokes_all_refresh_sessions_and_unblock_requires_new_login` | `app.users`, `app.auth` | Две сессии, блокировка, разблокировка и повторный вход | Сессии отозваны; старые токены отвергаются и после разблокировки; новый вход работает |
| `test_admin_initiates_reset_and_temporary_password_is_single_use` | `app.users`, `app.auth` | Перевод учётной записи в сброс, неверный и верный временные пароли; повторное использование | Старый пароль и токены отвергаются; верный временный пароль позволяет заменить пароль один раз; новый вход успешен |
| `test_non_admin_cannot_reach_admin_pages_or_submit_changes` (2) | `app.users`, `app.security` | Отдельные прогоны для студента и преподавателя, запросы к управлению и аудиту | Для каждой роли прямые GET и POST получают 403 |
| `test_student_profile_links_once_to_existing_account` | `app.students`, `app.users` | Существующая учётная запись студента и две отправки формы привязки | Первый запрос создаёт профиль, повторный получает 409; студент видит свой профиль |
| `test_invalid_or_duplicate_account_and_self_lock_leave_state_unchanged` | `app.users` | Дублирующий и недопустимый логин, несуществующая роль, попытка заблокировать или понизить себя | Попытки отклонены; учётные записи и аудит не изменились |
