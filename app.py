import os
import pdfplumber
import pytesseract
import cv2
import numpy as np
from PIL import Image
from pdf2image import convert_from_path
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from openai import OpenAI
from langdetect import DetectorFactory
from flask_dance.contrib.google import make_google_blueprint, google

# ---------------------------------------------------------
# LOAD ENV FIRST (CRITICAL)
# ---------------------------------------------------------
load_dotenv()

# ---------------------------------------------------------
# INIT APP
# ---------------------------------------------------------
app = Flask(__name__)
app.secret_key = "bharatform-secret-key"

# ---------------------------------------------------------
# HEALTH CHECK (PREVENTS 502)
# ---------------------------------------------------------
@app.route("/health")
def health():
    return "OK", 200

# ---------------------------------------------------------
# GOOGLE LOGIN
# ---------------------------------------------------------
google_bp = make_google_blueprint(
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    scope=["profile", "email"]
)
app.register_blueprint(google_bp, url_prefix="/login")

# ---------------------------------------------------------
# UPLOAD CONFIG
# ---------------------------------------------------------
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

DetectorFactory.seed = 0

# ---------------------------------------------------------
# OCR CONFIG (LINUX / RAILWAY SAFE)
# ---------------------------------------------------------
# Railway Docker installs system tesseract & poppler
POPPLER_PATH_ARG = None

# ---------------------------------------------------------
# OPENAI CLIENT (LAZY LOAD)
# ---------------------------------------------------------
def get_openai_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set")
    return OpenAI(api_key=api_key)

# ---------------------------------------------------------
# ROUTES
# ---------------------------------------------------------
@app.route("/")
def index():
    user = None
    try:
        if google.authorized:
            resp = google.get("/oauth2/v2/userinfo")
            user = resp.json()
    except Exception:
        user = None
    return render_template("index.html", user=user)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/help")
def help():
    return render_template("help.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/terms")
def terms():
    return render_template("terms.html")

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/analyze", methods=["POST"])
def analyze():
    file = request.files.get("document")
    if not file or file.filename == "":
        return "Please upload a document."

    filename = secure_filename(file.filename)
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(file_path)

    extracted_text = ""

    # ---------- PDF ----------
    if filename.lower().endswith(".pdf"):
        try:
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    extracted_text += (page.extract_text() or "") + "\n"
        except Exception:
            pass

        if not extracted_text.strip():
            images = convert_from_path(file_path, dpi=400)
            for img in images:
                extracted_text += pytesseract.image_to_string(img)

    # ---------- IMAGE ----------
    elif filename.lower().endswith((".png", ".jpg", ".jpeg")):
        img = Image.open(file_path)
        extracted_text = pytesseract.image_to_string(img)

    else:
        return "Unsupported file type."

    if not extracted_text.strip():
        return "Could not extract text."

    user_lang = request.form.get("language", "English")
    explanation = get_ai_explanation(extracted_text, user_lang)

    return render_template("result.html", explanation=explanation)

# ---------------------------------------------------------
# AI LOGIC (SMART MODEL SELECTION)
# ---------------------------------------------------------
def get_ai_explanation(text, target_lang):
    try:
        estimated_tokens = len(text) // 4

        model_name = "gpt-3.5-turbo" if estimated_tokens < 1500 else "gpt-4o"

        client = get_openai_client()

        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {
                    "role": "user",
                    "content": f"""
Explain the following document in {target_lang}.
Use very simple language.

DOCUMENT:
{text}
"""
                }
            ],
            temperature=0.3,
            max_tokens=800
        )

        return response.choices[0].message.content

    except Exception as e:
        return f"AI Error: {str(e)}"

# ---------------------------------------------------------
# RUN (LOCAL ONLY)
# ---------------------------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
