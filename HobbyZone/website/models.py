from . import db
from flask_login import UserMixin
from sqlalchemy.sql import func


class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key = True)
    email = db.Column(db.String(150), unique = True)
    password = db.Column(db.String(255))
    username = db.Column(db.String(150), unique = True)
    projects = db.relationship('Project', backref='user', cascade='all, delete-orphan')


class Project(db.Model):
    id = db.Column(db.Integer, primary_key = True)
    project_name = db.Column(db.String(150))
    status = db.Column(db.String(100))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=func.now())

    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    moodboards = db.relationship('Moodboard', backref='project', cascade='all, delete-orphan')
    milestones = db.relationship('Milestone', backref='project', cascade='all, delete-orphan')


class Moodboard(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    note = db.Column(db.Text)
    image_file = db.Column(db.String(64))
    created_at = db.Column(db.DateTime(timezone=True), default=func.now())

    project_id = db.Column(db.Integer, db.ForeignKey('project.id'), nullable=False)


class Milestone(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.Enum('Pending', 'Active', 'Completed'),
            default='Pending',
            nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id'), nullable=False)
    tasks = db.relationship('Task', backref='milestone', cascade='all, delete-orphan')


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    status = db.Column(
        db.Enum('todo', 'doing', 'done'),
        default='todo',
        nullable=False
    )

    milestone_id = db.Column(db.Integer, db.ForeignKey('milestone.id'), nullable=False)