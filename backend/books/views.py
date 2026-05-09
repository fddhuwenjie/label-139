"""图书模块视图"""
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q

from .models import Book, Category, Rating, BrowseHistory, SystemLog
from recommender.algorithms import get_similar_books


def book_list_view(request):
    """图书列表页（分类/搜索）"""
    category_id = request.GET.get('category')
    search_q = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'rating')

    books = Book.objects.select_related('category').all()

    if category_id:
        books = books.filter(category_id=category_id)
    if search_q:
        books = books.filter(
            Q(title__icontains=search_q) |
            Q(author__icontains=search_q) |
            Q(tags__icontains=search_q) |
            Q(description__icontains=search_q)
        )

    if sort == 'rating':
        books = books.order_by('-avg_rating', '-rating_count')
    elif sort == 'new':
        books = books.order_by('-id')
    elif sort == 'popular':
        books = books.order_by('-rating_count')

    paginator = Paginator(books, 12)
    page = request.GET.get('page', 1)
    books_page = paginator.get_page(page)

    categories = Category.objects.all()

    context = {
        'books': books_page,
        'categories': categories,
        'current_category': category_id,
        'search_q': search_q,
        'sort': sort,
    }
    return render(request, 'books/list.html', context)


def book_detail_view(request, book_id):
    """图书详情页"""
    book = get_object_or_404(Book, id=book_id)

    # 记录浏览历史
    if request.user.is_authenticated:
        BrowseHistory.objects.create(user=request.user, book=book)

    # 获取评分评论
    ratings = Rating.objects.filter(book=book).select_related('user').order_by('-created_at')[:20]

    # 用户自己的评分
    user_rating = None
    if request.user.is_authenticated:
        user_rating = Rating.objects.filter(user=request.user, book=book).first()

    # 相关推荐
    similar_books = get_similar_books(book.id, top_n=6)

    context = {
        'book': book,
        'ratings': ratings,
        'user_rating': user_rating,
        'similar_books': similar_books,
    }
    return render(request, 'books/detail.html', context)


@login_required
def rate_book_view(request, book_id):
    """评分/评论"""
    if request.method == 'POST':
        book = get_object_or_404(Book, id=book_id)
        score = float(request.POST.get('score', 3))
        comment = request.POST.get('comment', '').strip()

        score = max(1.0, min(5.0, score))

        rating, created = Rating.objects.update_or_create(
            user=request.user, book=book,
            defaults={'score': score, 'comment': comment}
        )

        # 更新图书平均评分
        from django.db.models import Avg, Count
        agg = Rating.objects.filter(book=book).aggregate(
            avg=Avg('score'), cnt=Count('id')
        )
        book.avg_rating = round(agg['avg'] or 0, 1)
        book.rating_count = agg['cnt'] or 0
        book.save(update_fields=['avg_rating', 'rating_count'])

        action = '评分' if created else '更新评分'
        messages.success(request, f'{action}成功')
        SystemLog.objects.create(
            log_type='user_action',
            message=f'{request.user.username} 对《{book.title}》{action}: {score}分'
        )

    return redirect('books:detail', book_id=book_id)
