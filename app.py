from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from datetime import datetime, timedelta
import threading, time
from flask_mail import Mail, Message

app = Flask(__name__)
app.secret_key = "supersecret"

# -------------------- EMAIL CONFIG --------------------
app.config.update(
    MAIL_SERVER='smtp.gmail.com',
    MAIL_PORT=587,
    MAIL_USE_TLS=True,
    MAIL_USERNAME='priyansv29@gmail.com',       # 👈 replace with your Gmail
    MAIL_PASSWORD='qwvf zfgj idoi nrbi'        # 👈 replace with your Gmail App Password
)
mail = Mail(app)

# -------------------- DATABASE INIT --------------------
def init_db():
    with sqlite3.connect("clinic.db") as conn:
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS doctors (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT,
                        specialty TEXT,
                        available_slots TEXT
                    )''')
        c.execute('''CREATE TABLE IF NOT EXISTS appointments (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        doctor_id INTEGER,
                        patient_name TEXT,
                        email TEXT,
                        appointment_time TEXT,
                        reminder INTEGER DEFAULT 0,
                        FOREIGN KEY(doctor_id) REFERENCES doctors(id)
                    )''')
        conn.commit()

        # Auto-seed doctors if none exist
        c.execute("SELECT COUNT(*) FROM doctors")
        if c.fetchone()[0] == 0:
            doctors = [
                ("Dr. Ananya Mehta", "Cardiologist", "10:00,11:00,12:00,14:00,15:00"),
                ("Dr. Rajesh Kumar", "Dermatologist", "09:00,10:30,11:30,13:00,16:00"),
                ("Dr. Sneha Reddy", "Pediatrician", "10:00,11:00,12:00,14:30,15:30")
            ]
            c.executemany("INSERT INTO doctors (name, specialty, available_slots) VALUES (?,?,?)", doctors)
            conn.commit()

# -------------------- REMINDER SYSTEM --------------------
def send_email_reminder(patient_name, email, time_slot):
    try:
        msg = Message(
            subject="Clinic Appointment Reminder",
            sender=app.config['MAIL_USERNAME'],
            recipients=[email]
        )
        msg.body = f"Dear {patient_name},\n\nThis is a reminder for your appointment at {time_slot}.\n\nThank you,\nClinic Team"
        mail.send(msg)
        print(f"✅ Email sent to {email}")
    except Exception as e:
        print(f"❌ Error sending email to {email}: {e}")

def reminder_daemon():
    while True:
        with sqlite3.connect("clinic.db") as conn:
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            c.execute("SELECT id, patient_name, email, appointment_time FROM appointments WHERE reminder=1")
            for appt_id, patient_name, email, appt_time in c.fetchall():
                try:
                    appt_dt = datetime.strptime(appt_time, "%Y-%m-%d %H:%M")
                    if datetime.now() + timedelta(minutes=1) >= appt_dt:
                        print(f"🔔 Reminder triggered for {patient_name}")
                        send_email_reminder(patient_name, email, appt_time)
                        c.execute("UPDATE appointments SET reminder=0 WHERE id=?", (appt_id,))
                        conn.commit()
                except Exception as e:
                    print(f"⚠️ Error parsing appointment time {appt_time}: {e}")
        time.sleep(30)

threading.Thread(target=reminder_daemon, daemon=True).start()

# -------------------- ROUTES --------------------
@app.route('/')
def home():
    with sqlite3.connect("clinic.db") as conn:
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM doctors")
        doctors = c.fetchall()
    return render_template('index.html', doctors=doctors)

@app.route('/book', methods=['POST'])
def book():
    doctor_id = request.form.get('doctor')
    patient_name = request.form.get('patient_name')
    email = request.form.get('email')
    date = request.form.get('date')
    time_slot = request.form.get('time')
    reminder = 1 if request.form.get('reminder') else 0

    if not all([doctor_id, patient_name, email, date, time_slot]):
        flash("Please fill out all required fields.", "error")
        return redirect(url_for('home'))

    appointment_time = f"{date} {time_slot}"

    try:
        with sqlite3.connect("clinic.db") as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO appointments (doctor_id, patient_name, email, appointment_time, reminder) VALUES (?,?,?,?,?)",
                (doctor_id, patient_name, email, appointment_time, reminder)
            )
            conn.commit()
        flash("✅ Appointment booked successfully!", "success")
    except Exception as e:
        print(f"❌ Error inserting appointment: {e}")
        flash("Failed to book appointment. Please try again.", "error")

    return redirect(url_for('home'))

@app.route('/doctor_dashboard')
def doctor_dashboard():
    now = datetime.now()
    with sqlite3.connect("clinic.db") as conn:
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('''SELECT a.id, d.name AS doctor_name, a.patient_name, a.email, a.appointment_time, a.reminder
                     FROM appointments a
                     JOIN doctors d ON a.doctor_id = d.id
                     ORDER BY a.appointment_time ASC''')
        appointments = []
        for row in c.fetchall():
            appt_time = datetime.strptime(row['appointment_time'], "%Y-%m-%d %H:%M")
            due_soon = (0 <= (appt_time - now).total_seconds() <= 300)  # within 5 minutes
            appointments.append({**row, 'due_soon': due_soon})
    return render_template('doctor_dashboard.html', appointments=appointments)

@app.route('/appointment/delete/<int:id>', methods=['POST'])
def delete_appointment(id):
    with sqlite3.connect("clinic.db") as conn:
        c = conn.cursor()
        c.execute("DELETE FROM appointments WHERE id=?", (id,))
        conn.commit()
    flash("Appointment deleted successfully!", "success")
    return redirect(url_for('doctor_dashboard'))

@app.route('/appointment/edit/<int:id>', methods=['GET', 'POST'])
def edit_appointment(id):
    with sqlite3.connect("clinic.db") as conn:
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        if request.method == 'POST':
            doctor_id = request.form.get('doctor')
            patient_name = request.form.get('patient_name')
            email = request.form.get('email')
            date = request.form.get('date')
            time_slot = request.form.get('time')
            reminder = 1 if request.form.get('reminder') else 0
            appointment_time = f"{date} {time_slot}"

            c.execute("""
                UPDATE appointments 
                SET doctor_id=?, patient_name=?, email=?, appointment_time=?, reminder=? 
                WHERE id=?
            """, (doctor_id, patient_name, email, appointment_time, reminder, id))
            conn.commit()
            flash("✅ Appointment updated successfully!", "success")
            return redirect(url_for('doctor_dashboard'))

        c.execute("SELECT * FROM appointments WHERE id=?", (id,))
        appointment = c.fetchone()
        c.execute("SELECT * FROM doctors")
        doctors = c.fetchall()

    return render_template('edit_appointment.html', appointment=appointment, doctors=doctors)

# -------------------- MAIN --------------------
if __name__ == '__main__':
    init_db()
    app.run(debug=True)
