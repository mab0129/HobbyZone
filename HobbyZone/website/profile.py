from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required, current_user, logout_user
from .account_service import AccountService, ServiceError
from .views import check_csrf, upload_dir

profile = Blueprint('profile', __name__)
profile.before_request(check_csrf)  # blueprint hooks are per-blueprint, so reuse the CSRF check


def run(action, success):
    try:
        action()
        flash(success, category='success')
    except ServiceError as e:
        flash(str(e), category='error')
    return redirect(url_for('profile.show'))


def service():
    return AccountService(upload_dir())


@profile.route('/profile')
@login_required
def show():
    return render_template('profile.html', user=current_user, stats=service().stats(current_user))


@profile.route('/profile/update', methods=['POST'])
@login_required
def update():
    return run(lambda: service().update_profile(current_user, request.form.get('username'), request.form.get('email')), 'Profile updated')


@profile.route('/profile/password', methods=['POST'])
@login_required
def password():
    return run(lambda: service().change_password(current_user, request.form.get('current'), request.form.get('new'), request.form.get('confirm')), 'Password changed')


@profile.route('/profile/delete', methods=['POST'])
@login_required
def delete():
    try:
        service().delete_account(current_user, request.form.get('password'))
    except ServiceError as e:
        flash(str(e), category='error')
        return redirect(url_for('profile.show'))
    logout_user()
    flash('Your account and all its data were deleted', category='success')
    return redirect(url_for('auth.login'))