"""Campus Connect - Student Enrollment and Information System (Flask + SQLite)."""
import os
import re
import sqlite3
from datetime import datetime

from flask import Flask, g, jsonify, render_template, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "campus.db")

app = Flask(__name__)


# Allow the separate Base44 frontend (any origin) to call the API (CORS).
@app.after_request
def add_cors_headers(resp):
    if request.path.startswith("/api"):
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return resp


@app.route("/api/<path:_any>", methods=["OPTIONS"])
def api_preflight(_any):
    return ("", 204)


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CATEGORIES = ["General", "Academic", "Event", "Urgent"]


# ----------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_code TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    major TEXT NOT NULL,
    year INTEGER NOT NULL CHECK (year BETWEEN 1 AND 6),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    instructor TEXT NOT NULL,
    credits INTEGER NOT NULL CHECK (credits BETWEEN 1 AND 6),
    capacity INTEGER NOT NULL CHECK (capacity >= 1),
    description TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'enrolled' CHECK (status IN ('enrolled','dropped')),
    enrolled_at TEXT NOT NULL,
    UNIQUE (student_id, course_id)
);
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    pinned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        students = [
            ("S2026001", "Amina Okafor", "amina.okafor@campus.edu", "Computer Science", 2),
            ("S2026002", "Daniel Mensah", "daniel.mensah@campus.edu", "Business Administration", 3),
            ("S2026003", "Grace Wanjiru", "grace.wanjiru@campus.edu", "Biology", 1),
            ("S2026004", "Liam Patel", "liam.patel@campus.edu", "Mechanical Engineering", 4),
        ]
        db.executemany(
            "INSERT INTO students (student_code, full_name, email, major, year, created_at) "
            "VALUES (?,?,?,?,?,?)",
            [s + (now(),) for s in students],
        )
        courses = [
            ("CS101", "Intro to Programming", "Dr. Nkemelu", 3, 30, "Python fundamentals and problem solving."),
            ("CS220", "Web Development", "Prof. Adeyemi", 4, 25, "HTML, CSS, JavaScript and Flask."),
            ("BUS110", "Principles of Management", "Dr. Hall", 3, 40, "Core management theory and practice."),
            ("BIO105", "General Biology", "Dr. Amoah", 4, 3, "Cells, genetics and ecology."),
        ]
        db.executemany(
            "INSERT INTO courses (code, title, instructor, credits, capacity, description) "
            "VALUES (?,?,?,?,?,?)",
            courses,
        )
        db.executemany(
            "INSERT INTO enrollments (student_id, course_id, status, enrolled_at) VALUES (?,?,?,?)",
            [(1, 1, "enrolled", now()), (1, 2, "enrolled", now()), (2, 3, "enrolled", now()), (3, 4, "enrolled", now())],
        )
        db.executemany(
            "INSERT INTO announcements (title, body, category, pinned, created_at) VALUES (?,?,?,?,?)",
            [
                ("Spring registration is open", "Enroll in your spring courses before the deadline on the enrollment page.", "Academic", 1, now()),
                ("Campus career fair", "Over 40 employers will be in the main hall next Thursday, 10am to 4pm.", "Event", 0, now()),
                ("Library hours extended", "The library stays open until midnight during exam weeks.", "General", 0, now()),
            ],
        )
    db.commit()
    db.close()


# ------------------------------------------------------------------ helpers
def rows(cursor):
    return [dict(r) for r in cursor.fetchall()]


def error(message, status=400):
    return jsonify({"error": message}), status


def clean(data, key):
    return str(data.get(key, "") or "").strip()


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# -------------------------------------------------------------------- pages
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/students")
def students_page():
    return render_template("students.html")


@app.route("/courses")
def courses_page():
    return render_template("courses.html")


@app.route("/enrollment")
def enrollment_page():
    return render_template("enrollment.html")


@app.route("/announcements")
def announcements_page():
    return render_template("announcement.html")


# ------------------------------------------------------------------- health
@app.get("/api")
@app.get("/api/")
@app.get("/api/health")
def health():
    return jsonify(status="ok", service="student-course-api")


