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
    模拟模型训练接口
    """
    if request.method == 'POST':
        try:
            # 模拟训练过程
            time.sleep(2) # 模拟耗时
            
            # 模拟生成的指标
            new_rmse = round(random.uniform(0.8, 0.95), 4)
            new_mae = round(random.uniform(0.6, 0.75), 4)
            
            return JsonResponse({
                'status': 'success',
                'message': '模型训练完成',
                'metrics': {
                    'rmse': new_rmse,
                    'mae': new_mae,
                    'last_trained': time.strftime('%Y-%m-%d %H:%M:%S')
                }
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
    # 由于 genres 是字符串 "Action / Sci-Fi"，需要处理
    # 这里简单统计包含某类型的电影数量 (Top 8)
    # 注意：新的爬虫脚本 genres 字段格式为 "Action / Adventure" (带空格)
    # 更正：TMDB 中文接口返回的 Genres 是中文！如 "动作 / 冒险"
    all_genres = [
        '动作', '冒险', '动画', '喜剧', '犯罪', 
        '纪录片', '剧情', '奇幻', '恐怖', '科幻', '惊悚', '爱情'
    ]
    # 类型中文映射 (这里 key 就是中文了)
    genre_map = {
        '动作': '动作', '冒险': '冒险', '动画': '动画', 
        '喜剧': '喜剧', '犯罪': '犯罪', '纪录片': '纪录片', 
        '剧情': '剧情', '奇幻': '奇幻', '恐怖': '恐怖', 
        '科幻': '科幻', '惊悚': '惊悚', '爱情': '爱情'
    }
    
    genre_data = []
    for genre in all_genres:
        # 使用 icontains 忽略大小写
        count = Movie.objects.filter(genres__icontains=genre).count()
        genre_data.append({'name': genre, 'value': count})
    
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
    # 假设 keywords 存储的是列表 ["kw1", "kw2"]
    # 统计所有电影的关键词频率
    keyword_counter = {}
    # 为了性能，只取前 200 部热门电影
    for m in Movie.objects.all().order_by('-avg_rating')[:200]:
        if m.keywords:
            for k in m.keywords:
                keyword_counter[k] = keyword_counter.get(k, 0) + 1
    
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
