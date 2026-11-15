# Образ фронтенда: сборка статики и раздача через nginx.
# Обычно запускается вместе с бэкендом из корня проекта: docker compose up --build

# 1. Сборка
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

# 2. Раздача готовых файлов
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
