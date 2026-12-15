import os
from datetime import date
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
#generate_password_hash() → Converts a password into a secure hash.
#check_password_hash() → Checks whether an entered password matches its stored hash.
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")   # <-- replaced
DATABASE = "hms.db"

# ---------- Database helpers ----------
def get_db(): # connecting a python with sqlite database
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row   # lets us use column names
    return conn

def init_db():  #initialize the database and create tables if they don't exist
    conn = get_db() 
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        age INTEGER,
        gender TEXT,
        phone TEXT,
        address TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

    # add the starting users only if the table is empty
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0: #fetchone() → Gets the first result.
        starter_users = [
            ("admin", "admin123", "Admin"),
            ("reception", "rec123", "Receptionist"),
            ("doctor", "doc123", "Doctor"),
            ("pharmacy", "pharma123", "Pharmacist"),
        ]
        for username, password, role in starter_users:
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, generate_password_hash(password), role))
                
    conn.execute("""CREATE TABLE IF NOT EXISTS appointments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL,
        doctor_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        token INTEGER NOT NULL,
        status TEXT DEFAULT 'Waiting',
        FOREIGN KEY (patient_id) REFERENCES patients(id),
        FOREIGN KEY (doctor_id) REFERENCES users(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS prescriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        appointment_id INTEGER NOT NULL,
        diagnosis TEXT NOT NULL,
        notes TEXT,
        status TEXT DEFAULT 'Pending',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (appointment_id) REFERENCES appointments(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS prescription_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prescription_id INTEGER NOT NULL,
        medicine TEXT NOT NULL,
        dosage TEXT,
        duration TEXT,
        FOREIGN KEY (prescription_id) REFERENCES prescriptions(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lab_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        appointment_id INTEGER NOT NULL,
        test_name TEXT NOT NULL,
        result TEXT,
        status TEXT DEFAULT 'Pending',
        FOREIGN KEY (appointment_id) REFERENCES appointments(id))""")

    # add the lab user if it doesn't exist yet
    if not conn.execute("SELECT 1 FROM users WHERE username = 'lab'").fetchone():
        conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ("lab", generate_password_hash("lab123"), "Lab Technician"))

    conn.execute("""CREATE TABLE IF NOT EXISTS bills (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        appointment_id INTEGER UNIQUE NOT NULL,
        consultation_fee REAL DEFAULT 0,
        medicine_charges REAL DEFAULT 0,
        lab_charges REAL DEFAULT 0,
        total REAL NOT NULL,
        status TEXT DEFAULT 'Unpaid',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (appointment_id) REFERENCES appointments(id))""")
    conn.commit()
    conn.close()

def allowed(*roles):
    """True if someone is logged in and has one of these roles"""
    return "username" in session and session["role"] in roles

# ---------- Login / Logout ----------
@app.route("/")
def home():
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"] 
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))
        flash("Wrong username or password", "error")
    return render_template("login.html")

@app.route("/dashboard")
def dashboard():
    if "username" not in session:
        return redirect(url_for("login"))
    return render_template("dashboard.html", username=session["username"], role=session["role"])

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ---------- Patients ----------
@app.route("/patients")
def patients():
    if not allowed("Admin", "Receptionist", "Doctor"):
        return redirect(url_for("login"))
    q = request.args.get("q", "") # This collects search information from the URL.
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM patients WHERE name LIKE ? OR phone LIKE ? ORDER BY id DESC",
        (f"%{q}%", f"%{q}%")).fetchall()
    conn.close()
    return render_template("patients.html", patients=rows, q=q)

@app.route("/patients/add", methods=["GET", "POST"])
def add_patient():
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    if request.method == "POST":
        conn = get_db()
        conn.execute(
            "INSERT INTO patients (name, age, gender, phone, address) VALUES (?, ?, ?, ?, ?)",
            (request.form["name"], request.form["age"], request.form["gender"],
             request.form["phone"], request.form["address"]))
        conn.commit()
        conn.close()
        flash("Patient registered successfully")
        return redirect(url_for("patients"))
    return render_template("add_patient.html")