# ---------------------------------------------------------------- dashboard
@app.get("/api/stats")
def stats():
    db = get_db()
    one = lambda q: db.execute(q).fetchone()[0]
    return jsonify(
        students=one("SELECT COUNT(*) FROM students"),
        courses=one("SELECT COUNT(*) FROM courses"),
        enrollments=one("SELECT COUNT(*) FROM enrollments WHERE status='enrolled'"),
        announcements=one("SELECT COUNT(*) FROM announcements"),
    )


# ----------------------------------------------------------------- students
def validate_student(data, partial_id=None):
    name, email, major = clean(data, "full_name"), clean(data, "email").lower(), clean(data, "major")
    year = to_int(data.get("year"))
    if len(name) < 2:
        return None, "Enter the student's full name."
    if not EMAIL_RE.match(email):
        return None, "Enter a valid email address."
    if not major:
        return None, "Enter a major."
    if year is None or not 1 <= year <= 6:
        return None, "Year must be between 1 and 6."
    return {"full_name": name, "email": email, "major": major, "year": year}, None


@app.get("/api/students")
def list_students():
    q = f"%{request.args.get('q', '').strip()}%"
    cur = get_db().execute(
        "SELECT s.*, (SELECT COUNT(*) FROM enrollments e WHERE e.student_id=s.id AND e.status='enrolled') AS course_count "
        "FROM students s WHERE full_name LIKE ? OR email LIKE ? OR major LIKE ? OR student_code LIKE ? "
        "ORDER BY full_name",
        (q, q, q, q),
    )
    return jsonify(rows(cur))


@app.post("/api/students")
def create_student():
    data, err = validate_student(request.get_json(silent=True) or {})
    if err:
        return error(err)
    db = get_db()
    if db.execute("SELECT 1 FROM students WHERE email=?", (data["email"],)).fetchone():
        return error("A student with this email already exists.", 409)
    next_id = (db.execute("SELECT COALESCE(MAX(id),0)+1 FROM students").fetchone()[0])
    code = f"S{datetime.now().year}{next_id:03d}"
    cur = db.execute(
        "INSERT INTO students (student_code, full_name, email, major, year, created_at) VALUES (?,?,?,?,?,?)",
        (code, data["full_name"], data["email"], data["major"], data["year"], now()),
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM students WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.put("/api/students/<int:sid>")
def update_student(sid):
    data, err = validate_student(request.get_json(silent=True) or {})
    if err:
        return error(err)
    db = get_db()
    if not db.execute("SELECT 1 FROM students WHERE id=?", (sid,)).fetchone():
        return error("Student not found.", 404)
    if db.execute("SELECT 1 FROM students WHERE email=? AND id<>?", (data["email"], sid)).fetchone():
        return error("Another student already uses this email.", 409)
    db.execute(
        "UPDATE students SET full_name=?, email=?, major=?, year=? WHERE id=?",
        (data["full_name"], data["email"], data["major"], data["year"], sid),
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()))


@app.delete("/api/students/<int:sid>")
def delete_student(sid):
    db = get_db()
    cur = db.execute("DELETE FROM students WHERE id=?", (sid,))
    db.commit()
    if cur.rowcount == 0:
        return error("Student not found.", 404)
    return jsonify(ok=True)


# ------------------------------------------------------------------ courses
def validate_course(data):
    code, title = clean(data, "code").upper(), clean(data, "title")
    instructor, description = clean(data, "instructor"), clean(data, "description")
    credits, capacity = to_int(data.get("credits")), to_int(data.get("capacity"))
    if not code:
        return None, "Enter a course code."
    if len(title) < 2:
        return None, "Enter a course title."
    if not instructor:
        return None, "Enter an instructor."
    if credits is None or not 1 <= credits <= 6:
        return None, "Credits must be between 1 and 6."
    if capacity is None or capacity < 1:
        return None, "Capacity must be at least 1."
    return {"code": code, "title": title, "instructor": instructor, "credits": credits,
            "capacity": capacity, "description": description}, None


