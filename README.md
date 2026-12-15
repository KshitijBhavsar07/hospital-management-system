# Hospital Management System

A web-based Hospital Management System built with Python (Flask) and SQLite.

## Features
- Role-based login: Admin, Receptionist, Doctor, Pharmacist, Lab Technician
- Patient registration and search
- Appointment booking with token queue
- Doctor consultation: diagnosis, prescription, lab test orders
- Pharmacy dispensing and lab result entry
- Billing with printable bill
- Admin reports (patients, revenue, pending work)

## Tech Stack
Python, Flask, SQLite, HTML, CSS

## How to Run
```
python -m venv venv
venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Demo Logins (fake, for demo only)
| Role | Username | Password |
|---|---|---|
| Admin | admin | admin123 |
| Receptionist | reception | rec123 |
| Doctor | doctor | doc123 |
| Pharmacist | pharmacy | pharma123 |
| Lab Technician | lab | lab123 |

## Limitations
- Charges are entered manually
- No pharmacy stock tracking
- Uses fake data only

## Author
[Kshitij Bhavsar], MY Project