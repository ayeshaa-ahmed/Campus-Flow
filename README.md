# 🎓 Campus-Flow – Student Learning Management System

**Campus-Flow** is a Python and Django-based Student Learning Management System (SLMS) developed as a team project. It provides a centralized platform for managing authentication, user accounts, student and teacher profiles, courses, attendance, and dashboard views.

The system aims to simplify academic management by bringing essential student and faculty operations together in one application.

---

## 🚀 Live Demo

**Application:** [Campus-Flow – Live Website](https://campus-flow-rfzv.onrender.com)

---

## 🛠️ Languages & Technologies

| Category | Technologies |
|---|---|
| Languages | Python (68%), HTML (19.8%), CSS (10.9%), JavaScript (1.3%) |
| Backend | Python, Django, Gunicorn |
| Database | SQLite, PostgreSQL (via `DATABASE_URL`, if configured) |
| Static Files | WhiteNoise |
| CI/CD | GitHub Actions |
| Deployment | Render |

---

## ✨ Features

- **Authentication & User Management (`accounts`)** – Custom user model, role-based authentication, and account management.
- **Student Profiles (`students`)** – Student profile and academic record management.
- **Teacher Profiles (`teachers`)** – Faculty profile and record management.
- **Course Management (`courses`)** – Create and organize courses, enrollments, and academic offerings.
- **Attendance Tracking (`attendance`)** – Record and monitor student attendance across courses.
- **Dashboard (`dashboard`)** – Centralized interface for navigating the system's core modules.
- **Templates & Static Assets (`templates`, `static`)** – HTML templates, stylesheets, JavaScript, and other static resources.

---

## 📁 Project Structure

```text
Campus-Flow/
│
├── .github/
│   └── workflows/       # CI/CD pipeline configurations
│
├── accounts/            # Authentication and user management
├── attendance/          # Attendance tracking
├── config/              # Django settings, URLs, WSGI and ASGI
├── courses/             # Course and enrollment management
├── dashboard/           # Dashboard views and summaries
├── students/            # Student profiles and records
├── teachers/            # Teacher and faculty profiles
│
├── static/              # CSS, JavaScript and static assets
├── templates/           # HTML templates
│
├── manage.py            # Django management entry point
└── requirements.txt     # Python dependencies
```

---

## ⚙️ Local Installation & Setup

Follow these steps to run Campus-Flow on your local machine.

### 1. Clone the Repository

```bash
git clone https://github.com/ayeshaa-ahmed/Campus-Flow.git
cd Campus-Flow
```

### 2. Create a Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Apply Database Migrations

```bash
python manage.py migrate
```

### 5. Create a Superuser (Optional)

To access the Django administration panel:

```bash
python manage.py createsuperuser
```

### 6. Run the Development Server

```bash
python manage.py runserver
```

Open your browser and visit:

**http://127.0.0.1:8000/**

---

## 🧪 Testing

Run the following commands to collect static files and execute the Django test suite.

```bash
python manage.py collectstatic --no-input
python manage.py test
```

---

## 🔄 CI/CD & Deployment

Campus-Flow uses **GitHub Actions** for Continuous Integration and Continuous Deployment (CI/CD), with Render as the hosting platform.

The GitHub Actions workflow configurations are maintained in:

```text
.github/workflows/
```

The application is deployed on Render.

### Render Configuration

**Live URL:**  
https://campus-flow-rfzv.onrender.com

**Build Command:**

```bash
pip install -r requirements.txt && python manage.py collectstatic --no-input && python manage.py migrate
```

**Start Command:**

```bash
gunicorn config.wsgi:application
```

### Environment Variables

Configure the following environment variables in the Render dashboard:

| Variable | Description |
|---|---|
| `DEBUG` | Set to `False` in production. |
| `SECRET_KEY` | A secure Django secret key. |
| `ALLOWED_HOSTS` | Include your Render domain. |
| `DATABASE_URL` | PostgreSQL connection URL, if using PostgreSQL. |

---

## 🗄️ Database Persistence

Campus-Flow uses SQLite by default (`db.sqlite3`), with the database path configured through Django settings.

When SQLite is used on an ephemeral hosting environment, local database storage may not persist across restarts or redeployments.

For persistent production data storage, PostgreSQL can be configured through the `DATABASE_URL` environment variable, provided the project settings support it.

---

## 👥 Contributors

This project was developed collaboratively by:

- **Ayesha Ahmed** – [@ayeshaa-ahmed](https://github.com/ayeshaa-ahmed)
- **Khansa Rehman** – [@khansa-rehman](https://github.com/khansa-rehman)
- **Eman Farooq** – [@EmanFarooq95](https://github.com/EmanFarooq95)
- **Aleena Yousaf** – [@AleenaYousaf](https://github.com/AleenaYousaf)

---

## 📄 License

This project was developed for academic purposes as a team software development project.
