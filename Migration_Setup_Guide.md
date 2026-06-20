# MovieRec 电影推荐系统迁移与启动指南

这份文档详细记录了如何将本项目拷贝到一台全新的电脑上，并完整启动运行的全部步骤。

## 1. 环境准备 (新电脑需要安装的软件)

在开始之前，请确保新电脑上已经安装了以下两个必备环境：
1. **Docker Desktop**: 用于运行项目的容器化环境。
   - 下载地址: https://www.docker.com/products/docker-desktop
   - 安装后请启动 Docker Desktop，确保其在后台运行。
2. **Git** (可选): 如果你需要通过代码仓库拉取代码。

*注：因为项目完全容器化，新电脑上**不需要**安装 Python、MySQL 或 Redis。*

---

## 2. 拷贝与初始化项目

### 第一步：拷贝项目文件
将整个 `movie` 文件夹（包含所有的代码、`docker-compose.yml` 等）复制到新电脑的任意目录下（例如：`D:\Workspace\movie` 或 `~/Desktop/movie`）。

### 第二步：数据库备份迁移（重要）
为了保证换电脑后你之前注册的账号、电影数据、模型特征不会丢失，必须带上数据库的 SQL 备份文件：
1. 在旧电脑的项目根目录中，我已经为你生成了最新的数据库备份文件 `backup.sql`（大小约 11MB）。
2. 请确保这个 `backup.sql` 文件也一起复制到了新电脑的项目根目录中。

---

## 3. 一键启动流程

打开终端（Windows 的 PowerShell / CMD，或 Mac 的 Terminal），进入到项目根目录（`movie` 文件夹下）。

### 第一步：启动所有容器
执行以下命令，Docker 会自动下载所需的镜像（Python、MySQL、Redis、Nginx 等），并启动整个系统：
```bash
docker-compose up -d --build
```
*提示：第一次运行可能需要 5-10 分钟下载依赖，请耐心等待直到终端显示所有容器 `Started` 或 `Healthy`。*

### 第二步：恢复数据库数据
等 MySQL 容器启动完毕后，我们需要把之前备份的数据导入进去。在项目根目录下执行：
```bash
docker exec -i movie_mysql mysql -uroot movie_recommender_db < backup.sql
```
*提示：这个命令没有任何输出，大概执行几秒钟后结束，就代表导入成功了。*

### 第三步：清理可能的旧缓存 (可选但推荐)
为了防止旧的 Redis 缓存导致新环境数据不同步，顺手清理一下：
```bash
docker exec movie_redis redis-cli FLUSHALL
```

---

## 4. 访问系统

至此，系统已经完全在你的新电脑上跑起来了！

1. **访问前台网站**：打开浏览器，访问 http://localhost 
   - *注意：不是 localhost:8000 也不是 8001，直接访问 localhost 即可，因为我们配了 Nginx 代理 80 端口。*
2. **访问后台管理**：http://localhost/admin
   - 你可以使用之前注册的超级管理员账号登录。

---

## 5. 常见问题排查 (Troubleshooting)

**Q1: 页面打开报错 "Database is uninitialized" 或提示找不到电影？**
A: 这说明第二步的数据导入没成功，或者你在 MySQL 还没完全启动时就导入了。可以执行 `docker restart movie_mysql` 重启数据库，等待 10 秒后，再执行一次上面的导入命令。

**Q2: 电影详情页的评论功能或者大屏的性能监控（波浪线）不动了？**
A: 检查提供 Websocket 服务的 `daphne` 进程是否正常。可以通过 `docker restart movie_web` 重启主程序容器。

**Q3: 点击“重新训练模型”没反应或者报错？**
A: 检查 Celery worker 是否在正常运行：
```bash
docker ps | grep celery
```
如果没有运行，尝试重启：`docker restart movie_celery`。

**Q4: 我想彻底清空重来怎么办？**
如果你想把所有数据（包括 MySQL 和 Redis）全删了重置，执行以下命令：
```bash
# 停止并删除所有容器和挂载的本地数据卷
docker-compose down -v
# 然后重新启动
docker-compose up -d --build
```
*注意：这会删掉所有数据！重启后必须重新导入 `backup.sql`。*