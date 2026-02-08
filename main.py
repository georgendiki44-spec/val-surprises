# Valentine Surprise Creator - Production Ready
import os
import random
import string
import json
import base64
import uuid
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from flask import Flask, request, render_template_string, jsonify, send_from_directory
from markupsafe import escape
import time
import threading
import schedule
import atexit
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Configuration
app.secret_key = os.environ.get("SECRET_KEY", "valentine-magic-2024")
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Storage configuration
UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'uploads')
EXPIRE_DAYS = int(os.environ.get('EXPIRE_DAYS', '30'))
CLEANUP_INTERVAL = int(os.environ.get('CLEANUP_INTERVAL', '3600'))  # 1 hour in seconds

# Create upload directories
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(os.path.join(UPLOAD_FOLDER, 'music'), exist_ok=True)
os.makedirs(os.path.join(UPLOAD_FOLDER, 'images'), exist_ok=True)

# In-memory storage for metadata only (file paths, not actual files)
surprises = {}
view_counts = {}

# Themes
THEMES = {
    "romantic": {
        "name": "Romantic Red",
        "bg": "linear-gradient(135deg, #ff0000 0%, #ff3366 25%, #ff6699 50%, #ff99cc 75%, #ffcce6 100%)",
        "accent": "#ffffff",
        "text": "#ffffff",
        "glass": "rgba(255, 255, 255, 0.25)"
    },
    "rose": {
        "name": "Rose Gold",
        "bg": "linear-gradient(135deg, #b76e79 0%, #d4a5a5 25%, #e6c7c7 50%, #f4e1e1 75%, #ffffff 100%)",
        "accent": "#ffffff",
        "text": "#ffffff",
        "glass": "rgba(255, 255, 255, 0.25)"
    },
    "elegant": {
        "name": "Elegant Purple",
        "bg": "linear-gradient(135deg, #6a0dad 0%, #8a2be2 25%, #9370db 50%, #ba55d3 75%, #dda0dd 100%)",
        "accent": "#ffffff",
        "text": "#ffffff",
        "glass": "rgba(255, 255, 255, 0.25)"
    }
}

# Sweet words for animation
SWEET_WORDS = ["LOVE", "KISS", "HUG", "CUTE", "DEAR", "SWEET", "HONEY", "DARLING", "ANGEL", "HEART"]

# Allowed file extensions
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
ALLOWED_AUDIO_EXTENSIONS = {'mp3', 'wav', 'ogg', 'm4a'}


def generate_code():
    """Generate a unique 8-character code for the surprise."""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))


def allowed_file(filename, file_type='image'):
    """Check if the file extension is allowed."""
    if '.' not in filename:
        return False

    ext = filename.rsplit('.', 1)[1].lower()

    if file_type == 'image':
        return ext in ALLOWED_IMAGE_EXTENSIONS
    elif file_type == 'audio':
        return ext in ALLOWED_AUDIO_EXTENSIONS

    return False


def save_uploaded_file(file, file_type='image'):
    """Save uploaded file to disk and return the file path."""
    if not file or file.filename == '':
        return None

    # Generate unique filename
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"

    # Determine upload directory
    if file_type == 'image':
        upload_dir = os.path.join(UPLOAD_FOLDER, 'images')
    else:  # audio
        upload_dir = os.path.join(UPLOAD_FOLDER, 'music')

    # Create directory if it doesn't exist
    os.makedirs(upload_dir, exist_ok=True)

    # Save file
    file_path = os.path.join(upload_dir, filename)
    file.save(file_path)

    return file_path


def cleanup_expired():
    """Clean up expired surprises and their associated files."""
    now = datetime.now()
    expired = []

    # Find expired surprises
    for code, surprise in surprises.items():
        if 'expires' in surprise and now > surprise['expires']:
            expired.append(code)

    # Clean up expired surprises
    for code in expired:
        surprise = surprises.pop(code, None)
        view_counts.pop(code, None)

        if surprise:
            # Delete associated files
            if surprise.get('music_path'):
                try:
                    if os.path.exists(surprise['music_path']):
                        os.remove(surprise['music_path'])
                except:
                    pass

            if surprise.get('background_path'):
                try:
                    if os.path.exists(surprise['background_path']):
                        os.remove(surprise['background_path'])
                except:
                    pass

    print(f"Cleanup: Removed {len(expired)} expired surprises")
    return len(expired)


def cleanup_old_files():
    """Clean up orphaned files in upload directories."""
    # Get all files in upload directories
    music_files = set()
    image_files = set()

    music_dir = os.path.join(UPLOAD_FOLDER, 'music')
    image_dir = os.path.join(UPLOAD_FOLDER, 'images')

    if os.path.exists(music_dir):
        music_files = set(os.listdir(music_dir))

    if os.path.exists(image_dir):
        image_files = set(os.listdir(image_dir))

    # Get files referenced in surprises
    referenced_music = set()
    referenced_images = set()

    for surprise in surprises.values():
        if surprise.get('music_path'):
            filename = os.path.basename(surprise['music_path'])
            referenced_music.add(filename)

        if surprise.get('background_path'):
            filename = os.path.basename(surprise['background_path'])
            referenced_images.add(filename)

    # Find orphaned files
    orphaned_music = music_files - referenced_music
    orphaned_images = image_files - referenced_images

    # Delete orphaned files
    deleted_count = 0

    for filename in orphaned_music:
        try:
            file_path = os.path.join(music_dir, filename)
            if os.path.exists(file_path):
                # Check if file is old (created more than 1 day ago)
                file_age = datetime.now() - datetime.fromtimestamp(os.path.getctime(file_path))
                if file_age.days > 1:
                    os.remove(file_path)
                    deleted_count += 1
        except:
            pass

    for filename in orphaned_images:
        try:
            file_path = os.path.join(image_dir, filename)
            if os.path.exists(file_path):
                # Check if file is old (created more than 1 day ago)
                file_age = datetime.now() - datetime.fromtimestamp(os.path.getctime(file_path))
                if file_age.days > 1:
                    os.remove(file_path)
                    deleted_count += 1
        except:
            pass

    print(f"Cleanup: Removed {deleted_count} orphaned files")
    return deleted_count


def run_cleanup():
    """Run cleanup tasks."""
    while True:
        try:
            cleanup_expired()
            cleanup_old_files()
        except Exception as e:
            print(f"Cleanup error: {e}")

        # Sleep for the configured interval
        time.sleep(CLEANUP_INTERVAL)


def start_cleanup_thread():
    """Start the cleanup thread."""
    cleanup_thread = threading.Thread(target=run_cleanup, daemon=True)
    cleanup_thread.start()
    return cleanup_thread


# Start cleanup thread when module loads
cleanup_thread = start_cleanup_thread()


