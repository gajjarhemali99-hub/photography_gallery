#!/usr/bin/env python3
"""
Script to create database tables for the photography gallery application.
"""

from app import create_app
from extensions import db
import models

def create_tables():
    """Create all database tables."""
    app = create_app()
    
    with app.app_context():
        print("Creating database tables...")
        db.create_all()
        print("Tables created successfully!")
        
        # Show created tables
        inspector = db.inspect(db.engine)
        tables = inspector.get_table_names()
        print(f"Created tables: {', '.join(tables)}")

if __name__ == "__main__":
    create_tables()
