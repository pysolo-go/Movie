# MovieRec - 智能电影推荐系统

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Django](https://img.shields.io/badge/Django-4.2-green.svg)
![Surprise](https://img.shields.io/badge/ML-SVD%2B%2B-orange.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

基于混合推荐算法（Content-Based + SVD++协同过滤）的智能电影推荐平台，提供个性化推荐、实时训练监控、AI智能对话等核心功能。

## 核心特性

### 🎯 智能推荐系统
- **混合推荐策略**：内容相似召回（8席）+ SVD++协同过滤（4席）
- **冷启动处理**：基于用户偏好的规则推荐
- **向量相似度**：BERT向量化电影特征，支持语义匹配

### 🤖 AI推荐助手
- 基于RAG（检索增强生成）架构
- 支持个性化电影推荐对话
- 结合用户历史偏好进行智能推荐

### 📊 实时数据监控
- WebSocket实时推送训练日志
- 用户行为漏斗分析
- 电影类型分布可视化

### ⚡ 异步任务处理
- Celery分布式任务队列
- 模型自动化训练
- 情感分析异步处理

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | Django 4.2 + Django Channels |
| 推荐算法 | Surprise (SVD++) |
| 异步任务 | Celery + Redis |
| 实时通信 | WebSocket |
| 数据库 | MySQL 8.0 |
| 缓存 | Redis |
| 前端 | Bootstrap 5 + ECharts |
| AI模型 | 通义千问 (Qwen Turbo) |

## 快速开始

### 环境要求
- Python 3.10+
- Docker & Docker Compose (推荐)
- MySQL 8.0 / Redis 7

### 方式一：Docker部署（推荐）

```bash
# 1. 克隆项目
git clone https://github.com/pysolo-go/movie.git
cd movie

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 填入必要的配置（见下方配置说明）

# 3. 启动服务
docker-compose up -d --build

# 4. 初始化数据库
docker exec -it movie_web python manage.py migrate
docker exec -it movie_web python scripts/import_movielens.py
docker exec -it movie_web python scripts/train_svd.py
```

访问 http://localhost:8001 查看应用

### 方式二：本地开发

```bash
# 1. 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env 填入配置

# 4. 初始化数据库
python manage.py migrate
python scripts/import_movielens.py  # 导入MovieLens数据集

# 5. 训练推荐模型
python scripts/train_svd.py

# 6. 启动服务
python manage.py runserver 8001
```

## 配置说明

编辑 `.env` 文件：

```bash
# Django配置
DJANGO_SECRET_KEY=your-secret-key-here
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost

# 数据库配置
DB_ENGINE=mysql
APP_MYSQL_DATABASE=movie_recommender_db
APP_MYSQL_USER=root
APP_MYSQL_PASSWORD=your-mysql-password
APP_MYSQL_HOST=localhost
APP_MYSQL_PORT=3306

# AI配置（可选，用于AI推荐助手）
LLM_API_KEY=your-dashscope-api-key
LLM_API_URL=https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation
LLM_MODEL=qwen-turbo

# TMDB配置（可选，用于获取电影元数据）
TMDB_API_KEY=your-tmdb-api-key
```

### 获取API密钥

- **通义千问API**: https://dashscope.console.aliyun.com/
- **TMDB API**: https://www.themoviedb.org/settings/api

## 项目结构

```
movie/
├── apps/
│   ├── ai_assistant/      # AI对话助手
│   ├── dashboard/         # 数据监控后台
│   ├── engine/            # 推荐算法引擎
│   ├── movies/            # 电影管理
│   ├── recommender/       # 推荐服务
│   └── users/             # 用户系统
├── scripts/               # 数据导入与模型训练脚本
├── templates/              # 前端模板
├── docker/                # Docker配置
├── data/                   # 数据集
└── movie_recommender/      # Django配置
```

## 推荐算法详解

### 混合推荐策略

系统采用"蓝标优先、绿标补充"的混合推荐策略：

1. **内容相似召回（Content-Based）**
   - 基于用户最近好评的电影（评分>5）
   - 计算电影特征向量相似度
   - 最多分配8个推荐席位（每部电影2个）

2. **SVD++协同过滤**
   - 基于隐因子模型的协同过滤
   - 分析用户-电影评分矩阵
   - 分配4个推荐席位，打破信息茧房

3. **兜底策略**
   - 从高分榜补充推荐至12部
   - 确保推荐结果丰富度

### 模型训练

```bash
# 训练SVD++模型
python scripts/train_svd.py

# 可选：生成BERT向量特征
python scripts/generate_bert_vectors.py
```

## API接口

### 电影接口
- `GET /` - 首页（包含个性化推荐）
- `GET /movies/` - 电影列表
- `GET /movies/<id>/` - 电影详情
- `POST /movies/<id>/rate/` - 评分
- `POST /movies/<id>/comment/` - 评论

### 用户接口
- `POST /accounts/register/` - 注册
- `POST /accounts/login/` - 登录
- `GET /accounts/profile/` - 个人资料
- `GET /accounts/watchlist/` - 我的收藏

### AI助手
- `GET /ai/` - AI对话页面
- `POST /ai/api/chat/` - AI对话接口

### 后台管理
- `GET /dashboard/` - 数据监控面板
- `POST /dashboard/train/` - 触发模型训练

## Docker服务说明

| 服务 | 端口 | 说明 |
|------|------|------|
| web | 8001 | Django应用 |
| nginx | 80 | 反向代理 |
| mysql | 3306 | 数据库 |
| redis | 6380 | 缓存 |
| elasticsearch | 9200 | 搜索引擎 |
| celery | - | 异步任务 |

### 常用Docker命令

```bash
# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f web

# 重启服务
docker-compose restart

# 清理数据
docker-compose down -v
```

## 开发指南

### 运行测试
```bash
python manage.py test
```

### 代码规范
```bash
# 检查代码风格
flake8 .

# 自动格式化
black .
```

### Celery任务
```bash
# 本地启动Celery worker
celery -A movie_recommender worker -l info

# 启动flower监控
celery -A movie_recommender flower
```

## 常见问题

### Q: 首次部署推荐结果为空？
A: 需要先导入数据并训练模型：
```bash
python scripts/import_movielens.py
python scripts/train_svd.py
```

### Q: AI助手无法使用？
A: 需要配置 `LLM_API_KEY`，指向通义千问API。

### Q: Docker启动失败？
A: 确保Docker和Docker Compose已正确安装，检查端口占用情况。

## 贡献指南

欢迎提交Issue和Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 创建Pull Request

## 许可证

本项目基于 MIT 许可证开源，详见 [LICENSE](LICENSE) 文件。

## 致谢

- [MovieLens](https://grouplens.org/datasets/movielens/) - 数据集提供
- [TMDB](https://www.themoviedb.org/) - 电影元数据
- [Surprise](https://surpriselib.com/) - 推荐算法库
- [通义千问](https://tongyi.aliyun.com/) - AI大语言模型