@app.route('/')
def home():
    """Render the home page with the surprise creation form."""
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>💝 Valentine Surprise Creator</title>
        <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
        <link href="https://fonts.googleapis.com/css2?family=Dancing+Script:wght@400;700&family=Pacifico&family=Sacramento&display=swap" rel="stylesheet">
        <style>
            /* Reset and Base */
            * { 
                margin: 0; 
                padding: 0; 
                box-sizing: border-box;
                -webkit-tap-highlight-color: transparent;
            }

            html, body {
                width: 100%;
                height: 100%;
                overflow: hidden;
                position: fixed;
            }

            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #ff0000 0%, #ff3366 50%, #ff6699 100%);
                color: white;
                position: fixed;
                width: 100%;
                height: 100%;
                overflow-y: auto;
                -webkit-overflow-scrolling: touch;
                touch-action: pan-y;
            }

            /* Performance optimizations */
            .animate-on-scroll {
                will-change: transform, opacity;
            }

            /* Main Container */
            .main-container {
                position: relative;
                min-height: 100vh;
                display: flex;
                flex-direction: column;
            }

            /* Header */
            .header {
                text-align: center;
                padding: 20px 15px;
                width: 100%;
                background: rgba(255, 255, 255, 0.15);
                border-bottom: 2px solid rgba(255, 255, 255, 0.3);
                position: sticky;
                top: 0;
                z-index: 10;
                animation: fadeInDown 0.5s ease-out;
            }

            h1 {
                font-family: 'Pacifico', cursive;
                font-size: 3.5rem;
                margin-bottom: 10px;
                text-shadow: 0 0 30px rgba(255, 255, 255, 0.9);
                animation: heartbeat 1.5s infinite;
                line-height: 1.2;
            }

            .subtitle {
                font-family: 'Dancing Script', cursive;
                font-size: 2rem;
                text-shadow: 0 0 15px rgba(255, 255, 255, 0.8);
                line-height: 1.2;
            }

            /* Form Container */
            .form-container {
                background: rgba(255, 255, 255, 0.2);
                border-radius: 25px;
                padding: 20px;
                margin: 15px;
                border: 3px solid rgba(255, 255, 255, 0.4);
                box-shadow: 0 15px 40px rgba(255, 255, 255, 0.3);
                margin-bottom: 100px;
                position: relative;
                overflow: hidden;
                animation: fadeInUp 0.8s ease-out;
            }

            .form-background {
                position: absolute;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                object-fit: cover;
                opacity: 0.3;
                z-index: 1;
                display: none;
            }

            .form-content {
                position: relative;
                z-index: 2;
            }

            /* Form Elements */
            .form-group {
                margin-bottom: 20px;
            }

            label {
                display: block;
                margin-bottom: 8px;
                font-weight: bold;
                font-size: 1.4rem;
                font-family: 'Dancing Script', cursive;
                text-shadow: 0 0 10px rgba(255, 255, 255, 0.9);
            }

            input, textarea, select {
                width: 100%;
                padding: 14px;
                border: 3px solid rgba(255, 255, 255, 0.6);
                border-radius: 15px;
                font-size: 1.2rem;
                background: rgba(255, 255, 255, 0.15);
                color: white;
                font-family: 'Dancing Script', cursive;
                transition: all 0.3s ease;
                font-weight: bold;
            }

            input::placeholder, textarea::placeholder {
                color: rgba(255, 255, 255, 0.7);
                font-weight: normal;
            }

            input:focus, textarea:focus, select:focus {
                outline: none;
                border-color: rgba(255, 255, 255, 0.9);
                background: rgba(255, 255, 255, 0.25);
                box-shadow: 0 0 0 4px rgba(255, 255, 255, 0.3);
                transform: translateY(-2px);
            }

            textarea {
                min-height: 120px;
                resize: vertical;
                max-height: 180px;
            }

            /* File Upload */
            .file-upload {
                position: relative;
                overflow: hidden;
                margin: 10px 0;
            }

            .file-upload input[type="file"] {
                position: absolute;
                top: 0;
                right: 0;
                margin: 0;
                padding: 0;
                font-size: 20px;
                cursor: pointer;
                opacity: 0;
                width: 100%;
                height: 100%;
            }

            .file-upload label {
                display: block;
                padding: 15px;
                background: rgba(255, 255, 255, 0.15);
                border: 3px dashed rgba(255, 255, 255, 0.5);
                border-radius: 15px;
                text-align: center;
                cursor: pointer;
                transition: all 0.3s ease;
                margin-bottom: 0;
            }

            .file-info {
                margin-top: 8px;
                font-size: 0.9rem;
                color: rgba(255, 255, 255, 0.8);
                font-family: 'Dancing Script', cursive;
                text-align: center;
            }

            /* Theme Selector */
            .theme-selector {
                display: flex;
                gap: 10px;
                margin-top: 10px;
                flex-wrap: wrap;
            }

            .theme-btn {
                flex: 1;
                padding: 15px;
                border: 3px solid rgba(255, 255, 255, 0.3);
                border-radius: 15px;
                background: rgba(255, 255, 255, 0.15);
                cursor: pointer;
                text-align: center;
                font-family: 'Dancing Script', cursive;
                font-size: 1.1rem;
                color: white;
                transition: all 0.3s ease;
                min-width: 100px;
                font-weight: bold;
            }

            .theme-btn.active {
                background: rgba(255, 255, 255, 0.3);
                border-color: white;
                box-shadow: 0 0 20px rgba(255, 255, 255, 0.5);
            }

            /* Suggestions */
            .suggestions {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
                gap: 10px;
                margin-top: 10px;
            }

            .suggestion-btn {
                padding: 15px;
                border: 3px solid rgba(255, 255, 255, 0.3);
                border-radius: 15px;
                background: rgba(255, 255, 255, 0.15);
                cursor: pointer;
                text-align: left;
                font-family: 'Dancing Script', cursive;
                font-size: 1rem;
                color: white;
                transition: all 0.3s ease;
                font-weight: bold;
            }

            /* Create Button */
            .create-btn-container {
                position: fixed;
                bottom: 0;
                left: 0;
                width: 100%;
                padding: 15px;
                background: rgba(255, 255, 255, 0.15);
                border-top: 3px solid rgba(255, 255, 255, 0.3);
                z-index: 20;
                box-shadow: 0 -10px 30px rgba(255, 255, 255, 0.2);
            }

            .create-btn {
                display: block;
                width: 100%;
                padding: 20px;
                background: linear-gradient(135deg, rgba(255, 255, 255, 0.3), rgba(255, 255, 255, 0.5));
                color: #ff3366;
                border: 3px solid rgba(255, 255, 255, 0.7);
                border-radius: 20px;
                font-size: 1.6rem;
                font-family: 'Pacifico', cursive;
                cursor: pointer;
                transition: all 0.3s ease;
                text-shadow: 0 0 15px rgba(255, 255, 255, 0.8);
                font-weight: bold;
            }

            .create-btn:active {
                transform: translateY(-3px) scale(0.98);
            }

            /* Link Display Overlay */
            .link-display-overlay {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background: rgba(0, 0, 0, 0.9);
                z-index: 1000;
                display: none;
                justify-content: center;
                align-items: center;
                padding: 20px;
            }

            .link-display {
                background: linear-gradient(135deg, rgba(255, 0, 0, 0.9), rgba(255, 102, 102, 0.9));
                padding: 25px;
                border-radius: 25px;
                border: 4px solid rgba(255, 255, 255, 0.5);
                box-shadow: 0 20px 50px rgba(255, 255, 255, 0.4);
                width: 100%;
                max-width: 500px;
                text-align: center;
                animation: slideUp 0.5s ease-out;
            }

            .link-display h3 {
                font-family: 'Pacifico', cursive;
                font-size: 1.8rem;
                margin-bottom: 15px;
                text-shadow: 0 0 15px rgba(255,255,255,0.8);
            }

            .link-display input {
                width: 100%;
                padding: 15px;
                margin: 15px 0;
                text-align: center;
                font-family: monospace;
                font-size: 1rem;
                background: rgba(255, 255, 255, 0.15);
                border: 3px solid rgba(255, 255, 255, 0.6);
                border-radius: 12px;
                color: white;
                font-weight: bold;
            }

            .share-buttons {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 12px;
                margin-top: 20px;
            }

            .share-btn {
                padding: 14px;
                background: rgba(255, 255, 255, 0.2);
                color: white;
                border: 2px solid rgba(255, 255, 255, 0.5);
                border-radius: 12px;
                font-family: 'Pacifico', cursive;
                cursor: pointer;
                transition: all 0.2s ease;
                text-decoration: none;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 6px;
                font-size: 1rem;
                font-weight: bold;
            }

            /* Animations - Optimized */
            @keyframes fadeInDown {
                from { opacity: 0; transform: translateY(-20px); }
                to { opacity: 1; transform: translateY(0); }
            }

            @keyframes fadeInUp {
                from { opacity: 0; transform: translateY(30px); }
                to { opacity: 1; transform: translateY(0); }
            }

            @keyframes heartbeat {
                0%, 100% { transform: scale(1); }
                50% { transform: scale(1.03); }
            }

            @keyframes slideUp {
                from { opacity: 0; transform: translateY(30px); }
                to { opacity: 1; transform: translateY(0); }
            }

            /* Mobile Optimizations */
            @media (max-width: 768px) {
                h1 { font-size: 2.5rem; }
                .subtitle { font-size: 1.6rem; }
                .form-container { padding: 15px; margin: 10px; }
                .create-btn { font-size: 1.4rem; padding: 16px; }
                .link-display { padding: 20px 15px; }
                .link-display h3 { font-size: 1.6rem; }
            }

            @media (max-width: 480px) {
                h1 { font-size: 2rem; }
                .subtitle { font-size: 1.3rem; }
                label { font-size: 1.2rem; }
                input, textarea, select { font-size: 1rem; padding: 12px; }
                .create-btn { font-size: 1.2rem; padding: 14px; }
                .header { padding: 15px 10px; }
            }
        </style>
    </head>
    <body>
        <!-- Main Container -->
        <div class="main-container">
            <!-- Header -->
            <div class="header">
                <h1>💝 Valentine Surprise</h1>
                <p class="subtitle">Create & Share Magic</p>
            </div>

            <!-- Form Container -->
            <div class="form-container">
                <img class="form-background" id="form-background" src="" alt="Background Image">
                <div class="form-content">
                    <form id="surprise-form">
                        <div class="form-group">
                            <label for="sender">💌 From (Your Name)</label>
                            <input type="text" id="sender" name="sender" placeholder="Your name..." required>
                        </div>

                        <div class="form-group">
                            <label for="receiver">💖 To (Their Name)</label>
                            <input type="text" id="receiver" name="receiver" placeholder="Their name..." required>
                        </div>

                        <div class="form-group">
                            <label for="message">📝 Your Love Message</label>
                            <textarea id="message" name="message" placeholder="Write your heartfelt message here..." required></textarea>
                        </div>

                        <div class="form-group">
                            <label>✨ Quick Suggestions</label>
                            <div class="suggestions">
                                <button type="button" class="suggestion-btn" onclick="useSuggestion('romantic')">
                                    💕 Romantic
                                </button>
                                <button type="button" class="suggestion-btn" onclick="useSuggestion('cute')">
                                    😊 Cute
                                </button>
                                <button type="button" class="suggestion-btn" onclick="useSuggestion('short')">
                                    💖 Short
                                </button>
                            </div>
                        </div>

                        <div class="form-group">
                            <label>🖼️ Background Image (Optional)</label>
                            <div class="file-upload">
                                <input type="file" id="background" name="background" accept="image/*" onchange="showBackgroundPreview(this)">
                                <label for="background">
                                    📷 Tap to upload background
                                </label>
                            </div>
                            <div class="file-info" id="background-info"></div>
                        </div>

                        <div class="form-group">
                            <label>🎵 Love Song (Optional)</label>
                            <div class="file-upload">
                                <input type="file" id="music" name="music" accept="audio/*" onchange="showFileName(this)">
                                <label for="music">
                                    🎶 Tap to upload love song
                                </label>
                            </div>
                            <div class="file-info" id="music-info"></div>
                        </div>

                        <div class="form-group">
                            <label>🎨 Theme Color</label>
                            <div class="theme-selector">
                                <button type="button" class="theme-btn active" onclick="selectTheme('romantic')">❤️ Red</button>
                                <button type="button" class="theme-btn" onclick="selectTheme('rose')">🌹 Rose</button>
                                <button type="button" class="theme-btn" onclick="selectTheme('elegant')">💜 Purple</button>
                            </div>
                            <input type="hidden" name="theme" id="selected-theme" value="romantic">
                        </div>
                    </form>
                </div>
            </div>

            <!-- Create Button -->
            <div class="create-btn-container">
                <button class="create-btn" onclick="createSurprise()">
                    ✨ CREATE SURPRISE ✨
                </button>
            </div>
        </div>

        <!-- Link Display Overlay -->
        <div class="link-display-overlay" id="link-display-overlay">
            <div class="link-display">
                <h3>🎉 Surprise Ready! 🎉</h3>
                <p>Share this magical link:</p>
                <input type="text" id="surprise-link" readonly>

                <div class="share-buttons">
                    <button onclick="copyLink()" class="share-btn">📋 Copy</button>
                    <a href="#" id="whatsapp-share" target="_blank" class="share-btn">📱 WhatsApp</a>
                    <a href="#" id="view-surprise" target="_blank" class="share-btn">👀 Preview</a>
                    <a href="/" class="share-btn">✨ New</a>
                </div>

                <button onclick="closeLinkDisplay()" class="share-btn" style="margin-top:15px;grid-column:1/-1;">Close</button>
            </div>
        </div>

        <script>
            const suggestions = {
                romantic: [
                    "Every moment with you is magical. My love for you grows stronger each day. You are my everything.",
                    "In your eyes, I found my home. In your heart, I found my love. In your soul, I found my match.",
                    "You are the poetry my heart writes, the melody my soul sings. With you, every moment is perfect."
                ],
                cute: [
                    "Your smile is my sunrise. Your laughter is my melody. Your heart is my home. I love you! 🌟",
                    "I love you more than pizza! 🍕❤️ You're the cheese to my pizza - absolutely perfect!",
                    "You're the sprinkles on my donut, the sunshine in my day - you make everything better!"
                ],
                short: [
                    "ILYSM! 💖 You mean everything!",
                    "You + Me = Forever ❤️ Always yours.",
                    "My heart beats for you 💓 Today & always.",
                    "All my love 💝 You're my everything."
                ]
            };

            // Simple celebration function
            function createSimpleCelebration() {
                const hearts = ['❤️', '💖', '💝'];
                for (let i = 0; i < 3; i++) {
                    setTimeout(() => {
                        const heart = document.createElement('div');
                        heart.textContent = hearts[i];
                        heart.style.position = 'fixed';
                        heart.style.top = '50%';
                        heart.style.left = '50%';
                        heart.style.fontSize = '3rem';
                        heart.style.opacity = '1';
                        heart.style.zIndex = '9999';
                        heart.style.transform = 'translate(-50%, -50%) scale(0)';
                        heart.style.transition = 'all 0.5s ease-out';

                        document.body.appendChild(heart);

                        setTimeout(() => {
                            heart.style.transform = 'translate(-50%, -50%) scale(2)';
                            heart.style.opacity = '0';
                        }, 10);

                        setTimeout(() => heart.remove(), 510);
                    }, i * 200);
                }
            }

            // Show background preview
            function showBackgroundPreview(input) {
                const info = document.getElementById('background-info');
                const bgImg = document.getElementById('form-background');

                if (input.files.length > 0) {
                    const file = input.files[0];
                    const reader = new FileReader();

                    reader.onload = function(e) {
                        bgImg.src = e.target.result;
                        bgImg.style.display = 'block';
                        info.innerHTML = `Selected: ${file.name}`;
                        info.style.color = '#ffccff';
                    }

                    reader.readAsDataURL(file);

                    // Simple celebration
                    createSimpleCelebration();
                } else {
                    bgImg.style.display = 'none';
                    info.innerHTML = '';
                }
            }

            // Show file name for music upload
            function showFileName(input) {
                const fileInfo = document.getElementById('music-info');
                if (input.files.length > 0) {
                    const fileName = input.files[0].name;
                    fileInfo.innerHTML = `Selected: ${fileName}`;
                    fileInfo.style.color = '#ffccff';

                    // Simple celebration
                    createSimpleCelebration();
                } else {
                    fileInfo.innerHTML = '';
                }
            }

            function useSuggestion(category) {
                const messages = suggestions[category];
                const randomMessage = messages[Math.floor(Math.random() * messages.length)];
                document.getElementById('message').value = randomMessage;

                // Simple celebration
                createSimpleCelebration();
            }

            function selectTheme(theme) {
                // Update active button
                document.querySelectorAll('.theme-btn').forEach(btn => {
                    btn.classList.remove('active');
                });
                event.target.classList.add('active');
                document.getElementById('selected-theme').value = theme;

                // Change background gradient
                const themes = {
                    romantic: 'linear-gradient(135deg, #ff0000 0%, #ff3366 50%, #ff6699 100%)',
                    rose: 'linear-gradient(135deg, #b76e79 0%, #d4a5a5 50%, #e6c7c7 100%)',
                    elegant: 'linear-gradient(135deg, #6a0dad 0%, #8a2be2 50%, #9370db 100%)'
                };
                document.body.style.background = themes[theme];

                // Simple celebration
                createSimpleCelebration();
            }

            function createSurprise() {
                const form = document.getElementById('surprise-form');

                // Validate
                const sender = document.getElementById('sender').value.trim();
                const receiver = document.getElementById('receiver').value.trim();
                const message = document.getElementById('message').value.trim();

                if (!sender || !receiver || !message) {
                    alert('Please fill in all required fields 💖');
                    return false;
                }

                if (message.length < 10) {
                    alert('Please write a heartfelt message of at least 10 characters 💖');
                    return false;
                }

                // Show loading state
                const submitBtn = document.querySelector('.create-btn');
                const originalText = submitBtn.innerHTML;
                submitBtn.innerHTML = '✨ Creating... ✨';
                submitBtn.disabled = true;

                // Simple celebration
                createSimpleCelebration();

                // Submit form data to server
                const formData = new FormData(document.getElementById('surprise-form'));

                fetch('/create_surprise', {
                    method: 'POST',
                    body: formData
                })
                .then(response => response.json())
                .then(data => {
                    if (data.error) {
                        alert('Error: ' + data.error);
                        submitBtn.innerHTML = originalText;
                        submitBtn.disabled = false;
                        return;
                    }

                    // Display the link
                    const linkInput = document.getElementById('surprise-link');
                    linkInput.value = data.url;

                    // Setup share buttons
                    const shareMessage = encodeURIComponent(`💝 A Magical Valentine's Surprise for you! Click here: ${data.url}`);
                    document.getElementById('whatsapp-share').href = `https://wa.me/?text=${shareMessage}`;
                    document.getElementById('view-surprise').href = data.url;

                    // Show link display overlay
                    document.getElementById('link-display-overlay').style.display = 'flex';

                    // Reset button
                    submitBtn.innerHTML = originalText;
                    submitBtn.disabled = false;
                })
                .catch(error => {
                    alert('Error creating surprise. Please try again.');
                    console.error(error);
                    submitBtn.innerHTML = originalText;
                    submitBtn.disabled = false;
                });

                return false;
            }

            function copyLink() {
                const linkInput = document.getElementById('surprise-link');
                linkInput.select();
                linkInput.setSelectionRange(0, 99999);

                try {
                    navigator.clipboard.writeText(linkInput.value).then(() => {
                        // Visual feedback
                        const btn = event.target;
                        const originalText = btn.innerHTML;
                        btn.innerHTML = '✅ Copied!';

                        setTimeout(() => {
                            btn.innerHTML = originalText;
                        }, 2000);
                    });
                } catch (err) {
                    document.execCommand('copy');
                    alert('Link copied to clipboard! 📋');
                }
            }

            function closeLinkDisplay() {
                document.getElementById('link-display-overlay').style.display = 'none';
            }

            // Initialize
            window.addEventListener('load', () => {
                // Auto-resize textarea
                const textarea = document.getElementById('message');
                textarea.addEventListener('input', function() {
                    this.style.height = 'auto';
                    this.style.height = Math.min(this.scrollHeight, 180) + 'px';
                });

                // Prevent form submission on enter
                document.addEventListener('keydown', function(e) {
                    if (e.key === 'Enter' && e.target.tagName !== 'TEXTAREA') {
                        e.preventDefault();
                    }
                });
            });

            // Handle back button
            window.addEventListener('popstate', function() {
                if (document.getElementById('link-display-overlay').style.display === 'flex') {
                    closeLinkDisplay();
                }
            });
        </script>
    </body>
    </html>
    '''


@app.route('/create_surprise', methods=['POST'])
def create_surprise():
    """Create a new surprise and save uploaded files to disk."""
    try:
        # Clean up expired surprises first
        cleanup_expired()

        # Generate a unique code
        code = generate_code()
        while code in surprises:
            code = generate_code()

        # Get form data
        sender = request.form.get('sender', '').strip()
        receiver = request.form.get('receiver', '').strip()
        message = request.form.get('message', '').strip()
        theme = request.form.get('theme', 'romantic')

        # Validate required fields
        if not sender or not receiver or not message:
            return jsonify({'error': 'All fields are required'}), 400

        # Handle file uploads - save to disk instead of storing in memory
        music_path = None
        background_path = None

        # Handle music upload
        if 'music' in request.files:
            music_file = request.files['music']
            if music_file and music_file.filename and allowed_file(music_file.filename, 'audio'):
                music_path = save_uploaded_file(music_file, 'audio')

        # Handle background image upload
        if 'background' in request.files:
            background_file = request.files['background']
            if background_file and background_file.filename and allowed_file(background_file.filename, 'image'):
                background_path = save_uploaded_file(background_file, 'image')

        # Store only metadata in memory (file paths, not file contents)
        surprises[code] = {
            'sender': escape(sender),
            'receiver': escape(receiver),
            'message': escape(message),
            'theme': theme,
            'music_path': music_path,  # Store file path, not file data
            'background_path': background_path,  # Store file path, not file data
            'created': datetime.now().isoformat(),
            'expires': datetime.now() + timedelta(days=EXPIRE_DAYS)
        }

        # Initialize view count
        view_counts[code] = 0

        # Return the URL
        base_url = request.host_url.rstrip('/')
        return jsonify({
            'url': f'{base_url}/surprise/{code}',
            'code': code
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    """Serve uploaded files."""
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route('/surprise/<code>')
def surprise(code):
    """Render the surprise page with dark background and animations."""
    start_time = time.time()

    # Clean up expired surprises
    cleanup_expired()

    # Check if surprise exists
    if code not in surprises:
        return '''
        <!DOCTYPE html>
        <html>
        <head>
            <title>Surprise Not Found</title>
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <link href="https://fonts.googleapis.com/css2?family=Dancing+Script:wght@400;700&family=Pacifico&display=swap" rel="stylesheet">
            <style>
                * { margin: 0; padding: 0; box-sizing: border-box; }
                html, body {
                    width: 100%;
                    height: 100%;
                    overflow: hidden;
                    position: fixed;
                }
                body {
                    background: linear-gradient(135deg, #ff3366, #ff6699);
                    color: white;
                    font-family: 'Segoe UI', sans-serif;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    height: 100vh;
                    margin: 0;
                    text-align: center;
                    padding: 20px;
                }
                .container {
                    background: rgba(255, 255, 255, 0.2);
                    padding: 40px;
                    border-radius: 30px;
                    border: 3px solid rgba(255, 255, 255, 0.4);
                    box-shadow: 0 20px 40px rgba(255, 255, 255, 0.3);
                    max-width: 500px;
                    animation: fadeIn 0.8s ease-out;
                }
                h1 {
                    font-family: 'Pacifico', cursive;
                    font-size: 3rem;
                    margin-bottom: 20px;
                    color: white;
                    text-shadow: 0 0 20px rgba(255, 255, 255, 0.8);
                }
                p {
                    font-size: 1.3rem;
                    margin-bottom: 30px;
                    line-height: 1.5;
                    font-family: 'Dancing Script', cursive;
                }
                a {
                    display: inline-block;
                    color: white;
                    text-decoration: none;
                    background: rgba(255, 255, 255, 0.3);
                    padding: 15px 30px;
                    border-radius: 20px;
                    border: 2px solid rgba(255, 255, 255, 0.5);
                    font-family: 'Pacifico', cursive;
                    font-size: 1.4rem;
                    transition: all 0.3s;
                    margin-top: 20px;
                }
                a:hover {
                    background: rgba(255, 255, 255, 0.5);
                    transform: translateY(-3px);
                    box-shadow: 0 10px 20px rgba(255, 255, 255, 0.3);
                }
                .hearts {
                    font-size: 4rem;
                    margin-bottom: 20px;
                    animation: heartbeat 1.5s infinite;
                }
                @keyframes fadeIn {
                    from { opacity: 0; transform: translateY(30px); }
                    to { opacity: 1; transform: translateY(0); }
                }
                @keyframes heartbeat {
                    0%, 100% { transform: scale(1); }
                    50% { transform: scale(1.2); }
                }
            </style>
        </head>
        <body>
            <div class="container">
                <div class="hearts">💔</div>
                <h1>Surprise Not Found</h1>
                <p>This Valentine's surprise has expired or the link is incorrect.</p>
                <p>The magic has faded, but you can create a new one! 💖</p>
                <a href="/">✨ Create New Surprise ✨</a>
            </div>
        </body>
        </html>
        ''', 404

    # Increment view count
    view_counts[code] = view_counts.get(code, 0) + 1

    # Get surprise data
    surprise_data = surprises[code]

    # Check if music exists
    has_music = surprise_data.get('music_path') is not None
    music_url = f"/uploads/music/{os.path.basename(surprise_data['music_path'])}" if has_music else ""
    music_mimetype = "audio/mpeg"  # Default, can be improved by checking file extension

    # Check if background exists
    has_background = surprise_data.get('background_path') is not None
    background_url = f"/uploads/images/{os.path.basename(surprise_data['background_path'])}" if has_background else ""
    background_mimetype = "image/jpeg"  # Default, can be improved by checking file extension

    # Enhanced sweet words list
    enhanced_sweet_words = SWEET_WORDS + [
        "ROMANCE", "PASSION", "DEVOTION", "ADORE", "CHERISH",
        "BEAUTY", "GRACE", "TENDER", "GENTLE", "WARMTH",
        "MAGIC", "DREAM", "SPARKLE", "GLOW", "SHINE"
    ]

    # Flowers list
    flowers = ["🌹", "🌸", "💐", "🌺", "🌷", "🌼", "🥀", "🌻", "🏵️", "💮"]

    # Render the surprise page with DARK BACKGROUND
    html = render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <title>💝 From {{ sender }} to {{ receiver }}</title>
        <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
        <link href="https://fonts.googleapis.com/css2?family=Dancing+Script:wght@400;700&family=Pacifico&display=swap" rel="stylesheet">
        <style>
            * { 
                margin: 0; 
                padding: 0; 
                box-sizing: border-box;
                -webkit-tap-highlight-color: transparent;
            }

            html, body {
                width: 100%;
                height: 100%;
                overflow: hidden;
                position: fixed;
                top: 0;
                left: 0;
                right: 0;
                bottom: 0;
                background: #000000 !important; /* DARK BACKGROUND */
            }

            body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                background: #000000 !important; /* DARK BACKGROUND */
                color: #ffffff;
                position: fixed;
                width: 100%;
                height: 100%;
                overflow-y: auto;
                -webkit-overflow-scrolling: touch;
            }

            /* Countdown Overlay */
            .countdown-overlay {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background: rgba(0, 0, 0, 0.95);
                z-index: 1000;
                display: flex;
                justify-content: center;
                align-items: center;
                flex-direction: column;
            }

            .countdown-number {
                font-size: 20rem;
                font-weight: bold;
                color: #ff3366;
                text-shadow: 0 0 100px rgba(255, 255, 255, 0.8);
                animation: countdownPop 1s ease-out;
            }

            .countdown-text {
                font-size: 3rem;
                color: white;
                margin-top: 2rem;
                text-shadow: 0 0 20px rgba(255, 255, 255, 0.8);
                animation: pulse 2s infinite;
            }

            /* Dancing Couple Container */
            .dance-container {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                z-index: 1;
                display: flex !important;
                justify-content: center;
                align-items: center;
                pointer-events: none;
                opacity: 1 !important;
                visibility: visible !important;
            }

            .dancing-couple {
                width: 300px;
                height: 300px;
                position: relative;
                animation: slowDance 8s infinite ease-in-out;
            }

            /* Create the couple using CSS */
            .couple {
                position: absolute;
                top: 50%;
                left: 50%;
                transform: translate(-50%, -50%);
            }

            .boy, .girl {
                position: absolute;
                width: 60px;
                height: 120px;
                border-radius: 50% 50% 40% 40%;
                background: linear-gradient(135deg, #4a90e2, #357ae8);
            }

            .girl {
                background: linear-gradient(135deg, #ff6b9d, #ff3366);
                margin-left: 50px;
            }

            .boy:before, .girl:before {
                content: '';
                position: absolute;
                top: -20px;
                left: 20px;
                width: 20px;
                height: 20px;
                border-radius: 50%;
                background: #333;
            }

            .boy:after, .girl:after {
                content: '';
                position: absolute;
                top: -15px;
                left: 25px;
                width: 10px;
                height: 5px;
                border-radius: 50%;
                background: white;
                transform: rotate(20deg);
            }

            /* Arms */
            .boy-arm, .girl-arm {
                position: absolute;
                width: 40px;
                height: 15px;
                background: inherit;
                border-radius: 10px;
                top: 40px;
            }

            .boy-arm {
                left: -20px;
                transform: rotate(-45deg);
            }

            .girl-arm {
                right: -20px;
                transform: rotate(45deg);
            }

            /* Connected arms */
            .connected-arms {
                position: absolute;
                width: 60px;
                height: 15px;
                background: linear-gradient(135deg, #4a90e2, #ff6b9d);
                border-radius: 10px;
                top: 40px;
                left: 45px;
            }

            /* Fairy Lights */
            .fairy-lights {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                pointer-events: none;
                z-index: 2;
            }

            .light {
                position: absolute;
                width: 15px;
                height: 15px;
                border-radius: 50%;
                background: gold;
                box-shadow: 0 0 20px gold, 0 0 40px gold;
                animation: twinkle 3s infinite ease-in-out;
            }

            /* Love Message Container */
            .message-container {
                position: relative;
                z-index: 3;
                min-height: 100vh;
                padding: 20px;
                display: flex !important;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                opacity: 1 !important;
                visibility: visible !important;
            }

            .message-card {
                background: rgba(0, 0, 0, 0.7); /* Dark semi-transparent */
                border-radius: 30px;
                padding: 40px;
                width: 100%;
                max-width: 600px;
                border: 3px solid rgba(255, 64, 129, 0.5);
                box-shadow: 0 20px 60px rgba(255, 64, 129, 0.3);
                text-align: center;
                margin: 20px;
                animation: cardAppear 1.5s ease-out;
            }

            {% if has_background %}
            .message-card {
                background-image: linear-gradient(rgba(0, 0, 0, 0.8), rgba(0, 0, 0, 0.8)), url('{{ background_url }}');
                background-size: cover;
                background-position: center;
                background-blend-mode: overlay;
            }
            {% endif %}

            .hearts {
                font-size: 4rem;
                margin-bottom: 20px;
                animation: heartbeat 1.5s infinite;
                color: #ff4081;
            }

            .title {
                font-size: 3rem;
                margin-bottom: 10px;
                text-shadow: 0 0 20px rgba(255, 64, 129, 0.8);
                font-weight: bold;
                color: #ff4081;
            }

            .subtitle {
                font-size: 2.5rem;
                margin-bottom: 30px;
                text-shadow: 0 0 15px rgba(255, 64, 129, 0.7);
                font-weight: bold;
                color: #ff80ab;
            }

            .message-box {
                background: rgba(255, 255, 255, 0.1);
                padding: 30px;
                border-radius: 20px;
                border: 2px solid rgba(255, 255, 255, 0.2);
                margin: 30px 0;
                font-size: 1.8rem;
                line-height: 1.6;
                text-align: left;
                white-space: pre-wrap;
                animation: messageReveal 2s ease-out;
                font-weight: bold;
                color: #ffffff;
            }

            .from-to {
                margin-top: 30px;
                font-size: 2rem;
                font-weight: bold;
                color: #ffcc00;
            }

            /* Sweet Words Animation */
            .sweet-word {
                position: fixed;
                color: #ff4081;
                font-size: 28px;
                font-weight: bold;
                font-family: 'Dancing Script', cursive;
                text-shadow: 
                    0 0 10px #ff4081,
                    0 0 20px #ff4081,
                    0 0 30px #ff4081,
                    0 0 40px #ff00ff,
                    0 0 70px #ff00ff;
                opacity: 0;
                z-index: 3;
                white-space: nowrap;
                pointer-events: none;
            }

            /* Flowers Animation */
            .flower {
                position: fixed;
                font-size: 36px;
                opacity: 0;
                z-index: 2;
                pointer-events: none;
                text-shadow: 
                    0 0 10px rgba(255,255,255,0.5),
                    0 0 20px rgba(255,255,255,0.3);
            }

            /* Floating Hearts */
            .floating-hearts {
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                pointer-events: none;
                z-index: 2;
            }

            .heart {
                position: absolute;
                font-size: 2rem;
                opacity: 0;
                animation: floatUp 10s linear forwards;
            }

            /* Animations */
            @keyframes countdownPop {
                0% { transform: scale(0.1); opacity: 0; }
                50% { transform: scale(1.2); opacity: 1; }
                100% { transform: scale(1); opacity: 1; }
            }

            @keyframes pulse {
                0%, 100% { opacity: 1; }
                50% { opacity: 0.7; }
            }

            @keyframes slowDance {
                0%, 100% { transform: translate(-50%, -50%) rotate(0deg); }
                25% { transform: translate(-50%, -50%) rotate(-5deg) translateY(-10px); }
                50% { transform: translate(-50%, -50%) rotate(0deg); }
                75% { transform: translate(-50%, -50%) rotate(5deg) translateY(-10px); }
            }

            @keyframes twinkle {
                0%, 100% { opacity: 0.3; transform: scale(0.8); }
                50% { opacity: 1; transform: scale(1.2); }
            }

            @keyframes cardAppear {
                from { opacity: 0; transform: scale(0.8) translateY(50px); }
                to { opacity: 1; transform: scale(1) translateY(0); }
            }

            @keyframes heartbeat {
                0%, 100% { transform: scale(1); }
                50% { transform: scale(1.1); }
            }

            @keyframes messageReveal {
                from { opacity: 0; transform: translateY(30px); }
                to { opacity: 1; transform: translateY(0); }
            }

            @keyframes floatUp {
                0% { transform: translateY(100vh) rotate(0deg); opacity: 0; }
                10% { opacity: 0.8; }
                90% { opacity: 0.8; }
                100% { transform: translateY(-100px) rotate(360deg); opacity: 0; }
            }

            @keyframes floatWordUp {
                0% { 
                    transform: translateY(100vh) scale(0.8); 
                    opacity: 0; 
                }
                20% { 
                    opacity: 1; 
                    transform: translateY(80vh) scale(1); 
                }
                80% { 
                    opacity: 1; 
                    transform: translateY(20vh) scale(1.1); 
                }
                100% { 
                    transform: translateY(-100px) scale(1.2); 
                    opacity: 0; 
                }
            }

            @keyframes floatFlowerAcross {
                0% { 
                    transform: translateX(100vw) rotate(0deg) scale(0.8); 
                    opacity: 0; 
                }
                20% { 
                    opacity: 1; 
                    transform: translateX(80vw) rotate(90deg) scale(1); 
                }
                80% { 
                    opacity: 1; 
                    transform: translateX(20vw) rotate(270deg) scale(1.1); 
                }
                100% { 
                    transform: translateX(-100px) rotate(360deg) scale(1.2); 
                    opacity: 0; 
                }
            }

            /* Media Queries */
            @media (max-width: 768px) {
                .message-card {
                    padding: 30px 20px;
                    margin: 10px;
                }
                .title { font-size: 2.5rem; }
                .subtitle { font-size: 2rem; }
                .message-box { font-size: 1.5rem; padding: 20px; }
                .from-to { font-size: 1.8rem; }
                .countdown-number { font-size: 15rem; }
                .countdown-text { font-size: 2rem; }
                .dancing-couple { width: 250px; height: 250px; }
                .sweet-word { font-size: 22px; }
                .flower { font-size: 30px; }
            }
        </style>
    </head>
    <body>
        <!-- Countdown Sound -->
        <audio id="countdown-sound" loop>
            <source src="https://assets.mixkit.co/sfx/preview/mixkit-heartbeat-1182.mp3" type="audio/mpeg">
        </audio>

        <!-- Uploaded Music -->
        {% if has_music %}
        <audio id="love-music" loop>
            <source src="{{ music_url }}" type="{{ music_mimetype }}">
        </audio>
        {% endif %}

        <!-- Countdown Overlay -->
        <div class="countdown-overlay" id="countdown-overlay">
            <div class="countdown-number">3</div>
            <div class="countdown-text">Get ready for love! 💝</div>
        </div>

        <!-- Dancing Couple -->
        <div class="dance-container" id="dance-container">
            <div class="dancing-couple">
                <div class="couple">
                    <div class="boy"></div>
                    <div class="girl"></div>
                    <div class="boy-arm"></div>
                    <div class="girl-arm"></div>
                    <div class="connected-arms"></div>
                </div>
            </div>
        </div>

        <!-- Fairy Lights -->
        <div class="fairy-lights" id="fairy-lights"></div>

        <!-- Container for Sweet Words -->
        <div id="sweet-words-container" style="position:fixed; top:0; left:0; width:100%; height:100%; pointer-events:none; z-index:2;"></div>

        <!-- Container for Flowers -->
        <div id="flowers-container" style="position:fixed; top:0; left:0; width:100%; height:100%; pointer-events:none; z-index:2;"></div>

        <!-- Floating Hearts -->
        <div class="floating-hearts" id="floating-hearts"></div>

        <!-- Message Container -->
        <div class="message-container" id="message-container">
            <div class="message-card">
                <div class="hearts">💝</div>
                <h1 class="title">From {{ sender }}</h1>
                <h2 class="subtitle">To {{ receiver }} 💌</h2>

                <div class="message-box">
                    {{ message }}
                </div>

                <div class="from-to">
                    With all my love ❤️
                </div>
                <!-- View count removed as requested -->
            </div>
        </div>

        <script>
            // Sweet words and flowers data
            const SWEET_WORDS = {{ enhanced_sweet_words|tojson }};
            const FLOWERS = {{ flowers|tojson }};

            // Initialize variables
            let currentCountdown = 3;
            let countdownInterval;
            {% if has_music %}
            const audioPlayer = document.getElementById('love-music');
            {% endif %}
            const countdownSound = document.getElementById('countdown-sound');

            // Start everything when page loads
            window.addEventListener('load', () => {
                console.log('Starting Valentine surprise...');
                startSurpriseExperience();
            });

            function startSurpriseExperience() {
                console.log('Starting countdown...');
                // Start countdown with sound
                startCountdown();

                // Create fairy lights
                createFairyLights(15);
            }

            function startCountdown() {
                const overlay = document.getElementById('countdown-overlay');
                const countdownNumber = overlay.querySelector('.countdown-number');
                const countdownText = overlay.querySelector('.countdown-text');

                // Play countdown heartbeat sound
                countdownSound.volume = 0.3;
                countdownSound.play().catch(e => console.log('Countdown sound autoplay prevented'));

                countdownInterval = setInterval(() => {
                    if (currentCountdown > 1) {
                        currentCountdown--;
                        countdownNumber.textContent = currentCountdown;

                        // Reset animation
                        countdownNumber.style.animation = 'none';
                        setTimeout(() => {
                            countdownNumber.style.animation = 'countdownPop 1s ease-out';
                        }, 10);

                    } else {
                        clearInterval(countdownInterval);

                        // Stop countdown sound
                        countdownSound.pause();
                        countdownSound.currentTime = 0;

                        // Final count
                        countdownNumber.textContent = 'LOVE!';
                        countdownText.textContent = 'Your surprise is here! 💘';

                        // Show everything after countdown
                        setTimeout(() => {
                            overlay.style.opacity = '0';
                            overlay.style.transition = 'opacity 1s ease-out';

                            setTimeout(() => {
                                overlay.style.display = 'none';

                                // Show dancing couple
                                const danceContainer = document.getElementById('dance-container');
                                danceContainer.style.display = 'flex';
                                danceContainer.style.opacity = '1';
                                console.log('Dancing couple visible');

                                // Show message container
                                const messageContainer = document.getElementById('message-container');
                                messageContainer.style.display = 'flex';
                                messageContainer.style.opacity = '1';

                                // Start animations
                                startSweetWords();
                                startFlowers();
                                startFloatingHearts();

                                // Play uploaded music if available
                                {% if has_music %}
                                setTimeout(() => {
                                    audioPlayer.volume = 0.5;
                                    audioPlayer.play().catch(e => {
                                        console.log('Music autoplay prevented');
                                        // Music will play on user interaction
                                        document.body.addEventListener('click', function playOnClick() {
                                            audioPlayer.play();
                                            document.body.removeEventListener('click', playOnClick);
                                        }, { once: true });
                                    });
                                }, 500);
                                {% endif %}

                            }, 1000);
                        }, 2000);
                    }
                }, 1000);
            }

            function createFairyLights(count) {
                const container = document.getElementById('fairy-lights');
                const colors = ['gold', '#ffcc00', '#ff9900', '#ff6666', '#ff99cc'];

                for (let i = 0; i < count; i++) {
                    const light = document.createElement('div');
                    light.className = 'light';
                    light.style.left = Math.random() * 100 + 'vw';
                    light.style.top = Math.random() * 100 + 'vh';
                    light.style.background = colors[Math.floor(Math.random() * colors.length)];
                    light.style.animationDelay = Math.random() * 3 + 's';
                    light.style.animationDuration = (2 + Math.random() * 2) + 's';
                    container.appendChild(light);
                }
            }

            // Sweet words animation (bottom to top)
            function startSweetWords() {
                const container = document.getElementById('sweet-words-container');

                function createSweetWord() {
                    const word = SWEET_WORDS[Math.floor(Math.random() * SWEET_WORDS.length)];
                    const element = document.createElement('div');
                    element.className = 'sweet-word';
                    element.textContent = word;

                    // Start at bottom
                    const startX = Math.random() * (window.innerWidth - 100) + 50;
                    element.style.left = startX + 'px';
                    element.style.bottom = '-50px';

                    // Random size and color
                    const size = 24 + Math.random() * 12;
                    element.style.fontSize = size + 'px';

                    const colors = ['#ff4081', '#ff80ab', '#ff1744', '#f50057', '#ff4081'];
                    element.style.color = colors[Math.floor(Math.random() * colors.length)];

                    container.appendChild(element);

                    // Animate from bottom to top
                    const duration = 8 + Math.random() * 7;
                    const animation = element.animate([
                        {
                            bottom: '-50px',
                            opacity: 0,
                            transform: 'translateY(0) scale(0.8)'
                        },
                        {
                            bottom: '20%',
                            opacity: 0.8,
                            transform: 'translateY(0) scale(1)'
                        },
                        {
                            bottom: '80%',
                            opacity: 1,
                            transform: 'translateY(-20px) scale(1.1)'
                        },
                        {
                            bottom: '100%',
                            opacity: 0,
                            transform: 'translateY(-40px) scale(1.2)'
                        }
                    ], {
                        duration: duration * 1000,
                        easing: 'cubic-bezier(0.4, 0, 0.2, 1)'
                    });

                    animation.onfinish = () => {
                        if (element.parentNode) {
                            element.remove();
                        }
                    };

                    // Gentle sway animation
                    const sway = element.animate([
                        { transform: 'translateX(0px)' },
                        { transform: 'translateX(15px)' },
                        { transform: 'translateX(-15px)' },
                        { transform: 'translateX(0px)' }
                    ], {
                        duration: 3000,
                        iterations: Infinity
                    });
                }

                // Create initial sweet words
                for (let i = 0; i < 5; i++) {
                    setTimeout(createSweetWord, i * 800);
                }

                // Continue creating sweet words
                setInterval(createSweetWord, 1200);
            }

            // Flowers animation (right to left)
            function startFlowers() {
                const container = document.getElementById('flowers-container');

                function createFlower() {
                    const flower = FLOWERS[Math.floor(Math.random() * FLOWERS.length)];
                    const element = document.createElement('div');
                    element.className = 'flower';
                    element.textContent = flower;

                    // Start at right side
                    const startY = Math.random() * (window.innerHeight - 100) + 50;
                    element.style.top = startY + 'px';
                    element.style.right = '-50px';

                    // Random size
                    const size = 28 + Math.random() * 16;
                    element.style.fontSize = size + 'px';

                    container.appendChild(element);

                    // Animate from right to left
                    const duration = 10 + Math.random() * 10;
                    const animation = element.animate([
                        {
                            right: '-50px',
                            opacity: 0,
                            transform: 'translateX(0) rotate(0deg) scale(0.8)'
                        },
                        {
                            right: '50%',
                            opacity: 1,
                            transform: 'translateX(0) rotate(180deg) scale(1)'
                        },
                        {
                            right: '100%',
                            opacity: 0,
                            transform: 'translateX(-50px) rotate(360deg) scale(1.2)'
                        }
                    ], {
                        duration: duration * 1000,
                        easing: 'cubic-bezier(0.4, 0, 0.2, 1)'
                    });

                    animation.onfinish = () => {
                        if (element.parentNode) {
                            element.remove();
                        }
                    };

                    // Bobbing animation
                    const bobbing = element.animate([
                        { transform: 'translateY(0px)' },
                        { transform: 'translateY(-10px)' },
                        { transform: 'translateY(10px)' },
                        { transform: 'translateY(0px)' }
                    ], {
                        duration: 2000,
                        iterations: Infinity
                    });
                }

                // Create initial flowers
                for (let i = 0; i < 3; i++) {
                    setTimeout(createFlower, i * 1000);
                }

                // Continue creating flowers
                setInterval(createFlower, 1500);
            }

            function startFloatingHearts() {
                const container = document.getElementById('floating-hearts');
                const hearts = ['❤️', '💖', '💝', '💕', '💓'];

                function createHeart() {
                    const heart = document.createElement('div');
                    heart.className = 'heart';
                    heart.textContent = hearts[Math.floor(Math.random() * hearts.length)];
                    heart.style.left = Math.random() * 100 + 'vw';
                    heart.style.fontSize = (1.5 + Math.random() * 1) + 'rem';
                    heart.style.color = `rgba(255, ${Math.floor(Math.random() * 100 + 155)}, ${Math.floor(Math.random() * 100 + 155)}, 0.8)`;
                    heart.style.animationDuration = (8 + Math.random() * 7) + 's';
                    heart.style.animationDelay = Math.random() * 5 + 's';

                    container.appendChild(heart);

                    // Remove heart after animation
                    setTimeout(() => {
                        if (heart.parentNode) {
                            heart.parentNode.removeChild(heart);
                        }
                    }, 15000);
                }

                // Create initial hearts
                for (let i = 0; i < 10; i++) {
                    setTimeout(createHeart, i * 300);
                }

                // Create hearts periodically
                const heartInterval = setInterval(createHeart, 2000);

                // Store interval for cleanup
                window.heartInterval = heartInterval;
            }

            // Click interaction
            document.addEventListener('click', function(event) {
                // Create heart at click position
                const heart = document.createElement('div');
                heart.textContent = '💖';
                heart.style.position = 'fixed';
                heart.style.left = event.clientX + 'px';
                heart.style.top = event.clientY + 'px';
                heart.style.fontSize = '2rem';
                heart.style.zIndex = '1000';
                heart.style.pointerEvents = 'none';

                document.body.appendChild(heart);

                // Animate heart
                const anim = heart.animate([
                    { opacity: 1, transform: 'translateY(0) scale(1)' },
                    { opacity: 0, transform: 'translateY(-50px) scale(1.5)' }
                ], {
                    duration: 1000,
                    easing: 'ease-out'
                });

                anim.onfinish = () => heart.remove();
            });

            // Cleanup
            window.addEventListener('beforeunload', () => {
                if (window.heartInterval) {
                    clearInterval(window.heartInterval);
                }
            });
        </script>
    </body>
    </html>
    ''',
                                  receiver=surprise_data['receiver'],
                                  sender=surprise_data['sender'],
                                  message=surprise_data['message'],
                                  has_music=has_music,
                                  music_url=music_url,
                                  music_mimetype=music_mimetype,
                                  has_background=has_background,
                                  background_url=background_url,
                                  background_mimetype=background_mimetype,
                                  enhanced_sweet_words=enhanced_sweet_words,
                                  flowers=flowers)

    # Log performance
    end_time = time.time()
    print(f"Page generated in {end_time - start_time:.3f} seconds")

    return html


