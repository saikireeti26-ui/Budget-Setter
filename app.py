from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from models import db, User, Transaction, Budget, Goal
from parser import parse_bank_statement, CATEGORIES
import bcrypt
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///budget.db'
app.config['JWT_SECRET_KEY'] = 'your-secret-key' # Change in production
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
jwt = JWTManager(app)

# Create database tables
with app.app_context():
    db.create_all()

# --- Auth Routes ---

@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({"msg": "Missing email or password"}), 400
        
    if User.query.filter_by(email=email).first():
        return jsonify({"msg": "Email already exists"}), 400
        
    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    new_user = User(email=email, password_hash=hashed_password)
    db.session.add(new_user)
    db.session.commit()
    
    return jsonify({"msg": "User registered successfully"}), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    
    user = User.query.filter_by(email=email).first()
    if not user or not bcrypt.checkpw(password.encode('utf-8'), user.password_hash.encode('utf-8')):
        return jsonify({"msg": "Invalid email or password"}), 401
        
    access_token = create_access_token(identity=user.id)
    return jsonify(access_token=access_token, user_id=user.id), 200

# --- Transaction Routes ---

@app.route('/api/upload', methods=['POST'])
@jwt_required()
def upload_file():
    if 'file' not in request.files:
        return jsonify({"msg": "No file part"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"msg": "No selected file"}), 400
        
    user_id = get_jwt_identity()
    content = file.read()
    transactions_data, error = parse_bank_statement(content)
    
    if error:
        return jsonify({"msg": error}), 400
        
    for t_data in transactions_data:
        new_transaction = Transaction(
            user_id=user_id,
            date=t_data['date'],
            description=t_data['description'],
            amount=t_data['amount'],
            category=t_data['category'],
            type=t_data['type']
        )
        db.session.add(new_transaction)
    
    db.session.commit()
    return jsonify({"msg": "Transactions uploaded successfully"}), 200

@app.route('/api/transactions', methods=['GET'])
@jwt_required()
def get_transactions():
    user_id = get_jwt_identity()
    transactions = Transaction.query.filter_by(user_id=user_id).all()
    results = []
    for t in transactions:
        results.append({
            "id": t.id,
            "date": t.date,
            "description": t.description,
            "amount": t.amount,
            "category": t.category,
            "type": t.type
        })
    return jsonify(results), 200

@app.route('/api/transactions/<int:t_id>', methods=['DELETE'])
@jwt_required()
def delete_transaction(t_id):
    user_id = get_jwt_identity()
    transaction = Transaction.query.filter_by(id=t_id, user_id=user_id).first()
    if not transaction:
        return jsonify({"msg": "Transaction not found"}), 404
    
    db.session.delete(transaction)
    db.session.commit()
    return jsonify({"msg": "Transaction deleted"}), 200

# --- Budget Routes ---

@app.route('/api/budget/generate', methods=['POST'])
@jwt_required()
def generate_budget():
    user_id = get_jwt_identity()
    data = request.get_json()
    month = data.get('month') # YYYY-MM
    
    if not month:
        return jsonify({"msg": "Month is required"}), 400
        
    transactions = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.date.contains(month)
    ).all()
    
    income = sum(t.amount for t in transactions if t.type == 'income')
    spent_needs = abs(sum(t.amount for t in transactions if t.category == CATEGORIES['NEEDS']))
    spent_wants = abs(sum(t.amount for t in transactions if t.category == CATEGORIES['WANTS']))
    
    # Simple 55/20/25 rule
    needs_target = income * 0.55
    wants_target = income * 0.20
    savings_target = income * 0.25
    
    existing_budget = Budget.query.filter_by(user_id=user_id, month=month).first()
    if existing_budget:
        existing_budget.income = income
        existing_budget.needs_total = needs_target
        existing_budget.wants_total = wants_target
        existing_budget.savings_total = savings_target
        existing_budget.needs_spent = spent_needs
        existing_budget.wants_spent = spent_wants
    else:
        new_budget = Budget(
            user_id=user_id,
            month=month,
            income=income,
            needs_total=needs_target,
            wants_total=wants_target,
            savings_total=savings_target,
            needs_spent=spent_needs,
            wants_spent=spent_wants
        )
        db.session.add(new_budget)
    
    db.session.commit()
    return jsonify({"msg": "Budget generated successfully"}), 200

@app.route('/api/budget', methods=['GET'])
@jwt_required()
def get_budget():
    user_id = get_jwt_identity()
    month = request.args.get('month')
    budget = Budget.query.filter_by(user_id=user_id, month=month).first()
    if not budget:
        return jsonify({"msg": "No budget found for this month"}), 404
        
    return jsonify({
        "income": budget.income,
        "needs_target": budget.needs_total,
        "wants_target": budget.wants_total,
        "savings_target": budget.savings_total,
        "spent_needs": budget.needs_spent,
        "spent_wants": budget.wants_spent
    }), 200

# --- Goals Routes ---

@app.route('/api/goals', methods=['GET', 'POST'])
@jwt_required()
def manage_goals():
    user_id = get_jwt_identity()
    if request.method == 'GET':
        goals = Goal.query.filter_by(user_id=user_id).all()
        return jsonify([{
            "id": g.id,
            "name": g.name,
            "target": g.target_amount,
            "current": g.current_amount,
            "deadline": g.deadline
        } for g in goals]), 200
        
    data = request.get_json()
    new_goal = Goal(
        user_id=user_id,
        name=data.get('name'),
        target_amount=data.get('target'),
        deadline=data.get('deadline')
    )
    db.session.add(new_goal)
    db.session.commit()
    return jsonify({"msg": "Goal added"}), 201

if __name__ == '__main__':
    app.run(port=4000, debug=True)
