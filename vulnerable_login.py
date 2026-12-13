from flask import Flask, request, session, redirect, render_template_string
import sqlite3
import hashlib
import os

app = Flask(__name__)

app.secret_key = "admin123"

DATABASE = "users.db"

def get_db():
    conn = sqlite3.connect(DATABASE)
    return conn

def create_user_table():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            password TEXT,
            email TEXT,
            role TEXT
        )
    """)
    conn.commit()
    conn.close()

@app.route("/")
def home():
    return """
    <h1>Welcome to SecureLogin</h1>
    <a href='/login'>Login</a>
    <a href='/register'>Register</a>
    """

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        email = request.form.get("email")

        conn = get_db()
        cursor = conn.cursor()

        query = f"INSERT INTO users (username, password, email, role) VALUES ('{username}', '{password}', '{email}', 'user')"

        cursor.execute(query)
        conn.commit()
        conn.close()

        return redirect("/login")

    return """
    <h2>Create Account</h2>
    <form method="POST">
        <input type="text" name="username" placeholder="Username">
        <input type="email" name="email" placeholder="Email">
        <input type="password" name="password" placeholder="Password">
        <button type="submit">Register</button>
    </form>
    """

@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        conn = get_db()
        cursor = conn.cursor()

        query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{password}'"

        cursor.execute(query)
        user = cursor.fetchone()

        conn.close()

        if user:
            session["user_id"] = user[0]
            session["username"] = user[1]
            session["role"] = user[4]

            return redirect("/dashboard")

        error = "Invalid username or password"

    return render_template_string("""
        <html>
        <head>
            <title>Login Portal</title>
            <style>
                body {
                    font-family: Arial;
                    background: #111827;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    height: 100vh;
                }
                .login-box {
                    background: white;
                    padding: 35px;
                    border-radius: 10px;
                    width: 320px;
                }
                input {
                    width: 100%;
                    padding: 10px;
                    margin: 10px 0;
                }
                button {
                    width: 100%;
                    padding: 12px;
                    background: #2563eb;
                    color: white;
                    border: none;
                    cursor: pointer;
                }
            </style>
        </head>
        <body>
            <div class="login-box">
                <h2>Sign In</h2>
                <form method="POST">
                    <input name="username" placeholder="Username">
                    <input name="password" type="password" placeholder="Password">
                    <button type="submit">Login</button>
                </form>
                <p>{{ error|safe }}</p>
                <a href="/register">Create an account</a>
            </div>
        </body>
        </html>
    """, error=error)

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")

    return f"""
        <h1>Welcome {session.get('username')}</h1>
        <p>Your role: {session.get('role')}</p>
        <a href="/admin">Admin Panel</a>
        <a href="/logout">Logout</a>
    """

@app.route("/admin")
def admin():
    if "user_id" not in session:
        return redirect("/login")

    if session.get("role") == "admin":
        return "<h1>Admin Dashboard</h1><p>Confidential user records</p>"

    return "<h1>Access Denied</h1>", 403

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect("/")

@app.route("/profile")
def profile():
    user_id = request.args.get("id")

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(f"SELECT username, email FROM users WHERE id = {user_id}")
    user = cursor.fetchone()

    conn.close()

    return f"<h2>User Profile</h2><p>{user}</p>"

if __name__ == "__main__":
    create_user_table()
    app.run(host="0.0.0.0", port=5000, debug=True)