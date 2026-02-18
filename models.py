from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class Restaurant(db.Model):
    __tablename__ = 'restaurants'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    state = db.Column(db.String(2), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    wines = db.relationship('Wine', backref='restaurant', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'state': self.state,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Supplier(db.Model):
    __tablename__ = 'suppliers'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name
        }


class Distributor(db.Model):
    __tablename__ = 'distributors'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name
        }


class Wine(db.Model):
    __tablename__ = 'wines'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    grape = db.Column(db.String(100))
    country = db.Column(db.String(100))
    region = db.Column(db.String(100))
    price = db.Column(db.String(50))
    service_type = db.Column(db.String(20))  # 'glass' or 'bottle'

    restaurant_id = db.Column(db.Integer, db.ForeignKey('restaurants.id'), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey('suppliers.id'))
    distributor_id = db.Column(db.Integer, db.ForeignKey('distributors.id'))

    supplier = db.relationship('Supplier', backref='wines')
    distributor = db.relationship('Distributor', backref='wines')

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'grape': self.grape,
            'country': self.country,
            'region': self.region,
            'price': self.price,
            'service_type': self.service_type,
            'restaurant_id': self.restaurant_id,
            'restaurant_name': self.restaurant.name if self.restaurant else None,
            'supplier': self.supplier.name if self.supplier else None,
            'supplier_id': self.supplier_id,
            'distributor': self.distributor.name if self.distributor else None,
            'distributor_id': self.distributor_id
        }


class BrandReference(db.Model):
    __tablename__ = 'brand_references'
    __table_args__ = (
        db.UniqueConstraint('brand_name', 'state', name='uq_brand_state'),
    )

    id = db.Column(db.Integer, primary_key=True)
    brand_name = db.Column(db.String(255), nullable=False, index=True)
    supplier = db.Column(db.String(255), nullable=False)
    distributor = db.Column(db.String(255), nullable=True)
    state = db.Column(db.String(10), nullable=False)  # 2-char abbreviation or "National"
    category = db.Column(db.String(50), nullable=True)  # Wine, Spirits, Beer
    region = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'brand_name': self.brand_name,
            'supplier': self.supplier,
            'distributor': self.distributor,
            'state': self.state,
            'category': self.category,
            'region': self.region,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
