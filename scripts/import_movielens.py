import os
import sys
import django
import requests
import zipfile
import pandas as pd
import io
import time
from datetime import datetime
from django.db.models import Avg # Fix: Import Avg

# 设置 Django 环境
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'movie_recommender.settings')
django.setup()

from movies.models import Movie, Rating
from users.models import UserProfile

# 配置
DATA_URL = "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip"
DOWNLOAD_DIR = "data/movielens"
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
TMDB_BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

def download_and_extract():
    if os.path.exists(os.path.join(DOWNLOAD_DIR, "ml-latest-small", "movies.csv")):
        print("Local data already exists, skipping download.")
        return
        
    if not os.path.exists(DOWNLOAD_DIR):
        os.makedirs(DOWNLOAD_DIR)
    
    print(f"Downloading dataset from {DATA_URL}...")
    response = requests.get(DATA_URL)
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        z.extractall(DOWNLOAD_DIR)
    print("Download and extraction complete.")

def fetch_tmdb_info(tmdb_id):
    """
    根据 TMDB ID 获取海报和简介
    """
    if not TMDB_API_KEY:
        return None, None

    if pd.isna(tmdb_id):
        return None, None
    
    try:
        url = f"{TMDB_BASE_URL}/movie/{int(tmdb_id)}?api_key={TMDB_API_KEY}&language=zh-CN"
        res = requests.get(url, timeout=5)
        if res.status_code == 200:
            data = res.json()
            poster_path = data.get('poster_path')
            poster_url = f"{IMAGE_BASE_URL}{poster_path}" if poster_path else None
            overview = data.get('overview')
            # 如果中文简介为空，尝试获取英文
            if not overview:
                url_en = f"{TMDB_BASE_URL}/movie/{int(tmdb_id)}?api_key={TMDB_API_KEY}&language=en-US"
                res_en = requests.get(url_en, timeout=5)
                if res_en.status_code == 200:
                    overview = res_en.json().get('overview')
            return poster_url, overview
    except Exception as e:
        print(f"Error fetching TMDB info for {tmdb_id}: {e}")
    
    return None, None

def import_movies():
    movies_path = os.path.join(DOWNLOAD_DIR, "ml-latest-small", "movies.csv")
    links_path = os.path.join(DOWNLOAD_DIR, "ml-latest-small", "links.csv")
    
    df_movies = pd.read_csv(movies_path)
    df_links = pd.read_csv(links_path)
    
    # 合并 links 数据以获取 tmdbId
    df = pd.merge(df_movies, df_links, on='movieId', how='left')
    
    print(f"Found {len(df)} movies. Starting import...")
    
    count = 0
    for _, row in df.iterrows():
        movie_id = row['movieId']
        title = row['title']
        genres = row['genres'].replace('|', ' / ')
        tmdb_id = row['tmdbId']
        
        # 提取年份 "Toy Story (1995)" -> 1995
        try:
            release_year = title.strip()[-5:-1]
            if not release_year.isdigit():
                release_year = None
        except:
            release_year = None
            
        # 优化策略：如果电影已存在且有海报，则跳过
        try:
            existing_movie = Movie.objects.get(id=movie_id)
            if existing_movie.poster_url:
                print(f"Skipping {title} (already has poster)")
                count += 1
                if count % 100 == 0:
                    print(f"Processed {count} movies...")
                continue
        except Movie.DoesNotExist:
            pass

        movie, created = Movie.objects.get_or_create(
            id=movie_id,
            defaults={
                'title': title,
                'genres': genres,
                'release_year': release_year,
                'imdb_id': str(row['imdbId'])
            }
        )
        
        # 如果没有海报，尝试获取
        if not movie.poster_url:
            if TMDB_API_KEY:
                poster_url, overview = fetch_tmdb_info(tmdb_id)
                if poster_url:
                    movie.poster_url = poster_url
                    movie.overview = overview
                    movie.save()
                    # print(f"Updated metadata for: {title}")
                time.sleep(0.2)
        
        count += 1
        if count % 100 == 0:
            print(f"Processed {count} movies...")
            
    print("Movies import finished.")

def import_ratings():
    ratings_path = os.path.join(DOWNLOAD_DIR, "ml-latest-small", "ratings.csv")
    df_ratings = pd.read_csv(ratings_path)
    
    print(f"Found {len(df_ratings)} ratings. Starting import...")
    
    # 批量创建用户 (如果不存在)
    user_ids = df_ratings['userId'].unique()
    existing_users = UserProfile.objects.filter(id__in=user_ids).values_list('id', flat=True)
    new_users = []
    for uid in user_ids:
        if uid not in existing_users:
            new_users.append(UserProfile(id=uid, username=f"user_{uid}"))
    
    if new_users:
        UserProfile.objects.bulk_create(new_users, batch_size=1000)
        print(f"Created {len(new_users)} new users.")
    
    # 批量创建评分
    ratings_to_create = []
    # 为了演示速度，只导入前 10000 条评分
    for _, row in df_ratings.head(10000).iterrows():
        ratings_to_create.append(Rating(
            user_id=row['userId'],
            movie_id=row['movieId'],
            score=row['rating']
        ))
        
    Rating.objects.bulk_create(ratings_to_create, batch_size=1000, ignore_conflicts=True)
    print(f"Imported {len(ratings_to_create)} ratings.")

    # 更新电影平均分
    print("Updating average ratings...")
    for movie in Movie.objects.filter(ratings__isnull=False).distinct():
        avg = movie.ratings.aggregate(Avg('score'))['score__avg'] # Fix: use Avg
        movie.avg_rating = avg
        movie.save()

if __name__ == "__main__":
    download_and_extract()
    import_movies()
    import_ratings()
