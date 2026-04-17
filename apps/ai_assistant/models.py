from django.db import models
from django.conf import settings

class ChatSession(models.Model):
    """一个完整的对话会话"""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    session_id = models.CharField(max_length=100, unique=True, help_text="如果是未登录用户，使用 UUID")
    title = models.CharField(max_length=200, default="新对话")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} ({self.created_at.strftime('%Y-%m-%d')})"

    class Meta:
        ordering = ['-updated_at']

class ChatMessage(models.Model):
    """会话中的单条消息"""
    ROLE_CHOICES = (
        ('user', 'User'),
        ('ai', 'AI'),
    )
    session = models.ForeignKey(ChatSession, related_name='messages', on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    
    # 可选：如果是 AI 推荐的电影，存储 ID 列表
    recommended_movies = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ['created_at']
