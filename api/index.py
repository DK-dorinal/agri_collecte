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

# Vercel a besoin que l'instance Flask soit nommée 'app'
app = Flask(__name__, 
            static_folder='../static',
            template_folder='../templates')

# Configuration de la base de données Neon PostgreSQL
# DATABASE_URL doit être défini dans les variables d'environnement Vercel
database_url = os.getenv('DATABASE_URL')
if not database_url:
    raise ValueError("DATABASE_URL environment variable is not set")

# Pour PostgreSQL sur Neon, pas besoin de modification de chemin
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_pre_ping': True,  # Vérifie la connexion avant utilisation
    'pool_recycle': 300,     # Recycle les connexions toutes les 5 minutes
}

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
    collects = db.relationship('Collect', back_populates='product', lazy=True, cascade='all, delete-orphan')
    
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
    product_id: Mapped[int] = mapped_column(Integer, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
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
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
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
    existing = db.session.execute(db.select(Product).where(func.lower(Product.name) == func.lower(name))).scalar_one_or_none()
    
    if existing:
        return jsonify({'error': f'Le produit "{name}" existe déjà'}), 409
    
    product = Product(name=name, category=data.get('category'))
    db.session.add(product)
    db.session.commit()
    
    return jsonify(product.to_dict()), 201

@app.route('/api/products/<int:product_id>', methods=['PUT'])
def update_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({'error': 'Produit non trouvé'}), 404
    
    data = request.get_json()
    if 'name' in data:
        name = data['name'].strip()
        existing = db.session.execute(
            db.select(Product).where(
                func.lower(Product.name) == func.lower(name),
                Product.id != product_id
            )
        ).scalar_one_or_none()
        
        if existing:
            return jsonify({'error': f'Le produit "{name}" existe déjà'}), 409
        
        product.name = name
    
    if 'category' in data:
        product.category = data.get('category')
    
    db.session.commit()
    return jsonify(product.to_dict())

@app.route('/api/products/<int:product_id>', methods=['DELETE'])
def delete_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({'error': 'Produit non trouvé'}), 404
    
    db.session.delete(product)
    db.session.commit()
    return jsonify({'message': 'Produit supprimé avec succès'}), 200

@app.route('/api/collects', methods=['GET'])
def get_collects():
    # Récupérer tous les enregistrements de collecte
    collects = db.session.execute(
        db.select(Collect).order_by(Collect.harvest_date.desc())
    ).scalars().all()
    return jsonify([c.to_dict() for c in collects])

@app.route('/api/collects', methods=['POST'])
def create_collect():
    data = request.get_json()
    
    # Validation des champs requis
    required_fields = ['product_name', 'quantity', 'harvest_date']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Le champ {field} est requis'}), 400
    
    product_name = data['product_name'].strip()
    harvest_date = datetime.strptime(data['harvest_date'], '%Y-%m-%d').date()
    
    # Chercher ou créer le produit
    product = db.session.execute(
        db.select(Product).where(func.lower(Product.name) == func.lower(product_name))
    ).scalar_one_or_none()
    
    if not product:
        product = Product(name=product_name, category=data.get('category'))
        db.session.add(product)
        db.session.flush()  # Pour obtenir l'ID sans commit
    
    # Créer la collecte
    collect = Collect(
        product_id=product.id,
        quantity=float(data['quantity']),
        units=int(data.get('units', 0)),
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

@app.route('/api/collects/<int:collect_id>', methods=['PUT'])
def update_collect(collect_id):
    collect = db.session.get(Collect, collect_id)
    if not collect:
        return jsonify({'error': 'Collecte non trouvée'}), 404
    
    data = request.get_json()
    
    # Mise à jour des champs
    if 'quantity' in data:
        collect.quantity = float(data['quantity'])
    if 'units' in data:
        collect.units = int(data['units'])
    if 'quality' in data:
        collect.quality = data['quality']
    if 'parcel' in data:
        collect.parcel = data['parcel']
    if 'harvest_date' in data:
        collect.harvest_date = datetime.strptime(data['harvest_date'], '%Y-%m-%d').date()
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
    collect = db.session.get(Collect, collect_id)
    if not collect:
        return jsonify({'error': 'Collecte non trouvée'}), 404
    
    db.session.delete(collect)
    db.session.commit()
    return jsonify({'message': 'Collecte supprimée avec succès'}), 200

@app.route('/api/stats/overview', methods=['GET'])
def get_stats_overview():
    # Statistiques générales
    total_collects = db.session.execute(db.select(func.count(Collect.id))).scalar() or 0
    total_quantity = db.session.execute(db.select(func.sum(Collect.quantity))).scalar() or 0.0
    
    # Top 5 produits par quantité
    top_products = db.session.execute(
        db.select(
            Product.name,
            func.sum(Collect.quantity).label('total_quantity')
        )
        .join(Collect, Product.id == Collect.product_id)
        .group_by(Product.id, Product.name)
        .order_by(func.sum(Collect.quantity).desc())
        .limit(5)
    ).all()
    
    top_products_list = [
        {'name': name, 'total_quantity': float(total_quantity or 0)}
        for name, total_quantity in top_products
    ]
    
    # Statistiques mensuelles (6 derniers mois)
    from sqlalchemy import extract
    monthly_stats = db.session.execute(
        db.select(
            extract('year', Collect.harvest_date).label('year'),
            extract('month', Collect.harvest_date).label('month'),
            func.count(Collect.id).label('count'),
            func.sum(Collect.quantity).label('total_quantity')
        )
        .group_by('year', 'month')
        .order_by('year', 'month')
        .limit(6)
    ).all()
    
    monthly_stats_list = [
        {
            'month': f"{int(stat.year)}-{int(stat.month):02d}",
            'count': int(stat.count),
            'total_quantity': float(stat.total_quantity or 0)
        }
        for stat in monthly_stats
    ]
    
    return jsonify({
        'total_collects': total_collects,
        'total_quantity': float(total_quantity),
        'top_products': top_products_list,
        'monthly_stats': monthly_stats_list
    })

# ============================================================
# Gestion des erreurs
# ============================================================

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Ressource non trouvée'}), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return jsonify({'error': 'Erreur interne du serveur'}), 500

# ============================================================
# Initialisation de la base de données
# ============================================================

def init_db():
    """Initialise la base de données avec des données de test si nécessaire"""
    try:
        # Créer toutes les tables
        db.create_all()
        
        # Vérifier si la base est vide
        if db.session.execute(db.select(func.count(Product.id))).scalar() == 0:
            # Ajouter quelques produits de démonstration
            demo_products = [
                Product(name='Tomates', category='Légumes'),
                Product(name='Concombres', category='Légumes'),
                Product(name='Fraises', category='Fruits'),
                Product(name='Laitue', category='Légumes feuilles'),
                Product(name='Poivrons', category='Légumes')
            ]
            
            for product in demo_products:
                db.session.add(product)
            
            db.session.commit()
            print("Base de données initialisée avec des données de démonstration")
    
    except Exception as e:
        print(f"Erreur lors de l'initialisation de la base: {e}")

# Initialiser la base de données au démarrage
with app.app_context():
    init_db()

# Pour le développement local
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=int(os.getenv('PORT', 5000)))