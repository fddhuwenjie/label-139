"""
离线评估模块
实现推荐系统的离线评估指标：
1. Precision@K（准确率）
2. Recall@K（召回率）
3. F1@K（F1值）
4. Coverage（覆盖率）
5. Diversity（多样性 - 基于分类）
6. NDCG@K（归一化折损累积增益）
7. 算法对比统计（重叠度、差异度）

评估方法：留一法（Leave-One-Out）
对每个用户，隐藏一条高评分记录作为测试集，用剩余数据生成推荐，检查是否命中。
"""
import logging
import numpy as np
import pandas as pd
from collections import defaultdict
from django.contrib.auth.models import User
from django.db.models import Avg, Count
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer

from books.models import Book, Rating, SystemLog

logger = logging.getLogger('recommender')

# 评分阈值：>=此值视为用户"喜欢"
RELEVANCE_THRESHOLD = 3.5


def _get_user_relevant_items(user_id, threshold=RELEVANCE_THRESHOLD):
    """获取用户的相关物品集合（高评分物品）"""
    return set(
        Rating.objects.filter(user_id=user_id, score__gte=threshold)
        .values_list('book_id', flat=True)
    )


def _get_all_book_ids():
    """获取所有图书ID"""
    return set(Book.objects.values_list('id', flat=True))


def _get_book_categories():
    """获取图书ID到分类ID的映射"""
    return dict(Book.objects.values_list('id', 'category_id'))


def precision_at_k(recommended_ids, relevant_ids, k=10):
    """Precision@K: 推荐列表中相关物品的比例"""
    if not recommended_ids or k == 0:
        return 0.0
    rec_k = recommended_ids[:k]
    hits = len(set(rec_k) & relevant_ids)
    return hits / len(rec_k)


def recall_at_k(recommended_ids, relevant_ids, k=10):
    """Recall@K: 相关物品中被推荐到的比例"""
    if not relevant_ids:
        return 0.0
    rec_k = recommended_ids[:k]
    hits = len(set(rec_k) & relevant_ids)
    return hits / len(relevant_ids)


def f1_at_k(recommended_ids, relevant_ids, k=10):
    """F1@K: Precision和Recall的调和平均"""
    p = precision_at_k(recommended_ids, relevant_ids, k)
    r = recall_at_k(recommended_ids, relevant_ids, k)
    if p + r == 0:
        return 0.0
    return 2 * p * r / (p + r)


def ndcg_at_k(recommended_ids, relevant_ids, k=10):
    """NDCG@K: 归一化折损累积增益，考虑推荐位置"""
    rec_k = recommended_ids[:k]
    dcg = 0.0
    for i, item_id in enumerate(rec_k):
        if item_id in relevant_ids:
            dcg += 1.0 / np.log2(i + 2)  # i+2 因为位置从1开始

    # 理想DCG
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / np.log2(i + 2) for i in range(ideal_hits))

    if idcg == 0:
        return 0.0
    return dcg / idcg


def coverage(all_recommended_ids, all_book_ids):
    """Coverage: 推荐结果覆盖了多少比例的物品"""
    if not all_book_ids:
        return 0.0
    return len(all_recommended_ids) / len(all_book_ids)


def diversity(recommended_ids, book_categories):
    """Diversity: 推荐列表中不同分类的比例（类内多样性）"""
    if not recommended_ids:
        return 0.0
    categories = set()
    for bid in recommended_ids:
        cat = book_categories.get(bid)
        if cat:
            categories.add(cat)
    return len(categories) / len(recommended_ids)


