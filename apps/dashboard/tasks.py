import os
import pickle
import pandas as pd
import time
from celery import shared_task
from django.conf import settings
from surprise import SVDpp, Dataset, Reader, accuracy
from surprise.model_selection import train_test_split
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from movies.models import Rating, Movie, MovieFeature

@shared_task
def train_svd_model_task():
    channel_layer = get_channel_layer()
    group_name = 'dashboard_logs'
    
    def send_log(msg):
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                group_name,
                {
                    'type': 'train_log',
                    'message': msg
                }
            )
        print(msg)
        
    send_log('> [SYSTEM] Initializing SVD training process...')
    
    ratings = Rating.objects.all().values('user_id', 'movie_id', 'score')
    df = pd.DataFrame(list(ratings))
    
    if df.empty:
        send_log('> [ERROR] No ratings data found in database. Cannot train.')
        return {'status': 'error', 'message': 'No ratings data'}
        
    send_log(f'> Loading user-item interaction matrix... ({len(df)} records)')
    
    reader = Reader(rating_scale=(0.5, 5.0))
    data = Dataset.load_from_df(df[['user_id', 'movie_id', 'score']], reader)
    
    send_log('> Splitting dataset (Train: 80%, Test: 20%)...')
    trainset, testset = train_test_split(data, test_size=0.2, random_state=42)
    
    send_log('> Building SVD algorithm (Factors=20, Epochs=10)...')
    algo = SVDpp(n_factors=20, n_epochs=10, lr_all=0.007, reg_all=0.02, random_state=42)
    
    send_log('> Training in progress...')
    # Surprise doesn't have built-in epoch callbacks for Python easily exposed, so we just fit
    algo.fit(trainset)
    
    send_log('> Evaluating model on testset...')
    predictions = algo.test(testset)
    rmse = accuracy.rmse(predictions, verbose=False)
    mae = accuracy.mae(predictions, verbose=False)
    
    send_log(f'> Final RMSE: {rmse:.4f} | MAE: {mae:.4f}')
    
    model_dir = os.path.join(settings.BASE_DIR, 'apps', 'engine', 'models')
    os.makedirs(model_dir, exist_ok=True)
    model_path = os.path.join(model_dir, 'svd_model.pkl')
    
    with open(model_path, 'wb') as f:
        pickle.dump(algo, f)
        
    send_log(f'> [SUCCESS] Model converged and saved.')
    
    # Save latent vectors
    send_log('> Saving movie latent vectors to database...')
    count = 0
    for inner_iid in range(algo.trainset.n_items):
        raw_iid = algo.trainset.to_raw_iid(inner_iid)
        vector = algo.qi[inner_iid]
        try:
            movie = Movie.objects.get(id=raw_iid)
            MovieFeature.objects.update_or_create(
                movie=movie,
                defaults={'latent_vector': pickle.dumps(vector)}
            )
            count += 1
        except Movie.DoesNotExist:
            continue
            
    send_log(f'> [DONE] Successfully updated {count} movie features.')
    
    result = {
        'status': 'success',
        'metrics': {
            'rmse': round(rmse, 4),
            'mae': round(mae, 4),
            'last_trained': time.strftime('%Y-%m-%d %H:%M:%S')
        }
    }
    
    # Send final result via websocket
    if channel_layer:
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                'type': 'train_result',
                'data': result
            }
        )
        
    return result
