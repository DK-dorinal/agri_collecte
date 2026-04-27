# app.py
"""
FarmGen - Application de collecte de données agricoles
Version complète avec SQLite, SQLAlchemy 2.0+, Flask-Migrate et API REST
"""

import os
from datetime import datetime, date
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from sqlalchemy import Integer, String, Float, DateTime, Boolean, Date, Text, func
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

app = Flask(__name__, 
            static_folder='static',
            template_folder='templates')

# Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///farmgen.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'farmgen-secret-key-2024')

# Initialisation des extensions
db.init_app(app)
migrate = Migrate(app, db)

# ============================================================
# Modèles de données
# ============================================================

class Product(db.Model):
    """Modèle des produits agricoles"""
    __tablename__ = 'products'
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relations
    collects = db.relationship('Collect', back_populates='product', lazy=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Collect(db.Model):
    """Modèle des collectes agricoles (formulaire)"""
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
    
    # Météo (données optionnelles)
    weather_active: Mapped[bool] = mapped_column(Boolean, default=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=True)
    humidity: Mapped[int] = mapped_column(Integer, nullable=True)
    wind_speed: Mapped[float] = mapped_column(Float, nullable=True)
    precipitation: Mapped[float] = mapped_column(Float, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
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
# Routes principales
# ============================================================

@app.route('/')
def index():
    """Page principale du formulaire de collecte"""
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    """Page du tableau de bord d'analyse"""
    return render_template('dashboard.html')

# ============================================================
# API - Gestion des produits
# ============================================================

@app.route('/api/products', methods=['GET'])
def get_products():
    """Récupère tous les produits"""
    products = db.session.execute(db.select(Product).order_by(Product.name)).scalars().all()
    return jsonify([p.to_dict() for p in products])

@app.route('/api/products', methods=['POST'])
def create_product():
    """Crée un nouveau produit"""
    data = request.get_json()
    if not data or 'name' not in data:
        return jsonify({'error': 'Le nom du produit est requis'}), 400
    
    name = data['name'].strip()
    if not name:
        return jsonify({'error': 'Le nom ne peut pas être vide'}), 400
    
    # Vérifier si le produit existe déjà
    existing = db.session.execute(
        db.select(Product).where(db.func.lower(Product.name) == db.func.lower(name))
    ).scalar_one_or_none()
    
    if existing:
        return jsonify({'error': f'Le produit "{name}" existe déjà'}), 409
    
    product = Product(name=name, category=data.get('category'))
    db.session.add(product)
    db.session.commit()
    
    return jsonify(product.to_dict()), 201

@app.route('/api/products/<int:product_id>', methods=['DELETE'])
def delete_product(product_id):
    """Supprime un produit (uniquement s'il n'a pas de collectes associées)"""
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({'error': 'Produit non trouvé'}), 404
    
    # Vérifier si des collectes existent
    collect_count = db.session.execute(
        db.select(db.func.count(Collect.id)).where(Collect.product_id == product_id)
    ).scalar()
    
    if collect_count and collect_count > 0:
        return jsonify({'error': 'Impossible de supprimer un produit qui a des collectes associées'}), 409
    
    db.session.delete(product)
    db.session.commit()
    return jsonify({'message': 'Produit supprimé avec succès'}), 200

# ============================================================
# API - Gestion des collectes
# ============================================================

@app.route('/api/collects', methods=['GET'])
def get_collects():
    """Récupère toutes les collectes (avec filtres optionnels)"""
    query = db.select(Collect)
    
    # Filtres
    product_id = request.args.get('product_id')
    if product_id:
        query = query.where(Collect.product_id == int(product_id))
    
    from_date = request.args.get('from_date')
    if from_date:
        query = query.where(Collect.harvest_date >= from_date)
    
    to_date = request.args.get('to_date')
    if to_date:
        query = query.where(Collect.harvest_date <= to_date)
    
    # Tri par date décroissante
    query = query.order_by(Collect.harvest_date.desc())
    
    collects = db.session.execute(query).scalars().all()
    return jsonify([c.to_dict() for c in collects])

@app.route('/api/collects', methods=['POST'])
def create_collect():
    """Crée une nouvelle collecte agricole"""
    data = request.get_json()
    
    # Validation des champs requis
    required_fields = ['product_name', 'quantity', 'harvest_date']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Le champ "{field}" est requis'}), 400
    
    product_name = data['product_name'].strip()
    quantity = float(data['quantity'])
    harvest_date = datetime.strptime(data['harvest_date'], '%Y-%m-%d').date()
    
    # Vérifier ou créer le produit
    product = db.session.execute(
        db.select(Product).where(db.func.lower(Product.name) == db.func.lower(product_name))
    ).scalar_one_or_none()
    
    if not product:
        product = Product(name=product_name)
        db.session.add(product)
        db.session.flush()
    
    # Création de la collecte
    collect = Collect(
        product_id=product.id,
        quantity=quantity,
        units=data.get('units', 0),
        quality=data.get('quality'),
        parcel=data.get('parcel'),
        harvest_date=harvest_date,
        agent_name=data.get('agent_name'),
        notes=data.get('notes'),
        weather_active=data.get('weather_active', False),
        temperature=data.get('temperature'),
        humidity=data.get('humidity'),
        wind_speed=data.get('wind_speed'),
        precipitation=data.get('precipitation')
    )
    
    db.session.add(collect)
    db.session.commit()
    
    return jsonify(collect.to_dict()), 201

@app.route('/api/collects/<int:collect_id>', methods=['GET'])
def get_collect(collect_id):
    """Récupère une collecte spécifique"""
    collect = db.session.get(Collect, collect_id)
    if not collect:
        return jsonify({'error': 'Collecte non trouvée'}), 404
    return jsonify(collect.to_dict())

@app.route('/api/collects/<int:collect_id>', methods=['PUT'])
def update_collect(collect_id):
    """Met à jour une collecte"""
    collect = db.session.get(Collect, collect_id)
    if not collect:
        return jsonify({'error': 'Collecte non trouvée'}), 404
    
    data = request.get_json()
    
    if 'quantity' in data:
        collect.quantity = float(data['quantity'])
    if 'units' in data:
        collect.units = data['units']
    if 'quality' in data:
        collect.quality = data['quality']
    if 'parcel' in data:
        collect.parcel = data['parcel']
    if 'agent_name' in data:
        collect.agent_name = data['agent_name']
    if 'notes' in data:
        collect.notes = data['notes']
    if 'weather_active' in data:
        collect.weather_active = data['weather_active']
    if 'temperature' in data:
        collect.temperature = data['temperature']
    if 'humidity' in data:
        collect.humidity = data['humidity']
    if 'wind_speed' in data:
        collect.wind_speed = data['wind_speed']
    if 'precipitation' in data:
        collect.precipitation = data['precipitation']
    
    db.session.commit()
    return jsonify(collect.to_dict())

@app.route('/api/collects/<int:collect_id>', methods=['DELETE'])
def delete_collect(collect_id):
    """Supprime une collecte"""
    collect = db.session.get(Collect, collect_id)
    if not collect:
        return jsonify({'error': 'Collecte non trouvée'}), 404
    
    db.session.delete(collect)
    db.session.commit()
    return jsonify({'message': 'Collecte supprimée avec succès'}), 200

# ============================================================
# API - Statistiques pour le dashboard
# ============================================================

@app.route('/api/stats/overview', methods=['GET'])
def get_stats_overview():
    """Statistiques générales pour le tableau de bord"""
    
    # Statistiques des collectes
    total_collects = db.session.execute(db.select(db.func.count(Collect.id))).scalar() or 0
    total_quantity = db.session.execute(db.select(db.func.sum(Collect.quantity))).scalar() or 0.0
    
    # Top produits
    top_products_query = db.session.execute(
        db.select(
            Product.name,
            db.func.sum(Collect.quantity).label('total_quantity')
        )
        .join(Collect, Product.id == Collect.product_id)
        .group_by(Product.id)
        .order_by(db.desc('total_quantity'))
        .limit(5)
    ).all()
    
    # Statistiques météo moyennes (collectes avec météo active)
    weather_data = db.session.execute(
        db.select(
            db.func.avg(Collect.temperature).label('avg_temp'),
            db.func.avg(Collect.humidity).label('avg_hum'),
            db.func.avg(Collect.precipitation).label('avg_precip')
        ).where(Collect.weather_active == True)
    ).first()
    
    # Collectes par mois
    monthly_stats = db.session.execute(
        db.select(
            db.func.strftime('%Y-%m', Collect.harvest_date).label('month'),
            db.func.sum(Collect.quantity).label('total')
        )
        .group_by('month')
        .order_by('month')
        .limit(12)
    ).all()
    
    # Répartition par qualité
    quality_stats = db.session.execute(
        db.select(
            Collect.quality,
            db.func.count(Collect.id).label('count'),
            db.func.sum(Collect.quantity).label('total_quantity')
        )
        .group_by(Collect.quality)
    ).all()
    
    return jsonify({
        'total_collects': total_collects,
        'total_quantity': float(total_quantity),
        'top_products': [{'name': p[0], 'total_quantity': float(p[1])} for p in top_products_query],
        'weather_avg': {
            'temperature': float(weather_data[0]) if weather_data and weather_data[0] else None,
            'humidity': float(weather_data[1]) if weather_data and weather_data[1] else None,
            'precipitation': float(weather_data[2]) if weather_data and weather_data[2] else None
        },
        'monthly_stats': [{'month': m[0], 'total': float(m[1])} for m in monthly_stats if m[0]],
        'quality_stats': [{'quality': q[0] or 'Non spécifié', 'count': q[1], 'total_quantity': float(q[2])} for q in quality_stats]
    })

# ============================================================
# API - Météo (optionnelle)
# ============================================================

@app.route('/api/weather/current', methods=['GET'])
def get_current_weather():
    """Retourne des données météo (à connecter à une vraie API)"""
    # À remplacer par une vraie API météo comme OpenWeatherMap
    return jsonify({
        'message': 'Configurez une clé API météo dans les variables d\'environnement',
        'temperature': None,
        'humidity': None,
        'wind_speed': None,
        'precipitation': None
    }), 501

# ============================================================
# Initialisation de la base de données
# ============================================================

def init_db():
    """Initialise la base de données (sans données de test)"""
    db.create_all()
    print("✅ Base de données initialisée avec succès")

# ============================================================
# Commandes CLI
# ============================================================

@app.cli.command('init-db')
def init_db_command():
    """Commande Flask pour initialiser la base de données"""
    with app.app_context():
        init_db()
        print("✅ Base de données initialisée avec succès")

# ============================================================
# Lancement de l'application
# ============================================================

if __name__ == '__main__':
    with app.app_context():
        init_db()
    
    print("\n" + "="*50)
    print("🚀 FarmGen Application démarrée")
    print("📱 Accédez au formulaire: http://localhost:5000")
    print("📊 Accédez au dashboard: http://localhost:5000/dashboard")
    print("="*50 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000)