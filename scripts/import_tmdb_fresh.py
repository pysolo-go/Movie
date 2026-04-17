import os
import sys
import django
import requests
import time
from datetime import datetime

# 设置 Django 环境
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'movie_recommender.settings')
django.setup()

from movies.models import Movie

# 配置
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
TMDB_BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

def fetch_tmdb_data(endpoint, pages=3):
    if not TMDB_API_KEY:
        raise RuntimeError("TMDB_API_KEY 未设置，请先配置环境变量后再运行该脚本。")

    print(f"Fetching {endpoint} (Top {pages} pages)...")
    movies_to_process = []
    
    for page in range(1, pages + 1):
        try:
            url = f"{TMDB_BASE_URL}/{endpoint}?api_key={TMDB_API_KEY}&language=zh-CN&page={page}"
            res = requests.get(url, timeout=10)
            if res.status_code == 200:
                results = res.json().get('results', [])
                movies_to_process.extend(results)
                print(f"  Page {page}: Found {len(results)} movies")
            else:
                print(f"  Failed to fetch page {page}: {res.status_code}")
        except Exception as e:
            print(f"  Error fetching page {page}: {e}")
        time.sleep(0.5)
        
    return movies_to_process

def process_and_save_movies(movies_list):
    print(f"Processing {len(movies_list)} movies...")
    new_count = 0
    updated_count = 0
    
    for item in movies_list:
        tmdb_id = item.get('id')
        title = item.get('title')
        
        # 1. 获取详细信息 (为了 IMDb ID 和 Genres)
        try:
            detail_url = f"{TMDB_BASE_URL}/movie/{tmdb_id}?api_key={TMDB_API_KEY}&language=zh-CN"
            detail_res = requests.get(detail_url, timeout=5)
            if detail_res.status_code != 200:
                print(f"  Skipping {title} (Details fetch failed)")
                continue
            
            details = detail_res.json()
            imdb_id = details.get('imdb_id')
            
            # 如果没有中文简介，尝试获取英文
            overview = details.get('overview')
            if not overview:
                en_url = f"{TMDB_BASE_URL}/movie/{tmdb_id}?api_key={TMDB_API_KEY}&language=en-US"
                en_res = requests.get(en_url, timeout=5)
                if en_res.status_code == 200:
                    overview = en_res.json().get('overview')

            # 构建字段
            release_date = details.get('release_date', '')
            release_year = release_date[:4] if release_date else None
            
            genres_list = [g['name'] for g in details.get('genres', [])]
            genres_str = " / ".join(genres_list)
            
            poster_path = details.get('poster_path')
            poster_url = f"{IMAGE_BASE_URL}{poster_path}" if poster_path else None
            
            vote_average = details.get('vote_average', 0)
            avg_rating = round(vote_average / 2, 1) # 转换 10分制 -> 5分制
            
            # 2. 查重与保存
            # 优先通过 TMDB ID 查找
            movie = None
            try:
                movie = Movie.objects.get(tmdb_id=tmdb_id)
            except Movie.DoesNotExist:
                # 其次通过 IMDb ID 查找
                if imdb_id:
                    try:
                        movie = Movie.objects.get(imdb_id=imdb_id)
                        # 如果找到了，补全 tmdb_id
                        movie.tmdb_id = tmdb_id
                        movie.save()
                    except Movie.DoesNotExist:
                        pass
            
            if movie:
                # 更新现有电影信息 (如评分、海报)
                if not movie.poster_url and poster_url:
                    movie.poster_url = poster_url
                movie.avg_rating = avg_rating # 更新为最新评分
                movie.overview = overview
                movie.save()
                updated_count += 1
                # print(f"  Updated: {title}")
            else:
                # 创建新电影
                Movie.objects.create(
                    title=title,
                    tmdb_id=tmdb_id,
                    imdb_id=imdb_id,
                    genres=genres_str,
                    release_year=release_year,
                    poster_url=poster_url,
                    avg_rating=avg_rating,
                    overview=overview
                )
                new_count += 1
                print(f"  Created: {title} ({release_year})")
                
        except Exception as e:
            print(f"  Error processing {title}: {e}")
            
        time.sleep(0.2) # Rate limit
        
    print(f"Done! Created {new_count} new movies, Updated {updated_count} existing movies.")

if __name__ == "__main__":
    # 1. 获取正在热映 (Fresh Blood!)
    print("=== Fetching Now Playing ===")
    now_playing = fetch_tmdb_data('movie/now_playing', pages=3) # Top 60
    process_and_save_movies(now_playing)
    
    # 2. 获取热门电影 (Popular)
    print("\n=== Fetching Popular ===")
    popular = fetch_tmdb_data('movie/popular', pages=3) # Top 60
    process_and_save_movies(popular)
