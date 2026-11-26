import os
from datetime import date, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-to-a-private-secret")


def get_db():
    conn = sqlite3.connect("planner.db")
    conn.row_factory = sqlite3.Row
    return conn


def create_database():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            task TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS study_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            subject TEXT NOT NULL,
            topic TEXT NOT NULL,
            completed INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            habit_name TEXT NOT NULL,
            streak INTEGER NOT NULL DEFAULT 0,
            last_completed TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            title TEXT NOT NULL,
            due_date TEXT,
            is_done INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/dashboard')
def dashboard():
    if 'email' in session:
        conn = get_db()
        user = conn.execute(
            "SELECT name FROM users WHERE email = ?",
            (session['email'],)
        ).fetchone()
        conn.close()
        username = user["name"] if user else ""
        return render_template('dashboard.html', name=username)
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        conn = get_db()
        user = conn.execute(
            "SELECT password FROM users WHERE email = ?",
            (email,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session['email'] = email
            return redirect(url_for('dashboard'))
        flash("Invalid email or password")
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        hashed_password = generate_password_hash(password)
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, hashed_password)
            )
            conn.commit()
            flash("Registration successful! Please login.")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Email already registered.")
        finally:
            conn.close()
    return render_template('register.html')


@app.route('/daily', methods=['GET', 'POST'])
def daily_planner():
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    if request.method == 'POST':
        task_text = request.form['task']
        if task_text.strip():
            conn.execute(
                "INSERT INTO tasks (email, task) VALUES (?, ?)",
                (session['email'], task_text.strip())
            )
            conn.commit()
            flash("Task added!")

    tasks = conn.execute(
        "SELECT id, task FROM tasks WHERE email = ? ORDER BY id DESC",
        (session['email'],)
    ).fetchall()
    conn.close()

    return render_template('daily.html', tasks=tasks)


# Remove a specific task from Daily Planner
@app.route('/daily/delete/<int:task_id>', methods=['POST'])
def delete_daily_task(task_id):
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    conn.execute(
        "DELETE FROM tasks WHERE id = ? AND email = ?",
        (task_id, session['email'])
    )
    conn.commit()
    conn.close()
    flash("Task removed!")
    return redirect(url_for('daily_planner'))


# Study Planner: add and view study items
@app.route('/study', methods=['GET', 'POST'])
def study_planner():
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    if request.method == 'POST':
        subject = request.form.get('subject', '').strip()
        topic = request.form.get('topic', '').strip()
        if subject and topic:
            conn.execute(
                "INSERT INTO study_tasks (email, subject, topic, completed) VALUES (?, ?, ?, 0)",
                (session['email'], subject, topic)
            )
            conn.commit()
            flash("Study topic added!")

    study_items = conn.execute(
        "SELECT id, subject, topic, completed FROM study_tasks WHERE email = ? ORDER BY id DESC",
        (session['email'],)
    ).fetchall()
    conn.close()
    return render_template('study.html', study_items=study_items)


# Study Planner: toggle completed status (0 <-> 1)
@app.route('/study/toggle/<int:item_id>', methods=['POST'])
def toggle_study_item(item_id):
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    item = conn.execute(
        "SELECT completed FROM study_tasks WHERE id = ? AND email = ?",
        (item_id, session['email'])
    ).fetchone()
    if item:
        new_status = 0 if item["completed"] else 1
        conn.execute(
            "UPDATE study_tasks SET completed = ? WHERE id = ? AND email = ?",
            (new_status, item_id, session['email'])
        )
        conn.commit()
    conn.close()
    return redirect(url_for('study_planner'))


# Habit Tracker: add and view habits
@app.route('/habits', methods=['GET', 'POST'])
def habit_tracker():
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    if request.method == 'POST':
        habit_name = request.form.get('habit_name', '').strip()
        if habit_name:
            conn.execute(
                "INSERT INTO habits (email, habit_name, streak, last_completed) VALUES (?, ?, 0, NULL)",
                (session['email'], habit_name)
            )
            conn.commit()
            flash("Habit added!")

    today_str = date.today().isoformat()
    habits = conn.execute(
        "SELECT id, habit_name, streak, last_completed FROM habits WHERE email = ? ORDER BY id DESC",
        (session['email'],)
    ).fetchall()
    conn.close()
    return render_template('habits.html', habits=habits, today_str=today_str)


# Habit Tracker: check in for today and update streak
@app.route('/habits/check/<int:habit_id>', methods=['POST'])
def check_habit(habit_id):
    if 'email' not in session:
        return redirect(url_for('login'))

    today = date.today()
    today_str = today.isoformat()
    yesterday_str = (today - timedelta(days=1)).isoformat()

    conn = get_db()
    habit = conn.execute(
        "SELECT streak, last_completed FROM habits WHERE id = ? AND email = ?",
        (habit_id, session['email'])
    ).fetchone()

    if habit:
        last_done = habit["last_completed"]
        current_streak = habit["streak"] or 0

        if last_done == today_str:
            new_streak = current_streak  # Already completed today
        elif last_done == yesterday_str:
            new_streak = current_streak + 1  # Continued streak from yesterday
        else:
            new_streak = 1  # Started fresh or missed a day

        conn.execute(
            "UPDATE habits SET streak = ?, last_completed = ? WHERE id = ? AND email = ?",
            (new_streak, today_str, habit_id, session['email'])
        )
        conn.commit()
        flash("Habit updated for today!")

    conn.close()
    return redirect(url_for('habit_tracker'))


# Reminders: add and view reminders
@app.route('/reminders', methods=['GET', 'POST'])
def reminders():
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        due_date = request.form.get('due_date', '').strip()
        if title:
            conn.execute(
                "INSERT INTO reminders (email, title, due_date, is_done) VALUES (?, ?, ?, 0)",
                (session['email'], title, due_date)
            )
            conn.commit()
            flash("Reminder added!")

    reminder_list = conn.execute(
        "SELECT id, title, due_date, is_done FROM reminders WHERE email = ? ORDER BY id DESC",
        (session['email'],)
    ).fetchall()
    conn.close()
    return render_template('reminders.html', reminders=reminder_list)


# Reminders: mark reminder as done
@app.route('/reminders/done/<int:reminder_id>', methods=['POST'])
def mark_reminder_done(reminder_id):
    if 'email' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    conn.execute(
        "UPDATE reminders SET is_done = 1 WHERE id = ? AND email = ?",
        (reminder_id, session['email'])
    )
    conn.commit()
    conn.close()
    flash("Reminder marked as done!")
    return redirect(url_for('reminders'))


@app.route('/logout')
def logout():
    session.pop('email', None)
    flash("You have been logged out.")
    return redirect(url_for('home'))


create_database()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port) 
