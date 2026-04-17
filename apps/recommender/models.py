from django.db import models
from django.conf import settings

class Recommendation(models.Model):
    ALGO_CHOICES = (
        ('UserCF', 'User Collaborative Filtering'),
        ('ItemCF', 'Item Collaborative Filtering'),
        ('ContentBased', 'Content Based'),
        ('Hot', 'Popularity'),
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='recommendations')
    movie = models.ForeignKey('movies.Movie', on_delete=models.CASCADE)
    score = models.FloatField()
    algorithm = models.CharField(max_length=20, choices=ALGO_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Recommendation'
        verbose_name_plural = 'Recommendations'
        ordering = ['-score']
    
    def __str__(self):
        return f"{self.user.username} -> {self.movie.title} ({self.algorithm})"
