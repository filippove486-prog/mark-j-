import os
import json
import base64
from io import BytesIO
from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS
import requests
from PIL import Image
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.urandom(24)
CORS(app)

# Конфигурация OpenRouter
OPENROUTER_API_KEY = os.getenv("sk-WosjiUZJr7LUBJk76RZlnvslNRzd7k1f")
API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "meta-llama/llama-3-8b-instruct:free"

def compress_image(image_file, max_size=(512, 512)):
    """Сжимаем изображение для экономии памяти"""
    try:
        img = Image.open(image_file)
        
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
        
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        buffered = BytesIO()
        img.save(buffered, format="JPEG", quality=60, optimize=True)
        buffered.seek(0)
        
        img_str = base64.b64encode(buffered.read()).decode()
        return f"data:image/jpeg;base64,{img_str}"
    except Exception as e:
        print(f"Image error: {e}")
        return None

def call_openrouter(messages):
    """Вызов API OpenRouter"""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": 500,
        "temperature": 0.7
    }
    
    try:
        response = requests.post(API_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"API Error: {e}")
        return "Ошибка. Попробуйте позже."

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/chat', methods=['POST'])
def chat():
    if 'history' not in session:
        session['history'] = []
    
    user_message = request.form.get('message', '').strip()
    image_file = request.files.get('image')
    
    if len(session['history']) > 20:
        session['history'] = session['history'][-10:]
    
    image_data = None
    if image_file and image_file.filename:
        image_data = compress_image(image_file)
    
    if not user_message and not image_data:
        return jsonify({"error": "Пустое сообщение"})
    
    # Формируем сообщение для API
    user_content = []
    
    if user_message:
        user_content.append({"type": "text", "text": user_message})
    
    if image_data:
        user_content.append({
            "type": "image_url",
            "image_url": {
                "url": image_data,
                "detail": "low"
            }
        })
    
    # Добавляем в историю
    session['history'].append({
        "role": "user", 
        "content": user_message if not image_data else "Изображение + текст"
    })
    
    # Формируем сообщения для API
    api_messages = [
        {"role": "system", "content": "Ты полезный ассистент. Отвечай кратко и по делу."}
    ]
    
    # Добавляем историю
    for msg in session['history']:
        if isinstance(msg['content'], str):
            api_messages.append({"role": msg['role'], "content": msg['content']})
    
    # Добавляем текущее сообщение с изображением
    if image_data:
        api_messages.append({
            "role": "user",
            "content": user_content
        })
    elif user_message:
        api_messages.append({"role": "user", "content": user_message})
    
    # Получаем ответ от модели
    response = call_openrouter(api_messages)
    
    # Сохраняем ответ в истории
    session['history'].append({"role": "assistant", "content": response})
    session.modified = True
    
    return jsonify({
        "response": response,
        "image_data": image_data
    })

@app.route('/clear', methods=['POST'])
def clear_chat():
    session['history'] = []
    return jsonify({"status": "История очищена"})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)