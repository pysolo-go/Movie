from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from movies import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.index, name='index'),
    path('demo/algorithms/', views.algorithm_demo, name='algorithm_demo'),
    path('library/', views.movie_library, name='movie_library'),
    path('latest/', views.latest_movies, name='latest_movies'),
    path('movie/<int:movie_id>/', views.movie_detail, name='movie_detail'),
    path('movie/<int:movie_id>/rate/', views.add_rating, name='add_rating'),
    path('movie/<int:movie_id>/comment/', views.add_comment, name='add_comment'),
    path('users/', include('users.urls')),
    path('dashboard/', include('dashboard.urls')),
    path('ai/', include('ai_assistant.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