# ---------- Appointments ----------
@app.route("/appointments/book", methods=["GET", "POST"])
def book_appointment():
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    conn = get_db()
    if request.method == "POST":
        patient_id = request.form["patient_id"]
        doctor_id = request.form["doctor_id"]
        today = date.today().isoformat()
        # token = next number in that doctor's queue today
        count = conn.execute(
            "SELECT COUNT(*) FROM appointments WHERE doctor_id = ? AND date = ?",
            (doctor_id, today)).fetchone()[0]
        conn.execute(
            "INSERT INTO appointments (patient_id, doctor_id, date, token) VALUES (?, ?, ?, ?)",
            (patient_id, doctor_id, today, count + 1))
        conn.commit()
        conn.close()
        flash(f"Appointment booked. Token number: {count + 1}")
        return redirect(url_for("appointments"))
    patients_list = conn.execute("SELECT id, name FROM patients ORDER BY name").fetchall()
    doctors = conn.execute("SELECT id, username FROM users WHERE role = 'Doctor'").fetchall()
    conn.close()
    return render_template("book_appointment.html", patients=patients_list, doctors=doctors)

@app.route("/appointments")
def appointments():
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    conn = get_db()
    rows = conn.execute("""
        SELECT a.id, a.token, a.status, p.name AS patient_name, u.username AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON a.doctor_id = u.id
        WHERE a.date = ?
        ORDER BY a.doctor_id, a.token""", (date.today().isoformat(),)).fetchall()
    conn.close()
    return render_template("appointments.html", appointments=rows)

# ---------- Doctor's queue ----------
@app.route("/doctor/queue")
def doctor_queue():
    if not allowed("Doctor"):
        return redirect(url_for("login"))
    conn = get_db()
    rows = conn.execute("""
        SELECT a.id, a.token, a.status, p.name AS patient_name, p.age, p.gender
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.doctor_id = ? AND a.date = ?
        ORDER BY a.token""", (session["user_id"], date.today().isoformat())).fetchall()
    conn.close()
    return render_template("doctor_queue.html", queue=rows)

