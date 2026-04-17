import os
import sys
import django
import requests
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 设置 Django 环境
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'movie_recommender.settings')
django.setup()

from movies.models import Movie
from django.db import connection

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
TMDB_BASE_URL = "https://api.themoviedb.org/3"

# Thread-safe counter
counter = 0
counter_lock = threading.Lock()
total_movies = 0

if not TMDB_API_KEY:
    raise RuntimeError("TMDB_API_KEY 未设置，请先配置环境变量后再运行该脚本。")

def get_session():
    session = requests.Session()
    retry = Retry(
        total=3,
        read=3,
        connect=3,
        backoff_factor=0.5,
        status_forcelist=[500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session

def fetch_and_update_review(movie_tmdb_id):
    global counter
    session = get_session()
    
    try:
        # Rate limiting sleep - increase to 1s for proxy stability
        time.sleep(1.0) 
        
        url = f"{TMDB_BASE_URL}/movie/{movie_tmdb_id}/reviews"
        params = {
            'api_key': TMDB_API_KEY,
            'page': 1
            # No language param -> get all languages
        }
        
        # Increase timeout to 30s
        res = session.get(url, params=params, timeout=30)
        
        if res.status_code == 200:
            data = res.json()
            results = data.get('results', [])
            
            # Get movie object inside thread (fresh DB connection)
            try:
                movie = Movie.objects.get(tmdb_id=movie_tmdb_id)
            except Movie.DoesNotExist:
                return

            if results:
                reviews = []
                for r in results[:5]: # Top 5
                    reviews.append({
                        'author': r['author'],
                        'content': r['content'],
                        'created_at': r['created_at']
                    })
                
                movie.reviews = reviews
                movie.save(update_fields=['reviews'])
                
                with counter_lock:
                    counter += 1
                    print(f"[{counter}/{total_movies}] Updated: {movie.title} (Found {len(results)})")
            else:
                with counter_lock:
                    counter += 1
                    # print(f"[{counter}/{total_movies}] No reviews: {movie.title}")
        else:
            print(f"Failed fetch {movie_tmdb_id}: {res.status_code}")
            
    except Exception as e:
        # Suppress verbose errors, just print simple ID
        print(f"Error {movie_tmdb_id}: {str(e)[:50]}...")
    finally:
        session.close()
        # Close DB connection for this thread
        connection.close()

def update_reviews():
    global total_movies
    
    print("Fetching movies with missing reviews...")
    all_movies = Movie.objects.all()
    target_movies = [m for m in all_movies if not m.reviews]
    
    total_movies = len(target_movies)
    # Increase workers to 2 as requested
    max_workers = 2
    print(f"Found {total_movies} movies to process. Starting ThreadPool ({max_workers} workers)...")
    
    movie_ids = [m.tmdb_id for m in target_movies]
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(fetch_and_update_review, mid) for mid in movie_ids]
        
        for future in as_completed(futures):
            pass
            
    print("All done!")

if __name__ == "__main__":
    update_reviews()
