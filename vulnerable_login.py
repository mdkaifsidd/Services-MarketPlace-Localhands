from flask import Flask, request, render_template_string
import sqlite3

app = Flask(__name__)

def get_db():
    conn = sqlite3.connect("users.db")
    return conn

# Create database
def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            password TEXT
        )
    """)

    cursor.execute("""
        INSERT OR IGNORE INTO users
        VALUES (1, 'admin', 'admin123')
    """)

    conn.commit()
    conn.close()


@app.route("/", methods=["GET", "POST"])
def login():

    message = ""

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        cursor = conn.cursor()

        # INTENTIONALLY VULNERABLE SQL QUERY
        query = (
            "SELECT * FROM users WHERE username = '"
            + username
            + "' AND password = '"
            + password
            + "'"
        )

        try:
            cursor.execute(query)
            user = cursor.fetchone()

            if user:
                message = "Login Successful!"
            else:
                message = "Invalid Credentials!"

        except sqlite3.Error as e:
            message = "Database Error: " + str(e)

        conn.close()

    return render_template_string("""
        <h2>Login Page</h2>

        <form method="POST">
            <input name="username" placeholder="Username">
            <br><br>
            <input name="password" type="password"
                   placeholder="Password">
            <br><br>
            <button type="submit">Login</button>
        </form>

        <p>{{ message }}</p>
    """, message=message)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
