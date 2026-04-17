# MovieLens 数据集说明

MovieLens 是推荐系统领域最经典、最常用的公开数据集之一，由明尼苏达大学的 GroupLens 研究小组维护。

## 1. 数据集版本
对于毕业设计和演示项目，通常使用 **MovieLens Latest Small** 版本：
*   **大小**: 约 1 MB (压缩后)
*   **规模**: 100,000 条评分，3,600 个标签，9,000 部电影，600 个用户。
*   **更新时间**: 持续更新 (Last updated: 9/2018)

## 2. 下载地址
*   **官方下载**: https://grouplens.org/datasets/movielens/latest/
*   **直链**: https://files.grouplens.org/datasets/movielens/ml-latest-small.zip

## 3. 文件格式 (CSV)
下载并解压 `ml-latest-small.zip` 后，主要包含以下文件：

### 3.1 `movies.csv` (电影元数据)
包含电影的基本信息。
```csv
movieId,title,genres
1,Toy Story (1995),Adventure|Animation|Children|Comedy|Fantasy
2,Jumanji (1995),Adventure|Children|Fantasy
3,Grumpier Old Men (1995),Comedy|Romance
...
```
*   `movieId`: 电影 ID (作为外键)
*   `title`: 电影标题 (包含年份)
*   `genres`: 电影类别 (竖线分隔)

### 3.2 `ratings.csv` (评分数据)
核心交互数据，用于协同过滤算法。
```csv
userId,movieId,rating,timestamp
1,1,4.0,964982703
1,3,4.0,964981247
1,6,4.0,964982224
...
```
*   `userId`: 用户 ID
*   `movieId`: 电影 ID
*   `rating`: 评分 (0.5 - 5.0)
*   `timestamp`: 时间戳

### 3.3 `links.csv` (外部链接)
用于获取海报和详细信息。
```csv
movieId,imdbId,tmdbId
1,0114709,862
2,0113497,8844
...
```
*   `imdbId`: IMDB 数据库 ID (用于爬取海报/简介)
*   `tmdbId`: The Movie DB ID

### 3.4 `tags.csv` (标签)
用户给电影打的自定义标签。
```csv
userId,movieId,tag,timestamp
2,60756,funny,1445714994
2,60756,Highly quotable,1445714996
...
```

## 4. 如何使用
1.  **下载**: `wget https://files.grouplens.org/datasets/movielens/ml-latest-small.zip`
2.  **解压**: `unzip ml-latest-small.zip`
3.  **清洗**:
    *   将 `movies.csv` 中的年份从 `title` 中提取出来。
    *   将 `genres` 转换为 JSON 或多对多关系。
    *   利用 `links.csv` 中的 `tmdbId` 调用 TMDB API 补全海报 URL 和剧情简介 (`overview`)，因为 MovieLens 本身不包含图片和文本描述。
