from django.db import models
from django.contrib.auth.models import AbstractUser

class UserProfile(AbstractUser):
    gender_choices = (
        ('M', 'Male'),
        ('F', 'Female'),
    )
    phone = models.CharField(max_length=11, blank=True, null=True)
    gender = models.CharField(max_length=1, choices=gender_choices, blank=True, null=True)
    age = models.IntegerField(blank=True, null=True)
    occupation = models.CharField(max_length=50, blank=True, null=True)
    
    # 用户画像特征
    preference_tags = models.JSONField(default=dict, blank=True, null=True) # {"sci-fi": 0.8}

    bio = models.TextField(max_length=500, blank=True)
    preferences = models.JSONField(default=list, blank=True) # 存储用户兴趣标签，例如 ["Sci-Fi", "Action"]
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.username

class UserFeature(models.Model):
    """
    存储 SVD++ 分解后的用户隐向量 (Latent Vector)
    通常维度为 20-100，使用 BinaryField 存储 numpy array bytes
    """
    user = models.OneToOneField(UserProfile, on_delete=models.CASCADE, related_name='feature')
    latent_vector = models.BinaryField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Feature of {self.user.username}"

class Watchlist(models.Model):
    user = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='watchlist')
    movie_id = models.IntegerField() # Store movie ID directly to avoid circular imports if needed, or import Movie lazily
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'movie_id')
        ordering = ['-added_at']

    def __str__(self):
        return f"{self.user.username} - Movie {self.movie_id}"
