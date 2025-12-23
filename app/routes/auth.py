from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from ..models import User
from .. import db
import jwt
import os
from datetime import datetime, timedelta

bp = Blueprint('auth', __name__)

@bp.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = 'remember' in request.form
        
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=remember)
            return redirect(url_for('main.index'))
        flash('Invalid username or password')
    return render_template('login.html')

@bp.route('/logout')
@login_required
def logout():
    """Handle user logout"""
    logout_user()
    return redirect(url_for('auth.login'))

# API Authentication Routes
@bp.route('/api/login', methods=['POST'])
def api_login():
    """Handle API login"""
    data = request.get_json()
    
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({'message': 'Missing username or password!'}), 400
        
    user = User.query.filter_by(username=data['username']).first()
    
    if not user or not user.check_password(data['password']):
        return jsonify({'message': 'Invalid username or password!'}), 401
        
    # Generate access token
    access_token = jwt.encode({
        'user_id': user.id,
        'exp': datetime.utcnow() + timedelta(minutes=30)
    }, os.getenv('JWT_SECRET_KEY'))
    
    # Generate refresh token
    refresh_token = jwt.encode({
        'user_id': user.id,
        'exp': datetime.utcnow() + timedelta(days=7)
    }, os.getenv('JWT_SECRET_KEY'))
    
    return jsonify({
        'access_token': access_token,
        'refresh_token': refresh_token,
        'expires_in': 1800  # 30 minutes in seconds
    }), 200

@bp.route('/api/refresh', methods=['POST'])
def refresh_token():
    """Refresh access token"""
    refresh_token = request.headers.get('Authorization')
    
    if not refresh_token:
        return jsonify({'message': 'Refresh token is missing!'}), 401
        
    try:
        refresh_token = refresh_token.split(" ")[1]
        data = jwt.decode(refresh_token, os.getenv('JWT_SECRET_KEY'), algorithms=["HS256"])
        user = User.query.filter_by(id=data['user_id']).first()
        
        if not user:
            return jsonify({'message': 'Invalid refresh token!'}), 401
            
        # Generate new access token
        access_token = jwt.encode({
            'user_id': user.id,
            'exp': datetime.utcnow() + timedelta(minutes=30)
        }, os.getenv('JWT_SECRET_KEY'))
        
        return jsonify({
            'access_token': access_token,
            'expires_in': 1800
        }), 200
        
    except jwt.ExpiredSignatureError:
        return jsonify({'message': 'Refresh token has expired!'}), 401
    except jwt.InvalidTokenError:
        return jsonify({'message': 'Invalid refresh token!'}), 401

@bp.route('/api/logout', methods=['POST'])
@login_required
def api_logout():
    """Handle API logout"""
    return jsonify({'message': 'Successfully logged out!'}), 200 