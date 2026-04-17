from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import UserProfile
from django.contrib.auth.views import LoginView
from django.views.generic.edit import CreateView
from django.urls import reverse_lazy
from .forms import RegisterForm

from django.contrib.auth import login, get_user_model
from django.db import models # Import models for aggregation
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST
from .models import UserProfile, Watchlist
from django.contrib.sites.shortcuts import get_current_site
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.template.loader import render_to_string
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage

@login_required
@require_POST
def add_to_watchlist(request, movie_id):
    try:
        # Check if already in watchlist
        if Watchlist.objects.filter(user=request.user, movie_id=movie_id).exists():
            return JsonResponse({'status': 'error', 'message': '该电影已在片单中'})
        
        Watchlist.objects.create(user=request.user, movie_id=movie_id)
        return JsonResponse({'status': 'success', 'message': '已加入片单'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

@login_required
def watchlist_view(request):
    # Lazy load movies to avoid circular import issues if models were in same file (here they are separate apps but good practice)
    from movies.models import Movie
    
    # Get movie IDs from watchlist
    movie_ids = Watchlist.objects.filter(user=request.user).values_list('movie_id', flat=True)
    
    # Get movie objects
    movies = Movie.objects.filter(id__in=movie_ids)
    
    # Process movies (add poster fallback etc)
    # We can reuse the helper from movies.views if we move it to a util, 
    # but for now let's just do simple fallback here or duplicate logic
    for m in movies:
        if not m.poster_url:
             m.poster_url = "https://placehold.co/300x450/2a2a2a/FFFFFF?text=" + m.title.replace(' ', '+')[:20]

    return render(request, 'users/watchlist.html', {'movies': movies})

@login_required
def profile_view(request):
    from movies.models import Rating, Comment, Movie
    
    user = request.user
    
    if request.method == 'POST':
        # Simple profile update
        user.first_name = request.POST.get('first_name', user.first_name)
        user.last_name = request.POST.get('last_name', user.last_name)
        user.email = request.POST.get('email', user.email)
        user.bio = request.POST.get('bio', user.bio)
        
        # Avatar Upload
        if 'avatar' in request.FILES:
            user.avatar = request.FILES['avatar']
            
        user.save()
        messages.success(request, '个人资料更新成功')
        return redirect('profile')

    # 1. Fetch Ratings
    ratings = Rating.objects.filter(user=user).select_related('movie').order_by('-created_at')
    
    # 2. Fetch Watchlist
    watchlist_ids = Watchlist.objects.filter(user=user).values_list('movie_id', flat=True)
    watchlist_movies = Movie.objects.filter(id__in=watchlist_ids)
    # Process poster urls for watchlist
    for m in watchlist_movies:
        if not m.poster_url:
             m.poster_url = "https://placehold.co/300x450/2a2a2a/FFFFFF?text=" + m.title.replace(' ', '+')[:20]

    # 3. Stats
    rated_count = ratings.count()
    watchlist_count = watchlist_movies.count()
    avg_score_given = ratings.aggregate(models.Avg('score'))['score__avg'] or 0
    
    # 4. Favorite Genre (Simple Count)
    # This is a bit heavy, optimize in production
    genre_counts = {}
    for r in ratings:
        if r.movie.genres:
            genres = r.movie.genres.split(' / ')
            for g in genres:
                genre_counts[g] = genre_counts.get(g, 0) + 1
    
    fav_genre = "暂无数据"
    if genre_counts:
        fav_genre = max(genre_counts, key=genre_counts.get)

    # 5. User Persona Calculation (Badges)
    badges = []
    
    # "观影狂魔": Rated > 20 movies
    if rated_count > 20:
        badges.append({'name': '观影狂魔', 'icon': 'fa-film', 'color': 'danger', 'desc': '阅片无数的电影达人'})
    
    # "恐怖大师": Watched > 5 Horror movies
    if genre_counts.get('恐怖', 0) > 5 or genre_counts.get('Horror', 0) > 5:
        badges.append({'name': '恐怖大师', 'icon': 'fa-ghost', 'color': 'dark', 'desc': '心脏强大的恐怖片爱好者'})
        
    # "浪漫主义": Watched > 5 Romance movies
    if genre_counts.get('爱情', 0) > 5 or genre_counts.get('Romance', 0) > 5:
        badges.append({'name': '浪漫主义', 'icon': 'fa-heart', 'color': 'pink', 'desc': '无可救药的浪漫派'})
        
    # "科幻迷": Watched > 5 Sci-Fi movies
    if genre_counts.get('科幻', 0) > 5 or genre_counts.get('Science Fiction', 0) > 5:
        badges.append({'name': '科幻迷', 'icon': 'fa-rocket', 'color': 'info', 'desc': '仰望星空的未来探索者'})
    
    # "毒舌评委": Avg score < 6.0 and rated > 5
    if rated_count > 5 and avg_score_given < 6.0:
        badges.append({'name': '毒舌评委', 'icon': 'fa-pepper-hot', 'color': 'warning', 'desc': '眼光独到的犀利影评人'})
        
    # "早期用户": ID < 100
    if user.id < 100:
        badges.append({'name': '元老', 'icon': 'fa-crown', 'color': 'gold', 'desc': '见证成长的早期用户'})

    context = {
        'user': user,
        'ratings': ratings,
        'watchlist_movies': watchlist_movies,
        'rated_count': rated_count,
        'watchlist_count': watchlist_count,
        'avg_score_given': round(avg_score_given, 1),
        'fav_genre': fav_genre,
        'badges': badges,
    }
    return render(request, 'users/profile.html', context)

@login_required
def interest_selection(request):
    if request.method == 'POST':
        selected_genres = request.POST.getlist('genres')
        if selected_genres:
            # 更新用户偏好
            user = request.user
            user.preferences = selected_genres
            user.save()
            messages.success(request, "兴趣设置成功，已为您定制推荐内容！")
            return redirect('index')
        else:
            messages.warning(request, "请至少选择一个感兴趣的类型")
    
    # 常用电影类型
    genres = [
        {'id': 'Action', 'name': '动作', 'icon': 'fa-fist-raised'},
        {'id': 'Comedy', 'name': '喜剧', 'icon': 'fa-laugh'},
        {'id': 'Sci-Fi', 'name': '科幻', 'icon': 'fa-rocket'},
        {'id': 'Romance', 'name': '爱情', 'icon': 'fa-heart'},
        {'id': 'Thriller', 'name': '惊悚', 'icon': 'fa-ghost'},
        {'id': 'Animation', 'name': '动画', 'icon': 'fa-magic'},
        {'id': 'Drama', 'name': '剧情', 'icon': 'fa-theater-masks'},
        {'id': 'Adventure', 'name': '冒险', 'icon': 'fa-compass'},
    ]
    
    return render(request, 'users/interest.html', {'genres': genres})

class CustomLoginView(LoginView):
    template_name = 'users/login.html'
    redirect_authenticated_user = True
    
    def get_success_url(self):
        return reverse_lazy('index')

class RegisterView(CreateView):
    template_name = 'users/register.html'
    form_class = RegisterForm
    success_url = reverse_lazy('interest_selection')

    def form_valid(self, form):
        user = form.save(commit=False)
        user.is_active = False # Deactivate account until email confirmation
        user.save()
        
        # Send verification email
        current_site = get_current_site(self.request)
        mail_subject = '激活您的 MovieRec 账号'
        message = render_to_string('users/acc_active_email.html', {
            'user': user,
            'domain': current_site.domain,
            'uid': urlsafe_base64_encode(force_bytes(user.pk)),
            'token': default_token_generator.make_token(user),
        })
        to_email = form.cleaned_data.get('email')
        email = EmailMessage(
            mail_subject, message, to=[to_email]
        )
        email.send()
        
        return render(self.request, 'users/email_verification_sent.html')

def activate(request, uidb64, token):
    User = get_user_model()
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except(TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    
    if user is not None and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save()
        login(request, user)
        messages.success(request, '您的账号已激活成功！')
        return redirect('interest_selection')
    else:
        return render(request, 'users/activation_invalid.html')
