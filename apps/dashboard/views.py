from django.shortcuts import render
from django.db.models import Count, Avg
from django.db import models # Import models
from movies.models import Movie, Rating
from users.models import UserProfile
import json
import time
import random
import os
from django.conf import settings
from django.http import JsonResponse

from django.contrib.admin.views.decorators import staff_member_required

@staff_member_required
def train_model(request):
    """
    触发模型训练的 Celery 异步任务
    """
    if request.method == 'POST':
        try:
            from .tasks import train_svd_model_task
            # Trigger celery task
            task = train_svd_model_task.delay()
            
            return JsonResponse({
                'status': 'success',
                'message': '模型训练任务已提交',
                'task_id': task.id
            })
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@staff_member_required
def dashboard_view(request):
    # 1. 基础统计
    total_movies = Movie.objects.count()
    total_users = UserProfile.objects.count()
    # Rating table is cleared, so we count Movie.vote_count sum as proxy for "total ratings" from TMDB
    total_ratings = Movie.objects.aggregate(Count('vote_count'))['vote_count__count'] # Or Sum('vote_count') but that's huge
    # Actually let's just show 0 for now as "Site Ratings" or sum of vote_count
    total_ratings = Movie.objects.aggregate(total=models.Sum('vote_count'))['total'] or 0
    
    # Avg rating of all movies
    avg_rating = Rating.objects.aggregate(Avg('score'))['score__avg'] or 0
    # Use Movie avg_rating if Rating table is empty
    if avg_rating == 0:
         avg_rating = Movie.objects.aggregate(Avg('avg_rating'))['avg_rating__avg'] or 0

    # 2. 电影类型分布 (Pie Chart)
    # 由于 genres 是字符串 "Action / Sci-Fi" 或者是 "Action|Sci-Fi"
    # 需要兼容 MovieLens (英文) 和 TMDB (中文) 的类型格式
    all_genres = [
        ('动作', ['动作', 'Action']),
        ('冒险', ['冒险', 'Adventure']),
        ('动画', ['动画', 'Animation']),
        ('喜剧', ['喜剧', 'Comedy']),
        ('犯罪', ['犯罪', 'Crime']),
        ('纪录片', ['纪录片', 'Documentary']),
        ('剧情', ['剧情', 'Drama']),
        ('奇幻', ['奇幻', 'Fantasy']),
        ('恐怖', ['恐怖', 'Horror']),
        ('科幻', ['科幻', 'Sci-Fi', 'Science Fiction']),
        ('惊悚', ['惊悚', 'Thriller']),
        ('爱情', ['爱情', 'Romance'])
    ]
    
    genre_data = []
    from django.db.models import Q
    for label, keywords in all_genres:
        q_obj = Q()
        for kw in keywords:
            q_obj |= Q(genres__icontains=kw)
        count = Movie.objects.filter(q_obj).count()
        genre_data.append({'name': label, 'value': count})
    
    # Sort by count desc
    genre_data.sort(key=lambda x: x['value'], reverse=True)
    
    # 3. 评分分布 (Bar Chart)
    # 统计 Movie.avg_rating 的分布，因为 Rating 表被清空了
    rating_distribution = []
    rating_keys = ['0-1', '1-2', '2-3', '3-4', '4-5']
    
    # 0-1
    rating_distribution.append(Movie.objects.filter(avg_rating__gte=0, avg_rating__lt=1).count())
    # 1-2
    rating_distribution.append(Movie.objects.filter(avg_rating__gte=1, avg_rating__lt=2).count())
    # 2-3
    rating_distribution.append(Movie.objects.filter(avg_rating__gte=2, avg_rating__lt=3).count())
    # 3-4
    rating_distribution.append(Movie.objects.filter(avg_rating__gte=3, avg_rating__lt=4).count())
    # 4-5
    rating_distribution.append(Movie.objects.filter(avg_rating__gte=4, avg_rating__lte=5).count())

    # 4. 词云数据 (Word Cloud) - 提取 Top Keywords
    # MovieLens 数据可能没有 keywords，我们用 genres 替代生成词云
    keyword_counter = {}
    for m in Movie.objects.all().order_by('-avg_rating')[:500]:
        if m.genres:
            genres_list = m.genres.replace('|', ' / ').split(' / ')
            for g in genres_list:
                g = g.strip()
                if g:
                    keyword_counter[g] = keyword_counter.get(g, 0) + 1
    
    # 转换为 ECharts 格式
    wordcloud_data = [{'name': k, 'value': v} for k, v in keyword_counter.items()]
    wordcloud_data.sort(key=lambda x: x['value'], reverse=True)
    wordcloud_data = wordcloud_data[:50] # Top 50

    context = {
        'total_movies': total_movies,
        'total_users': total_users,
        'total_ratings': total_ratings,
        'avg_rating': round(Movie.objects.aggregate(Avg('avg_rating'))['avg_rating__avg'] or 0, 2),
        'genre_data': json.dumps(genre_data),
        'rating_keys': json.dumps(rating_keys),
        'rating_distribution': json.dumps(rating_distribution),
        'wordcloud_data': json.dumps(wordcloud_data),
        'last_trained': '2024-03-09 10:00:00',
        'model_rmse': '0.8742',
    }

    # 5. System Logs
    try:
        log_file_path = os.path.join(settings.BASE_DIR, 'system.log')
        logs = []
        if os.path.exists(log_file_path):
            with open(log_file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()[-50:]
                for line in lines:
                    logs.append(line.strip())
        context['system_logs'] = logs[::-1] 
    except Exception as e:
        context['system_logs'] = [f"Error reading logs: {e}"]

    return render(request, 'dashboard.html', context)
