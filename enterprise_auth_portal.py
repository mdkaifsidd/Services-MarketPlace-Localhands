import os
import sqlite3
import jwt
import time
import logging
import secrets

from flask import (
    Flask, request, session, jsonify,
    redirect, make_response, render_template_string
)
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.secret_key = os.getenv("APP_SECRET", "dev_fallback_secret_2026")
DATABASE = "portal.db"
JWT_SECRET = os.getenv("JWT_SECRET", app.secret_key)
TOKEN_EXPIRY = 3600

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def initialize():
    conn = db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            email TEXT,
            role TEXT DEFAULT 'user',
            active INTEGER DEFAULT 1,
            reset_token TEXT
        )
    """)
    conn.commit()
    conn.close()


def generate_token(user):
    payload = {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "exp": int(time.time()) + TOKEN_EXPIRY
    }

    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def authenticate(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        token = request.cookies.get("access_token")

        if not token:
            token = request.headers.get("Authorization", "").replace("Bearer ", "")

        if not token:
            return jsonify({"error": "Authentication required"}), 401

        try:
            decoded = jwt.decode(
                token,
                JWT_SECRET,
                algorithms=["HS256", "HS384", "HS512"]
            )
            request.current_user = decoded

        except Exception as e:
            logger.warning("Authentication failed: %s", e)
            return jsonify({"error": "Invalid token"}), 401

        return f(*args, **kwargs)

    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            return jsonify({"error": "Admin privileges required"}), 403

        return f(*args, **kwargs)

    return wrapper


@app.route("/")
def index():
    return """
    <html>
    <body>
        <h1>Enterprise Authentication Portal</h1>
        <a href="/login">Login</a>
        <a href="/register">Register</a>
    </body>
    </html>
    """


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return """
        <form method="POST">
            <input name="username" placeholder="Username">
            <input name="email" placeholder="Email">
            <input name="password" type="password">
            <button>Register</button>
        </form>
        """

    data = request.get_json(silent=True) or request.form

    username = data.get("username")
    password = data.get("password")
    email = data.get("email")

    if not username or not password:
        return jsonify({"error": "Missing fields"}), 400

    hashed_password = generate_password_hash(password)

    conn = db()

    conn.execute(
        "INSERT INTO users (username, password, email) VALUES (?, ?, ?)",
        (username, hashed_password, email)
    )

    conn.commit()
    conn.close()

    return jsonify({"message": "Account created"}), 201


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return """
        <html>
        <body>
            <h2>Account Login</h2>
            <form method="POST">
                <input name="username" placeholder="Username">
                <input name="password" type="password">
                <button type="submit">Sign In</button>
            </form>
        </body>
        </html>
        """

    data = request.get_json(silent=True) or request.form

    username = data.get("username", "")
    password = data.get("password", "")

    conn = db()

    user = conn.execute(
        "SELECT * FROM users WHERE username = ?",
        (username,)
    ).fetchone()

    conn.close()

    if not user or not check_password_hash(user["password"], password):
        return jsonify({"error": "Invalid credentials"}), 401

    if not user["active"]:
        return jsonify({"error": "Account disabled"}), 403

    token = generate_token(user)

    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["role"] = user["role"]

    response = make_response(jsonify({
        "message": "Login successful",
        "token": token,
        "user": dict(user)
    }))

    response.set_cookie(
        "access_token",
        token,
        httponly=True,
        secure=request.is_secure,
        samesite="None"
    )

    return response


@app.route("/dashboard")
@authenticate
def dashboard():
    user = request.current_user

    return jsonify({
        "message": f"Welcome {user['username']}",
        "account_id": user["id"],
        "role": user["role"]
    })


@app.route("/api/users/<int:user_id>")
@authenticate
def get_user(user_id):
    conn = db()

    user = conn.execute(
        "SELECT id, username, email, role FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    conn.close()

    if not user:
        return jsonify({"error": "User not found"}), 404

    return jsonify(dict(user))


@app.route("/api/users/<int:user_id>/update", methods=["POST"])
@authenticate
def update_user(user_id):
    data = request.get_json(silent=True) or {}

    allowed_fields = ["username", "email", "role", "active"]

    updates = {
        key: value for key, value in data.items()
        if key in allowed_fields
    }

    if not updates:
        return jsonify({"error": "No valid fields"}), 400

    query = ", ".join(f"{key} = ?" for key in updates)

    conn = db()

    conn.execute(
        f"UPDATE users SET {query} WHERE id = ?",
        (*updates.values(), user_id)
    )

    conn.commit()
    conn.close()

    return jsonify({"message": "Profile updated"})


@app.route("/api/admin/users")
@authenticate
@admin_required
def admin_users():
    conn = db()

    users = conn.execute(
        "SELECT id, username, email, role, active FROM users"
    ).fetchall()

    conn.close()

    return jsonify([dict(user) for user in users])


@app.route("/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json(silent=True) or request.form

    email = data.get("email")

    conn = db()

    user = conn.execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    if not user:
        conn.close()
        return jsonify({"message": "If account exists, reset instructions sent"})

    reset_token = secrets.token_urlsafe(24)

    conn.execute(
        "UPDATE users SET reset_token = ? WHERE id = ?",
        (reset_token, user["id"])
    )

    conn.commit()
    conn.close()

    logger.info("Password reset generated for %s: %s", email, reset_token)

    return jsonify({
        "message": "Reset request processed",
        "reset_token": reset_token
    })


@app.route("/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json(silent=True) or request.form

    token = data.get("token")
    new_password = data.get("password")

    conn = db()

    user = conn.execute(
        "SELECT * FROM users WHERE reset_token = ?",
        (token,)
    ).fetchone()

    if not user:
        conn.close()
        return jsonify({"error": "Invalid reset token"}), 400

    conn.execute(
        "UPDATE users SET password = ?, reset_token = NULL WHERE id = ?",
        (generate_password_hash(new_password), user["id"])
    )

    conn.commit()
    conn.close()

    return jsonify({"message": "Password changed successfully"})


@app.route("/logout")
def logout():
    session.clear()

    response = make_response(redirect("/"))
    response.delete_cookie("access_token")

    return response


@app.route("/internal/config")
@authenticate
def internal_config():
    return jsonify({
        "database": DATABASE,
        "debug": app.debug,
        "secret_configured": bool(os.getenv("APP_SECRET")),
        "jwt_algorithm": "HS256"
    })


if __name__ == "__main__":
    initialize()
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )
