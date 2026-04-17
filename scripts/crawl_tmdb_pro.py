import os
import sys
import django
import requests
import time
from datetime import datetime
import json

# 设置 Django 环境
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'movie_recommender.settings')
django.setup()

from movies.models import Movie, Rating, MovieFeature
from users.models import Watchlist

# 配置
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
TMDB_BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p/original" # Get High Quality
TARGET_COUNT = 3000
START_YEAR = 2000

from django.db import connection

if not TMDB_API_KEY:
    raise RuntimeError("TMDB_API_KEY 未设置，请先配置环境变量后再运行该脚本。")

# ...

def clear_legacy_data():
    print("WARNING: This will delete ALL existing Movies and Ratings!")
    confirm = 'yes'
    if confirm == 'yes':
        # Delete related models first
        print("Deleting Ratings...")
        Rating.objects.all().delete()
        print("Deleting MovieFeatures...")
        MovieFeature.objects.all().delete()
        print("Deleting Watchlists...")
        Watchlist.objects.all().delete()
        
        # Force delete zombie table movies_viewinghistory if exists
        try:
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM movies_viewinghistory")
                print("Zombie table movies_viewinghistory cleared.")
        except Exception as e:
            print(f"Note: movies_viewinghistory cleanup skipped ({e})")

        print("Deleting Movies...")
        Movie.objects.all().delete()
        print("Legacy data cleared.")
    else:
        print("Operation cancelled.")
        sys.exit()