@app.route('/api/surprise/<code>')
def get_surprise(code):
    """API endpoint to get surprise metadata."""
    if code not in surprises:
        return jsonify({'error': 'Surprise not found'}), 404

    surprise_data = surprises[code].copy()
    # Don't send file paths in API response for security
    if 'music_path' in surprise_data:
        del surprise_data['music_path']
    if 'background_path' in surprise_data:
        del surprise_data['background_path']

    return jsonify({
        'surprise': surprise_data,
        'views': view_counts.get(code, 0)
    })


@app.route('/health')
def health_check():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'surprises_count': len(surprises),
        'views_total': sum(view_counts.values()),
        'timestamp': datetime.now().isoformat()
    })


@app.route('/cleanup', methods=['POST'])
def manual_cleanup():
    """Manual cleanup endpoint (protected by secret key in production)."""
    secret = request.args.get('secret')
    if secret != app.secret_key:
        return jsonify({'error': 'Unauthorized'}), 401

    expired = cleanup_expired()
    orphaned = cleanup_old_files()

    return jsonify({
        'expired_surprises_removed': expired,
        'orphaned_files_removed': orphaned,
        'timestamp': datetime.now().isoformat()
    })


# Cleanup on exit
atexit.register(cleanup_expired)
atexit.register(cleanup_old_files)

if __name__ == '__main__':
    # Run cleanup when starting up
    cleanup_expired()
    cleanup_old_files()

    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('RAILWAY_ENVIRONMENT') != 'production'
    app.run(host='0.0.0.0', port=port, debug=debug)