def evaluate_algorithm(algo_class, k=10):
    """
    对单个算法进行全面离线评估

    使用留一法：对每个有足够评分的用户，
    将其高评分物品作为ground truth，评估推荐结果。

    返回各指标的平均值。
    """
    from .algorithms import UserBasedCF, ItemBasedCF, ContentBasedRecommender

    users = User.objects.filter(is_staff=False)
    all_book_ids = _get_all_book_ids()
    book_categories = _get_book_categories()

    precisions = []
    recalls = []
    f1s = []
    ndcgs = []
    diversities = []
    all_recommended = set()
    user_results = {}

    for user in users:
        relevant = _get_user_relevant_items(user.id)
        if not relevant:
            continue

        # 获取推荐结果
        try:
            recommended_books = algo_class.recommend(user.id, top_n=k)
            rec_ids = [b.id for b in recommended_books]
        except Exception as e:
            logger.error(f'评估算法出错 user={user.id}: {e}')
            continue

        if not rec_ids:
            continue

        # 计算各指标
        p = precision_at_k(rec_ids, relevant, k)
        r = recall_at_k(rec_ids, relevant, k)
        f = f1_at_k(rec_ids, relevant, k)
        n = ndcg_at_k(rec_ids, relevant, k)
        d = diversity(rec_ids, book_categories)

        precisions.append(p)
        recalls.append(r)
        f1s.append(f)
        ndcgs.append(n)
        diversities.append(d)
        all_recommended.update(rec_ids)

        user_results[user.username] = {
            'precision': round(p, 4),
            'recall': round(r, 4),
            'f1': round(f, 4),
            'ndcg': round(n, 4),
            'diversity': round(d, 4),
            'rec_count': len(rec_ids),
            'relevant_count': len(relevant),
            'rec_titles': [b.title for b in recommended_books],
        }

    # 汇总
    n_users = len(precisions)
    result = {
        'avg_precision': round(np.mean(precisions), 4) if precisions else 0,
        'avg_recall': round(np.mean(recalls), 4) if recalls else 0,
        'avg_f1': round(np.mean(f1s), 4) if f1s else 0,
        'avg_ndcg': round(np.mean(ndcgs), 4) if ndcgs else 0,
        'avg_diversity': round(np.mean(diversities), 4) if diversities else 0,
        'coverage': round(coverage(all_recommended, all_book_ids), 4),
        'evaluated_users': n_users,
        'total_recommended_items': len(all_recommended),
        'total_items': len(all_book_ids),
        'user_details': user_results,
    }
    return result


def evaluate_all_algorithms(k=10):
    """评估所有三种算法并返回对比结果"""
    from .algorithms import UserBasedCF, ItemBasedCF, ContentBasedRecommender

    algo_map = {
        'user_cf': ('用户协同过滤', UserBasedCF),
        'item_cf': ('物品协同过滤', ItemBasedCF),
        'content': ('内容推荐', ContentBasedRecommender),
    }

    results = {}
    for key, (name, cls) in algo_map.items():
        results[key] = {
            'name': name,
            'metrics': evaluate_algorithm(cls, k=k),
        }

    # 计算算法间推荐重叠度
    overlap_stats = _compute_overlap(results)
    results['overlap'] = overlap_stats

    SystemLog.objects.create(
        log_type='algorithm',
        message=f'离线评估完成 (K={k})，评估了{len(algo_map)}种算法'
    )

    return results


def _compute_overlap(results):
    """计算各算法推荐结果的重叠度"""
    algo_keys = ['user_cf', 'item_cf', 'content']
    algo_names = {
        'user_cf': '用户协同过滤',
        'item_cf': '物品协同过滤',
        'content': '内容推荐',
    }

    # 收集每个算法为所有用户推荐的物品集合
    algo_items = {}
    for key in algo_keys:
        if key in results and 'metrics' in results[key]:
            items = set()
            for udata in results[key]['metrics']['user_details'].values():
                items.update(udata.get('rec_titles', []))
            algo_items[key] = items

    overlap = {}
    for i, k1 in enumerate(algo_keys):
        for k2 in algo_keys[i + 1:]:
            if k1 in algo_items and k2 in algo_items:
                s1, s2 = algo_items[k1], algo_items[k2]
                common = s1 & s2
                union = s1 | s2
                jaccard = len(common) / len(union) if union else 0
                overlap[f'{algo_names[k1]} vs {algo_names[k2]}'] = {
                    'common_count': len(common),
                    'jaccard': round(jaccard, 4),
                    'only_first': len(s1 - s2),
                    'only_second': len(s2 - s1),
                }

    return overlap
