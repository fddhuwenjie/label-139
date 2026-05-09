"""推荐模块视图"""
from django.shortcuts import render
from django.contrib.auth.decorators import login_required

from .algorithms import UserBasedCF, ItemBasedCF, ContentBasedRecommender, get_hot_books


def home_view(request):
    """首页：个性化推荐 + 热门推荐"""
    user_cf_books = []
    item_cf_books = []
    content_books = []
    hot_books = get_hot_books(top_n=12)

    if request.user.is_authenticated:
        user_cf_books = UserBasedCF.recommend(request.user.id, top_n=10)
        item_cf_books = ItemBasedCF.recommend(request.user.id, top_n=10)
        content_books = ContentBasedRecommender.recommend(request.user.id, top_n=10)

    context = {
        'user_cf_books': user_cf_books,
        'item_cf_books': item_cf_books,
        'content_books': content_books,
        'hot_books': hot_books,
        'has_recommendations': bool(user_cf_books or item_cf_books or content_books),
    }
    return render(request, 'recommender/home.html', context)


@login_required
def recommend_compare_view(request):
    """推荐算法对比页面（含量化对比统计）"""
    user_id = request.user.id
    user_cf_books = UserBasedCF.recommend(user_id, top_n=10)
    item_cf_books = ItemBasedCF.recommend(user_id, top_n=10)
    content_books = ContentBasedRecommender.recommend(user_id, top_n=10)

    # 计算推荐结果重叠度
    ucf_ids = set(b.id for b in user_cf_books)
    icf_ids = set(b.id for b in item_cf_books)
    cb_ids = set(b.id for b in content_books)

    def _overlap(s1, s2):
        common = len(s1 & s2)
        only1 = len(s1 - s2)
        only2 = len(s2 - s1)
        total = only1 + common + only2
        return {
            'common': common,
            'only1': only1,
            'only2': only2,
            'common_pct': round(common / total * 100) if total else 0,
            'only1_pct': round(only1 / total * 100) if total else 0,
            'only2_pct': round(only2 / total * 100) if total else 0,
        }

    ucf_icf = _overlap(ucf_ids, icf_ids)
    ucf_cb = _overlap(ucf_ids, cb_ids)
    icf_cb = _overlap(icf_ids, cb_ids)

    overlap_stats = {
        'ucf_icf_common': ucf_icf['common'], 'ucf_icf_only1': ucf_icf['only1'], 'ucf_icf_only2': ucf_icf['only2'],
        'ucf_icf_common_pct': ucf_icf['common_pct'], 'ucf_icf_only1_pct': ucf_icf['only1_pct'], 'ucf_icf_only2_pct': ucf_icf['only2_pct'],
        'ucf_cb_common': ucf_cb['common'], 'ucf_cb_only1': ucf_cb['only1'], 'ucf_cb_only2': ucf_cb['only2'],
        'ucf_cb_common_pct': ucf_cb['common_pct'], 'ucf_cb_only1_pct': ucf_cb['only1_pct'], 'ucf_cb_only2_pct': ucf_cb['only2_pct'],
        'icf_cb_common': icf_cb['common'], 'icf_cb_only1': icf_cb['only1'], 'icf_cb_only2': icf_cb['only2'],
        'icf_cb_common_pct': icf_cb['common_pct'], 'icf_cb_only1_pct': icf_cb['only1_pct'], 'icf_cb_only2_pct': icf_cb['only2_pct'],
    }

    context = {
        'user_cf_books': user_cf_books,
        'item_cf_books': item_cf_books,
        'content_books': content_books,
        'overlap_stats': overlap_stats if any([ucf_ids, icf_ids, cb_ids]) else None,
    }
    return render(request, 'recommender/compare.html', context)
