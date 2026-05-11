"""
推荐算法模块
实现三种推荐算法：
1. 基于用户的协同过滤 (User-Based CF)
2. 基于物品的协同过滤 (Item-Based CF)
3. 基于内容的推荐 (Content-Based)
"""
import logging
import os
import hashlib
import numpy as np
import pandas as pd
from collections import defaultdict
from pathlib import Path
from django.contrib.auth.models import User
from django.core.cache import cache
from django.conf import settings
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer
import joblib

from books.models import Book, Rating, SystemLog

logger = logging.getLogger('recommender')

CACHE_TIMEOUT = 1800
RATING_MATRIX_CACHE_KEY = 'rating_matrix_data'
CONTENT_SIM_CACHE_KEY = 'content_similarity_index'

CACHE_DIR = Path(settings.BASE_DIR) / 'cache' / 'recommender'
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _get_cached_rating_matrix():
    cached = cache.get(RATING_MATRIX_CACHE_KEY)
    if cached is not None:
        return cached['matrix'], cached['df'], cached['ratings']
    return None, None, None


def _set_cached_rating_matrix(matrix, df, ratings):
    cache.set(RATING_MATRIX_CACHE_KEY, {
        'matrix': matrix,
        'df': df,
        'ratings': list(ratings.values('user_id', 'book_id', 'score'))
    }, CACHE_TIMEOUT)


def _build_rating_matrix():
    """构建用户-图书评分矩阵（带缓存）"""
    matrix, df, ratings = _get_cached_rating_matrix()
    if matrix is not None:
        return matrix, df, ratings

    ratings_qs = Rating.objects.select_related('user', 'book').all()
    if not ratings_qs.exists():
        return None, None, None

    data = []
    for r in ratings_qs:
        data.append({'user_id': r.user_id, 'book_id': r.book_id, 'score': r.score})

    df = pd.DataFrame(data)
    matrix = df.pivot_table(index='user_id', columns='book_id', values='score', fill_value=0)
    
    _set_cached_rating_matrix(matrix, df, ratings_qs)
    return matrix, df, ratings_qs


def _get_content_cache_path():
    return CACHE_DIR / 'content_similarity.joblib'


def _compute_content_hash():
    books = Book.objects.all().order_by('id')
    hash_input = '|'.join([f"{b.id}:{b.updated_at.timestamp() if b.updated_at else 0}" for b in books])
    return hashlib.md5(hash_input.encode()).hexdigest()


def _get_cached_content_similarity():
    cache_index = cache.get(CONTENT_SIM_CACHE_KEY)
    cache_path = _get_content_cache_path()
    
    if cache_index is not None and cache_path.exists():
        try:
            data = joblib.load(cache_path)
            if data.get('content_hash') == cache_index.get('content_hash'):
                return data['book_ids'], data['content_sim'], data['id_to_idx']
        except Exception as e:
            logger.warning(f"Failed to load cached content similarity: {e}")
    return None, None, None


def _set_cached_content_similarity(book_ids, content_sim, id_to_idx):
    content_hash = _compute_content_hash()
    cache_path = _get_content_cache_path()
    
    data = {
        'book_ids': book_ids,
        'content_sim': content_sim,
        'id_to_idx': id_to_idx,
        'content_hash': content_hash
    }
    
    try:
        joblib.dump(data, cache_path)
        cache.set(CONTENT_SIM_CACHE_KEY, {'content_hash': content_hash}, CACHE_TIMEOUT)
    except Exception as e:
        logger.warning(f"Failed to cache content similarity: {e}")


def invalidate_rating_cache():
    cache.delete(RATING_MATRIX_CACHE_KEY)


def invalidate_content_cache():
    cache.delete(CONTENT_SIM_CACHE_KEY)
    cache_path = _get_content_cache_path()
    if cache_path.exists():
        try:
            cache_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete content cache file: {e}")


def invalidate_all_recommender_cache():
    invalidate_rating_cache()
    invalidate_content_cache()


