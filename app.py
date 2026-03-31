from flask import Flask, request, jsonify, send_from_directory
import os
import time
import jwt
import requests
from werkzeug.utils import secure_filename

app = Flask(__name__)

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

ACCESS_KEY = "AJJDmFrmAYA49Fk9a9ggtapBGEK9MAm3"
SECRET_KEY = "RGRpRJLpL8QFtKnDQ9CM9N8ATCeJFDNF"
BASE_URL = "https://api-singapore.klingai.com"

def generate_jwt():
    headers = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": ACCESS_KEY,
        "exp": int(time.time()) + 1800,  # 30 minutes
        "nbf": int(time.time()) - 5
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256", headers=headers)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

@app.route('/generate', methods=['POST'])
def generate():
    if 'image' not in request.files or 'video' not in request.files:
        return jsonify({"error": "Reference Image এবং Motion Video উভয়ই আপলোড করুন"}), 400

    image_file = request.files['image']
    video_file = request.files['video']
    prompt = request.form.get('prompt', '')
    character_orientation = request.form.get('character_orientation', 'image')
    mode = request.form.get('mode', 'pro')
    model_name = request.form.get('model_name', 'kling-v2-6')

    # Save files
    image_filename = secure_filename(image_file.filename)
    video_filename = secure_filename(video_file.filename)
    
    image_path = os.path.join(UPLOAD_FOLDER, image_filename)
    video_path = os.path.join(UPLOAD_FOLDER, video_filename)
    
    image_file.save(image_path)
    video_file.save(video_path)

    # Public URL
    base = request.host_url.rstrip('/')
    image_url = f"{base}/uploads/{image_filename}"
    video_url = f"{base}/uploads/{video_filename}"

    # Generate JWT and call Kling API
    token = generate_jwt()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    payload = {
        "model_name": model_name,
        "image_url": image_url,
        "video_url": video_url,
        "prompt": prompt,
        "keep_original_sound": "yes",
        "character_orientation": character_orientation,
        "mode": mode
    }

    try:
        resp = requests.post(f"{BASE_URL}/v1/videos/motion-control", 
                           json=payload, 
                           headers=headers, 
                           timeout=20)
        
        if resp.status_code != 200:
            return jsonify({"error": "Kling API connection failed", "details": resp.text}), 500

        api_data = resp.json()
        if api_data.get("code") != 0:
            return jsonify({"error": "Kling API Error", "details": api_data}), 500

        task_id = api_data["data"]["task_id"]

        # Polling for result (max 4 minutes)
        for _ in range(48):
            time.sleep(5)
            status_resp = requests.get(
                f"{BASE_URL}/v1/videos/motion-control/{task_id}",
                headers={"Authorization": f"Bearer {token}"}
            )
            status_data = status_resp.json()

            if status_data.get("code") == 0:
                task_status = status_data["data"].get("task_status")
                if task_status == "succeed":
                    video_url = status_data["data"]["task_result"]["videos"][0]["url"]
                    return jsonify({"success": True, "video_url": video_url})
                elif task_status == "failed":
                    return jsonify({"error": "Generation failed on Kling side"}), 500

        return jsonify({"error": "Generation timeout. Try again."}), 408

    except Exception as e:
        return jsonify({"error": f"Server Error: {str(e)}"}), 500

@app.route('/')
def index():
    return open('index.html', 'r', encoding='utf-8').read()

if __name__ == '__main__':
    print("\n🚀 Kling Motion Control App Running!")
    print("   Local: http://127.0.0.1:5000")
    print("   Use ngrok: ngrok http 5000")
    print("   Then open the ngrok URL in browser\n")
    app.run(debug=True, port=5000)
