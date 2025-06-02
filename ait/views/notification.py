from flask import Blueprint, jsonify
from flask_login import current_user, login_required
from ait import db_fire
from datetime import datetime
import firebase_admin
from firebase_admin import auth, firestore
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv

notification_bp = Blueprint('notification', __name__)
load_dotenv()

def send_smtp_email(to_email, subject, message_body):
    """
    Sends an email using SMTP (like in your verification email example)
    """
    try:
        sender = os.getenv('EMAIL')
        if not sender:
            raise ValueError("EMAIL environment variable not set")

        smtp_password = os.getenv('EMAIL_PWD')
        if not smtp_password:
            raise ValueError("EMAIL_PWD environment variable not set")

        # Create message container
        message = MIMEMultipart()
        message['From'] = sender
        message['To'] = to_email
        message['Subject'] = subject

        # Attach the message body
        message.attach(MIMEText(message_body, 'plain'))

        # SMTP server configuration (using Gmail as example)
        smtp_server = 'smtp.gmail.com'
        smtp_port = 587

        with smtplib.SMTP(smtp_server, smtp_port) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(sender, smtp_password)
            smtp.sendmail(sender, to_email, message.as_string())

        return True
    except Exception as e:
        print(f"Error sending email via SMTP: {str(e)}")
        return False


@notification_bp.route('/notifications',methods = ['GET'])
# def get_notifications():
#     print(notifications)
#     return jsonify(notifications=notifications)
def fetch_notifications():
    """
    Fetches notifications for the logged-in user.
    """
    notification_ref = db_fire.collection('notifications').document(current_user.username)
    notification_doc = notification_ref.get()

    if notification_doc.exists:
        notifications = notification_doc.to_dict().get('notifications', [])
    else:
        notifications = []

    return jsonify({'notifications': notifications})


# @notification_bp.route('/notifications/mark-read', methods=['POST'])
# def mark_notifications_as_read():
#     """
#     Marks all notifications as read for the logged-in user.
#     """
#     notification_ref = db_fire.collection('notifications').document(current_user.username)
#     notification_doc = notification_ref.get()
#
#     if notification_doc.exists:
#         notifications = notification_doc.to_dict().get('notifications', [])
#         for notification in notifications:
#             notification['read'] = True
#         notification_ref.set({'notifications': notifications}, merge=True)
#
#     return jsonify({'message': 'Notifications marked as read'})


@notification_bp.route('/notifications/mark-read', methods=['POST'])
@login_required
def mark_notifications_as_read():
    """
    Marks all notifications as read for the logged-in user.
    Sets their read status to True without auto-deleting old notifications.
    """
    try:
        notification_ref = db_fire.collection('notifications').document(current_user.username)
        notification_doc = notification_ref.get()

        if not notification_doc.exists:
            return jsonify({'message': 'No notifications found for the user.'}), 404

        notifications = notification_doc.to_dict().get('notifications', [])

        # Mark all notifications as read
        for notification in notifications:
            notification['read'] = True

        # Update notifications in Firestore
        notification_ref.set({'notifications': notifications}, merge=True)

        return jsonify({
            'message': f'{len(notifications)} notifications are marked as read.',
            'read_count': len(notifications)
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


def create_notification(username, message, send_email=False, email_subject=None):
    """
    Creates a notification for the specified user with optional email sending.
    Checks both Alumni and Student collections for user data.
    """
    try:
        # 1. First create the notification in Firestore
        notification_ref = db_fire.collection('notifications').document(username)
        notification_doc = notification_ref.get()

        new_notification = {
            'message': message,
            'timestamp': datetime.utcnow(),
            'read': False,
            'type': 'system'
        }

        if notification_doc.exists:
            notifications = notification_doc.to_dict().get('notifications', [])
            notifications = [n for n in notifications if isinstance(n, dict)][-99:]
            notifications.append(new_notification)
            notification_ref.set({'notifications': notifications}, merge=True)
        else:
            notification_ref.set({'notifications': [new_notification]})

        # 2. Handle email sending if requested
        if send_email:
            try:
                user_email = None

                # Check Alumni collection first
                alumni_doc = db_fire.collection('Alumini').document(username).get()
                if alumni_doc.exists:
                    user_email = alumni_doc.to_dict().get('email')

                # If not found in Alumni, check Student collection
                if not user_email:
                    student_doc = db_fire.collection('Student').document(username).get()
                    if student_doc.exists:
                        user_email = student_doc.to_dict().get('email')

                if user_email:
                    email_sent = send_smtp_email(
                        to_email=user_email,
                        subject=email_subject or "New Notification",
                        message_body=message
                    )
                    if not email_sent:
                        print(f"Failed to send email notification to {user_email}")
                else:
                    print(f"No email found for user {username} in Alumni or Student collections")

            except Exception as e:
                print(f"Error sending notification email: {str(e)}")

        return True
    except Exception as e:
        print(f"Error creating notification: {str(e)}")
        return False