def fetch_movies():
    # Use DB count as the source of truth
    current_count = Movie.objects.count()
    print(f"Current DB count: {current_count}. Target: {TARGET_COUNT}")
    
    page = 1
    # Skip pages if we already have a lot of data to speed up resume
    # Rough estimate: 20 items per page
    if current_count > 200:
        page = (current_count // 20) - 5 # Start a bit earlier to fill gaps
        if page < 1: page = 1
        print(f"Resuming from page {page}...")

    discovery_url = f"{TMDB_BASE_URL}/discover/movie"
    
    while Movie.objects.count() < TARGET_COUNT:
        print(f"Fetching discovery page {page}... (DB: {Movie.objects.count()})")
        try:
            params = {
                'api_key': TMDB_API_KEY,
                'language': 'zh-CN',
                'sort_by': 'primary_release_date.desc',
                'primary_release_date.gte': '2000-01-01',
                'vote_count.gte': 50, # Filter out junk
                'page': page
            }
            res = requests.get(discovery_url, params=params, timeout=10)
            if res.status_code != 200:
                print(f"Failed to fetch discovery page {page}: {res.status_code}")
                break
                
            results = res.json().get('results', [])
            if not results:
                break
                
            for item in results:
                if Movie.objects.count() >= TARGET_COUNT:
                    break
                    
                tmdb_id = item['id']
                
                # Check if exists
                if Movie.objects.filter(tmdb_id=tmdb_id).exists():
                    # print(f"Skipping existing movie: {item['title']}")
                    continue
                
                process_movie_detail(tmdb_id)
                # Check count again after processing
                if Movie.objects.count() >= TARGET_COUNT:
                    break
                
            page += 1
            time.sleep(0.5)
            
        except Exception as e:
            print(f"Error in discovery loop: {e}")
            time.sleep(2)

def process_movie_detail(tmdb_id):
    try:
        # Append all extra info in one call
        url = f"{TMDB_BASE_URL}/movie/{tmdb_id}"
        params = {
            'api_key': TMDB_API_KEY,
            'language': 'zh-CN',
            'append_to_response': 'credits,videos,images,keywords,external_ids'
        }
        res = requests.get(url, params=params, timeout=10)
        if res.status_code != 200:
            print(f"Failed to fetch details for {tmdb_id}")
            return

        data = res.json()
        
        # 1. Basic Info
        title = data.get('title')
        original_title = data.get('original_title')
        overview = data.get('overview')
        if not overview: # Fallback to English overview
             en_url = f"{TMDB_BASE_URL}/movie/{tmdb_id}?api_key={TMDB_API_KEY}&language=en-US"
             en_res = requests.get(en_url, timeout=5)
             if en_res.status_code == 200:
                 overview = en_res.json().get('overview')

        release_date = data.get('release_date')
        release_year = release_date[:4] if release_date else None
        
        poster_path = data.get('poster_path')
        poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None
        
        vote_average = data.get('vote_average', 0)
        avg_rating = round(vote_average / 2, 1) # 10 -> 5 scale
        vote_count = data.get('vote_count', 0)
        
        imdb_id = data.get('external_ids', {}).get('imdb_id')
        
        genres = " / ".join([g['name'] for g in data.get('genres', [])])
        
        status = data.get('status')
        original_language = data.get('original_language')
        runtime = data.get('runtime')
        budget = data.get('budget')
        revenue = data.get('revenue')
        
        # 2. Rich Data Processing
        
        # Keywords
        keywords = [k['name'] for k in data.get('keywords', {}).get('keywords', [])]
        
        # Cast (Top 10)
        cast = []
        for c in data.get('credits', {}).get('cast', [])[:10]:
            cast.append({
                'name': c['name'],
                'role': c['character'],
                'avatar': f"https://image.tmdb.org/t/p/w185{c['profile_path']}" if c['profile_path'] else None
            })
            
        # Crew (Director & Writer)
        crew = []
        for c in data.get('credits', {}).get('crew', []):
            if c['job'] in ['Director', 'Writer', 'Screenplay']:
                crew.append({
                    'name': c['name'],
                    'job': c['job']
                })
        
        # Videos (Trailers only)
        videos = []
        for v in data.get('videos', {}).get('results', []):
            if v['site'] == 'YouTube' and v['type'] == 'Trailer':
                videos.append({
                    'name': v['name'],
                    'key': v['key'],
                    'site': 'YouTube'
                })
                
        # Images (Backdrops - Top 5)
        images = []
        for i in data.get('images', {}).get('backdrops', [])[:5]:
             images.append({
                 'file_path': f"https://image.tmdb.org/t/p/original{i['file_path']}"
             })
             
        # Reviews (Top 5) - Separate request
        reviews = []
        try:
            reviews_url = f"{TMDB_BASE_URL}/movie/{tmdb_id}/reviews"
            # No language param to get default/all reviews (usually English)
            reviews_params = {'api_key': TMDB_API_KEY, 'page': 1} 
            rev_res = requests.get(reviews_url, params=reviews_params, timeout=5)
            if rev_res.status_code == 200:
                rev_data = rev_res.json()
                for r in rev_data.get('results', [])[:5]:
                    reviews.append({
                        'author': r['author'],
                        'content': r['content'],
                        'created_at': r['created_at']
                    })
        except Exception as e:
            print(f"Error fetching reviews for {tmdb_id}: {e}")

        # Save to DB
        Movie.objects.create(
            title=title,
            original_title=original_title,
            tmdb_id=tmdb_id,
            imdb_id=imdb_id,
            genres=genres,
            release_date=release_date if release_date else None,
            release_year=release_year,
            poster_url=poster_url,
            avg_rating=avg_rating,
            vote_count=vote_count,
            overview=overview,
            status=status,
            original_language=original_language,
            runtime=runtime,
            budget=budget,
            revenue=revenue,
            keywords=keywords,
            cast=cast,
            crew=crew,
            videos=videos,
            images=images,
            reviews=reviews
        )
        print(f"Saved: {title} ({release_year})")
        
    except Exception as e:
        print(f"Error processing {tmdb_id}: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == '--clean':
        clear_legacy_data()
    
    print(f"Starting crawl for {TARGET_COUNT} movies from {START_YEAR}...")
    fetch_movies()
    print("Done!")
