"""
lgtools - 在线洛谷工具
"""
from app.init import app, init_scheduler

init_scheduler(app)

# gunicorn main:app -w 1 -b 0.0.0.0:8002 --timeout 30
if __name__ == '__main__':
    # app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.run(host='0.0.0.0', port=8000)
