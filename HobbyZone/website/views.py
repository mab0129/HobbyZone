import os, secrets, uuid
from datetime import date
from flask import (Blueprint, render_template, request, flash, redirect, url_for,
                   session, abort, send_from_directory, current_app)
from flask_login import login_required, current_user
from . import db
from .models import Project, Moodboard, Milestone, Task

views = Blueprint('views', __name__)

MAX_IMAGE = 5 * 1024 * 1024
NEXT_STATUS = {'todo': 'doing', 'doing': 'done', 'done': 'todo'}


# ---------- helpers ----------
def upload_dir():
    path = os.path.join(current_app.root_path, 'uploads')
    os.makedirs(path, exist_ok=True)
    return path


def my_project(pid):
    return Project.query.filter_by(id=pid, user_id=current_user.id).first_or_404()


def parse_date(text):
    try:
        return date.fromisoformat(text or '')
    except ValueError:
        return None


def image_type(blob):
    if blob.startswith(b'\xff\xd8\xff'): return 'jpg'
    if blob.startswith(b'\x89PNG'): return 'png'
    if blob.startswith(b'GIF8'): return 'gif'
    if blob[:4] == b'RIFF' and blob[8:12] == b'WEBP': return 'webp'
    return None


def sync_milestone(m):
    """Milestone status follows its tasks."""
    states = [t.status for t in m.tasks]
    if states and all(s == 'done' for s in states):
        m.status = 'Completed'
    elif any(s in ('doing', 'done') for s in states):
        m.status = 'Active'
    else:
        m.status = 'Pending'


def back(pid):
    return redirect(url_for('views.project', pid=pid))


def fail(message, pid=None):
    flash(message, category='error')
    return back(pid) if pid else redirect(url_for('views.home'))


# ---------- CSRF (every POST must carry the session token) ----------
@views.app_context_processor
def inject_csrf():
    session.setdefault('csrf', secrets.token_hex(16))
    return {'csrf_token': session['csrf']}


@views.before_request
def check_csrf():
    if request.method == 'POST' and request.form.get('csrf') != session.get('csrf'):
        abort(400, 'Session expired. Reload the page and try again.')


# ---------- project list ----------
@views.route('/')
@login_required
def home():
    projects = Project.query.filter_by(user_id=current_user.id).order_by(Project.end_date).all()
    return render_template('home.html', user=current_user, projects=projects)


@views.route('/projects/new', methods=['POST'])
@login_required
def new_project():
    name = request.form.get('name', '').strip()[:150]
    start = parse_date(request.form.get('start'))
    end = parse_date(request.form.get('end'))
    if not name or not start or not end:
        return fail('Enter a project name, a start date and an end date.')
    if end < start:
        return fail('The end date is before the start date.')
    p = Project(project_name=name, start_date=start, end_date=end, status='Active', user_id=current_user.id)
    db.session.add(p)
    db.session.commit()
    return back(p.id)


# ---------- single project ----------
@views.route('/project/<int:pid>')
@login_required
def project(pid):
    p = my_project(pid)
    span = max((p.end_date - p.start_date).days, 1)
    pct = lambda d: round(min(max((d - p.start_date).days / span * 100, 0), 100), 1)
    milestones = sorted(p.milestones, key=lambda m: m.due_date)
    total = sum(len(m.tasks) for m in milestones)
    done = sum(t.status == 'done' for m in milestones for t in m.tasks)
    return render_template('project.html', user=current_user, p=p, milestones=milestones,
                           moodboards=sorted(p.moodboards, key=lambda i: i.id, reverse=True),
                           pct=pct, today_pct=pct(date.today()), total=total, done=done)


@views.route('/project/<int:pid>/edit', methods=['POST'])
@login_required
def edit_project(pid):
    p = my_project(pid)
    name = request.form.get('name', '').strip()[:150]
    start, end = parse_date(request.form.get('start')), parse_date(request.form.get('end'))
    if not name or not start or not end:
        return fail('Enter a project name, a start date and an end date.', pid)
    if end < start:
        return fail('The end date is before the start date.', pid)
    p.project_name, p.start_date, p.end_date = name, start, end
    db.session.commit()
    flash('Project updated', category='success')
    return back(pid)


