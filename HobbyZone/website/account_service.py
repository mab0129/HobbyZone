import os
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from . import db
from .models import User, Project, Moodboard


class ServiceError(Exception):
    """A rule was broken. The message is safe to show to the user."""


class AccountService:
    def __init__(self, upload_folder):
        self.upload_folder = upload_folder

    # ---- rules shared by several operations ----
    @staticmethod
    def _check_password_rules(password, confirm):
        if len(password) < 6:
            raise ServiceError('Password needs to be bigger than 5 characters')
        if password != confirm:
            raise ServiceError('Passwords do not match')

    @staticmethod
    def _require_current_password(user, password):
        if not check_password_hash(user.password, password or ''):
            raise ServiceError('Current password is incorrect')

    # ---- use cases ----
    def update_profile(self, user, username, email):
        username, email = (username or '').strip(), (email or '').strip()
        if len(username) < 4:
            raise ServiceError('Username must be bigger than 3 characters')
        if len(email) < 4 or '@' not in email:
            raise ServiceError('Enter a valid email')
        clash = User.query.filter(User.id != user.id,
                                  or_(User.username == username, User.email == email)).first()
        if clash:
            raise ServiceError('Username already exists' if clash.username == username
                               else 'Email already exists')
        user.username, user.email = username, email
        self._commit()

    def change_password(self, user, current, new, confirm):
        self._require_current_password(user, current)
        self._check_password_rules(new or '', confirm)
        user.password = generate_password_hash(new, method='pbkdf2:sha256')
        self._commit()

    def delete_account(self, user, password):

        self._require_current_password(user, password)
        files = [i.image_file for i in Moodboard.query.join(Project)
                 .filter(Project.user_id == user.id, Moodboard.image_file.isnot(None))]
        db.session.delete(user)  # ORM cascade removes everything the user owns
        self._commit()
        for name in files:  # only after the database delete succeeded
            try:
                os.remove(os.path.join(self.upload_folder, name))
            except FileNotFoundError:
                pass

    @staticmethod
    def stats(user):
        projects = Project.query.filter_by(user_id=user.id).all()
        return {'projects': len(projects),
                'moodboards': sum(len(p.moodboards) for p in projects),
                'milestones': sum(len(p.milestones) for p in projects)}

    @staticmethod
    def _commit():
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise ServiceError('That username or email is already taken')