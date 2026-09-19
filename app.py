from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import threading
import json

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///students.db'
app.config['SECRET_KEY'] = 'your-secret-key-here'

db = SQLAlchemy(app)

# Database Model
class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    reg_number = db.Column(db.String(50), unique=True, nullable=False)
    dob = db.Column(db.String(10), nullable=False)  # DD/MM/YYYY
    result = db.Column(db.JSON, nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, success, failed
    last_checked = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'reg_number': self.reg_number,
            'dob': self.dob,
            'result': self.result,
            'status': self.status,
            'last_checked': self.last_checked.strftime('%d-%m-%Y %H:%M:%S') if self.last_checked else None
        }

# Create tables
with app.app_context():
    db.create_all()

# Function to scrape results from Madras University
def fetch_student_result(reg_number, dob):
    try:
        url = "https://egovernance.unom.ac.in/results/"
        
        # Prepare data for POST request
        data = {
            'regno': reg_number,
            'dob': dob
        }
        
        # Try to fetch the result
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.post(url, data=data, headers=headers, timeout=10)
        response.raise_for_status()
        
        # Parse the response
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extract result information (adjust selectors based on actual HTML structure)
        result_data = {
            'marks': 'N/A',
            'grade': 'N/A',
            'status': 'Available'
        }
        
        # Try to find result tables or divs
        result_tables = soup.find_all('table')
        if result_tables:
            result_data['raw_html'] = str(result_tables)
        
        return result_data, 'success'
        
    except requests.exceptions.Timeout:
        return {'error': 'Request timeout'}, 'failed'
    except requests.exceptions.ConnectionError:
        return {'error': 'Connection error'}, 'failed'
    except Exception as e:
        return {'error': str(e)}, 'failed'

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/students', methods=['GET'])
def get_students():
    students = Student.query.all()
    return jsonify([student.to_dict() for student in students])

@app.route('/api/students', methods=['POST'])
def add_student():
    data = request.json
    
    # Check if student already exists
    existing = Student.query.filter_by(reg_number=data['reg_number']).first()
    if existing:
        return jsonify({'error': 'Student already registered'}), 400
    
    student = Student(
        name=data['name'],
        reg_number=data['reg_number'],
        dob=data['dob']
    )
    
    db.session.add(student)
    db.session.commit()
    
    return jsonify(student.to_dict()), 201

@app.route('/api/students/<int:id>', methods=['DELETE'])
def delete_student(id):
    student = Student.query.get(id)
    if not student:
        return jsonify({'error': 'Student not found'}), 404
    
    db.session.delete(student)
    db.session.commit()
    
    return jsonify({'message': 'Student deleted'}), 200

@app.route('/api/fetch-all-results', methods=['POST'])
def fetch_all_results():
    """Fetch results for all registered students"""
    students = Student.query.all()
    
    if not students:
        return jsonify({'error': 'No students registered'}), 400
    
    results = []
    for student in students:
        result_data, status = fetch_student_result(student.reg_number, student.dob)
        
        # Update student in database
        student.result = result_data
        student.status = status
        student.last_checked = datetime.now()
        
        results.append({
            'name': student.name,
            'reg_number': student.reg_number,
            'status': status,
            'result': result_data
        })
    
    db.session.commit()
    
    return jsonify({
        'message': f'Fetched results for {len(students)} students',
        'total': len(students),
        'success': sum(1 for r in results if r['status'] == 'success'),
        'failed': sum(1 for r in results if r['status'] == 'failed'),
        'results': results
    }), 200

@app.route('/api/fetch-result/<int:id>', methods=['POST'])
def fetch_single_result(id):
    """Fetch result for a single student"""
    student = Student.query.get(id)
    if not student:
        return jsonify({'error': 'Student not found'}), 404
    
    result_data, status = fetch_student_result(student.reg_number, student.dob)
    
    student.result = result_data
    student.status = status
    student.last_checked = datetime.now()
    db.session.commit()
    
    return jsonify(student.to_dict()), 200

if __name__ == '__main__':
    app.run(debug=True, port=5000)

