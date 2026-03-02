import os
import sqlite3
import base64
from flask import Flask, render_template, request, redirect, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from openai import OpenAI

app = Flask(__name__)
app.secret_key = "super_secure_secret_key"
app.config["UPLOAD_FOLDER"] = "uploads"

os.makedirs("uploads", exist_ok=True)
os.makedirs("static", exist_ok=True)

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

# ---------------- DATABASE ----------------

def init_db():
    conn = sqlite3.connect("archive.db")
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT
    )
    """)

    conn.commit()
    conn.close()

init_db()

# ---------------- ROUTES ----------------

@app.route("/")
def home():
    return redirect("/login")

# ---------- REGISTER ----------
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(request.form["password"])

        conn = sqlite3.connect("archive.db")
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username,password) VALUES (?,?)",
                      (username,password))
            conn.commit()
        except:
            conn.close()
            return "User already exists"

        conn.close()
        return redirect("/login")

    return render_template("register.html")

# ---------- LOGIN ----------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = sqlite3.connect("archive.db")
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=?", (username,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            session["user_id"] = user[0]
            return redirect("/dashboard")

        return "Invalid credentials"

    return render_template("login.html")

# ---------- DASHBOARD ----------
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("dashboard.html")

# ---------- UPLOAD ----------
@app.route("/upload", methods=["GET","POST"])
def upload():
    if "user_id" not in session:
        return redirect("/login")

    message = ""

    if request.method == "POST":
        file = request.files.get("file")

        if file and file.filename:
            filename = secure_filename(file.filename)

            upload_folder = os.path.join(os.getcwd(), "uploads")
            os.makedirs(upload_folder, exist_ok=True)

            path = os.path.join(upload_folder, filename)
            file.save(path)

            session["uploaded_file"] = filename
            message = "File uploaded successfully ✅"

    return render_template("upload.html", message=message)
# ---------- CHAT ----------
@app.route("/chat", methods=["GET","POST"])
def chat():
    if "user_id" not in session:
        return redirect("/login")

    response_text = ""
    audio_file = None

    if request.method == "POST":
        try:
            msg = request.form["message"]

            if "uploaded_file" in session:
                filename = session["uploaded_file"]
                upload_folder = os.path.join(os.getcwd(), "uploads")
                path = os.path.join(upload_folder, filename)

                if os.path.exists(path):
                    with open(path, "rb") as img:
                        base64_img = base64.b64encode(img.read()).decode("utf-8")

                    response = client.responses.create(
                        model="gpt-4.1-mini",
                        input=[{
                            "role": "user",
                            "content": [
                                {"type": "input_text",
                                 "text": f"User question: {msg}. Analyze this image carefully."},
                                {"type": "input_image",
                                 "image_url": {
                                     "url": f"data:image/jpeg;base64,{base64_img}"
                                 }}
                            ]
                        }]
                    )

                    response_text = response.output_text
                else:
                    response_text = "Uploaded file not found on server."
            else:
                response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role":"system","content":"You are a luxury AI assistant."},
                        {"role":"user","content":msg}
                    ]
                )
                response_text = response.choices[0].message.content

            # Voice generation (safe)
            speech = client.audio.speech.create(
                model="gpt-4o-mini-tts",
                voice="alloy",
                input=response_text
            )

            os.makedirs("static", exist_ok=True)
            audio_path = os.path.join("static", "reply.mp3")

            with open(audio_path, "wb") as f:
                f.write(speech.content)

            audio_file = "/static/reply.mp3"

        except Exception as e:
            response_text = f"Technical error: {str(e)}"

    return render_template("chat.html",
                           response=response_text,
                           audio_file=audio_file)
# ---------- LOGOUT ----------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)