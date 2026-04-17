import pandas as pd
from surprise import SVD, SVDpp, Dataset, Reader, accuracy
from surprise.model_selection import cross_validate, train_test_split
import os

def demo_svd_pp():
    print(">>> Starting SVD++ Algorithm Demo...")
    
    # 1. 模拟数据加载 (通常从数据库读取)
    # 格式: user_id, item_id, rating (1-5), timestamp
    data_dict = {
        'userID': [1, 1, 1, 2, 2, 3, 3, 3, 4, 4],
        'itemID': [101, 102, 103, 101, 104, 102, 105, 106, 101, 103],
        'rating': [5.0, 4.0, 3.5, 4.5, 5.0, 2.0, 3.0, 4.0, 5.0, 4.5]
    }
    df = pd.DataFrame(data_dict)
    
    print(f"Loaded {len(df)} interaction records.")
    
    # 2. 构建 Surprise 数据集
    reader = Reader(rating_scale=(1, 5))
    data = Dataset.load_from_df(df[['userID', 'itemID', 'rating']], reader)
    
    # 3. 划分训练集和测试集
    trainset, testset = train_test_split(data, test_size=0.25)
    
    # 4. 初始化 SVD++ 模型
    # SVD++ 相比 SVD 增加了隐式反馈的处理 (Implicit Feedback)
    algo = SVDpp(n_factors=20, n_epochs=20, lr_all=0.007, reg_all=0.02)
    
    # 5. 训练模型
    print("Training model...")
    algo.fit(trainset)
    
    # 6. 预测测试集
    print("Evaluating model...")
    predictions = algo.test(testset)
    
    # 7. 计算 RMSE
    rmse = accuracy.rmse(predictions)
    print(f"Model RMSE: {rmse:.4f}")
    
    # 8. 单个用户预测示例
    uid = 1
    iid = 104 # 用户1没看过的电影
    pred = algo.predict(uid, iid, verbose=True)
    
    print(f"\nPrediction for User {uid} on Item {iid}:")
    print(f"Estimated Score: {pred.est:.2f}")
    
    # 9. 获取隐向量 (Latent Vectors)
    user_vector = algo.pu[algo.trainset.to_inner_uid(uid)]
    item_vector = algo.qi[algo.trainset.to_inner_iid(101)]
    
    print(f"\nUser Latent Vector (first 5 dims): {user_vector[:5]}")
    print(f"Item Latent Vector (first 5 dims): {item_vector[:5]}")

if __name__ == "__main__":
    demo_svd_pp()
