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

    c.execute("""
    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        filename TEXT
    )
    """)

    conn.commit()
    conn.close()

init_db()

# ---------------- ROUTES ----------------

@app.route("/")
def home():
    return redirect("/login")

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

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    conn = sqlite3.connect("archive.db")
    c = conn.cursor()
    c.execute("SELECT filename FROM files WHERE user_id=?", (session["user_id"],))
    files = c.fetchall()
    conn.close()

    return render_template("dashboard.html", files=files)

@app.route("/upload", methods=["GET","POST"])
def upload():
    if "user_id" not in session:
        return redirect("/login")

    ai_description = ""

    if request.method == "POST":
        file = request.files.get("file")

        if file and file.filename != "":
            filename = secure_filename(file.filename)
            path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(path)

            with open(path, "rb") as img:
                base64_img = base64.b64encode(img.read()).decode("utf-8")

            response = client.responses.create(
                model="gpt-4.1-mini",
                input=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": "List detected objects first, then provide a premium styled intelligent description with emojis."
                        },
                        {
                            "type": "input_image",
                            "image_url": f"data:image/jpeg;base64,{base64_img}"
                        }
                    ]
                }]
            )

            ai_description = response.output[0].content[0].text

            conn = sqlite3.connect("archive.db")
            c = conn.cursor()
            c.execute(
                "INSERT INTO files (user_id,filename) VALUES (?,?)",
                (session["user_id"], filename)
            )
            conn.commit()
            conn.close()

    return render_template("upload.html", ai_description=ai_description)

@app.route("/chat", methods=["GET","POST"])
def chat():
    if "user_id" not in session:
        return redirect("/login")

    response_text = ""
    audio_file = None

    if request.method == "POST":
        msg = request.form["message"]

        # Text response
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role":"system",
                 "content":"You are a premium AI assistant. Speak elegantly with smart emojis."},
                {"role":"user","content":msg}
            ]
        )

        response_text = response.choices[0].message.content

        # Generate voice
        speech = client.audio.speech.create(
            model="gpt-4o-mini-tts",
            voice="alloy",
            input=response_text
        )

        audio_path = os.path.join("static", "reply.mp3")
        os.makedirs("static", exist_ok=True)

        with open(audio_path, "wb") as f:
            f.write(speech.content)

        audio_file = "/static/reply.mp3"

    return render_template("chat.html", response=response_text, audio_file=audio_file)
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)