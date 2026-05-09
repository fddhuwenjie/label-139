"""
推荐算法模块
实现三种推荐算法：
1. 基于用户的协同过滤 (User-Based CF)
2. 基于物品的协同过滤 (Item-Based CF)
3. 基于内容的推荐 (Content-Based)
"""
import logging
import numpy as np
import pandas as pd
from collections import defaultdict
from django.contrib.auth.models import User
from django.core.cache import cache
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer

from books.models import Book, Rating, SystemLog

logger = logging.getLogger('recommender')


def _build_rating_matrix():
    """构建用户-图书评分矩阵"""
    ratings = Rating.objects.select_related('user', 'book').all()
    if not ratings.exists():
        return None, None, None

    data = []
    for r in ratings:
        data.append({'user_id': r.user_id, 'book_id': r.book_id, 'score': r.score})

    df = pd.DataFrame(data)
    matrix = df.pivot_table(index='user_id', columns='book_id', values='score', fill_value=0)
    return matrix, df, ratings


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

            # 计算用户间余弦相似度
            user_sim = cosine_similarity(matrix)
            user_sim_df = pd.DataFrame(user_sim, index=matrix.index, columns=matrix.index)

            # 获取目标用户已评分的图书
            user_ratings = matrix.loc[user_id]
            rated_books = set(user_ratings[user_ratings > 0].index)

            # 获取相似用户（排除自己）
            sim_scores = user_sim_df[user_id].drop(user_id).sort_values(ascending=False)
            top_similar_users = sim_scores.head(20)

            # 加权预测评分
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

            # 计算预测评分并排序
            predictions = {}
            for book_id in book_scores:
                if book_sim_sum[book_id] > 0:
                    predictions[book_id] = book_scores[book_id] / book_sim_sum[book_id]

            sorted_books = sorted(predictions.items(), key=lambda x: x[1], reverse=True)[:top_n]
            book_ids = [b[0] for b in sorted_books]

            books = list(Book.objects.filter(id__in=book_ids))
            # 保持推荐顺序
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

            # 计算物品间余弦相似度（转置矩阵）
            item_sim = cosine_similarity(matrix.T)
            item_sim_df = pd.DataFrame(item_sim, index=matrix.columns, columns=matrix.columns)

            # 获取用户已评分的图书及评分
            user_ratings = matrix.loc[user_id]
            rated_books = user_ratings[user_ratings > 0]

            if rated_books.empty:
                return []

            # 对每本未评分图书，基于已评分图书的相似度加权预测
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
    def recommend(user_id, top_n=10):
        """
        基于内容的推荐：分析图书的标签、分类、简介等特征，
        找到与用户历史偏好内容相似的图书进行推荐。
        """
        try:
            # 获取用户高评分图书（>=3.5分）
            user_ratings = Rating.objects.filter(
                user_id=user_id, score__gte=3.5
            ).select_related('book')

            if not user_ratings.exists():
                return []

            liked_book_ids = set(r.book_id for r in user_ratings)
            all_rated_ids = set(
                Rating.objects.filter(user_id=user_id).values_list('book_id', flat=True)
            )

            # 获取所有图书
            all_books = list(Book.objects.all())
            if len(all_books) < 2:
                return []

            # 构建内容特征：标签 + 分类 + 作者 + 简介关键词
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

            book_ids = list(book_features.keys())
            feature_texts = [book_features[bid] for bid in book_ids]

            # TF-IDF向量化
            tfidf = TfidfVectorizer(max_features=500, token_pattern=r'(?u)\b\w+\b')
            tfidf_matrix = tfidf.fit_transform(feature_texts)

            # 计算内容相似度
            content_sim = cosine_similarity(tfidf_matrix)

            # 构建ID到索引的映射
            id_to_idx = {bid: idx for idx, bid in enumerate(book_ids)}

            # 对用户喜欢的每本书，找到内容相似的书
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

        # 补充同作者的书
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
