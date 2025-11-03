# server.py
from flask import Flask, request, jsonify, render_template_string
import secrets
import datetime
from collections import defaultdict
import threading

app = Flask(__name__)

# Хранилище данных
users = {}  # registered users: {username: {password, api_key}}
messages = defaultdict(list)  # messages by username
active_connections = {}  # active connections tracking

# Генерация API ключа
def generate_api_key():
    return secrets.token_hex(16)

# HTML страница для мониторинга
MONITOR_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>📡 Мониторинг сообщений</title>
    <meta charset="utf-8">
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; }
        .header { background: #2c3e50; color: white; padding: 20px; border-radius: 10px; }
        .stats { display: flex; gap: 20px; margin: 20px 0; }
        .stat-card { background: white; padding: 15px; border-radius: 8px; flex: 1; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        .messages { background: white; padding: 20px; border-radius: 8px; margin-top: 20px; }
        .message { border-left: 4px solid #3498db; padding: 10px; margin: 10px 0; background: #f8f9fa; }
        .user-list { background: white; padding: 15px; border-radius: 8px; margin-top: 20px; }
        .user { padding: 8px; margin: 5px 0; background: #e8f4fd; border-radius: 5px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📡 Система мониторинга сообщений</h1>
            <p>Сервер запущен: {{ server_start_time }}</p>
        </div>

        <div class="stats">
            <div class="stat-card">
                <h3>👥 Пользователи</h3>
                <p style="font-size: 24px; margin: 10px 0; color: #2c3e50;">{{ users_count }}</p>
            </div>
            <div class="stat-card">
                <h3>📨 Сообщения</h3>
                <p style="font-size: 24px; margin: 10px 0; color: #2c3e50;">{{ total_messages }}</p>
            </div>
            <div class="stat-card">
                <h3>🟢 Активные</h3>
                <p style="font-size: 24px; margin: 10px 0; color: #27ae60;">{{ active_users }}</p>
            </div>
        </div>

        <div style="display: flex; gap: 20px;">
            <div style="flex: 2;">
                <div class="messages">
                    <h3>📝 Последние сообщения</h3>
                    {% for msg in recent_messages %}
                    <div class="message">
                        <strong>👤 {{ msg.sender }}</strong> →
                        <strong>👥 {{ msg.receiver or 'ВСЕМ' }}</strong>
                        <br>
                        {{ msg.message }}
                        <br>
                        <small style="color: #666;">🕒 {{ msg.timestamp }}</small>
                        <small style="color: #666;">📍 {{ msg.ip }}</small>
                    </div>
                    {% endfor %}
                </div>
            </div>

            <div style="flex: 1;">
                <div class="user-list">
                    <h3>👤 Зарегистрированные пользователи</h3>
                    {% for user in all_users %}
                    <div class="user">
                        <strong>{{ user.username }}</strong>
                        {% if user.last_seen %}
                        <br><small>🕒 Был онлайн: {{ user.last_seen }}</small>
                        {% endif %}
                        {% if user.is_active %}
                        <span style="color: green; float: right;">🟢</span>
                        {% else %}
                        <span style="color: red; float: right;">🔴</span>
                        {% endif %}
                    </div>
                    {% endfor %}
                </div>
            </div>
        </div>
    </div>

    <script>
        setTimeout(() => { location.reload(); }, 5000);
    </script>
</body>
</html>
"""

@app.route('/')
def monitor():
    """Страница мониторинга"""
    recent_msg_list = []
    for username, msg_list in messages.items():
        recent_msg_list.extend(msg_list[-5:])  # Последние 5 сообщений от каждого пользователя

    recent_msg_list.sort(key=lambda x: x['timestamp'], reverse=True)
    recent_msg_list = recent_msg_list[:20]  # Последние 20 сообщений всего

    user_list = []
    for username, user_data in users.items():
        user_list.append({
            'username': username,
            'last_seen': active_connections.get(username, {}).get('last_seen'),
            'is_active': username in active_connections
        })

    return render_template_string(MONITOR_HTML,
        server_start_time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        users_count=len(users),
        total_messages=sum(len(msg_list) for msg_list in messages.values()),
        active_users=len(active_connections),
        recent_messages=recent_msg_list,
        all_users=user_list
    )

@app.route('/api/register', methods=['POST'])
def register():
    """Регистрация нового пользователя"""
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400

    if username in users:
        return jsonify({'error': 'Username already exists'}), 400

    api_key = generate_api_key()
    users[username] = {
        'password': password,  # В реальном приложении нужно хэшировать!
        'api_key': api_key,
        'created_at': datetime.datetime.now().isoformat()
    }

    return jsonify({
        'status': 'success',
        'message': 'User registered successfully',
        'api_key': api_key,
        'username': username
    })

@app.route('/api/login', methods=['POST'])
def login():
    """Вход пользователя"""
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if username not in users or users[username]['password'] != password:
        return jsonify({'error': 'Invalid credentials'}), 401

    # Обновляем информацию о подключении
    active_connections[username] = {
        'ip': request.remote_addr,
        'last_seen': datetime.datetime.now().isoformat(),
        'user_agent': request.headers.get('User-Agent', 'Unknown')
    }

    return jsonify({
        'status': 'success',
        'message': 'Login successful',
        'api_key': users[username]['api_key'],
        'username': username
    })

def verify_api_key():
    """Проверка API ключа"""
    api_key = request.headers.get('Authorization') or request.args.get('api_key')
    if not api_key:
        return None

    for username, user_data in users.items():
        if user_data['api_key'] == api_key:
            # Обновляем время последней активности
            active_connections[username] = {
                'ip': request.remote_addr,
                'last_seen': datetime.datetime.now().isoformat(),
                'user_agent': request.headers.get('User-Agent', 'Unknown')
            }
            return username
    return None

@app.route('/api/send_message', methods=['POST'])
def send_message():
    """Отправка сообщения"""
    username = verify_api_key()
    if not username:
        return jsonify({'error': 'Invalid API key'}), 401

    data = request.get_json()
    message = data.get('message')
    receiver = data.get('receiver')  # Если None - сообщение для всех

    if not message:
        return jsonify({'error': 'Message is required'}), 400

    message_data = {
        'sender': username,
        'receiver': receiver,
        'message': message,
        'timestamp': datetime.datetime.now().isoformat(),
        'ip': request.remote_addr
    }

    if receiver:
        # Личное сообщение
        if receiver not in users:
            return jsonify({'error': 'Receiver not found'}), 404
        messages[receiver].append(message_data)
    else:
        # Сообщение для всех
        for user in users:
            messages[user].append(message_data)

    # Также сохраняем у отправителя
    messages[username].append(message_data)

    return jsonify({
        'status': 'success',
        'message': 'Message sent successfully',
        'receiver': receiver or 'ALL'
    })

@app.route('/api/get_messages', methods=['GET'])
def get_messages():
    """Получение сообщений пользователя"""
    username = verify_api_key()
    if not username:
        return jsonify({'error': 'Invalid API key'}), 401

    user_messages = messages.get(username, [])

    return jsonify({
        'status': 'success',
        'username': username,
        'message_count': len(user_messages),
        'messages': user_messages[-50:]  # Последние 50 сообщений
    })

@app.route('/api/users', methods=['GET'])
def get_users():
    """Получение списка пользователей"""
    username = verify_api_key()
    if not username:
        return jsonify({'error': 'Invalid API key'}), 401

    user_list = []
    for user in users:
        user_list.append({
            'username': user,
            'is_online': user in active_connections,
            'last_seen': active_connections.get(user, {}).get('last_seen')
        })

    return jsonify({
        'status': 'success',
        'users': user_list
    })

@app.route('/api/status', methods=['GET'])
def status():
    """Статус сервера"""
    return jsonify({
        'status': 'running',
        'server_time': datetime.datetime.now().isoformat(),
        'total_users': len(users),
        'online_users': len(active_connections),
        'total_messages': sum(len(msg_list) for msg_list in messages.values())
    })

# Очистка неактивных подключений каждые 5 минут
def clean_inactive_connections():
    while True:
        current_time = datetime.datetime.now()
        inactive_users = []
        for username, connection_data in active_connections.items():
            last_seen = datetime.datetime.fromisoformat(connection_data['last_seen'])
            if (current_time - last_seen).total_seconds() > 300:  # 5 минут
                inactive_users.append(username)

        for username in inactive_users:
            del active_connections[username]

        threading.Event().wait(300)  # Проверять каждые 5 минут

if __name__ == '__main__':
    # Запускаем очистку неактивных подключений в фоне
    cleaner_thread = threading.Thread(target=clean_inactive_connections, daemon=True)
    cleaner_thread.start()

    print("🚀 Сервер запускается...")
    print("📊 Мониторинг: http://localhost:5000")
    print("🔑 API доступен по адресу: http://localhost:5000/api/")
    app.run(host='0.0.0.0', port=5000, debug=True)