# Деплой

Как развернуть приложение на сервере и что делать потом. Описано то, что уже
проверено на рабочем стенде, а не «примерно так».

- Текущий стенд: http://195.208.2.27:8080 — Reg.ru Cloud, 2 vCPU / 4 ГБ RAM /
  10 ГБ SSD, Ubuntu 26.04.
- Код на сервере: `/opt/csa`.
- Снаружи открыт только веб (nginx), API доступен лишь через него.
- Вход по SSH — только по ключу, пароль root отключён.

## Что понадобится

| Что | Зачем | Ориентир |
|---|---|---|
| VPS 2 vCPU / 4 ГБ RAM / 20+ ГБ SSD | сборка образов и расчёт моделей | ~1 000–2 000 ₽/мес |
| Ubuntu 24.04 (или 26.04) | под неё написаны команды | — |
| Домен | HTTPS через Let's Encrypt; без него — только `http://IP:8080` | ~200–300 ₽/год |
| SSH-ключ | доступ к серверу без пароля | — |

Диска меньше 10 ГБ не хватит: образы занимают ~2 ГБ, кэш сборки — ещё 2–3 ГБ.

## 1. Сервер: Docker

```bash
apt-get update -qq
apt-get install -y docker.io docker-compose-v2
systemctl enable --now docker
docker --version          # 29.x
docker compose version    # 2.40+
```

## 2. Код на сервере

Проект stateless, поэтому достаточно скопировать исходники (без датасетов и
виртуального окружения — их исключает `.dockerignore`).

С локальной машины (Windows PowerShell):

```powershell
# архив без тяжёлых папок
tar -czf deploy.tar.gz `
  --exclude='__pycache__' --exclude='node_modules' --exclude='dist' --exclude='.venv' `
  --exclude='main/researchDatasets' --exclude='main/experiment/results' `
  cloud-scaling-advisor-backend/cloud-scaling-advisor-core cloud-scaling-advisor-web `
  compose.yaml compose.prod.yaml Caddyfile

scp -i .deploykey deploy.tar.gz root@<IP>:/tmp/
ssh -i .deploykey root@<IP> 'mkdir -p /opt/csa && tar -xzf /tmp/deploy.tar.gz -C /opt/csa && rm /tmp/deploy.tar.gz'
```

Проверка: `du -sh /opt/csa` — около 700 КБ.

## 3. Сборка и запуск

```bash
cd /opt/csa
docker compose build          # первый раз 3–5 минут
docker builder prune -af      # освободить кэш сборки, если диск маленький
docker compose -f compose.yaml -f compose.prod.yaml up -d
```

Проверка:

```bash
docker compose -f compose.yaml -f compose.prod.yaml ps
curl -s http://127.0.0.1:8080/api/health   # {"status":"ok"}
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/   # 200
```

Если в `ps` у `core` не `healthy` — смотрите `docker compose logs core`.

## Что делает `compose.prod.yaml`

Дополняет базовый [compose.yaml](compose.yaml):

- `core` больше не публикует порт 8000 наружу — только `127.0.0.1:8000`;
- лимит памяти на `core` — 3 ГБ (на сервере 4 ГБ);
- ротация логов: по 10 МБ, 3 файла.

Применять всегда вместе с базовым:

```bash
docker compose -f compose.yaml -f compose.prod.yaml up -d
```

## 4. HTTPS (после того как домен указывает на сервер)

1. В DNS: `A` для домена (и `A` для `www`, если нужен) → IP сервера.
   Проверить: `nslookup ваш-домен` должен вернуть этот IP.
2. В [compose.prod.yaml](compose.prod.yaml) поменять публикацию веба, чтобы
   снаружи оставался только Caddy:

   ```yaml
   web:
     ports: !override
       - "127.0.0.1:8080:80"
   ```

3. Задать домен в `/opt/csa/.env` (файлы [Caddyfile](Caddyfile) и
   [compose.caddy.yaml](compose.caddy.yaml) уже в репозитории, править их не нужно):

   ```
   DOMAIN=ваш-домен
   ```

