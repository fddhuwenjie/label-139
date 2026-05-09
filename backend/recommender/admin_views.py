"""后台管理视图"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.paginator import Paginator

from books.models import Book, Category, Rating, SystemLog
from .algorithms import UserBasedCF, ItemBasedCF, ContentBasedRecommender
from .evaluation import evaluate_all_algorithms


def is_admin(user):
    return user.is_staff or user.is_superuser


@login_required
@user_passes_test(is_admin)
def admin_dashboard(request):
    """后台首页"""
    context = {
        'user_count': User.objects.count(),
        'book_count': Book.objects.count(),
        'rating_count': Rating.objects.count(),
        'category_count': Category.objects.count(),
        'recent_logs': SystemLog.objects.all()[:10],
    }
    return render(request, 'admin_panel/dashboard.html', context)


@login_required
@user_passes_test(is_admin)
def admin_users(request):
    """用户管理"""
    users = User.objects.all().order_by('-date_joined')
    paginator = Paginator(users, 20)
    page = request.GET.get('page', 1)
    context = {'users': paginator.get_page(page)}
    return render(request, 'admin_panel/users.html', context)


@login_required
@user_passes_test(is_admin)
def admin_user_edit(request, user_id=None):
    """用户编辑/新增"""
    edit_user = get_object_or_404(User, id=user_id) if user_id else None

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()
        is_staff = request.POST.get('is_staff') == 'on'

        if not username:
            messages.error(request, '用户名不能为空')
            return render(request, 'admin_panel/user_edit.html', {'edit_user': edit_user})

        # 检查用户名是否重复（排除自身）
        qs = User.objects.filter(username=username)
        if edit_user:
            qs = qs.exclude(id=edit_user.id)
        if qs.exists():
            messages.error(request, '用户名已存在')
            return render(request, 'admin_panel/user_edit.html', {'edit_user': edit_user})

        if edit_user is None:
            # 新增用户必须设置密码
            if not password:
                messages.error(request, '新用户必须设置密码')
                return render(request, 'admin_panel/user_edit.html', {'edit_user': edit_user})
            edit_user = User.objects.create_user(username=username, email=email, password=password)
            edit_user.is_staff = is_staff
            edit_user.is_superuser = is_staff
            edit_user.save()
            SystemLog.objects.create(log_type='user_action', message=f'管理员新增用户: {username}')
            messages.success(request, '用户创建成功')
        else:
            edit_user.username = username
            edit_user.email = email
            edit_user.is_staff = is_staff
            edit_user.is_superuser = is_staff
            if password:
                edit_user.set_password(password)
            edit_user.save()
            SystemLog.objects.create(log_type='user_action', message=f'管理员编辑用户: {username}')
            messages.success(request, '用户信息已更新')

        return redirect('admin_panel:users')

    context = {'edit_user': edit_user}
    return render(request, 'admin_panel/user_edit.html', context)


@login_required
@user_passes_test(is_admin)
def admin_user_delete(request, user_id):
    """删除用户"""
    del_user = get_object_or_404(User, id=user_id)
    if del_user == request.user:
        messages.error(request, '不能删除当前登录的管理员账号')
        return redirect('admin_panel:users')
    username = del_user.username
    del_user.delete()
    SystemLog.objects.create(log_type='user_action', message=f'管理员删除用户: {username}')
    messages.success(request, f'用户 {username} 已删除')
    return redirect('admin_panel:users')


@login_required
@user_passes_test(is_admin)
def admin_books(request):
    """图书管理"""
    books = Book.objects.select_related('category').all().order_by('-id')
    paginator = Paginator(books, 20)
    page = request.GET.get('page', 1)
    context = {
        'books': paginator.get_page(page),
        'categories': Category.objects.all(),
    }
    return render(request, 'admin_panel/books.html', context)


@login_required
@user_passes_test(is_admin)
def admin_book_edit(request, book_id=None):
    """图书编辑/新增"""
    book = get_object_or_404(Book, id=book_id) if book_id else None

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        author = request.POST.get('author', '').strip()
        publisher = request.POST.get('publisher', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        tags = request.POST.get('tags', '').strip()
        cover_url = request.POST.get('cover_url', '').strip()

        if not title:
            messages.error(request, '书名不能为空')
            return redirect('admin_panel:books')

        if book is None:
            book = Book()
        book.title = title
        book.author = author
        book.publisher = publisher
        book.description = description
        book.tags = tags
        book.cover_url = cover_url
        if category_id:
            book.category_id = int(category_id)
        book.save()

        messages.success(request, '保存成功')
        return redirect('admin_panel:books')

    context = {
        'book': book,
        'categories': Category.objects.all(),
    }
    return render(request, 'admin_panel/book_edit.html', context)


@login_required
@user_passes_test(is_admin)
def admin_book_delete(request, book_id):
    """删除图书"""
    book = get_object_or_404(Book, id=book_id)
    book.delete()
    messages.success(request, '删除成功')
    return redirect('admin_panel:books')


@login_required
@user_passes_test(is_admin)
def admin_logs(request):
    """系统日志"""
    log_type = request.GET.get('type', '')
    logs = SystemLog.objects.all()
    if log_type:
        logs = logs.filter(log_type=log_type)
    paginator = Paginator(logs, 30)
    page = request.GET.get('page', 1)
    context = {
        'logs': paginator.get_page(page),
        'current_type': log_type,
    }
    return render(request, 'admin_panel/logs.html', context)


@login_required
@user_passes_test(is_admin)
def admin_run_algorithm(request):
    """手动触发算法计算"""
    if request.method == 'POST':
        algo = request.POST.get('algorithm', '')
        results = {}
        test_users = User.objects.filter(is_staff=False)[:5]

        for user in test_users:
            if algo == 'user_cf':
                books = UserBasedCF.recommend(user.id, top_n=5)
            elif algo == 'item_cf':
                books = ItemBasedCF.recommend(user.id, top_n=5)
            elif algo == 'content':
                books = ContentBasedRecommender.recommend(user.id, top_n=5)
            else:
                books = []
            results[user.username] = [b.title for b in books]

        SystemLog.objects.create(
            log_type='algorithm',
            message=f'管理员手动触发算法: {algo}，为{len(results)}个用户生成推荐'
        )
        messages.success(request, f'算法 {algo} 运行完成')
        context = {
            'results': results,
            'algorithm': algo,
        }
        return render(request, 'admin_panel/algorithm_result.html', context)

    return render(request, 'admin_panel/run_algorithm.html')


@login_required
@user_passes_test(is_admin)
def admin_evaluation(request):
    """离线评估指标页面"""
    results = None
    k = 10

    if request.method == 'POST':
        k = int(request.POST.get('k', 10))
        results = evaluate_all_algorithms(k=k)

    context = {
        'results': results,
        'k': k,
    }
    return render(request, 'admin_panel/evaluation.html', context)