COURSE_SELECT = (
    "SELECT c.*, (SELECT COUNT(*) FROM enrollments e WHERE e.course_id=c.id AND e.status='enrolled') AS enrolled "
    "FROM courses c"
)


@app.get("/api/courses")
def list_courses():
    q = f"%{request.args.get('q', '').strip()}%"
    cur = get_db().execute(
        COURSE_SELECT + " WHERE c.code LIKE ? OR c.title LIKE ? OR c.instructor LIKE ? ORDER BY c.code",
        (q, q, q),
    )
    return jsonify(rows(cur))


@app.post("/api/courses")
def create_course():
    data, err = validate_course(request.get_json(silent=True) or {})
    if err:
        return error(err)
    db = get_db()
    if db.execute("SELECT 1 FROM courses WHERE code=?", (data["code"],)).fetchone():
        return error("A course with this code already exists.", 409)
    cur = db.execute(
        "INSERT INTO courses (code, title, instructor, credits, capacity, description) VALUES (?,?,?,?,?,?)",
        (data["code"], data["title"], data["instructor"], data["credits"], data["capacity"], data["description"]),
    )
    db.commit()
    return jsonify(dict(db.execute(COURSE_SELECT + " WHERE c.id=?", (cur.lastrowid,)).fetchone())), 201


@app.put("/api/courses/<int:cid>")
def update_course(cid):
    data, err = validate_course(request.get_json(silent=True) or {})
    if err:
        return error(err)
    db = get_db()
    current = db.execute(COURSE_SELECT + " WHERE c.id=?", (cid,)).fetchone()
    if not current:
        return error("Course not found.", 404)
    if db.execute("SELECT 1 FROM courses WHERE code=? AND id<>?", (data["code"], cid)).fetchone():
        return error("Another course already uses this code.", 409)
    if data["capacity"] < current["enrolled"]:
        return error(f"Capacity can't be below the {current['enrolled']} students already enrolled.", 409)
    db.execute(
        "UPDATE courses SET code=?, title=?, instructor=?, credits=?, capacity=?, description=? WHERE id=?",
        (data["code"], data["title"], data["instructor"], data["credits"], data["capacity"], data["description"], cid),
    )
    db.commit()
    return jsonify(dict(db.execute(COURSE_SELECT + " WHERE c.id=?", (cid,)).fetchone()))


@app.delete("/api/courses/<int:cid>")
def delete_course(cid):
    db = get_db()
    cur = db.execute("DELETE FROM courses WHERE id=?", (cid,))
    db.commit()
    if cur.rowcount == 0:
        return error("Course not found.", 404)
    return jsonify(ok=True)


# -------------------------------------------------------------- enrollments
ENROLL_SELECT = (
    "SELECT e.id, e.status, e.enrolled_at, e.student_id, e.course_id, "
    "s.full_name, s.student_code, c.code AS course_code, c.title AS course_title "
    "FROM enrollments e JOIN students s ON s.id=e.student_id JOIN courses c ON c.id=e.course_id"
)


@app.get("/api/enrollments")
def list_enrollments():
    status = request.args.get("status", "")
    q = f"%{request.args.get('q', '').strip()}%"
    sql = ENROLL_SELECT + " WHERE (s.full_name LIKE ? OR c.code LIKE ? OR c.title LIKE ?)"
    params = [q, q, q]
    if status in ("enrolled", "dropped"):
        sql += " AND e.status=?"
        params.append(status)
    sql += " ORDER BY e.id DESC"
    return jsonify(rows(get_db().execute(sql, params)))


