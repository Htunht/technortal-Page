from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from datetime import datetime, timedelta

app = Flask(__name__)
app.config['SECRET_KEY'] = 'myanmarlibrarysecretkey' # Change this in production
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///library.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- MODELS ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False) # In real app, hash this!
    class_number = db.Column(db.String(50), nullable=False) # e.g., "Grade 10-A"
    is_admin = db.Column(db.Boolean, default=False)
    borrows = db.relationship('Borrowing', backref='user', lazy=True)

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    # Using a placeholder image for demo purposes
    image_url = db.Column(db.String(500), default="https://via.placeholder.com/150")

class Borrowing(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    book_title = db.Column(db.String(200)) # Storing title in case book is deleted later
    borrow_date = db.Column(db.DateTime, default=datetime.now)
    due_date = db.Column(db.DateTime, nullable=False)
    return_date = db.Column(db.DateTime, nullable=True) # Null means not returned yet
    status = db.Column(db.String(20), default="Borrowed") # Borrowed, Returned, Overdue

    @property
    def calculate_fine(self):
        # Logic: 500 MMK fine per day late
        if self.return_date:
            return 0 # No fine if already returned (simplified logic)
        
        if datetime.now() > self.due_date:
            overdue_days = (datetime.now() - self.due_date).days
            return overdue_days * 500 # 500 MMK per day
        return 0

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- ROUTES ---

@app.route('/')
def home():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.password == password:
            login_user(user)
            return redirect(url_for('home'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        class_num = request.form.get('class_number')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'warning')
            return redirect(url_for('register'))
            
        new_user = User(username=username, password=password, class_number=class_num)
        db.session.add(new_user)
        db.session.commit()
        login_user(new_user)
        return redirect(url_for('dashboard'))
    return render_template('register.html')

@app.route('/dashboard')
@login_required
def dashboard():
    books = Book.query.all()
    # Get user's active borrowings
    my_borrows = Borrowing.query.filter_by(user_id=current_user.id, status="Borrowed").all()
    return render_template('dashboard.html', books=books, my_borrows=my_borrows)

@app.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        return redirect(url_for('dashboard'))
    
    # Fetch all borrowings to monitor
    all_borrows = Borrowing.query.order_by(Borrowing.borrow_date.desc()).all()
    users = User.query.filter_by(is_admin=False).all()
    return render_template('admin_dashboard.html', borrows=all_borrows, users=users)

@app.route('/borrow/<int:book_id>', methods=['POST'])
@login_required
def borrow_book(book_id):
    book = Book.query.get_or_404(book_id)
    if book.quantity > 0:
        book.quantity -= 1
        # Set due date to 7 days from now
        due = datetime.now() + timedelta(days=7)
        
        new_borrow = Borrowing(
            user_id=current_user.id,
            book_id=book.id,
            book_title=book.title,
            due_date=due
        )
        db.session.add(new_borrow)
        db.session.commit()
        flash(f'Successfully borrowed {book.title}!', 'success')
    else:
        flash('Book is out of stock!', 'danger')
    return redirect(url_for('dashboard'))

@app.route('/return/<int:borrow_id>')
@login_required
def return_book(borrow_id):
    borrow = Borrowing.query.get_or_404(borrow_id)
    
    # Security check: only admin or the owner can return
    if current_user.id != borrow.user_id and not current_user.is_admin:
        return redirect(url_for('home'))

    book = Book.query.get(borrow.book_id)
    book.quantity += 1
    
    borrow.return_date = datetime.now()
    borrow.status = "Returned"
    
    db.session.commit()
    flash('Book returned successfully.', 'success')
    return redirect(request.referrer) # Redirects back to previous page

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- DB SEEDING (Run once) ---
def seed_data():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='admin').first():
            # Create Admin
            admin = User(username='admin', password='admin123', class_number='Staff', is_admin=True)
            db.session.add(admin)
            
            # Create Books
            b1 = Book(title="Python for Beginners", author="John Doe", category="Tech", quantity=5)
            b2 = Book(title="History of Myanmar", author="U Thant", category="History", quantity=2)
            b3 = Book(title="Advanced Flask", author="Jane Smith", category="Tech", quantity=3)
            db.session.add_all([b1, b2, b3])
            
            db.session.commit()
            print("Database initialized with Admin and Books.")

if __name__ == '__main__':
    seed_data()
    app.run(debug=True)