@app.route("/appointments/<int:appt_id>/done", methods=["POST"])
def mark_done(appt_id):
    if not allowed("Doctor"):
        return redirect(url_for("login"))
    conn = get_db()
    conn.execute(
        "UPDATE appointments SET status = 'Done' WHERE id = ? AND doctor_id = ?",
        (appt_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("doctor_queue"))

# ---------- Doctor: consultation ----------
@app.route("/doctor/consult/<int:appt_id>", methods=["GET", "POST"])
def consult(appt_id):
    if not allowed("Doctor"):
        return redirect(url_for("login"))
    conn = get_db()
    appt = conn.execute("""
        SELECT a.id, a.token, p.name, p.age, p.gender
        FROM appointments a JOIN patients p ON a.patient_id = p.id
        WHERE a.id = ? AND a.doctor_id = ?""",
        (appt_id, session["user_id"])).fetchone()
    if appt is None:
        conn.close()
        flash("Appointment not found")
        return redirect(url_for("doctor_queue"))

    if request.method == "POST":
        cur = conn.execute(
            "INSERT INTO prescriptions (appointment_id, diagnosis, notes) VALUES (?, ?, ?)",
            (appt_id, request.form["diagnosis"], request.form["notes"]))
        presc_id = cur.lastrowid

        has_medicines = False
        for m, d, du in zip(request.form.getlist("medicine"),
                            request.form.getlist("dosage"),
                            request.form.getlist("duration")):
            if m.strip():
                conn.execute(
                    "INSERT INTO prescription_items (prescription_id, medicine, dosage, duration) VALUES (?, ?, ?, ?)",
                    (presc_id, m.strip(), d.strip(), du.strip()))
                has_medicines = True
        if not has_medicines:
            conn.execute("UPDATE prescriptions SET status = 'No medicines' WHERE id = ?", (presc_id,))

        # lab tests: separate several with commas
        for test in request.form["lab_tests"].split(","):
            if test.strip():
                conn.execute(
                    "INSERT INTO lab_orders (appointment_id, test_name) VALUES (?, ?)",
                    (appt_id, test.strip()))

        conn.execute("UPDATE appointments SET status = 'Done' WHERE id = ?", (appt_id,))
        conn.commit()
        conn.close()
        flash("Consultation saved")
        return redirect(url_for("doctor_queue"))

    conn.close()
    return render_template("consult.html", appt=appt)

@app.route("/doctor/lab-results")
def doctor_lab_results():
    if not allowed("Doctor"):
        return redirect(url_for("login"))
    conn = get_db()
    rows = conn.execute("""
        SELECT l.test_name, l.result, l.status, p.name AS patient_name
        FROM lab_orders l
        JOIN appointments a ON l.appointment_id = a.id
        JOIN patients p ON a.patient_id = p.id
        WHERE a.doctor_id = ?
        ORDER BY l.id DESC""", (session["user_id"],)).fetchall()
    conn.close()
    return render_template("doctor_lab_results.html", orders=rows)

# ---------- Pharmacy ----------
@app.route("/pharmacy")
def pharmacy():
    if not allowed("Admin", "Pharmacist"):
        return redirect(url_for("login"))
    conn = get_db()
    prescs = conn.execute("""
        SELECT pr.id, pr.diagnosis, p.name AS patient_name, u.username AS doctor_name
        FROM prescriptions pr
        JOIN appointments a ON pr.appointment_id = a.id
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON a.doctor_id = u.id
        WHERE pr.status = 'Pending'
        ORDER BY pr.id""").fetchall()
    result = []
    for pr in prescs:
        items = conn.execute(
            "SELECT medicine, dosage, duration FROM prescription_items WHERE prescription_id = ?",
            (pr["id"],)).fetchall()
        result.append({"info": pr, "items": items})
    conn.close()
    return render_template("pharmacy.html", prescriptions=result)

@app.route("/pharmacy/<int:presc_id>/dispense", methods=["POST"])
def dispense(presc_id):
    if not allowed("Admin", "Pharmacist"):
        return redirect(url_for("login"))
    conn = get_db()
    conn.execute("UPDATE prescriptions SET status = 'Dispensed' WHERE id = ?", (presc_id,))
    conn.commit()
    conn.close()
    flash("Medicines dispensed")
    return redirect(url_for("pharmacy"))

# ---------- Lab ----------
@app.route("/lab")
def lab():
    if not allowed("Admin", "Lab Technician"):
        return redirect(url_for("login"))
    conn = get_db()
    rows = conn.execute("""
        SELECT l.id, l.test_name, p.name AS patient_name
        FROM lab_orders l
        JOIN appointments a ON l.appointment_id = a.id
        JOIN patients p ON a.patient_id = p.id
        WHERE l.status = 'Pending'
        ORDER BY l.id""").fetchall()
    conn.close()
    return render_template("lab.html", orders=rows)

@app.route("/lab/<int:order_id>/result", methods=["POST"])
def lab_result(order_id):
    if not allowed("Admin", "Lab Technician"):
        return redirect(url_for("login"))
    conn = get_db()
    conn.execute(
        "UPDATE lab_orders SET result = ?, status = 'Completed' WHERE id = ?",
        (request.form["result"], order_id))
    conn.commit()
    conn.close()
    flash("Result saved")
    return redirect(url_for("lab"))

# ---------- Billing ----------
def to_amount(value):
    """Safely turn form input into a non-negative number"""
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return 0.0

@app.route("/billing")
def billing():
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    conn = get_db()
    pending = conn.execute("""
        SELECT a.id, a.date, p.name AS patient_name, u.username AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON a.doctor_id = u.id
        WHERE a.status = 'Done'
          AND a.id NOT IN (SELECT appointment_id FROM bills)
        ORDER BY a.id DESC""").fetchall()
    bills = conn.execute("""
        SELECT b.id, b.total, b.status, p.name AS patient_name
        FROM bills b
        JOIN appointments a ON b.appointment_id = a.id
        JOIN patients p ON a.patient_id = p.id
        ORDER BY b.id DESC LIMIT 20""").fetchall()
    conn.close()
    return render_template("billing.html", pending=pending, bills=bills)

@app.route("/billing/create/<int:appt_id>", methods=["GET", "POST"])
def create_bill(appt_id):
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    conn = get_db()
    appt = conn.execute("""
        SELECT a.id, a.date, p.name AS patient_name, u.username AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON a.doctor_id = u.id
        WHERE a.id = ?""", (appt_id,)).fetchone()
    if appt is None:
        conn.close()
        flash("Appointment not found", "error")
        return redirect(url_for("billing"))

    # if a bill already exists, just show it
    existing = conn.execute("SELECT id FROM bills WHERE appointment_id = ?", (appt_id,)).fetchone()
    if existing:
        conn.close()
        return redirect(url_for("view_bill", bill_id=existing["id"]))

    if request.method == "POST":
        consultation = to_amount(request.form.get("consultation_fee"))
        medicine = to_amount(request.form.get("medicine_charges"))
        lab = to_amount(request.form.get("lab_charges"))
        cur = conn.execute(
            """INSERT INTO bills (appointment_id, consultation_fee, medicine_charges, lab_charges, total)
               VALUES (?, ?, ?, ?, ?)""",
            (appt_id, consultation, medicine, lab, consultation + medicine + lab))
        conn.commit()
        bill_id = cur.lastrowid
        conn.close()
        flash("Bill generated")
        return redirect(url_for("view_bill", bill_id=bill_id))

    # show what was prescribed, so the receptionist can calculate charges
    medicines = conn.execute("""
        SELECT pi.medicine, pi.dosage, pi.duration
        FROM prescription_items pi
        JOIN prescriptions pr ON pi.prescription_id = pr.id
        WHERE pr.appointment_id = ?""", (appt_id,)).fetchall()
    tests = conn.execute(
        "SELECT test_name FROM lab_orders WHERE appointment_id = ?", (appt_id,)).fetchall()
    conn.close()
    return render_template("create_bill.html", appt=appt, medicines=medicines, tests=tests)

@app.route("/billing/<int:bill_id>")
def view_bill(bill_id):
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    conn = get_db()
    bill = conn.execute("""
        SELECT b.*, a.date, p.name AS patient_name, p.phone, u.username AS doctor_name
        FROM bills b
        JOIN appointments a ON b.appointment_id = a.id
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON a.doctor_id = u.id
        WHERE b.id = ?""", (bill_id,)).fetchone()
    conn.close()
    if bill is None:
        flash("Bill not found", "error")
        return redirect(url_for("billing"))
    return render_template("bill.html", bill=bill)

@app.route("/billing/<int:bill_id>/paid", methods=["POST"])
def mark_paid(bill_id):
    if not allowed("Admin", "Receptionist"):
        return redirect(url_for("login"))
    conn = get_db()
    conn.execute("UPDATE bills SET status = 'Paid' WHERE id = ?", (bill_id,))
    conn.commit()
    conn.close()
    flash("Payment recorded")
    return redirect(url_for("view_bill", bill_id=bill_id))

# ---------- Admin reports ----------
@app.route("/reports")
def reports():
    if not allowed("Admin"):
        return redirect(url_for("login"))
    conn = get_db()
    today = date.today().isoformat()

    stats = {
        "total_patients": conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0],
        "today_appointments": conn.execute(
            "SELECT COUNT(*) FROM appointments WHERE date = ?", (today,)).fetchone()[0],
        "pending_prescriptions": conn.execute(
            "SELECT COUNT(*) FROM prescriptions WHERE status = 'Pending'").fetchone()[0],
        "pending_lab": conn.execute(
            "SELECT COUNT(*) FROM lab_orders WHERE status = 'Pending'").fetchone()[0],
        "unpaid_bills": conn.execute(
            "SELECT COUNT(*) FROM bills WHERE status = 'Unpaid'").fetchone()[0],
        "revenue": conn.execute(
            "SELECT COALESCE(SUM(total), 0) FROM bills WHERE status = 'Paid'").fetchone()[0],
    }

    per_doctor = conn.execute("""
        SELECT u.username AS doctor_name, COUNT(*) AS total
        FROM appointments a
        JOIN users u ON a.doctor_id = u.id
        GROUP BY u.id
        ORDER BY total DESC""").fetchall()

    daily_revenue = conn.execute("""
        SELECT DATE(created_at) AS day, SUM(total) AS amount
        FROM bills
        WHERE status = 'Paid'
        GROUP BY day
        ORDER BY day DESC
        LIMIT 7""").fetchall()

    conn.close()
    return render_template("reports.html", stats=stats,
                           per_doctor=per_doctor, daily_revenue=daily_revenue)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)