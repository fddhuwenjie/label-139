"""用户模块视图"""
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages

from books.models import Rating, BrowseHistory, SystemLog


def register_view(request):
    """用户注册"""
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        password2 = request.POST.get('password2', '').strip()
        email = request.POST.get('email', '').strip()

        if not username or not password:
            messages.error(request, '用户名和密码不能为空')
            return render(request, 'users/register.html')

        if password != password2:
            messages.error(request, '两次密码不一致')
            return render(request, 'users/register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, '用户名已存在')
            return render(request, 'users/register.html')

        user = User.objects.create_user(username=username, password=password, email=email)
        SystemLog.objects.create(log_type='user_action', message=f'新用户注册: {username}')
        login(request, user)
        messages.success(request, '注册成功')
        return redirect('home')

    return render(request, 'users/register.html')


def login_view(request):
    """用户登录"""
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            SystemLog.objects.create(log_type='user_action', message=f'用户登录: {username}')
            messages.success(request, f'欢迎回来，{username}')
            return redirect('home')
        else:
            messages.error(request, '用户名或密码错误')
            return render(request, 'users/login.html', {
                'login_username': username,
                'login_password': password,
            })

    return render(request, 'users/login.html')


def logout_view(request):
    """用户注销"""
    if request.user.is_authenticated:
        SystemLog.objects.create(log_type='user_action', message=f'用户注销: {request.user.username}')
    logout(request)
    messages.success(request, '已退出登录')
    return redirect('home')


@login_required
def profile_view(request):
    """个人中心"""
    user = request.user
    ratings = Rating.objects.filter(user=user).select_related('book').order_by('-created_at')[:20]
    history = BrowseHistory.objects.filter(user=user).select_related('book').order_by('-created_at')[:20]

    context = {
        'ratings': ratings,
        'history': history,
        'rating_count': Rating.objects.filter(user=user).count(),
    }
    return render(request, 'users/profile.html', context)
