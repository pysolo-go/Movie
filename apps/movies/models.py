from django.db import models
from django.conf import settings

class Movie(models.Model):
    title = models.CharField(max_length=255)
    original_title = models.CharField(max_length=255, blank=True, null=True)
    
    imdb_id = models.CharField(max_length=20, unique=True, blank=True, null=True)
    tmdb_id = models.IntegerField(unique=True, blank=True, null=True)
    
    genres = models.CharField(max_length=255, blank=True, null=True) # "Action|Sci-Fi"
    release_date = models.DateField(blank=True, null=True)
    release_year = models.CharField(max_length=4, blank=True, null=True)
    
    poster_url = models.URLField(max_length=500, blank=True, null=True)
    avg_rating = models.FloatField(default=0.0)
    vote_count = models.IntegerField(default=0)
    
    overview = models.TextField(blank=True, null=True)
    tags = models.TextField(blank=True, null=True)
    
    # Detailed Info
    status = models.CharField(max_length=50, blank=True, null=True) # Released, Post Production...
    original_language = models.CharField(max_length=10, blank=True, null=True)
    runtime = models.IntegerField(blank=True, null=True) # Minutes
    budget = models.BigIntegerField(default=0)
    revenue = models.BigIntegerField(default=0)
    
    # Rich Data (JSON)
    keywords = models.JSONField(default=list, blank=True)
    cast = models.JSONField(default=list, blank=True) # [{'name':..., 'role':..., 'avatar':...}]
    crew = models.JSONField(default=list, blank=True) # [{'name':..., 'job':...}]
    videos = models.JSONField(default=list, blank=True) # Trailers
    images = models.JSONField(default=list, blank=True) # Backdrops/Posters
    reviews = models.JSONField(default=list, blank=True) # User Reviews from TMDB
    
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    
    # 拼音字段
    pinyin_title = models.CharField(max_length=500, blank=True, null=True, db_index=True) # "na xie nian..."
    initials_title = models.CharField(max_length=100, blank=True, null=True, db_index=True) # "nxn..."

    class Meta:
        verbose_name = 'Movie'
        verbose_name_plural = 'Movies'
        ordering = ['-release_date', '-avg_rating']
    
    def __str__(self):
        return self.title

class MovieFeature(models.Model):
    """
    存储电影的多模态特征向量
    """
    movie = models.OneToOneField(Movie, on_delete=models.CASCADE, related_name='feature')
    bert_vector = models.BinaryField(null=True) # BERT 768维向量
    latent_vector = models.BinaryField(null=True) # SVD 隐向量
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Feature of {self.movie.title}"

class Rating(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ratings')
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='ratings')
    score = models.FloatField() # 0-10
    mood = models.CharField(max_length=50, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'movie')
    
    def __str__(self):
        return f"{self.user.username} - {self.movie.title}: {self.score}"

class Comment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='comments')
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='comments')
    content = models.TextField(max_length=1000)
    
    # 情感分析结果
    sentiment_score = models.FloatField(default=0.5, db_index=True) # 0-1 (0=Negative, 1=Positive)
    sentiment_label = models.CharField(max_length=20, default='neutral') # positive, negative, neutral
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        
    def __str__(self):
        return f"{self.user.username} on {self.movie.title}"
