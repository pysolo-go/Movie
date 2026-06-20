from django.shortcuts import render, get_object_or_404
from .models import Movie, Rating, MovieFeature, Comment
from users.models import UserProfile # Import UserProfile
import random
import os
import pickle
from django.conf import settings
from django.core.cache import cache
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Avg, Q

import logging
logger = logging.getLogger('movies')

@require_POST
def add_comment(request, movie_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': '请先登录'}, status=403)
        
    content = request.POST.get('content', '').strip()
    if not content:
        return JsonResponse({'status': 'error', 'message': '评论内容不能为空'}, status=400)
        
    movie = get_object_or_404(Movie, pk=movie_id)
    
    comment = Comment.objects.create(
        user=request.user,
        movie=movie,
        content=content,
        sentiment_score=0.5,
        sentiment_label='neutral'
    )
    
    # Trigger Celery task for async sentiment analysis
    from .tasks import analyze_comment_sentiment
    analyze_comment_sentiment.delay(comment.id)
    
    logger.info(f"User {request.user.username} commented on movie {movie.title} (ID: {movie.id}). Sentiment analysis queued.")
    
    return JsonResponse({
        'status': 'success',
        'comment': {
            'author': request.user.username,
            'content': comment.content,
            'created_at': comment.created_at.strftime('%Y-%m-%d'),
            'sentiment_label': 'neutral',
            'sentiment_score': 0.5
        }
    })

@require_POST
def add_rating(request, movie_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': '请先登录'}, status=403)
        
    try:
        score_val = float(request.POST.get('score', 0))
        mood_val = request.POST.get('mood', '')
        
        # Validate score range (0-10)
        if not (0 <= score_val <= 10):
            return JsonResponse({'status': 'error', 'message': '评分必须在0-10之间'}, status=400)

        is_toggle = request.POST.get('toggle', 'false') == 'true'
        movie = get_object_or_404(Movie, pk=movie_id)

        if is_toggle:
            existing_rating = Rating.objects.filter(user=request.user, movie=movie).first()
            if existing_rating and existing_rating.score >= 8:
                existing_rating.delete()
                # Update avg rating
                new_avg = movie.ratings.aggregate(Avg('score'))['score__avg']
                movie.avg_rating = round(new_avg, 1) if new_avg else 0
                movie.save(update_fields=['avg_rating'])
                
                # Clear cache
                from django.core.cache import cache
                cache.delete(f'svd_rec_user_{request.user.id}')
                
                return JsonResponse({'status': 'success', 'action': 'removed', 'message': '已取消喜欢'})

        # Update or Create rating
        rating, created = Rating.objects.update_or_create(
            user=request.user,
            movie=movie,
            defaults={
                'score': score_val,
                'mood': mood_val
            }
        )
        
        logger.info(f"User {request.user.username} rated movie {movie.title} (ID: {movie.id}): {score_val}/10. Mood: {mood_val}")
        
        # Trigger async task to update movie avg rating or do it here
        # Simple avg update:
        new_avg = movie.ratings.aggregate(Avg('score'))['score__avg']
        movie.avg_rating = round(new_avg, 1) if new_avg else 0
        movie.save(update_fields=['avg_rating'])
        
        # Clear the recommendation cache for this user since their rating history changed
        from django.core.cache import cache
        cache_key = f'svd_rec_user_{request.user.id}'
        cache.delete(cache_key)
        
        return JsonResponse({
            'status': 'success',
            'action': 'added',
            'new_avg': movie.avg_rating
        })
        
    except ValueError:
        return JsonResponse({'status': 'error', 'message': '无效的评分数值'}, status=400)
    except Exception as e:
        logger.error(f"Error adding rating: {e}")
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

import numpy as np

# 加载 SVD 模型 (如果存在)
SVD_MODEL_PATH = os.path.join(settings.BASE_DIR, 'apps', 'engine', 'models', 'svd_model.pkl')
svd_model = None
if os.path.exists(SVD_MODEL_PATH):
    try:
        with open(SVD_MODEL_PATH, 'rb') as f:
            svd_model = pickle.load(f)
        print("SVD Model loaded successfully.")
    except Exception as e:
        print(f"Failed to load SVD Model: {e}")

def get_similar_movies_vector(target_movie, limit=6):
    """
    基于 TF-IDF/BERT 向量计算相似电影 (如果无向量，兜底使用 Genre 匹配)
    """
    try:
        # 0. 尝试从缓存获取 (临时禁用)
        cache_key = f'similar_movies_{target_movie.id}'
        # cached_result = cache.get(cache_key)
        cached_result = None
        if cached_result:
            return cached_result[:limit]

        result = []
        
        # 1. 优先尝试向量匹配
        if hasattr(target_movie, 'feature') and target_movie.feature.bert_vector:
            target_vector = pickle.loads(target_movie.feature.bert_vector)
            candidates = MovieFeature.objects.exclude(movie_id=target_movie.id).filter(bert_vector__isnull=False).select_related('movie')
            
            scores = []
            for feat in candidates:
                candidate_vector = pickle.loads(feat.bert_vector)
                score = np.dot(target_vector, candidate_vector)
                scores.append((feat.movie, score))
            
            scores.sort(key=lambda x: x[1], reverse=True)
            result = scores[:limit]

        # 2. 如果向量匹配结果不足，使用 Genre 兜底 (Content-Based)
        if len(result) < limit:
            # 提取第一个主要类型
            main_genre = target_movie.genres.split(' / ')[0] if target_movie.genres else ''
            if main_genre:
                # 排除自身，且排除已经在向量结果里的电影
                exclude_ids = [target_movie.id] + [r[0].id for r in result]
                
                # 找同类型的热门电影
                genre_sims = Movie.objects.filter(genres__contains=main_genre).exclude(id__in=exclude_ids).order_by('-avg_rating')[:limit-len(result)]
                
                for m in genre_sims:
                    # 模拟一个相似度分数 (0.5 - 0.8)
                    fake_score = random.uniform(0.5, 0.8)
                    result.append((m, fake_score))

        # 4. 存入缓存 (24小时)
        if result:
            cache.set(cache_key, result, 60 * 60 * 24)
        
        return result
        
    except Exception as e:
        print(f"Error calculating similarity: {e}")
        return []

def process_movies(queryset, add_score=False):
    movies = list(queryset)
    # 一些真实的精美电影海报，用于没有海报时的随机展示
    fallback_posters = [
        "https://image.tmdb.org/t/p/w500/qJ2tW6WMUDux911r6m7haRef0WH.jpg", # The Dark Knight
        "https://image.tmdb.org/t/p/w500/gEU2QniE6E77NI6lCU6MvrIdlsR.jpg", # Forrest Gump
        "https://image.tmdb.org/t/p/w500/bptfVGEQuv6vDTIMVCHjJ9Dz8PX.jpg", # Inception
        "https://image.tmdb.org/t/p/w500/rCzpDGLbOoPwLjy3OAm5OUWqhX.jpg",  # Lord of the Rings
        "https://image.tmdb.org/t/p/w500/8VG8fDNiy50H4FedGwdSVUPoaJe.jpg", # Interstellar
        "https://image.tmdb.org/t/p/w500/q6y0Go1tsGEsmtFryDOJo3dENHA.jpg", # The Shawshank Redemption
        "https://image.tmdb.org/t/p/w500/7IiTTgloJzvGI1TAYymCfbfl3vT.jpg", # Parasite
        "https://image.tmdb.org/t/p/w500/3bhkrj58Vtu7enYsRolD1fZdja1.jpg", # The Godfather
        "https://image.tmdb.org/t/p/w500/arw2vcBveWOVZr6pxd9XTd1TdQa.jpg", # Forrest Gump
        "https://image.tmdb.org/t/p/w500/velWPhVMQeIcbLWEFiUjv9HQ8B0.jpg", # Spider-Man
    ]
    for m in movies:
        if not m.poster_url:
            # Fallback poster using title initials or random beautiful posters
            m.poster_url = random.choice(fallback_posters)
        if add_score and not hasattr(m, 'score'):
             m.score = random.randint(75, 98) # Default random score
             m.match_score = m.score
    return movies

def index(request):
    # 获取热门电影（按评分排序）
    # 优化：排除用户已经看过的电影，避免"打分后出现在热门推荐"的情况
    top_movies_qs = Movie.objects.all().order_by('-avg_rating')
    
    watched_ids = []
    if request.user.is_authenticated:
        watched_ids = list(Rating.objects.filter(user=request.user).values_list('movie_id', flat=True))
    
    # 热门推荐排除已看
    hot_movies_list = top_movies_qs.exclude(id__in=watched_ids)[:12]
    hot_movies = process_movies(hot_movies_list)
    
    # 动作片
    action_movies = process_movies(Movie.objects.filter(Q(genres__icontains='动作') | Q(genres__icontains='Action')).exclude(id__in=watched_ids).order_by('-avg_rating')[:12])
    
    # 科幻片
    scifi_movies = process_movies(Movie.objects.filter(Q(genres__icontains='科幻') | Q(genres__icontains='Sci-Fi')).exclude(id__in=watched_ids).order_by('-avg_rating')[:12])
    
    # 猜你喜欢 (SVD 算法推荐)
    recommended_movies = []
    if request.user.is_authenticated:
        # 0. 尝试从缓存获取 (临时禁用以确保展示最新逻辑)
        cache_key = f'svd_rec_user_{request.user.id}'
        # cached_rec = cache.get(cache_key)
        cached_rec = None
        
        if cached_rec:
            recommended_movies = cached_rec
        else:
            # 获取用户未看过的电影
            # watched_movie_ids = Rating.objects.filter(user=request.user).values_list('movie_id', flat=True)
            watched_movie_ids = watched_ids # Reuse
            
            # 从热门电影中筛选未看过的 (为了性能，先选前 50 部进行预测，原为 200)
            candidates = top_movies_qs.exclude(id__in=watched_movie_ids)[:50]
            
            predictions = []
            # 判断是否为冷启动用户（无评分记录）
            is_cold_start = not Rating.objects.filter(user=request.user).exists()
            
            if is_cold_start:
                # 尝试获取用户偏好
                preferences = request.user.preferences
                if preferences:
                        # 基于偏好标签的规则推荐
                        genre_map = {
                            'Action': '动作',
                            'Comedy': '喜剧',
                            'Sci-Fi': '科幻',
                            'Romance': '爱情',
                            'Thriller': '惊悚',
                            'Animation': '动画',
                            'Crime': '犯罪',
                            'Adventure': '冒险'
                        }
                        
                        q_obj = Q()
                        for genre_id in preferences:
                            cn_genre = genre_map.get(genre_id, genre_id)
                            q_obj |= Q(genres__contains=cn_genre)
                            q_obj |= Q(genres__contains=genre_id)
                        
                        # 从偏好类型中选高分电影
                        genre_candidates = Movie.objects.filter(q_obj).exclude(id__in=watched_movie_ids).order_by('-avg_rating')[:50]
                        if genre_candidates.exists():
                            temp_rec = list(genre_candidates)
                            random.shuffle(temp_rec) # 随机打散增加多样性
                            recommended_movies = process_movies(temp_rec[:12], add_score=True)
                            for m in recommended_movies:
                                m.rec_reason = "冷启动偏好推荐"
                            # 存入缓存
                        cache.set(cache_key, recommended_movies, 60 * 60)

            # 如果不是冷启动，或者基于偏好推荐失败，则使用 SVD
            if not recommended_movies and not is_cold_start:
                # 1. Real-time Content-Based Boost (基于最近高分评价的实时推荐)
                # 获取用户最近好评的最多4部电影 (评分>5，即大于50分)
                recent_high_ratings = Rating.objects.filter(user=request.user, score__gt=5).select_related('movie').order_by('-created_at')[:4]
                boost_candidates = []
                
                # We need to guarantee EXACTLY 2 recommendations per rated movie, up to max 8
                for rating in recent_high_ratings:
                    # Fetch more candidates to ensure we can find 2 un-watched ones
                    sim_movies = get_similar_movies_vector(rating.movie, limit=30)
                    boost_ids = {b.id for b in boost_candidates}
                    
                    added_for_this_movie = 0
                    for m, score in sim_movies:
                        if added_for_this_movie >= 2:
                            break
                        if m.id not in watched_movie_ids and m.id not in boost_ids and m.id != rating.movie.id:
                             m.score = int(score * 100)
                             m.match_score = m.score
                             m.rec_reason = "Liked " + rating.movie.title
                             boost_candidates.append(m)
                             boost_ids.add(m.id)
                             added_for_this_movie += 1
                
                # Ensure absolute max of 8 boost candidates
                boost_candidates = boost_candidates[:8]
                
                # 2. SVD Prediction (协同过滤)
                svd_candidates = []
                if svd_model:
                    for movie in candidates:
                        pred = svd_model.predict(uid=request.user.id, iid=movie.id)
                        svd_candidates.append((movie, pred.est))
                else:
                    for movie in list(candidates)[:50]:
                        svd_candidates.append((movie, random.uniform(3.5, 4.8)))
                
                svd_candidates.sort(key=lambda x: x[1], reverse=True)
                
                # 取前 4 部 SVD 结果 (严格限制为 4 个)
                svd_rec = []
                for movie, score in svd_candidates:
                    if len(svd_rec) >= 4:
                        break
                    # Ensure SVD doesn't duplicate Boost movies
                    if movie.id not in [b.id for b in boost_candidates] and movie.id not in watched_movie_ids:
                        movie.score = int(score / 5.0 * 100)
                        movie.match_score = movie.score
                        movie.rec_reason = "猜你喜欢 (SVD算法)"
                        svd_rec.append(movie)

                # 3. 混合推荐 (Boost 优先)
                final_rec = []
                existing_ids = set()
                
                # 先加 Boost
                for m in boost_candidates:
                    if m.id not in existing_ids:
                        final_rec.append(m)
                        existing_ids.add(m.id)
                
                # 再加 SVD
                for m in svd_rec:
                    if m.id not in existing_ids:
                        final_rec.append(m)
                        existing_ids.add(m.id)
                
                # 最后如果还不够 12 个，用热门电影兜底
                if len(final_rec) < 12:
                    fallback_count = 12 - len(final_rec)
                    fallback_movies = top_movies_qs.exclude(id__in=watched_movie_ids).exclude(id__in=existing_ids)[:fallback_count]
                    for m in fallback_movies:
                        m.rec_reason = "热门精选推荐"
                        m.score = random.randint(85, 95)
                        m.match_score = m.score
                        final_rec.append(m)
                        existing_ids.add(m.id)
                
                # IMPORTANT: Process movies first to handle poster urls
                recommended_movies = process_movies(final_rec[:12])
                
                # 存入缓存 (1小时)
                if recommended_movies:
                    cache.set(cache_key, recommended_movies, 60 * 60)
    
    if not recommended_movies:
        rec_list = list(top_movies_qs.exclude(id__in=watched_ids)[:50]) # Use exclude
        if not rec_list:
             rec_list = list(top_movies_qs[:50]) # Fallback if user watched all top 50
             
        random.shuffle(rec_list)
        recommended_movies = process_movies(rec_list[:10], add_score=True)
        # 兜底数据也加上推荐理由，避免空白
        for m in recommended_movies:
             m.rec_reason = "热门精选推荐"

    # Hero Banner 电影 (优先选有海报的高分电影，取前5部作为轮播)
    featured_movies = list(top_movies_qs.filter(poster_url__isnull=False)[:5])
    
    if not featured_movies and hot_movies:
        featured_movies = [hot_movies[0]]
    
    for fm in featured_movies:
        if not fm.poster_url:
             fm.poster_url = "https://placehold.co/1280x720/1a1a1a/FFFFFF?text=" + fm.title

    context = {
        'featured_movies': featured_movies,
        'hot_movies': hot_movies,
        'action_movies': action_movies,
        'scifi_movies': scifi_movies,
        'recommended_movies': recommended_movies,
    }
    return render(request, 'index.html', context)

def movie_detail(request, movie_id):
    movie = get_object_or_404(Movie, pk=movie_id)
    if not movie.poster_url:
        movie.poster_url = "https://placehold.co/300x450/2a2a2a/FFFFFF?text=" + movie.title.replace(' ', '+')[:20]

    # 相似推荐 (基于 TF-IDF/BERT 向量计算)
    # 优先使用向量相似度，如果没向量则回退到基于类型的简单推荐
    vector_similar = get_similar_movies_vector(movie)
    
    # 获取当前用户的评分 (如果已登录)
    user_rating = None
    is_liked = False
    in_watchlist = False
    if request.user.is_authenticated:
        user_rating = Rating.objects.filter(user=request.user, movie=movie).first()
        if user_rating and user_rating.score >= 8:
            is_liked = True
        
        from users.models import Watchlist
        in_watchlist = Watchlist.objects.filter(user=request.user, movie_id=movie.id).exists()
    
    if vector_similar:
        similar_movies = []
        for m, score in vector_similar:
            m.match_score = int(score * 100)
            if not m.poster_url:
                 m.poster_url = "https://placehold.co/300x450/2a2a2a/FFFFFF?text=" + m.title.replace(' ', '+')[:20]
            similar_movies.append(m)
    else:
        # Fallback: 基于类型简单的 Content-Based 推荐 Demo
        similar_qs = Movie.objects.filter(genres__icontains=movie.genres.split(' / ')[0]).exclude(id=movie.id).order_by('-avg_rating')[:6]
        similar_movies = process_movies(similar_qs, add_score=True)
    
    # Mock cast data removed, using real DB data
    # cast = [...] 

    context = {
        'movie': movie,
        # 'cast': cast, # Removed mock
        'similar_movies': similar_movies,
        'similar_qs': similar_movies, # Pass for fallback if template uses it
        'user_rating': user_rating,
        'is_liked': is_liked,
        'in_watchlist': in_watchlist,
    }
    return render(request, 'detail.html', context)

def movie_library(request):
    """
    电影库：展示所有电影，支持搜索和分页
    """
    query = request.GET.get('q')
    genre = request.GET.get('genre')
    
    movies_list = Movie.objects.all().order_by('-avg_rating')
    
    if query:
        # Pinyin Exact Match first if possible, or startswith
        if len(query) <= 2:
             # Short query: stricter matching (startswith)
             movies_list = Movie.objects.filter(
                Q(title__icontains=query) | 
                Q(initials_title__istartswith=query) | 
                Q(pinyin_title__istartswith=query) 
            ).order_by('-avg_rating')
        else:
             # Longer query: looser matching (contains)
             movies_list = Movie.objects.filter(
                Q(title__icontains=query) | 
                Q(genres__icontains=query) |
                Q(pinyin_title__contains=query) | 
                Q(initials_title__contains=query)
            ).order_by('-avg_rating')
    
    if genre:
        movies_list = movies_list.filter(genres__contains=genre)

    # 分页
    paginator = Paginator(movies_list, 24) 
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # 处理海报等
    processed_list = process_movies(page_obj.object_list)
    # Hack: 替换 page_obj 的 object_list 以便在模板中使用
    # 注意：Page 对象本身是不可变的，但在 Django 中 object_list 属性通常可以被覆盖（或者是我们直接传递处理后的列表）
    # 更安全的做法是传递 page_obj 和 movies 分开，或者创建一个自定义的上下文
    
    # 这里我们直接替换，Python允许这样做
    page_obj.object_list = processed_list

    context = {
        'page_obj': page_obj,
        'title': '电影库',
        'query': query,
        'genre': genre
    }
    return render(request, 'movie_list.html', context)

def latest_movies(request):
    """
    最新上映：按年份倒序
    """
    movies_list = Movie.objects.all().order_by('-release_year', '-avg_rating')
    
    paginator = Paginator(movies_list, 24)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    page_obj.object_list = process_movies(page_obj.object_list)
    
    context = {
        'page_obj': page_obj,
        'title': '最新上映'
    }
    return render(request, 'movie_list.html', context)

def algorithm_demo(request):
    context = {}
    return render(request, 'algorithm_demo_animation.html', context)
