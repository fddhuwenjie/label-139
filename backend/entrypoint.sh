#!/bin/bash
set -e

echo "等待 MySQL 启动..."
until python -c "
import os, MySQLdb
MySQLdb.connect(
    host=os.environ.get('DB_HOST', 'db'),
    port=int(os.environ.get('DB_PORT', '3306')),
    user=os.environ.get('DB_USER', 'root'),
    passwd=os.environ.get('DB_PASSWORD', 'root123456')
)
print('MySQL 已就绪')
" 2>/dev/null; do
    echo "MySQL 尚未就绪，等待中..."
    sleep 3
done

echo "执行数据库迁移..."
python manage.py migrate --noinput

echo "收集静态文件..."
python manage.py collectstatic --noinput 2>/dev/null || true

echo "初始化数据..."
python init_data.py

echo "启动服务器 (端口 8081)..."
exec gunicorn book_recommend.wsgi:application \
    --bind 0.0.0.0:8081 \
    --workers 2 \
    --timeout 120 \
    --access-logfile - \
    --error-logfile -
