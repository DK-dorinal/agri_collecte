import os
from datetime import datetime, date
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from sqlalchemy import Integer, String, Float, DateTime, Boolean, Date, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from dotenv import load_dotenv

# Chargement des variables d'environnement
load_dotenv()

# ============================================================
# Configuration de l'application
# ============================================================

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

# Vercel a besoin que l'instance Flask soit nommée 'app'
app = Flask(__name__, 
            static_folder='../static',
            template_folder='../templates')

# --- CORRECTION CHEMIN SQLITE ---
# Sur Vercel, le système de fichiers est en lecture seule sauf /tmp/
# On définit le chemin de la base de données de manière relative pour le déploiement
basedir = os.path.abspath(os.path.dirname(__file__))
# Si DATABASE_URL n'est pas défini (Postgres), on utilise SQLite dans /tmp pour éviter les erreurs de droits
default_db = 'sqlite:///' + os.path.join('/tmp', 'farmgen.db')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', default_db)

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'farmgen-secret-key-2024')

# Initialisation des extensions
db.init_app(app)
migrate = Migrate(app, db)

# ============================================================
# Modèles de données
# ============================================================

class Product(db.Model):
    __tablename__ = 'products'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    collects = db.relationship('Collect', back_populates='product', lazy=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Collect(db.Model):
    __tablename__ = 'collects'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(Integer, db.ForeignKey('products.id'), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    units: Mapped[int] = mapped_column(Integer, default=0)
    quality: Mapped[str] = mapped_column(String(50), nullable=True)
    parcel: Mapped[str] = mapped_column(String(200), nullable=True)
    harvest_date: Mapped[date] = mapped_column(Date, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)
    weather_active: Mapped[bool] = mapped_column(Boolean, default=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=True)
    humidity: Mapped[int] = mapped_column(Integer, nullable=True)
    wind_speed: Mapped[float] = mapped_column(Float, nullable=True)
    precipitation: Mapped[float] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    product = db.relationship('Product', back_populates='collects')
    
    def to_dict(self):
        return {
            'id': self.id,
            'product_id': self.product_id,
            'product_name': self.product.name if self.product else None,
            'quantity': self.quantity,
            'units': self.units,
            'quality': self.quality,
            'parcel': self.parcel,
            'harvest_date': self.harvest_date.isoformat() if self.harvest_date else None,
            'agent_name': self.agent_name,
            'notes': self.notes,
            'weather_active': self.weather_active,
            'temperature': self.temperature,
            'humidity': self.humidity,
            'wind_speed': self.wind_speed,
            'precipitation': self.precipitation,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

# ============================================================
# Routes
# ============================================================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@app.route('/api/products', methods=['GET'])
def get_products():
    products = db.session.execute(db.select(Product).order_by(Product.name)).scalars().all()
    return jsonify([p.to_dict() for p in products])

@app.route('/api/products', methods=['POST'])
def create_product():
    data = request.get_json()
    if not data or 'name' not in data:
        return jsonify({'error': 'Le nom du produit est requis'}), 400
    name = data['name'].strip()
    existing = db.session.execute(db.select(Product).where(db.func.lower(Product.name) == db.func.lower(name))).scalar_one_or_none()
    if existing:
        return jsonify({'error': f'Le produit "{name}" existe déjà'}), 409
    product = Product(name=name, category=data.get('category'))
    db.session.add(product)
    db.session.commit()
    return jsonify(product.to_dict()), 201

@app.route('/api/collects', methods=['GET', 'POST'])
def handle_collects():
    if request.method == 'POST':
        data = request.get_json()
        product_name = data['product_name'].strip()
        harvest_date = datetime.strptime(data['harvest_date'], '%Y-%m-%d').date()
        product = db.session.execute(db.select(Product).where(db.func.lower(Product.name) == db.func.lower(product_name))).scalar_one_or_none()
        if not product:
            product = Product(name=product_name)
            db.session.add(product)
            db.session.flush()
        collect = Collect(
            product_id=product.id,
            quantity=float(data['quantity']),
            harvest_date=harvest_date,
            agent_name=data.get('agent_name'),
            # ... autres champs ...
        )
        db.session.add(collect)
        db.session.commit()
        return jsonify(collect.to_dict()), 201
    
    # GET Logic simplified
    collects = db.session.execute(db.select(Collect).order_by(Collect.harvest_date.desc())).scalars().all()
    return jsonify([c.to_dict() for c in collects])

@app.route('/api/stats/overview', methods=['GET'])
def get_stats_overview():
    total_collects = db.session.execute(db.select(db.func.count(Collect.id))).scalar() or 0
    total_quantity = db.session.execute(db.select(db.func.sum(Collect.quantity))).scalar() or 0.0
    return jsonify({
        'total_collects': total_collects,
        'total_quantity': float(total_quantity),
        'top_products': [], # Simplifié pour l'exemple
        'monthly_stats': []
    })

# --- INITIALISATION AUTO ---
# Important pour SQLite sur Vercel : recréer les tables si elles n'existent pas au démarrage de la fonction
with app.app_context():
    db.create_all()

# Ne pas utiliser app.run() pour Vercel, mais nécessaire pour le local
if __name__ == '__main__':
    app.run(debug=True)