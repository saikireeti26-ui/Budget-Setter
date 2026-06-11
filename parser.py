import pandas as pd
import io
import re

CATEGORIES = {
    'NEEDS': 'Needs',
    'WANTS': 'Wants',
    'SAVINGS': 'Savings',
    'INCOME': 'Income'
}

INCOME_KEYWORDS = ['SALARY', 'NEFT SALARY', 'IMPS CREDIT', 'PAYROLL', 'UPI CREDIT', 'CREDIT', 'APPRAISAL', 'BONUS', 'DEPOSIT']

NEEDS_KEYWORDS = [
    'RENT', 'PG', 'EMI', 'SIP', 'INSURANCE', 'SCHOOL', 'ELECTRICITY', 
    'BROADBAND', 'MAID', 'BSNL', 'JIO FIBER', 'AIRTEL XSTREAM', 'EB BILL',
    'TATA PLAY', 'DISH TV', 'WATER BILL', 'GAS', 'INDANE', 'HP GAS', 'BHARAT GAS',
    'LIC', 'HDFC LIFE', 'ICICI PRU', 'SBI LIFE', 'MUNICIPAL', 'TAX', 'PROPERTY TAX',
    'MAINTENANCE', 'RELIANCE ENERGY', 'ADANI ELECTRICITY', 'MORTGAGE', 'UTILITIES'
]

WANTS_KEYWORDS = [
    'SWIGGY', 'ZOMATO', 'UBER', 'OLA', 'AMAZON', 'FLIPKART', 'MYNTRA', 
    'RECHARGE', 'MOVIES', 'NETFLIX', 'HOTSTAR', 'BOOKMYSHOW', 'NYKAA', 'ZEPTO', 'BLINKIT',
    'PVR', 'INOX', 'STARBUCKS', 'MC DONALDS', 'KFC', 'BURGER KING', 'DOMINOS', 'PIZZA HUT',
    'AJIO', 'MEESHO', 'RELIANCE DIGITAL', 'CROMA', 'VI RECHARGE', 'AIRTEL RECHARGE',
    'MAKEMYTRIP', 'GOIBIBO', 'CLEAR TRIP', 'EASY DINER', 'NETFLIX', 'SHOPPING', 'FOOD', 'TRAVEL', 'ENTERTAINMENT'
]

def categorize_transaction(description, amount):
    desc = description.upper()
    
    if amount > 0:
        if any(k in desc for k in INCOME_KEYWORDS):
            return CATEGORIES['INCOME']
        return 'Other Income'
    
    if any(k in desc for k in NEEDS_KEYWORDS):
        return CATEGORIES['NEEDS']
    
    if any(k in desc for k in WANTS_KEYWORDS):
        return CATEGORIES['WANTS']
    
    return CATEGORIES['WANTS'] # Default for expenses

def parse_bank_statement(file_content):
    try:
        # Try different encodings
        try:
            df = pd.read_csv(io.StringIO(file_content.decode('utf-8')))
        except UnicodeDecodeError:
            df = pd.read_csv(io.StringIO(file_content.decode('latin1')))
            
        # Normalize columns
        cols = df.columns.str.lower()
        desc_col = next((c for c in df.columns if any(k in c.lower() for k in ['desc', 'narr', 'detail', 'particular'])), None)
        amt_col = next((c for c in df.columns if any(k in c.lower() for k in ['amount', 'value', 'balance'])), None)
        date_col = next((c for c in df.columns if 'date' in c.lower()), None)
        
        # If no amt_col, look for Debit/Credit
        if not amt_col:
            debit_col = next((c for c in df.columns if 'debit' in c.lower()), None)
            credit_col = next((c for c in df.columns if 'credit' in c.lower()), None)
            if debit_col and credit_col:
                df['amount'] = df[credit_col].fillna(0) - df[debit_col].fillna(0)
                amt_col = 'amount'
        
        if not all([desc_col, amt_col, date_col]):
            return None, "Required columns (Date, Description, Amount) not found."
            
        results = []
        for _, row in df.iterrows():
            desc = str(row[desc_col])
            amount = float(row[amt_col])
            date = str(row[date_col])
            
            if pd.isna(amount) or desc == 'nan':
                continue
                
            category = categorize_transaction(desc, amount)
            t_type = 'income' if amount > 0 else 'expense'
            
            results.append({
                'date': date,
                'description': desc,
                'amount': amount,
                'category': category,
                'type': t_type
            })
            
        return results, None
    except Exception as e:
        return None, str(e)
