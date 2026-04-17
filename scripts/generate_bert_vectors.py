import os
import sys
import django
import numpy as np
import pickle
from sklearn.feature_extraction.text import TfidfVectorizer

# Django setup
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'movie_recommender.settings')
django.setup()

from movies.models import Movie, MovieFeature

def generate_vectors():
    # 1. Fetch movies with overviews
    movies = Movie.objects.filter(overview__isnull=False).exclude(overview__exact='')
    total = movies.count()
    print(f"Found {total} movies with overviews.")

    if total == 0:
        print("No movies to process.")
        return

    # 2. Extract texts
    print("Extracting texts...")
    movie_ids = []
    texts = []
    for m in movies:
        movie_ids.append(m.id)
        texts.append(m.overview)

    # 3. Generate TF-IDF Vectors (Fallback for BERT)
    print("Generating TF-IDF vectors (Local mode, no download required)...")
    try:
        # Limit features to 768 to match BERT dimension style (optional, but keeps it compact)
        tfidf = TfidfVectorizer(stop_words='english', max_features=768)
        tfidf_matrix = tfidf.fit_transform(texts)
        
        # Convert to dense numpy array
        vectors = tfidf_matrix.toarray()
        
        print(f"Generated vectors shape: {vectors.shape}")
        
        # 4. Save to database
        print("Saving vectors to database...")
        count = 0
        for idx, vector in enumerate(vectors):
            movie_id = movie_ids[idx]
            # Normalize
            norm = np.linalg.norm(vector)
            if norm > 0:
                vector = vector / norm
                
            try:
                MovieFeature.objects.update_or_create(
                    movie_id=movie_id,
                    defaults={
                        'bert_vector': pickle.dumps(vector) # Storing TF-IDF as "bert_vector" for compatibility
                    }
                )
                count += 1
                if count % 100 == 0:
                    print(f"Saved {count} vectors...")
            except Exception as e:
                print(f"Error saving movie {movie_id}: {e}")
                
        print(f"Successfully saved {count} vectors.")
        
    except Exception as e:
        print(f"Error in vector generation: {e}")

if __name__ == "__main__":
    generate_vectors()