class UserBasedCF:
    """基于用户的协同过滤推荐"""

    @staticmethod
    def recommend(user_id, top_n=10):
        """
        基于用户的协同过滤：找到与目标用户兴趣相似的用户，
        推荐这些相似用户喜欢但目标用户未接触过的图书。
        """
        try:
            matrix, df, _ = _build_rating_matrix()
            if matrix is None or user_id not in matrix.index:
                return []

            user_sim = cosine_similarity(matrix)
            user_sim_df = pd.DataFrame(user_sim, index=matrix.index, columns=matrix.index)

            user_ratings = matrix.loc[user_id]
            rated_books = set(user_ratings[user_ratings > 0].index)

            sim_scores = user_sim_df[user_id].drop(user_id).sort_values(ascending=False)
            top_similar_users = sim_scores.head(20)

            book_scores = defaultdict(float)
            book_sim_sum = defaultdict(float)

            for sim_user_id, sim_val in top_similar_users.items():
                if sim_val <= 0:
                    continue
                sim_user_ratings = matrix.loc[sim_user_id]
                for book_id in sim_user_ratings.index:
                    if book_id not in rated_books and sim_user_ratings[book_id] > 0:
                        book_scores[book_id] += sim_val * sim_user_ratings[book_id]
                        book_sim_sum[book_id] += sim_val

            predictions = {}
            for book_id in book_scores:
                if book_sim_sum[book_id] > 0:
                    predictions[book_id] = book_scores[book_id] / book_sim_sum[book_id]

            sorted_books = sorted(predictions.items(), key=lambda x: x[1], reverse=True)[:top_n]
            book_ids = [b[0] for b in sorted_books]

            books = list(Book.objects.filter(id__in=book_ids))
            book_map = {b.id: b for b in books}
            result = [book_map[bid] for bid in book_ids if bid in book_map]

            SystemLog.objects.create(
                log_type='algorithm',
                message=f'用户协同过滤为用户{user_id}生成{len(result)}条推荐'
            )
            return result

        except Exception as e:
            logger.error(f'UserBasedCF error: {e}')
            return []


class ItemBasedCF:
    """基于物品的协同过滤推荐"""

    @staticmethod
    def recommend(user_id, top_n=10):
        """
        基于物品的协同过滤：计算图书之间的相似度，
        根据用户已评分的图书，推荐与之相似的其他图书。
        """
        try:
            matrix, df, _ = _build_rating_matrix()
            if matrix is None or user_id not in matrix.index:
                return []

            item_sim = cosine_similarity(matrix.T)
            item_sim_df = pd.DataFrame(item_sim, index=matrix.columns, columns=matrix.columns)

            user_ratings = matrix.loc[user_id]
            rated_books = user_ratings[user_ratings > 0]

            if rated_books.empty:
                return []

            book_scores = defaultdict(float)
            book_sim_sum = defaultdict(float)

            all_books = set(matrix.columns)
            rated_set = set(rated_books.index)
            unrated_books = all_books - rated_set

            for unrated_book in unrated_books:
                for rated_book, rating in rated_books.items():
                    sim = item_sim_df.loc[unrated_book, rated_book]
                    if sim > 0:
                        book_scores[unrated_book] += sim * rating
                        book_sim_sum[unrated_book] += sim

            predictions = {}
            for book_id in book_scores:
                if book_sim_sum[book_id] > 0:
                    predictions[book_id] = book_scores[book_id] / book_sim_sum[book_id]

            sorted_books = sorted(predictions.items(), key=lambda x: x[1], reverse=True)[:top_n]
            book_ids = [b[0] for b in sorted_books]

            books = list(Book.objects.filter(id__in=book_ids))
            book_map = {b.id: b for b in books}
            result = [book_map[bid] for bid in book_ids if bid in book_map]

            SystemLog.objects.create(
                log_type='algorithm',
                message=f'物品协同过滤为用户{user_id}生成{len(result)}条推荐'
            )
            return result

        except Exception as e:
            logger.error(f'ItemBasedCF error: {e}')
            return []


