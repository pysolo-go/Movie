from celery import shared_task
from .models import Comment
import logging

logger = logging.getLogger('movies')

@shared_task
def analyze_comment_sentiment(comment_id):
    try:
        comment = Comment.objects.get(id=comment_id)
        
        from snownlp import SnowNLP
        s = SnowNLP(comment.content)
        sentiment_score = s.sentiments # 0.0 - 1.0
        
        if sentiment_score > 0.6:
            sentiment_label = 'positive'
        elif sentiment_score < 0.4:
            sentiment_label = 'negative'
        else:
            sentiment_label = 'neutral'
            
        comment.sentiment_score = sentiment_score
        comment.sentiment_label = sentiment_label
        comment.save(update_fields=['sentiment_score', 'sentiment_label'])
        
        logger.info(f"Updated sentiment for comment {comment.id}: {sentiment_label} ({sentiment_score})")
        return True
    except Comment.DoesNotExist:
        logger.error(f"Comment {comment_id} not found for sentiment analysis")
        return False
    except Exception as e:
        logger.error(f"Error in sentiment analysis for comment {comment_id}: {e}")
        return False
