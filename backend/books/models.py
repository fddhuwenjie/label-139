"""图书相关模型"""
from django.db import models
from django.contrib.auth.models import User


class Category(models.Model):
    """图书分类"""
    name = models.CharField('分类名称', max_length=50, unique=True)
    description = models.TextField('分类描述', blank=True, default='')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        db_table = 'book_category'
        verbose_name = '图书分类'
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.name


class Book(models.Model):
    """图书信息"""
    title = models.CharField('书名', max_length=200)
    author = models.CharField('作者', max_length=100)
    publisher = models.CharField('出版社', max_length=100, blank=True, default='')
    publish_date = models.CharField('出版日期', max_length=20, blank=True, default='')
    isbn = models.CharField('ISBN', max_length=20, blank=True, default='')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True,
                                 verbose_name='分类', related_name='books')
    description = models.TextField('简介', blank=True, default='')
    cover_url = models.URLField('封面URL', max_length=500, blank=True, default='')
    avg_rating = models.FloatField('平均评分', default=0.0)
    rating_count = models.IntegerField('评分人数', default=0)
    tags = models.CharField('标签', max_length=500, blank=True, default='',
                            help_text='逗号分隔的标签')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'book_info'
        verbose_name = '图书'
        verbose_name_plural = verbose_name
        ordering = ['-avg_rating']

    def __str__(self):
        return f'{self.title} - {self.author}'

    def get_tags_list(self):
        if self.tags:
            return [t.strip() for t in self.tags.split(',') if t.strip()]
        return []


class Rating(models.Model):
    """用户评分"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='用户',
                             related_name='ratings')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, verbose_name='图书',
                             related_name='ratings')
    score = models.FloatField('评分', help_text='1-5分')
    comment = models.TextField('评论', blank=True, default='')
    created_at = models.DateTimeField('评分时间', auto_now_add=True)

    class Meta:
        db_table = 'book_rating'
        verbose_name = '评分'
        verbose_name_plural = verbose_name
        unique_together = ('user', 'book')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} -> {self.book.title}: {self.score}'


class BrowseHistory(models.Model):
    """浏览历史"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='用户',
                             related_name='browse_history')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, verbose_name='图书',
                             related_name='browse_history')
    created_at = models.DateTimeField('浏览时间', auto_now_add=True)

    class Meta:
        db_table = 'browse_history'
        verbose_name = '浏览历史'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']


class SystemLog(models.Model):
    """系统日志"""
    LOG_TYPES = (
        ('algorithm', '算法运行'),
        ('user_action', '用户操作'),
        ('system', '系统事件'),
    )
    log_type = models.CharField('日志类型', max_length=20, choices=LOG_TYPES)
    message = models.TextField('日志内容')
    extra_data = models.TextField('附加数据', blank=True, default='')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        db_table = 'system_log'
        verbose_name = '系统日志'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.log_type}] {self.message[:50]}'
