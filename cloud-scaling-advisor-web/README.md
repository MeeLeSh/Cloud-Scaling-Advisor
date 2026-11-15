# cloud-scaling-advisor-web

Веб-интерфейс СППР: загрузка телеметрии сервиса, выбор моделей и цен,
сравнение затрат и надёжности по каждой модели.

Стек: React 19, TypeScript, Vite, ECharts. Шрифт Golos Text лежит в пакете — интернет не нужен.

## Запуск

### В Docker, вместе с бэкендом

Из корня проекта (`cloud-scaling-advisor`): двойной щелчок по `docker-run.bat` или

```
docker compose up --build -d
```

Интерфейс: http://localhost:8080

### Для разработки

Нужен Node.js 22+ и запущенный бэкенд на http://localhost:8000.

```
npm install
npm run dev
```

Интерфейс: http://localhost:5173. Правки в коде видны сразу, без перезапуска.
Если бэкенд на другом адресе: `$env:VITE_API_TARGET="http://localhost:8001"; npm run dev`.

Проверка типов и сборка: `npm run build` (результат — в `dist/`).

## Как пользоваться

1. Слева выбрать файл `.parquet` (примеры —
   `cloud-scaling-advisor-core/main/researchDatasets/huaweiDataset/processed/`).
2. Отметить модели и при необходимости поменять цены.
3. Нажать «Рассчитать затраты».

Справа появятся: вывод одной фразой, затраты по моделям (оплата за поды или за узлы,
за месяц или за тест), график нагрузки и мощности, таблица всех показателей.

## Структура

| Файл | Что внутри |
|---|---|
| `src/App.tsx` | Состояние страницы: файл, параметры, запрос, результат |
| `src/api.ts` | Запросы к бэкенду (`/api/models`, `/api/evaluate`) |
| `src/types.ts` | Типы ответа бэкенда |
| `src/format.ts` | Цвета моделей, форматирование чисел, денег и дат |
| `src/components/SetupPanel.tsx` | Левая панель: файл, модели, цены |
| `src/components/EmptyState.tsx` | Экран до первого расчёта: что делает приложение и формат файла |
| `src/components/Results.tsx` | Экран результата и главный вывод |
| `src/components/CostBars.tsx` | Полосы затрат: идеал + переплата |
| `src/components/TimelineChart.tsx` | График нагрузки и мощности (ECharts) |
| `src/components/MetricsTable.tsx` | Таблица показателей |
| `src/styles.css` | Все стили |
| `vite.config.ts` | Dev-сервер; пересылает `/api` на бэкенд |
| `Dockerfile`, `nginx.conf` | Сборка и раздача в Docker; nginx пересылает `/api` бэкенду |

## Как фронтенд находит бэкенд

Браузер всегда обращается к `/api/...` на том же адресе, где открыт интерфейс.
В разработке запрос пересылает Vite, в Docker — nginx. Поэтому адрес бэкенда
в коде не прописан и настройка CORS не нужна.
