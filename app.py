import csv
import os
from datetime import datetime, timedelta
from sqlalchemy import inspect, text
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, send_file
)

from flask_sqlalchemy import SQLAlchemy

from flask_login import (
    LoginManager, UserMixin, login_user,
    login_required, logout_user, current_user
)

from werkzeug.security import generate_password_hash, check_password_hash

from io import BytesIO, StringIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)


app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "GRADELY_SECRET_KEY",
    "dev-only-change-this-secret-key"
)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///gradely.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Session Security
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False  # Local HTTP development
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=30)

app.config["SESSION_REFRESH_EACH_REQUEST"] = True
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///gradely.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.session_protection = "strong"


# ==============================
# DATABASE MODELS
# ==============================

class User(UserMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    password = db.Column(db.String(255), nullable=False)

    role = db.Column(db.String(20), nullable=False)

    full_name = db.Column(db.String(120))

    department = db.Column(db.String(100))

    semester = db.Column(db.String(20))
    
    # Login Security Fields
    failed_login_attempts = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    locked_until = db.Column(
        db.DateTime,
        nullable=True
    )

class FacultySubject(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    faculty_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    subject = db.Column(
        db.String(100),
        nullable=False
    )

    department = db.Column(
        db.String(100),
        nullable=False
    )

    semester = db.Column(
        db.String(20),
        nullable=False
    )

    faculty = db.relationship(
        "User",
        backref="assigned_subjects"
    )


class Result(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    subject = db.Column(db.String(100), nullable=False)

    max_marks = db.Column(
        db.Integer,
        nullable=False,
        default=100
    )

    marks_obtained = db.Column(
        db.Float,
        nullable=False
    )

    student = db.relationship(
        "User",
        backref="results"
    )

    @property
    def percentage(self):

        if self.max_marks <= 0:
            return 0

        return (
            self.marks_obtained / self.max_marks
        ) * 100

    @property
    def grade(self):

        p = self.percentage

        if p >= 90:
            return "A+"

        elif p >= 80:
            return "A"

        elif p >= 70:
            return "B"

        elif p >= 60:
            return "C"

        elif p >= 50:
            return "D"

        return "F"


@login_manager.user_loader
def load_user(user_id):

    return db.session.get(User, int(user_id))


# ==============================
# CREATE DATABASE AND DEMO USERS
# ==============================

with app.app_context():

    # Create tables that do not already exist
    db.create_all()

    # Add security columns to an existing database, if missing
    columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("user")
    }

    with db.engine.begin() as connection:
        if "failed_login_attempts" not in columns:
            connection.execute(text(
                "ALTER TABLE user ADD COLUMN failed_login_attempts INTEGER NOT NULL DEFAULT 0"
            ))

        if "locked_until" not in columns:
            connection.execute(text(
                "ALTER TABLE user ADD COLUMN locked_until DATETIME"
            ))

    # Create demo users only if they do not already exist
    if not User.query.filter_by(username="admin").first():
        admin = User(
            username="admin",
            password=generate_password_hash("Admin@123"),
            role="admin"
        )
        db.session.add(admin)

    if not User.query.filter_by(username="STU001").first():
        student = User(
            username="STU001",
            password=generate_password_hash("Student@123"),
            role="student"
        )
        db.session.add(student)

    db.session.commit()


# ==============================
# LOGIN
# ==============================

@app.route("/", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()

        if user:

            now = datetime.utcnow()

            # Check account lock
            if user.locked_until and user.locked_until > now:

                remaining = int(
                    (user.locked_until - now).total_seconds() / 60
                ) + 1

                flash(
                    f"Account temporarily locked. Try again in {remaining} minutes.",
                    "error"
                )

                return render_template("login.html")

            # Reset expired lock
            if user.locked_until and user.locked_until <= now:
                user.locked_until = None
                user.failed_login_attempts = 0

            if check_password_hash(user.password, password):

                user.failed_login_attempts = 0
                user.locked_until = None

                db.session.commit()

                login_user(user, remember=False)
                return redirect(url_for("dashboard"))

            else:

                user.failed_login_attempts += 1

                if user.failed_login_attempts >= 5:

                    user.locked_until = now + timedelta(minutes=15)

                    flash(
                        "Too many failed attempts. Account locked for 15 minutes.",
                        "error"
                    )

                else:

                    remaining_attempts = 5 - user.failed_login_attempts

                    flash(
                        f"Invalid username or password! {remaining_attempts} attempts remaining.",
                        "error"
                    )

                db.session.commit()

        else:

            flash(
                "Invalid username or password!",
                "error"
            )

    return render_template("login.html")


# ==============================
# AUTOMATIC ROLE DETECTION
# ==============================

@app.route("/dashboard")
@login_required
def dashboard():

    if current_user.role == "admin":

        return redirect(
            url_for("admin_dashboard")
        )

    elif current_user.role == "faculty":

        return redirect(
            url_for("faculty_dashboard")
        )

    else:

        return redirect(
            url_for("student_dashboard")
        )



# ==============================
# FACULTY DASHBOARD
# ==============================

@app.route("/faculty/dashboard")
@login_required
def faculty_dashboard():

    if current_user.role != "faculty":
        return redirect(url_for("dashboard"))

    assigned_subjects = FacultySubject.query.filter_by(
        faculty_id=current_user.id
    ).all()

    return render_template(
        "faculty_dashboard.html",
        faculty=current_user,
        assigned_subjects=assigned_subjects
    )


# ==============================
# STUDENT DASHBOARD
# ==============================

@app.route("/student")
@login_required
def student_dashboard():

    if current_user.role != "student":
        return redirect(url_for("dashboard"))

    results = Result.query.filter_by(
        student_id=current_user.id
    ).all()

    total_obtained = sum(r.marks_obtained for r in results)
    total_maximum = sum(r.max_marks for r in results)

    percentage = (
        total_obtained / total_maximum * 100
        if total_maximum > 0 else 0
    )

    chart_labels = [r.subject for r in results]
    chart_marks = [r.marks_obtained for r in results]
    chart_max_marks = [r.max_marks for r in results]
    chart_percentages = [round(r.percentage, 2) for r in results]

    if not results:
        overall_grade = "N/A"
        status = "No Results"
    elif percentage >= 90:
        overall_grade = "A+"
        status = "Pass"
    elif percentage >= 80:
        overall_grade = "A"
        status = "Pass"
    elif percentage >= 70:
        overall_grade = "B"
        status = "Pass"
    elif percentage >= 60:
        overall_grade = "C"
        status = "Pass"
    elif percentage >= 50:
        overall_grade = "D"
        status = "Pass"
    else:
        overall_grade = "F"
        status = "Fail"

    return render_template(
        "student_dashboard.html",
        results=results,
        total_obtained=total_obtained,
        total_maximum=total_maximum,
        percentage=percentage,
        overall_grade=overall_grade,
        status=status,
        chart_labels=chart_labels,
        chart_marks=chart_marks,
        chart_max_marks=chart_max_marks,
        chart_percentages=chart_percentages
    )


# ==============================
# ADMIN DASHBOARD
# ==============================

@app.route("/admin")
@login_required
def admin_dashboard():

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    students = User.query.filter_by(role="student").all()
    results = Result.query.all()

    total_students = len(students)
    total_results = len(results)

    # FACULTY ANALYTICS

    faculty_list = User.query.filter_by(role="faculty").all()

    faculty_assignments = FacultySubject.query.all()

    total_faculty = len(faculty_list)
    total_assignments = len(faculty_assignments)

    faculty_analytics = []

    for faculty in faculty_list:

        assigned_subjects = FacultySubject.query.filter_by(
            faculty_id=faculty.id
        ).all()

        faculty_result_count = 0

        for result in results:

            student = result.student

            has_assignment = any(
                item.subject.strip().lower() == result.subject.strip().lower()
                and item.department.strip().lower() == (student.department or "").strip().lower()
                and item.semester.strip() == str(student.semester).strip()
                for item in assigned_subjects
            )

            if has_assignment:
                faculty_result_count += 1

        faculty_analytics.append({
            "name": faculty.full_name or faculty.username,
            "username": faculty.username,
            "department": faculty.department or "Not Assigned",
            "assigned_subjects": len(assigned_subjects),
            "result_count": faculty_result_count
        })


    # DEPARTMENT-WISE ANALYTICS

    department_distribution = {}
    department_performance = {}

    for student in students:

        department = (
            student.department or "Not Assigned"
        ).strip().upper()

        if department not in department_distribution:

            department_distribution[department] = 0

            department_performance[department] = {
                "total_marks": 0,
                "max_marks": 0,
                "evaluated_students": 0,
                "passed_students": 0
            }

        department_distribution[department] += 1

        student_results = Result.query.filter_by(
            student_id=student.id
        ).all()

        obtained = sum(r.marks_obtained for r in student_results)
        maximum = sum(r.max_marks for r in student_results)

        if maximum > 0:

            data = department_performance[department]

            data["total_marks"] += obtained
            data["max_marks"] += maximum
            data["evaluated_students"] += 1

            if obtained / maximum * 100 >= 50:
                data["passed_students"] += 1

    for department, data in department_performance.items():

        data["average_percentage"] = (
            data["total_marks"] / data["max_marks"] * 100
            if data["max_marks"] > 0 else 0
        )

        data["pass_percentage"] = (
            data["passed_students"] /
            data["evaluated_students"] * 100
            if data["evaluated_students"] > 0 else 0
        )

    # SUBJECT-WISE ANALYTICS

    subject_performance = {}

    for result in results:

        subject = (
            result.subject or "Not Assigned"
        ).strip().upper()

        if subject not in subject_performance:

            subject_performance[subject] = {
                "total_marks": 0,
                "max_marks": 0,
                "highest_marks": 0,
                "attempted_students": 0,
                "passed_students": 0
            }

        data = subject_performance[subject]

        data["total_marks"] += result.marks_obtained
        data["max_marks"] += result.max_marks

        data["highest_marks"] = max(
            data["highest_marks"],
            result.marks_obtained
        )

        data["attempted_students"] += 1

        if result.percentage >= 50:
            data["passed_students"] += 1

    for subject, data in subject_performance.items():

        data["average_percentage"] = (
            data["total_marks"] / data["max_marks"] * 100
            if data["max_marks"] > 0 else 0
        )

        data["pass_percentage"] = (
            data["passed_students"] /
            data["attempted_students"] * 100
            if data["attempted_students"] > 0 else 0
        )

    # STUDENT PERFORMANCE

    student_performance = []

    for student in students:

        student_results = Result.query.filter_by(
            student_id=student.id
        ).all()

        obtained = sum(r.marks_obtained for r in student_results)
        maximum = sum(r.max_marks for r in student_results)

        if maximum > 0:

            student_performance.append({
                "name": student.full_name or student.username,
                "username": student.username,
                "percentage": obtained / maximum * 100
            })

    # OVERALL STATISTICS

    average_percentage = (
        sum(r.percentage for r in results) / total_results
        if total_results > 0 else 0
    )

    evaluated_students = len(student_performance)

    passed_students = sum(
        1 for s in student_performance
        if s["percentage"] >= 50
    )

    pass_percentage = (
        passed_students / evaluated_students * 100
        if evaluated_students > 0 else 0
    )

    # GRADE DISTRIBUTION

    grade_distribution = {
        "A+": 0,
        "A": 0,
        "B": 0,
        "C": 0,
        "D": 0,
        "F": 0
    }

    for result in results:
        grade_distribution[result.grade] += 1

    # TOP 5 STUDENTS

    top_students = sorted(
        student_performance,
        key=lambda s: s["percentage"],
        reverse=True
    )[:5]

    return render_template(
        "admin_dashboard.html",
        total_students=total_students,
        total_results=total_results,
        average_percentage=average_percentage,
        pass_percentage=pass_percentage,
        grade_distribution=grade_distribution,
        top_students=top_students,
        department_distribution=department_distribution,
        department_performance=department_performance,
        subject_performance=subject_performance,
        total_faculty=total_faculty,
total_assignments=total_assignments,
faculty_analytics=faculty_analytics
    )



# ==============================
# FACULTY MANAGEMENT
# ==============================

@app.route("/faculty", methods=["GET", "POST"])
@login_required
def manage_faculty():

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        department = request.form.get("department", "").strip()

        if not all([username, full_name, password, department]):
            flash("Please fill all fields.", "error")

        elif User.query.filter_by(username=username).first():
            flash("Faculty username already exists.", "error")

        else:
            faculty = User(
                username=username,
                password=generate_password_hash(password),
                role="faculty",
                full_name=full_name,
                department=department
            )

            db.session.add(faculty)
            db.session.commit()

            flash("Faculty account created successfully!", "success")

        return redirect(url_for("manage_faculty"))

    faculty_list = User.query.filter_by(role="faculty").all()

    return render_template(
        "faculty.html",
        faculty_list=faculty_list
    )

# ==============================
# EDIT FACULTY
# ==============================

@app.route("/faculty/edit/<int:faculty_id>", methods=["GET", "POST"])
@login_required
def edit_faculty(faculty_id):

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    faculty = User.query.filter_by(
        id=faculty_id,
        role="faculty"
    ).first_or_404()

    if request.method == "POST":

        full_name = request.form.get(
            "full_name", ""
        ).strip()

        department = request.form.get(
            "department", ""
        ).strip()

        password = request.form.get("password", "")

        if not full_name or not department:
            flash("Please fill all required fields.", "error")

        else:
            faculty.full_name = full_name
            faculty.department = department

            if password.strip():
                faculty.password = generate_password_hash(password)

            db.session.commit()

            flash("Faculty details updated successfully!", "success")

            return redirect(url_for("manage_faculty"))

    return render_template(
        "edit_faculty.html",
        faculty=faculty
    )

# ==============================
# DELETE FACULTY
# ==============================

@app.route("/faculty/delete/<int:faculty_id>", methods=["POST"])
@login_required
def delete_faculty(faculty_id):

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    faculty = User.query.filter_by(
        id=faculty_id,
        role="faculty"
    ).first_or_404()

    # Delete faculty subject assignments first
    FacultySubject.query.filter_by(
        faculty_id=faculty.id
    ).delete()

    db.session.delete(faculty)
    db.session.commit()

    flash("Faculty deleted successfully!", "success")

    return redirect(url_for("manage_faculty"))

# ==============================
# ASSIGN SUBJECTS TO FACULTY
# ==============================

@app.route("/faculty/assign", methods=["GET", "POST"])
@login_required
def assign_faculty_subject():

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    faculty_list = User.query.filter_by(
        role="faculty"
    ).all()

    if request.method == "POST":

        faculty_id = request.form.get("faculty_id")
        subject = request.form.get("subject", "").strip()
        department = request.form.get("department", "").strip()
        semester = request.form.get("semester", "").strip()

        if not all([faculty_id, subject, department, semester]):
            flash("Please fill all fields.", "error")

        elif not semester.isdigit() or not 1 <= int(semester) <= 8:
            flash("Enter a valid semester (1-8).", "error")

        else:
            faculty = User.query.filter_by(
                id=faculty_id,
                role="faculty"
            ).first()

            if not faculty:
                flash("Invalid faculty selected.", "error")

            else:
                existing = FacultySubject.query.filter_by(
                    faculty_id=faculty.id,
                    subject=subject,
                    department=department,
                    semester=semester
                ).first()

                if existing:
                    flash("This subject is already assigned.", "error")

                else:
                    assignment = FacultySubject(
                        faculty_id=faculty.id,
                        subject=subject,
                        department=department,
                        semester=semester
                    )

                    db.session.add(assignment)
                    db.session.commit()

                    flash("Subject assigned successfully!", "success")

        return redirect(url_for("assign_faculty_subject"))

    assignments = FacultySubject.query.all()

    return render_template(
        "assign_subject.html",
        faculty_list=faculty_list,
        assignments=assignments
    )

# ==============================
# EDIT FACULTY SUBJECT ASSIGNMENT
# ==============================

@app.route(
    "/faculty/assignment/edit/<int:assignment_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_faculty_assignment(assignment_id):

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    assignment = db.session.get(
        FacultySubject, assignment_id
    )

    if not assignment:
        flash("Assignment not found.", "error")
        return redirect(url_for("assign_faculty_subject"))

    if request.method == "POST":

        subject = request.form.get("subject", "").strip()
        department = request.form.get("department", "").strip()
        semester = request.form.get("semester", "").strip()

        if not all([subject, department, semester]):
            flash("Please fill all fields.", "error")

        elif not semester.isdigit() or not 1 <= int(semester) <= 8:
            flash("Invalid semester.", "error")

        else:
            duplicate = False

            existing_assignments = FacultySubject.query.filter_by(
                faculty_id=assignment.faculty_id
            ).all()

            for item in existing_assignments:
                if item.id != assignment.id:
                    if (
                        item.subject.strip().lower() == subject.lower()
                        and item.department.strip().lower() == department.lower()
                        and item.semester.strip() == semester
                    ):
                        duplicate = True
                        break

            if duplicate:
                flash("This assignment already exists.", "error")

            else:
                assignment.subject = subject
                assignment.department = department.upper()
                assignment.semester = semester

                db.session.commit()

                flash("Assignment updated successfully!", "success")

                return redirect(url_for("assign_faculty_subject"))

    return render_template(
        "edit_assignment.html",
        assignment=assignment
    )


# ==============================
# DELETE FACULTY SUBJECT ASSIGNMENT
# ==============================

@app.route(
    "/faculty/assignment/delete/<int:assignment_id>",
    methods=["POST"]
)
@login_required
def delete_faculty_assignment(assignment_id):

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    assignment = db.session.get(
        FacultySubject, assignment_id
    )

    if assignment:
        db.session.delete(assignment)
        db.session.commit()

        flash("Subject assignment deleted successfully!", "success")

    else:
        flash("Assignment not found.", "error")

    return redirect(url_for("assign_faculty_subject"))


# ==============================
# STUDENT MANAGEMENT
# ==============================

@app.route("/students", methods=["GET", "POST"])
@login_required
def manage_students():

    if current_user.role != "admin":

        return redirect(url_for("dashboard"))
       
    # BULK UPLOAD STUDENTS
    if request.method == "POST" and "student_file" in request.files:

        file = request.files.get("student_file")

        if not file or file.filename == "":
            flash("Please select a CSV file.", "error")
            return redirect(url_for("manage_students"))

        if not file.filename.lower().endswith(".csv"):
            flash("Only CSV files are allowed.", "error")
            return redirect(url_for("manage_students"))

        try:
            csv_data = file.read().decode("utf-8-sig").splitlines()
            reader = csv.DictReader(csv_data)

            required_columns = {
                "username", "full_name", "password",
                "department", "semester"
            }

            if not reader.fieldnames or not required_columns.issubset(
                set(reader.fieldnames)
            ):
                flash("CSV columns are incorrect. Please use the sample format.", "error")
                return redirect(url_for("manage_students"))

            added = 0
            duplicates = 0
            invalid = 0

            for row in reader:

                username = (row.get("username") or "").strip()
                full_name = (row.get("full_name") or "").strip()
                password = (row.get("password") or "").strip()
                department = (row.get("department") or "").strip()
                semester = (row.get("semester") or "").strip()

                # Check empty or invalid records
                if not all([username, full_name, password, department, semester]):
                    invalid += 1
                    continue

                if not semester.isdigit() or not 1 <= int(semester) <= 8:
                    invalid += 1
                    continue

                # Check duplicate Hall Ticket Number
                if User.query.filter_by(username=username).first():
                    duplicates += 1
                    continue

                student = User(
                    username=username,
                    password=generate_password_hash(password),
                    role="student",
                    full_name=full_name,
                    department=department,
                    semester=semester
                )

                db.session.add(student)
                added += 1

            db.session.commit()

            flash(
                f"Upload completed! {added} added, "
                f"{duplicates} duplicates, {invalid} invalid records.",
                "success"
            )

        except Exception:
            db.session.rollback()
            flash("Error processing CSV file. Please check the file format.", "error")

        return redirect(url_for("manage_students"))


    # ADD STUDENT

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        full_name = request.form.get(
            "full_name", ""
        ).strip()

        password = request.form.get("password", "")

        department = request.form.get(
            "department", ""
        ).strip()

        semester = request.form.get(
            "semester", ""
        ).strip()


        if not all([
            username,
            full_name,
            password,
            department,
            semester
        ]):

            flash(
                "Please fill all fields.",
                "error"
            )

        elif User.query.filter_by(
            username=username
        ).first():

            flash(
                "Hall Ticket Number already exists.",
                "error"
            )

        else:

            student = User(

                username=username,

                password=generate_password_hash(password),

                role="student",

                full_name=full_name,

                department=department,

                semester=semester
            )

            db.session.add(student)

            db.session.commit()

            flash(
                "Student added successfully!",
                "success"
            )

        return redirect(
            url_for("manage_students")
        )


    # SEARCH AND FILTER STUDENTS

    search_query = request.args.get(
        "search", ""
    ).strip()

    department_filter = request.args.get(
        "department", ""
    ).strip()

    student_query = User.query.filter_by(
        role="student"
    )

    if search_query:

        search_pattern = f"%{search_query}%"

        student_query = student_query.filter(

            (User.username.ilike(search_pattern)) |

            (User.full_name.ilike(search_pattern))
        )

    if department_filter:

        student_query = student_query.filter(
            User.department == department_filter
        )

    students = student_query.order_by(
        User.full_name.asc()
    ).all()


    # Available departments

    departments = db.session.query(
        User.department
    ).filter(

        User.role == "student",

        User.department.isnot(None),

        User.department != ""

    ).distinct().order_by(
        User.department
    ).all()


    return render_template(

        "students.html",

        students=students,

        departments=[d[0] for d in departments],

        search_query=search_query,

        department_filter=department_filter
    )


# ==============================
# EDIT STUDENT
# ==============================

@app.route(
    "/students/edit/<int:student_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_student(student_id):

    if current_user.role != "admin":

        return redirect(url_for("dashboard"))

    student = db.session.get(User, student_id)

    if not student or student.role != "student":

        flash(
            "Student not found.",
            "error"
        )

        return redirect(
            url_for("manage_students")
        )

    if request.method == "POST":

        student.full_name = request.form.get(
            "full_name", ""
        ).strip()

        student.department = request.form.get(
            "department", ""
        ).strip()

        student.semester = request.form.get(
            "semester", ""
        ).strip()

        new_password = request.form.get(
            "password", ""
        )

        if new_password:

            student.password = generate_password_hash(
                new_password
            )

        db.session.commit()

        flash(
            "Student updated successfully!",
            "success"
        )

        return redirect(
            url_for("manage_students")
        )

    return render_template(
        "edit_student.html",
        student=student
    )


# ==============================
# DELETE STUDENT
# ==============================


@app.route(
    "/students/delete/<int:student_id>",
    methods=["POST"]
)
@login_required
def delete_student(student_id):

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    student = db.session.get(User, student_id)

    if student and student.role == "student":

        # Delete related results first
        Result.query.filter_by(
            student_id=student.id
        ).delete(synchronize_session=False)

        # Delete student
        db.session.delete(student)
        db.session.commit()

        flash(
            "Student and related results deleted successfully!",
            "success"
        )

    return redirect(url_for("manage_students"))
    


# ==============================
# STUDENT PDF MARKSHEET
# ==============================

@app.route("/student/marksheet")
@login_required
def download_marksheet():

    if current_user.role != "student":

        return redirect(url_for("dashboard"))

    results = Result.query.filter_by(
        student_id=current_user.id
    ).all()

    total_obtained = sum(
        r.marks_obtained for r in results
    )

    total_maximum = sum(
        r.max_marks for r in results
    )
    
    percentage = (

        total_obtained / total_maximum * 100

        if total_maximum > 0 else 0
    )

    if not results:

        grade, status = "N/A", "No Results"

    elif percentage >= 90:

        grade, status = "A+", "Pass"

    elif percentage >= 80:

        grade, status = "A", "Pass"

    elif percentage >= 70:

        grade, status = "B", "Pass"

    elif percentage >= 60:

        grade, status = "C", "Pass"

    elif percentage >= 50:

        grade, status = "D", "Pass"

    else:

        grade, status = "F", "Fail"


    buffer = BytesIO()

    pdf = SimpleDocTemplate(

        buffer,

        pagesize=A4,

        rightMargin=40,

        leftMargin=40,

        topMargin=40,

        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    story = []


    title_style = ParagraphStyle(

        "TitleCustom",

        parent=styles["Title"],

        fontSize=24,

        textColor=colors.HexColor("#312E81"),

        alignment=TA_CENTER
    )


    story.append(
        Paragraph("GRADELY", title_style)
    )

    story.append(
        Paragraph(
            "STUDENT ACADEMIC MARKSHEET",
            styles["Heading2"]
        )
    )

    story.append(
        Spacer(1, 25)
    )


    student_data = [

        [
            "Student Name",
            current_user.full_name or current_user.username
        ],

        [
            "Hall Ticket Number",
            current_user.username
        ],

        [
            "Department",
            current_user.department or "N/A"
        ],

        [
            "Semester",
            current_user.semester or "N/A"
        ]
    ]


    info_table = Table(
        student_data,
        colWidths=[160, 320]
    )

    info_table.setStyle(TableStyle([

        (
            "BACKGROUND",
            (0, 0),
            (0, -1),
            colors.HexColor("#EDE9FE")
        ),

        (
            "FONTNAME",
            (0, 0),
            (0, -1),
            "Helvetica-Bold"
        ),

        (
            "GRID",
            (0, 0),
            (-1, -1),
            0.5,
            colors.grey
        ),

        (
            "PADDING",
            (0, 0),
            (-1, -1),
            10
        )
    ]))


    story.append(info_table)

    story.append(Spacer(1, 25))


    story.append(
        Paragraph(
            "Subject-wise Marks",
            styles["Heading2"]
        )
    )


    table_data = [

        [
            "Subject",
            "Maximum",
            "Obtained",
            "Percentage",
            "Grade"
        ]
    ]


    for result in results:

        table_data.append([

            result.subject,

            str(result.max_marks),

            str(result.marks_obtained),

            f"{result.percentage:.2f}%",

            result.grade
        ])


    if not results:

        table_data.append([

            "No results available",

            "-",

            "-",

            "-",

            "-"
        ])


    marks_table = Table(

        table_data,

        colWidths=[125, 75, 75, 105, 65],

        repeatRows=1
    )


    marks_table.setStyle(TableStyle([

        (
            "BACKGROUND",
            (0, 0),
            (-1, 0),
            colors.HexColor("#312E81")
        ),

        (
            "TEXTCOLOR",
            (0, 0),
            (-1, 0),
            colors.white
        ),

        (
            "FONTNAME",
            (0, 0),
            (-1, 0),
            "Helvetica-Bold"
        ),

        (
            "GRID",
            (0, 0),
            (-1, -1),
            0.5,
            colors.grey
        ),

        (
            "ALIGN",
            (1, 1),
            (-1, -1),
            "CENTER"
        ),

        (
            "PADDING",
            (0, 0),
            (-1, -1),
            9
        )
    ]))


    story.append(marks_table)

    story.append(Spacer(1, 25))


    summary_data = [

        [
            "Total Marks",
            f"{total_obtained:g} / {total_maximum:g}"
        ],

        [
            "Percentage",
            f"{percentage:.2f}%"
        ],

        [
            "Overall Grade",
            grade
        ],

        [
            "Result Status",
            status
        ]
    ]


    summary_table = Table(

        summary_data,

        colWidths=[200, 245]
    )


    summary_table.setStyle(TableStyle([

        (
            "BACKGROUND",
            (0, 0),
            (0, -1),
            colors.HexColor("#EDE9FE")
        ),

        (
            "FONTNAME",
            (0, 0),
            (0, -1),
            "Helvetica-Bold"
        ),

        (
            "GRID",
            (0, 0),
            (-1, -1),
            0.5,
            colors.grey
        ),

        (
            "PADDING",
            (0, 0),
            (-1, -1),
            10
        )
    ]))


    story.append(summary_table)

    story.append(Spacer(1, 30))


    story.append(
        Paragraph(
            "Generated by GRADELY - Smart Academic Management System",
            styles["Normal"]
        )
    )


    pdf.build(story)

    buffer.seek(0)


    return send_file(

        buffer,

        as_attachment=True,

        download_name=f"{current_user.username}_marksheet.pdf",

        mimetype="application/pdf"
    )


# ==============================
# RESULTS MANAGEMENT
# ==============================


@app.route("/results", methods=["GET", "POST"])
@login_required
def manage_results():

    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    students = User.query.filter_by(role="student").all()

    if request.method == "POST":

        try:
            student_id = int(request.form.get("student_id"))
            max_marks = int(request.form.get("max_marks"))
            marks_obtained = float(request.form.get("marks_obtained"))
            subject = request.form.get("subject", "").strip()

            student = db.session.get(User, student_id)

            if not student or student.role != "student":
                flash("Invalid student selected.", "error")

            elif (
                not subject
                or max_marks <= 0
                or not 0 <= marks_obtained <= max_marks
            ):
                flash("Please enter valid marks.", "error")

            else:
                result = Result(
                    student_id=student_id,
                    subject=subject,
                    max_marks=max_marks,
                    marks_obtained=marks_obtained
                )

                db.session.add(result)
                db.session.commit()

                flash("Result added successfully!", "success")

        except (ValueError, TypeError):
            flash("Please enter valid details.", "error")

        return redirect(url_for("manage_results"))

    
    # SEARCH AND FILTER

    search_query = request.args.get("search", "").strip()
    department_filter = request.args.get("department", "").strip()
    semester_filter = request.args.get("semester", "").strip()
    subject_filter = request.args.get("subject", "").strip()

    results_query = Result.query.join(User)

    if search_query:
        pattern = f"%{search_query}%"

        results_query = results_query.filter(
            (User.username.ilike(pattern)) |
            (User.full_name.ilike(pattern))
        )

    if department_filter:
        results_query = results_query.filter(
            User.department.ilike(f"%{department_filter}%")
        )

    if semester_filter:
        results_query = results_query.filter(
            User.semester == semester_filter
        )

    if subject_filter:
        results_query = results_query.filter(
            Result.subject.ilike(f"%{subject_filter}%")
        )

    # PAGINATION

    page = request.args.get("page", 1, type=int)

    pagination = results_query.order_by(
        Result.id.desc()
    ).paginate(
        page=page,
        per_page=10,
        error_out=False
    )

    results = pagination.items

    return render_template(
        "results.html",
        students=students,
        results=results,
        pagination=pagination,
        search_query=search_query,
        department_filter=department_filter,
        semester_filter=semester_filter,
        subject_filter=subject_filter
    )

@app.route("/results/export")
@login_required
def export_results():
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    output = StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Student Name",
        "Hall Ticket Number",
        "Department",
        "Semester",
        "Subject",
        "Maximum Marks",
        "Marks Obtained",
        "Percentage",
        "Grade"
    ])

    results = Result.query.join(User).filter(
        User.role == "student"
    ).order_by(User.username.asc(), Result.subject.asc()).all()

    for result in results:
        student = result.student

        writer.writerow([
            student.full_name or student.username,
            student.username,
            student.department or "Not Assigned",
            student.semester or "Not Assigned",
            result.subject,
            result.max_marks,
            result.marks_obtained,
            f"{result.percentage:.2f}%",
            result.grade
        ])

    csv_data = output.getvalue().encode("utf-8-sig")
    buffer = BytesIO(csv_data)
    output.close()

    return send_file(
        buffer,
        as_attachment=True,
        download_name="GRADELY_Student_Results.csv",
        mimetype="text/csv; charset=utf-8"
    )

# ==============================
# FACULTY RESULTS MANAGEMENT
# ==============================

@app.route("/faculty/results", methods=["GET", "POST"])
@login_required
def faculty_results():

    if current_user.role != "faculty":
        return redirect(url_for("dashboard"))

    assigned_subjects = FacultySubject.query.filter_by(
        faculty_id=current_user.id
    ).all()

    if not assigned_subjects:
        flash("No subjects assigned to you.", "error")
        return render_template(
            "faculty_results.html",
            assigned_subjects=[],
            students=[],
            results=[]
        )

    # Get only students belonging to assigned
    # departments and semesters
    students = User.query.filter(
        User.role == "student",
        db.or_(*[
            db.and_(
                User.department == item.department,
                User.semester == item.semester
            )
            for item in assigned_subjects
        ])
    ).all()

    
    if request.method == "POST":

        try:
            student_id = int(request.form.get("student_id"))
            subject = request.form.get("subject", "").strip()
            max_marks = int(request.form.get("max_marks"))
            marks_obtained = float(
                request.form.get("marks_obtained")
            )

            student = db.session.get(User, student_id)

            valid_assignment = any(
                item.subject.strip().lower() == subject.lower()
                and item.department.strip().lower() == student.department.strip().lower()
                and item.semester.strip() == str(student.semester).strip()
                for item in assigned_subjects
            ) if student and student.department else False

            if not student or student.role != "student":
                flash("Invalid student selected.", "error")

            elif not valid_assignment:
                flash("You are not assigned to this student or subject.", "error")

            elif max_marks <= 0 or not 0 <= marks_obtained <= max_marks:
                flash("Please enter valid marks.", "error")

            else:
                existing_result = Result.query.filter_by(
                    student_id=student.id
                ).all()

                duplicate = any(
                    item.subject.strip().lower() == subject.lower()
                    for item in existing_result
                )

                if duplicate:
                    flash(
                        "Result already exists for this student and subject.",
                        "error"
                    )

                else:
                    result = Result(
                        student_id=student.id,
                        subject=subject,
                        max_marks=max_marks,
                        marks_obtained=marks_obtained
                    )

                    db.session.add(result)
                    db.session.commit()

                    flash("Result added successfully!", "success")

        except (ValueError, TypeError):
            flash("Please enter valid details.", "error")

        return redirect(url_for("faculty_results"))


    

    all_results = Result.query.join(User).filter(
        User.id.in_([student.id for student in students])
    ).order_by(Result.id.desc()).all()

    results = [
        result for result in all_results
        if any(
            item.subject.strip().lower() == result.subject.strip().lower()
            and item.department.strip().lower() == result.student.department.strip().lower()
            and item.semester.strip() == str(result.student.semester).strip()
            for item in assigned_subjects
        )
    ]

    return render_template(
        "faculty_results.html",
        assigned_subjects=assigned_subjects,
        students=students,
        results=results
    )


# ==============================
# EDIT FACULTY STUDENT RESULT
# ==============================

@app.route(
    "/faculty/results/edit/<int:result_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_faculty_result(result_id):

    if current_user.role != "faculty":
        return redirect(url_for("dashboard"))

    result = db.session.get(Result, result_id)

    if not result:
        flash("Result not found.", "error")
        return redirect(url_for("faculty_results"))

    assigned_subjects = FacultySubject.query.filter_by(
        faculty_id=current_user.id
    ).all()

    student = result.student

    has_access = any(
        item.subject.strip().lower() == result.subject.strip().lower()
        and item.department.strip().lower() == student.department.strip().lower()
        and item.semester.strip() == str(student.semester).strip()
        for item in assigned_subjects
    )

    if not has_access:
        flash("You are not authorized to edit this result.", "error")
        return redirect(url_for("faculty_results"))

    if request.method == "POST":

        try:
            max_marks = int(request.form.get("max_marks"))
            marks_obtained = float(
                request.form.get("marks_obtained")
            )

            if (
                max_marks <= 0
                or not 0 <= marks_obtained <= max_marks
            ):
                flash("Please enter valid marks.", "error")

            else:
                result.max_marks = max_marks
                result.marks_obtained = marks_obtained

                db.session.commit()

                flash("Student result updated successfully!", "success")
                return redirect(url_for("faculty_results"))

        except (ValueError, TypeError):
            flash("Please enter valid marks.", "error")

    return render_template(
        "edit_faculty_result.html",
        result=result
    )


# ==============================
# DELETE FACULTY STUDENT RESULT
# ==============================

@app.route(
    "/faculty/results/delete/<int:result_id>",
    methods=["POST"]
)
@login_required
def delete_faculty_result(result_id):

    if current_user.role != "faculty":
        return redirect(url_for("dashboard"))

    result = db.session.get(Result, result_id)

    if not result:
        flash("Result not found.", "error")
        return redirect(url_for("faculty_results"))

    assigned_subjects = FacultySubject.query.filter_by(
        faculty_id=current_user.id
    ).all()

    student = result.student

    has_access = any(
        item.subject.strip().lower() == result.subject.strip().lower()
        and item.department.strip().lower() == student.department.strip().lower()
        and item.semester.strip() == str(student.semester).strip()
        for item in assigned_subjects
    )

    if not has_access:
        flash("You are not authorized to delete this result.", "error")
        return redirect(url_for("faculty_results"))

    db.session.delete(result)
    db.session.commit()

    flash("Student result deleted successfully!", "success")

    return redirect(url_for("faculty_results"))

# ==============================
# EDIT RESULT
# ==============================

@app.route(
    "/results/edit/<int:result_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_result(result_id):

    if current_user.role != "admin":

        return redirect(url_for("dashboard"))

    result = db.session.get(
        Result, result_id
    )

    if not result:

        flash(
            "Result not found.",
            "error"
        )

        return redirect(
            url_for("manage_results")
        )


    if request.method == "POST":

        try:

            subject = request.form.get(
                "subject", ""
            ).strip()

            max_marks = int(
                request.form.get("max_marks")
            )

            marks_obtained = float(
                request.form.get("marks_obtained")
            )


            if (
                not subject
                or max_marks <= 0
                or not 0 <= marks_obtained <= max_marks
            ):

                flash(
                    "Please enter valid marks.",
                    "error"
                )

            else:

                result.subject = subject

                result.max_marks = max_marks

                result.marks_obtained = marks_obtained

                db.session.commit()

                flash(
                    "Result updated successfully!",
                    "success"
                )

                return redirect(
                    url_for("manage_results")
                )


        except (ValueError, TypeError):

            flash(
                "Please enter valid details.",
                "error"
            )


    return render_template(
        "edit_result.html",
        result=result
    )


# ==============================
# DELETE RESULT
# ==============================

@app.route(
    "/results/delete/<int:result_id>",
    methods=["POST"]
)
@login_required
def delete_result(result_id):

    if current_user.role != "admin":

        return redirect(url_for("dashboard"))

    result = db.session.get(
        Result, result_id
    )

    if result:

        db.session.delete(result)

        db.session.commit()

        flash(
            "Result deleted successfully!",
            "success"
        )

    return redirect(
        url_for("manage_results")
    )


# ==============================
# LOGOUT
# ==============================

@app.route("/logout")
@login_required
def logout():

    logout_user()

    return redirect(
        url_for("login")
    )


# ==============================
# RUN APPLICATION
# ==============================

if __name__ == "__main__":

    app.run(debug=True)
