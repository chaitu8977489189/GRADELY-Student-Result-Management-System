# GRADELY – Student Result Management System

A web-based academic management system built using Python Flask. GRADELY provides separate modules for administrators, faculty members, and students to manage academic records and student performance efficiently.

## Application Screenshots

### Admin Dashboard – Overview
![Admin Dashboard](static/images/admin-dashboard-overview.png)

### Performance Analytics
![Performance Analytics](static/images/admin-dashboard-performance-analytics.png)

### Faculty Analytics
![Faculty Analytics](static/images/admin-dashboard-faculty-analytics.png)
### Student Dashboard – Overview
![Student Dashboard](static/images/student-dashboard-overview.png)

### Student Performance Analytics
![Student Performance Analytics](static/images/student-dashboard-performance-analytics.png)

### Student Academic Results
![Student Academic Results](static/images/student-dashboard-results.png)
## Features

### Admin Module
- Admin authentication and role-based access.
- Add, edit, delete, search, and filter student records.
- Bulk student registration through CSV upload.
- Add, edit, and delete student results.
- Export student results to CSV.
- Generate student PDF marksheets.
- Department-wise and subject-wise performance analytics.
- Faculty management and subject assignments.
- Faculty performance analytics.
- Search, filter, and paginate student results.

### Faculty Module
- Faculty login and dashboard.
- View assigned subjects.
- Manage results for assigned students.
- Add, edit, and delete marks.
- Prevent duplicate result entries.

### Student Module
- Student login and dashboard.
- View personal academic details.
- View subject-wise marks and grades.
- View academic performance and charts.
- Download PDF marksheets.

### Security
- Password hashing.
- Role-based access control.
- Session security settings.
- Temporary account lockout after repeated failed login attempts.

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | Web framework |
| Flask-SQLAlchemy | Database ORM |
| SQLite | Database |
| Flask-Login | Authentication |
| HTML5 | Web page structure |
| CSS3 | Styling |
| JavaScript | Frontend interactions |
| ReportLab | PDF generation |
| CSV | Data import and export |

## Project Structure

```text
GRADELY/
├── app.py
├── check_db.py
├── templates/
│   ├── admin_dashboard.html
│   ├── student_dashboard.html
│   ├── faculty_dashboard.html
│   ├── students.html
│   ├── results.html
│   └── ...
├── static/
│   ├── css/
│   │   ├── style.css
│   │   └── animations.js
├── instance/
│   └── gradely.db
└── README.md
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/chaitu8977489189/GRADELY-Student-Result-Management-System.git
```

### 2. Navigate to the project folder

```bash
cd GRADELY-Student-Result-Management-System
```

### 3. Create a virtual environment

```bash
python -m venv venv
```

### 4. Activate the virtual environment

Windows PowerShell:

```powershell
venv\Scripts\Activate.ps1
```

### 5. Install dependencies

```bash
pip install Flask Flask-SQLAlchemy Flask-Login Werkzeug ReportLab
```

### 6. Run the application

```bash
python app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000/
```

## Project Objective

The objective of GRADELY is to simplify academic result management by providing a centralized platform for administrators, faculty members, and students. It combines student record management, result processing, academic analytics, and secure authentication in one application.

## Author

**N. Sai Chaitanya**

B.Tech – Electronics and Communication Engineering

GitHub: https://github.com/chaitu8977489189

---

*GRADELY – Smart Academic Management System.*