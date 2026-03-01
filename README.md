# 📊 CallCenter Monitor — Инструкция по деплою

## Архитектура

```
Операторы → vercel.com/operator.html ──→ render.com (Flask API) ──→ neon.tech (PostgreSQL)
Админ    → vercel.com/admin.html    ──→ render.com (Flask API) ──→ neon.tech (PostgreSQL)
```

---

## Шаг 1 — GitHub (хранилище кода)

1. Зайди на **github.com** → Sign Up (бесплатно)
2. Нажми **New repository**
3. Назови: `callcenter-monitor`, выбери **Private**, нажми **Create**
4. Загрузи файлы:
   - Папку `backend/` → в репозиторий как есть
   - Папку `frontend/` → в репозиторий как есть

> Можно загрузить через кнопку **"uploading an existing file"** прямо на сайте GitHub

---

## Шаг 2 — Neon.tech (база данных PostgreSQL)

1. Зайди на **neon.tech** → Sign Up (через Google)
2. Нажми **Create Project**
   - Name: `callcenter`
   - Region: выбери ближайший (Europe Frankfurt или Singapore)
3. После создания нажми **"Connection string"**
4. Скопируй строку — она выглядит так:
   ```
   postgresql://user:password@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require
   ```
5. **Сохрани эту строку** — она понадобится на Render

> Таблицы создадутся автоматически при первом запуске бэкенда ✅

---

## Шаг 3 — Render.com (бэкенд Python Flask)

1. Зайди на **render.com** → Sign Up через GitHub
2. Нажми **New → Web Service**
3. Подключи свой GitHub репозиторий `callcenter-monitor`
4. Настройки:
   - **Name:** `callcenter-backend`
   - **Root Directory:** `backend`
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
   - **Plan:** Free
5. Прокрути вниз → **Environment Variables** → добавь:

   | Key | Value |
   |-----|-------|
   | `DATABASE_URL` | *(строка подключения с Neon из Шага 2)* |
   | `ADMIN_PASSWORD` | *(твой пароль, например: MyPass2025)* |
   | `SECRET_KEY` | *(любой случайный текст, например: xK9mP2qR7vL)* |
   | `FRONTEND_URL` | *(оставь пустым пока, заполним после Vercel)* |

6. Нажми **Create Web Service**
7. Подожди 2–3 минуты пока задеплоится
8. Скопируй URL твоего сервиса — выглядит как:
   ```
   https://callcenter-backend.onrender.com
   ```

> ⚠️ На бесплатном тарифе Render засыпает через 15 мин неактивности.
> Первый запрос после "сна" занимает ~30 сек. Это нормально для бесплатного тарифа.

---

## Шаг 4 — Обновить URL бэкенда во фронтенде

Открой оба файла и замени строку:
```javascript
const API = window.BACKEND_URL || 'https://ВАШ-ПРОЕКТ.onrender.com';
```
на твой реальный URL с Render, например:
```javascript
const API = 'https://callcenter-backend.onrender.com';
```

Файлы для изменения:
- `frontend/operator.html` — строка ~195
- `frontend/admin.html` — строка ~180

Затем сохрани и загрузи обновлённые файлы в GitHub.

---

## Шаг 5 — Vercel.com (фронтенд)

1. Зайди на **vercel.com** → Sign Up через GitHub
2. Нажми **Add New → Project**
3. Выбери репозиторий `callcenter-monitor`
4. Настройки:
   - **Root Directory:** `frontend`
   - Всё остальное оставь по умолчанию
5. Нажми **Deploy**
6. Через 1 минуту получишь URL, например:
   ```
   https://callcenter-monitor.vercel.app
   ```

---

## Шаг 6 — Финальная настройка CORS

1. Зайди на **render.com** → твой сервис → **Environment**
2. Добавь переменную:

   | Key | Value |
   |-----|-------|
   | `FRONTEND_URL` | `https://callcenter-monitor.vercel.app` |

3. Render автоматически перезапустит сервис

---

## ✅ Готово! Адреса системы

| Кому | Ссылка |
|------|--------|
| Операторы | `https://callcenter-monitor.vercel.app/operator.html` |
| Руководитель | `https://callcenter-monitor.vercel.app/admin.html` |

**Пароль входа:** тот, что ты указал в `ADMIN_PASSWORD` на Render

---

## 📁 Структура репозитория

```
callcenter-monitor/
├── backend/
│   ├── app.py              ← Flask API
│   ├── requirements.txt    ← Зависимости Python
│   ├── Procfile            ← Команда запуска
│   └── render.yaml         ← Конфиг Render (опционально)
└── frontend/
    ├── operator.html       ← Страница оператора
    ├── admin.html          ← Панель администратора
    └── vercel.json         ← Конфиг Vercel
```

---

## 💰 Стоимость

| Сервис | Тариф | Цена |
|--------|-------|------|
| GitHub | Free | $0 |
| Neon.tech | Free (0.5 GB) | $0 |
| Render.com | Free (750 ч/мес) | $0 |
| Vercel.com | Free (100 GB трафик) | $0 |
| **Итого** | | **$0/мес** |

---

## ❓ Частые проблемы

**Ошибка "CORS"** → проверь что `FRONTEND_URL` на Render совпадает с твоим Vercel URL

**Render не стартует** → проверь логи: Render Dashboard → твой сервис → Logs

**Neon не подключается** → убедись что строка `DATABASE_URL` скопирована полностью включая `?sslmode=require`

**Страница не открывается** → подожди 30 сек — Render мог "заснуть"