class ContentBasedRecommender:
    """基于内容的推荐"""

    @staticmethod
    def _build_content_features(all_books):
        book_features = {}
        for book in all_books:
            features = []
            if book.tags:
                features.append(book.tags.replace(',', ' '))
            if book.category:
                features.append(book.category.name)
            if book.author:
                features.append(book.author)
            if book.description:
                features.append(book.description[:200])
            book_features[book.id] = ' '.join(features) if features else '未知'
        return book_features

    @staticmethod
    def _compute_content_similarity(all_books):
        book_ids, content_sim, id_to_idx = _get_cached_content_similarity()
        if book_ids is not None:
            return book_ids, content_sim, id_to_idx

        book_features = ContentBasedRecommender._build_content_features(all_books)
        book_ids = list(book_features.keys())
        feature_texts = [book_features[bid] for bid in book_ids]

        tfidf = TfidfVectorizer(max_features=500, token_pattern=r'(?u)\b\w+\b')
        tfidf_matrix = tfidf.fit_transform(feature_texts)

        content_sim = cosine_similarity(tfidf_matrix)

        id_to_idx = {bid: idx for idx, bid in enumerate(book_ids)}

        _set_cached_content_similarity(book_ids, content_sim, id_to_idx)
        return book_ids, content_sim, id_to_idx

    @staticmethod
    def recommend(user_id, top_n=10):
        """
        基于内容的推荐：分析图书的标签、分类、简介等特征，
        找到与用户历史偏好内容相似的图书进行推荐。
        """
        try:
            user_ratings = Rating.objects.filter(
                user_id=user_id, score__gte=3.5
            ).select_related('book')

            if not user_ratings.exists():
                return []

            liked_book_ids = set(r.book_id for r in user_ratings)
            all_rated_ids = set(
                Rating.objects.filter(user_id=user_id).values_list('book_id', flat=True)
            )

            all_books = list(Book.objects.all())
            if len(all_books) < 2:
                return []

            book_ids, content_sim, id_to_idx = ContentBasedRecommender._compute_content_similarity(all_books)

            candidate_scores = defaultdict(float)
            for liked_id in liked_book_ids:
                if liked_id not in id_to_idx:
                    continue
                idx = id_to_idx[liked_id]
                sim_scores = content_sim[idx]
                for j, score in enumerate(sim_scores):
                    candidate_id = book_ids[j]
                    if candidate_id not in all_rated_ids and score > 0:
                        candidate_scores[candidate_id] += score

            sorted_books = sorted(candidate_scores.items(), key=lambda x: x[1], reverse=True)[:top_n]
            result_ids = [b[0] for b in sorted_books]

            books = list(Book.objects.filter(id__in=result_ids))
            book_map = {b.id: b for b in books}
            result = [book_map[bid] for bid in result_ids if bid in book_map]

            SystemLog.objects.create(
                log_type='algorithm',
                message=f'内容推荐为用户{user_id}生成{len(result)}条推荐'
            )
            return result

        except Exception as e:
            logger.error(f'ContentBased error: {e}')
            return []


def get_hot_books(top_n=10):
    """热门推荐（冷启动用），带缓存"""
    cache_key = f'hot_books_{top_n}'
    result = cache.get(cache_key)
    if result is not None:
        return result

    result = list(
        Book.objects.filter(rating_count__gt=0)
        .order_by('-avg_rating', '-rating_count')[:top_n]
    )
    if not result:
        result = list(Book.objects.all().order_by('-id')[:top_n])

    cache.set(cache_key, result, 3600)
    return result


def get_similar_books(book_id, top_n=6):
    """详情页相关推荐：基于内容相似度"""
    try:
        target_book = Book.objects.get(id=book_id)
        same_category = Book.objects.filter(
            category=target_book.category
        ).exclude(id=book_id).order_by('-avg_rating')[:top_n]

        if same_category.count() >= top_n:
            return list(same_category)

        same_author = Book.objects.filter(
            author=target_book.author
        ).exclude(id=book_id).order_by('-avg_rating')[:top_n]

        result_ids = set()
        result = []
        for book in list(same_category) + list(same_author):
            if book.id not in result_ids and len(result) < top_n:
                result.append(book)
                result_ids.add(book.id)
        return result
    except Book.DoesNotExist:
        return []
