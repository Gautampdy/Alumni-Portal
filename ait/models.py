from ait import login_manager
from flask_login import UserMixin

from firebase_admin import auth
from . import db_fire
from datetime import date

def roleProvider(email):

    username = email.split('@')[0]  # Extract username from the email
    role = None
    student_doc = db_fire.collection('Student').document(username).get()
    alumini_doc = db_fire.collection('Alumini').document(username).get()

    if student_doc.exists:
        role = 'Student'
    elif alumini_doc.exists:
        role = 'Alumini'

    return role


@login_manager.user_loader
def load_user(uid):
    try:
        user = auth.get_user(uid)
        return User(uid, user.email)
    except:
        pass

class User(UserMixin):
    def __init__(self, uid, email):
        self.uid = uid
        self._email = email
        self.username = email.split('@')[0]
        # self.username = email
        self.role = roleProvider(email)

    def get_id(self):
        return str(self.uid)

    @property
    def email(self):
        return self._email

    @email.setter
    def email(self, value):
        self._email = value

    @property
    def is_active(self):
        return True

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False
