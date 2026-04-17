import os
import sys
import django
import pickle
import pandas as pd
import numpy as np
from surprise import SVDpp, Dataset, Reader, accuracy
from surprise.model_selection import train_test_split

# 设置 Django 环境
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'movie_recommender.settings')
django.setup()

from movies.models import Rating, Movie, MovieFeature
from users.models import UserProfile

def train_svd_model():
    print("正在从数据库加载评分数据...")
    # 1. 从数据库读取评分数据
    ratings = Rating.objects.all().values('user_id', 'movie_id', 'score')
    df = pd.DataFrame(list(ratings))
    
    if df.empty:
        print("数据库中没有评分数据，无法训练。请先运行导入脚本。")
        return

    print(f"加载了 {len(df)} 条评分数据。")

    # 2. 转换数据格式供 surprise 使用
    reader = Reader(rating_scale=(0.5, 5.0))
    data = Dataset.load_from_df(df[['user_id', 'movie_id', 'score']], reader)

    # 3. 划分训练集和测试集
    trainset, testset = train_test_split(data, test_size=0.2, random_state=42)

    # 4. 初始化并训练 SVD++ 模型
    print("开始训练 SVD++ 模型 (这可能需要几分钟)...")
    # 为了演示速度，这里参数设置得较小，实际生产中需要调优
    algo = SVDpp(n_factors=20, n_epochs=10, lr_all=0.007, reg_all=0.02, random_state=42)
    algo.fit(trainset)

    # 5. 评估模型
    print("正在评估模型...")
    predictions = algo.test(testset)
    rmse = accuracy.rmse(predictions)
    print(f"模型 RMSE: {rmse:.4f}")

    # 6. 保存模型到文件
    model_path = os.path.join('apps', 'engine', 'models', 'svd_model.pkl')
    with open(model_path, 'wb') as f:
        pickle.dump(algo, f)
    print(f"模型已保存至: {model_path}")

    # 7. (可选) 将隐向量存入数据库
    # SVD++ 的 item_factors (qi) 代表电影的隐向量
    print("正在保存电影隐向量到数据库...")
    # algo.qi 是一个 numpy array, shape=(n_items, n_factors)
    # 也就是内部 item id 到 向量的映射
    # 我们需要将内部 item id 映射回 原始 movie_id
    
    count = 0
    for inner_iid in range(algo.trainset.n_items):
        raw_iid = algo.trainset.to_raw_iid(inner_iid) # 这里的 raw_iid 就是数据库里的 movie_id
        vector = algo.qi[inner_iid]
        
        try:
            movie = Movie.objects.get(id=raw_iid)
            # 使用 update_or_create 避免重复
            MovieFeature.objects.update_or_create(
                movie=movie,
                defaults={
                    'latent_vector': pickle.dumps(vector) # 将 numpy 数组序列化存储
                }
            )
            count += 1
        except Movie.DoesNotExist:
            continue
            
    print(f"成功更新了 {count} 部电影的隐向量特征。")

if __name__ == '__main__':
    train_svd_model()