# ---------- inspiration board ----------
@views.route('/project/<int:pid>/moodboard', methods=['POST'])
@login_required
def add_moodboard(pid):
    p = my_project(pid)
    note = request.form.get('note', '').strip()[:5000]
    file = request.files.get('image')
    blob = file.read(MAX_IMAGE + 1) if file and file.filename else b''
    if not note and not blob:
        return fail('Add some text or an image to pin.', pid)
    filename = None
    if blob:
        ext = image_type(blob)
        if len(blob) > MAX_IMAGE:
            return fail('Image is too large (5 MB max).', pid)
        if not ext:
            return fail('Use a JPG, PNG, GIF or WebP image.', pid)
        filename = f'{uuid.uuid4().hex}.{ext}'
        with open(os.path.join(upload_dir(), filename), 'wb') as f:
            f.write(blob)
    db.session.add(Moodboard(note=note or None, image_file=filename, project_id=p.id))
    db.session.commit()
    return back(pid)


@views.route('/moodboard/<int:iid>/image')
@login_required
def moodboard_image(iid):
    moodboard = Moodboard.query.join(Project).filter(Moodboard.id == iid, Project.user_id == current_user.id).first_or_404()
    if not moodboard.image_file:
        abort(404)
    return send_from_directory(upload_dir(), moodboard.image_file)


@views.route('/project/<int:pid>/moodboard/<int:iid>/delete', methods=['POST'])
@login_required
def delete_moodboard(pid, iid):
    moodboard = Moodboard.query.filter_by(id=iid, project_id=my_project(pid).id).first_or_404()
    if moodboard.image_file:
        try:
            os.remove(os.path.join(upload_dir(), moodboard.image_file))
        except FileNotFoundError:
            pass
    db.session.delete(moodboard)
    db.session.commit()
    return back(pid)


# ---------- timeline milestones ----------
@views.route('/project/<int:pid>/milestone', methods=['POST'])
@login_required
def add_milestone(pid):
    p = my_project(pid)
    title, due = request.form.get('title', '').strip()[:160], parse_date(request.form.get('due'))
    if not title or not due:
        return fail('Enter a milestone title and a due date.', pid)
    db.session.add(Milestone(title=title, due_date=due, project_id=p.id))
    db.session.commit()
    return back(pid)


@views.route('/project/<int:pid>/milestone/<int:mid>/delete', methods=['POST'])
@login_required
def delete_milestone(pid, mid):
    m = Milestone.query.filter_by(id=mid, project_id=my_project(pid).id).first_or_404()
    db.session.delete(m)  # its tasks are deleted too (cascade)
    db.session.commit()
    return back(pid)


# ---------- tasks (live inside a milestone) ----------
@views.route('/project/<int:pid>/milestone/<int:mid>/task', methods=['POST'])
@login_required
def add_task(pid, mid):
    m = Milestone.query.filter_by(id=mid, project_id=my_project(pid).id).first_or_404()
    title = request.form.get('title', '').strip()[:160]
    if not title:
        return fail('Enter a task title.', pid)
    m.tasks.append(Task(title=title))
    sync_milestone(m)
    db.session.commit()
    return back(pid)


def my_task(pid, tid):
    pid = my_project(pid).id
    return Task.query.join(Milestone).filter(Task.id == tid, Milestone.project_id == pid).first_or_404()


@views.route('/project/<int:pid>/task/<int:tid>/move', methods=['POST'])
@login_required
def move_task(pid, tid):
    t = my_task(pid, tid)
    t.status = NEXT_STATUS[t.status]
    sync_milestone(t.milestone)
    db.session.commit()
    return back(pid)


@views.route('/project/<int:pid>/task/<int:tid>/delete', methods=['POST'])
@login_required
def delete_task(pid, tid):
    t = my_task(pid, tid)
    m = t.milestone
    db.session.delete(t)
    db.session.flush()
    db.session.refresh(m)
    sync_milestone(m)
    db.session.commit()
    return back(pid)