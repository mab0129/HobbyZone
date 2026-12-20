from flask import Blueprint, render_template, request, flash, redirect, url_for
from . import db
from sqlalchemy import or_
from .models import User
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from flask_login import login_user, login_required, logout_user, current_user


auth = Blueprint('auth', __name__)

def logout_required(func):
    @wraps(func)
    def decorated_view(*args, **kwargs):
        if current_user.is_authenticated:
            return redirect(url_for('views.home'))

        return func(*args, **kwargs)

    return decorated_view


@auth.route('/login', methods = ['GET', 'POST'])
@logout_required
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()
        if user:
            if check_password_hash(user.password, password):
                flash('Logged in successfully!', category='success')
                login_user(user, remember=True)
                return redirect(url_for('views.home'))
            else:
                flash('Incorrect password', category='error')
        else:
            flash('Username does not exist', category='error')
    return render_template('login.html', user=current_user )



@auth.route('/signup', methods = ['GET', 'POST'])
@logout_required
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirmpassword = request.form.get('confirmpassword')

        user = User.query.filter(
            or_(
                User.username == username,
                User.email == email
            )
        ).first()
        if user:
            if user.username == username:
                flash('Username already exists', category='error')
            elif user.email == email:
                flash('Email already exists', category='error')
        elif(len(email) < 4):
            flash('Enter a valid email', category='error')
            pass
        elif len(username) < 4:
            flash('Username must be bigger than 3 characters', category='error')
            pass
        elif len(password) < 6:
            flash('Password needs to be bigger than 5 characters', category='error')
            pass
        elif password != confirmpassword:
            flash('Passwords do not match', category='error')
            pass
        else:
            new_user = User(email=email, username=username, password=generate_password_hash(password, method='pbkdf2:sha256'))
            db.session.add(new_user)
            db.session.commit()
            flash('Profile Created', category='success')
            login_user(new_user, remember=True)
            return redirect(url_for('views.home'))
            
    return render_template('signup.html', user=current_user )



@auth.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))