4. Поднять Caddy:

   ```bash
   docker compose -f compose.yaml -f compose.prod.yaml -f compose.caddy.yaml up -d
   ```

Caddy сам получит сертификат Let's Encrypt и будет обновлять его. Нужны открытые
порты 80 и 443 (и 22 для SSH), всё остальное можно закрыть.

## 5. Обновление версии

```bash
# локально: собрать новый архив и залить
scp -i .deploykey deploy.tar.gz root@<IP>:/tmp/
ssh -i .deploykey root@<IP> 'cd /opt/csa && tar -xzf /tmp/deploy.tar.gz && rm /tmp/deploy.tar.gz'
ssh -i .deploykey root@<IP> 'cd /opt/csa && docker compose build && docker compose -f compose.yaml -f compose.prod.yaml up -d'
```

Обновится только то, что изменилось: Docker переиспользует слои, где не менялись
`pyproject.toml`/`uv.lock` и `package-lock.json`.

## 6. Управление

| Задача | Команда |
|---|---|
| Статус | `docker compose -f compose.yaml -f compose.prod.yaml ps` |
| Логи | `docker compose -f compose.yaml -f compose.prod.yaml logs -f core` |
| Перезапуск | `docker compose -f compose.yaml -f compose.prod.yaml restart` |
| Остановка | `docker compose -f compose.yaml -f compose.prod.yaml down` |
| Пересборка | `docker compose build && docker compose -f compose.yaml -f compose.prod.yaml up -d` |

Контейнеры с `restart: unless-stopped` и Docker в автозапуске — после перезагрузки
сервера всё поднимется само.

## 7. Если что-то не работает

| Симптом | Причина | Что делать |
|---|---|---|
| `502 Bad Gateway` на странице | `core` ещё стартует или упал | `docker compose logs core`, ждать 10–20 с |
| `no space left on device` | забился диск сборкой | `docker builder prune -af && docker image prune -f` |
| `port is already allocated` | 8080 занят другим процессом | `ss -tlnp \| grep 8080` |
| Страница открывается, расчёт падает | файл не по формату | смотреть ответ `/api/evaluate`, там 422 с причиной |
| Не подключается SSH по паролю | так и задумано: только ключ | ключ `.deploykey`; если потерян — веб-консоль провайдера |
| Сайт не открывается по домену | DNS или порты | `nslookup`, проверить firewall (80/443) |

## 8. Безопасность

- **SSH только по ключу.** `PasswordAuthentication no` для root. В образах
  Reg.ru есть `/etc/ssh/sshd_config.d/99-qemu.conf` с `Match User root` и
  `PasswordAuthentication yes` — он перекрывает глобальные настройки, его нужно
  привести к `no` (сделано на текущем стенде).
- **Наружу только HTTPS.** API слушает `127.0.0.1:8000`, наружу — nginx.
- **Авторизации в приложении нет**: любой, кто знает адрес, может считать свои
  файлы. Для публичного стенда добавьте basic-auth в nginx:

  ```nginx
  auth_basic "restricted";
  auth_basic_user_file /etc/nginx/.htpasswd;
  ```

- **Резервные копии**: содержимого нет (см. ниже), поэтому достаточно снимков
  сервера в панели провайдера — раз в неделю.

## 9. Что хранится на сервере

Ничего пользовательского: загруженный Parquet читается в память и не пишется на
диск, результатов на сервере тоже нет — они возвращаются в браузер. Базы нет.
Поэтому перезапуск контейнеров ничего не теряет, а бэкапить нужно только код и
конфиги.

## 10. Проверено на

| Компонент | Версия |
|---|---|
| Ubuntu | 26.04 LTS |
| Docker | 29.1.3 |
| Docker Compose | 2.40.3 |
| Python (в образе) | 3.12 |
| Node (сборка фронта) | 22 |
