# CampusLost

Сервис «Найдено и потеряно» для кампуса университета. 

## Возможности
- Объявления «потерял» и «нашёл» с категорией, фото, местом, описанием, местом, и датой
- Лента с поиском и фильтрами (тип, категория, корпус, статус, диапазон дат)
- Автоподбор совпадений по категории, ключевым словам, корпусу и дате
- Процесс возврата: запрос, контакт, чат, подтверждение с двух сторон, отзывы
- Личный кабинет: объявления, возвраты, уведомления, рейтинг честности
- Модерация: администратор одобряет и снимает объявления

## Стек
Python, Django, Django REST Framework, SQLite, drf-spectacular (Swagger), Bootstrap 5, JavaScript (fetch)

## Запуск
```bash
python -m venv venv
source venv/Scripts/activate   # Windows (Git Bash)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # демо-данные
python manage.py createsuperuser
python manage.py runserver
```

Сайт: http://127.0.0.1:8000/ · Swagger: http://127.0.0.1:8000/api/docs/ · Админка: http://127.0.0.1:8000/admin/

Демо-пользователи (пароль `DemoPass123`): `ivan.sidorov@example.com`, `ekaterina.volkova@example.com`, `anna.petrova@example.com`, модератор `maria.kuznetsova@example.com`.

## Схема базы данных
![Схема БД]<img width="2188" height="1185" alt="db_shema" src="https://github.com/user-attachments/assets/4888a412-910d-412f-80f2-a20e1275f5df" />