@app.post("/api/enrollments")
def enroll():
    data = request.get_json(silent=True) or {}
    sid, cid = to_int(data.get("student_id")), to_int(data.get("course_id"))
    if sid is None or cid is None:
        return error("Choose a student and a course.")
    db = get_db()
    if not db.execute("SELECT 1 FROM students WHERE id=?", (sid,)).fetchone():
        return error("Student not found.", 404)
    course = db.execute(COURSE_SELECT + " WHERE c.id=?", (cid,)).fetchone()
    if not course:
        return error("Course not found.", 404)
    existing = db.execute("SELECT * FROM enrollments WHERE student_id=? AND course_id=?", (sid, cid)).fetchone()
    if existing and existing["status"] == "enrolled":
        return error("This student is already enrolled in the course.", 409)
    if course["enrolled"] >= course["capacity"]:
        return error(f"{course['code']} is full ({course['capacity']} of {course['capacity']} seats taken).", 409)
    if existing:
        db.execute("UPDATE enrollments SET status='enrolled', enrolled_at=? WHERE id=?", (now(), existing["id"]))
        eid = existing["id"]
    else:
        eid = db.execute(
            "INSERT INTO enrollments (student_id, course_id, status, enrolled_at) VALUES (?,?, 'enrolled', ?)",
            (sid, cid, now()),
        ).lastrowid
    db.commit()
    return jsonify(dict(db.execute(ENROLL_SELECT + " WHERE e.id=?", (eid,)).fetchone())), 201


@app.patch("/api/enrollments/<int:eid>")
def change_enrollment(eid):
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("enrolled", "dropped"):
        return error("Status must be 'enrolled' or 'dropped'.")
    db = get_db()
    enr = db.execute("SELECT * FROM enrollments WHERE id=?", (eid,)).fetchone()
    if not enr:
        return error("Enrollment not found.", 404)
    if status == "enrolled" and enr["status"] != "enrolled":
        course = db.execute(COURSE_SELECT + " WHERE c.id=?", (enr["course_id"],)).fetchone()
        if course["enrolled"] >= course["capacity"]:
            return error(f"{course['code']} is full.", 409)
    db.execute("UPDATE enrollments SET status=? WHERE id=?", (status, eid))
    db.commit()
    return jsonify(dict(db.execute(ENROLL_SELECT + " WHERE e.id=?", (eid,)).fetchone()))


@app.delete("/api/enrollments/<int:eid>")
def delete_enrollment(eid):
    db = get_db()
    cur = db.execute("DELETE FROM enrollments WHERE id=?", (eid,))
    db.commit()
    if cur.rowcount == 0:
        return error("Enrollment not found.", 404)
    return jsonify(ok=True)


# ------------------------------------------------------------ announcements
@app.get("/api/announcements")
def list_announcements():
    category = request.args.get("category", "")
    sql, params = "SELECT * FROM announcements", []
    if category in CATEGORIES:
        sql += " WHERE category=?"
        params.append(category)
    sql += " ORDER BY pinned DESC, id DESC"
    return jsonify(rows(get_db().execute(sql, params)))


@app.post("/api/announcements")
def create_announcement():
    data = request.get_json(silent=True) or {}
    title, body, category = clean(data, "title"), clean(data, "body"), clean(data, "category") or "General"
    if len(title) < 3:
        return error("Enter a title of at least 3 characters.")
    if len(body) < 3:
        return error("Enter the announcement message.")
    if category not in CATEGORIES:
        return error("Choose a valid category.")
    db = get_db()
    cur = db.execute(
        "INSERT INTO announcements (title, body, category, pinned, created_at) VALUES (?,?,?,?,?)",
        (title, body, category, 1 if data.get("pinned") else 0, now()),
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM announcements WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.patch("/api/announcements/<int:aid>")
def pin_announcement(aid):
    data = request.get_json(silent=True) or {}
    db = get_db()
    if not db.execute("SELECT 1 FROM announcements WHERE id=?", (aid,)).fetchone():
        return error("Announcement not found.", 404)
    db.execute("UPDATE announcements SET pinned=? WHERE id=?", (1 if data.get("pinned") else 0, aid))
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM announcements WHERE id=?", (aid,)).fetchone()))


@app.delete("/api/announcements/<int:aid>")
def delete_announcement(aid):
    db = get_db()
    cur = db.execute("DELETE FROM announcements WHERE id=?", (aid,))
    db.commit()
    if cur.rowcount == 0:
        return error("Announcement not found.", 404)
    return jsonify(ok=True)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
