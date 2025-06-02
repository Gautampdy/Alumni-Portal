from flask import Blueprint, request, jsonify, render_template
from flask_login import current_user, login_required
from ait import db_fire, socketio
from datetime import datetime
from google.cloud import firestore
from flask_socketio import emit, join_room
from firebase_admin import storage
from werkzeug.utils import secure_filename

onechat_bp = Blueprint('onechat', __name__)

# Send Message
@onechat_bp.route('/onechat/send', methods=['POST'])
@login_required
def send_message():
    try:
        data = request.json
        recipient = data.get('recipient')
        message = data.get('message')

        if not recipient or not message:
            return jsonify({'error': 'Recipient and message are required.'}), 400

        chat_id = f'{min(current_user.username, recipient)}_{max(current_user.username, recipient)}'
        print(f"Chat ID: {chat_id}")
        chat_ref = db_fire.collection('chats').document(chat_id)
        chat_doc = chat_ref.get()

        new_message = {
            'sender': current_user.username,
            'recipient': recipient,
            'message': message,
            'timestamp': datetime.utcnow().isoformat()
        }

        if chat_doc.exists:
            try:
                chat_ref.update({'messages': firestore.ArrayUnion([new_message])})
            except Exception as e:
                print(f"Error updating Firestore: {e}")
                return jsonify({'error': str(e)}), 500
        else:
            chat_ref.set({'messages': [new_message]}, merge=True)

        # Real-time message broadcast
        print(f"Broadcasting message to room: {chat_id}")
        socketio.emit('receive', new_message, room=chat_id, namespace='/onechat')

        return jsonify({'message': 'Message sent successfully.', 'new_message': new_message}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# Fetch Messages
@onechat_bp.route('/onechat/fetch/<recipient>', methods=['GET'])
@login_required
def fetch_messages(recipient):
    try:
        chat_id = f'{min(current_user.username, recipient)}_{max(current_user.username, recipient)}'
        print(f"Fetching messages for chat_id: {chat_id}")  # Debugging
        chat_ref = db_fire.collection('chats').document(chat_id)
        chat_doc = chat_ref.get()

        messages = chat_doc.to_dict().get('messages', []) if chat_doc.exists else []
        messages.sort(key=lambda x: x['timestamp'])

        return jsonify({'messages': messages}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# File Upload Route
@onechat_bp.route('/onechat/upload', methods=['POST'])
@login_required
def upload_file():
    try:
        # Check if a file is included
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided.'}), 400

        file = request.files['file']
        recipient = request.form.get('recipient')

        if not recipient:
            return jsonify({'error': 'Recipient is required.'}), 400

        # Secure the filename
        filename = secure_filename(file.filename)

        # Upload the file to Firebase Storage
        bucket = storage.bucket()
        blob = bucket.blob(f'chat_files/{current_user.username}_{recipient}/{filename}')
        blob.upload_from_file(file)

        # Make the file publicly accessible
        blob.make_public()

        # Return the file URL
        file_url = blob.public_url

        # Broadcast the file link to the chat room
        chat_id = f'{min(current_user.username, recipient)}_{max(current_user.username, recipient)}'
        new_message = {
            'sender': current_user.username,
            'recipient': recipient,
            'message': f'<a href="{file_url}" target="_blank">{file.filename}</a>',
            'timestamp': datetime.utcnow().isoformat()
        }

        # Save the message to Firestore
        chat_ref = db_fire.collection('chats').document(chat_id)
        chat_doc = chat_ref.get()

        if chat_doc.exists:
            chat_ref.update({'messages': firestore.ArrayUnion([new_message])})
        else:
            chat_ref.set({'messages': [new_message]}, merge=True)

        # Broadcast the file link to the chat room
        print(f"Broadcasting file link to room: {chat_id}")  # Debugging
        socketio.emit('receive', new_message, room=chat_id, namespace='/onechat')

        return jsonify({'file_url': file_url}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# OneChat Home
@onechat_bp.route('/onechat')
@login_required
def onechat_home():
    username = current_user.username
    user_data = db_fire.collection(current_user.role).document(current_user.username).get().to_dict()

    # Fetch followed users
    connections_ref = db_fire.collection('connection').document(current_user.username)
    connections_doc = connections_ref.get()
    connections = connections_doc.to_dict() if connections_doc.exists else {}

    followed_users = [
        {
            'username': user,
            'profile_url': details.get('profile_url', '')
        }
        for user, details in connections.items()
    ]

    # Fetch matched alumni (for students) or matched students (for alumni)
    matching_history_ref = db_fire.collection("MatchingHistory").document(current_user.username)
    matching_history = matching_history_ref.get().to_dict()

    matched_users = []
    if matching_history:
        if current_user.role == "Student":
            # For students, fetch matched alumni
            for alumni in matching_history.get("previously_matched_alumni", []):
                alumni_data = db_fire.collection('Alumini').document(alumni['username']).get().to_dict()
                if alumni_data:  # Check if alumni_data is not None
                    matched_users.append({
                        'username': alumni['username'],
                        'profile_url': alumni_data.get('profile_url', '')
                    })
        else:
            # For alumni, fetch matched students
            for student in matching_history.get("previously_matched_students", []):
                student_data = db_fire.collection('Student').document(student['username']).get().to_dict()
                if student_data:  # Check if student_data is not None
                    matched_users.append({
                        'username': student['username'],
                        'profile_url': student_data.get('profile_url', '')
                    })

    # Combine followed users and matched users (remove duplicates)
    all_users = {user['username']: user for user in followed_users + matched_users}.values()

    return render_template('onechat.html', username=username, user_data=user_data, all_users=all_users)


# Chat with Specific User
@onechat_bp.route('/onechat/<recipient>')
@login_required
def chat_with_user(recipient):
    username = current_user.username
    user_data = db_fire.collection(current_user.role).document(current_user.username).get().to_dict()

    # Fetch followed users
    connections_ref = db_fire.collection('connection').document(current_user.username)
    connections_doc = connections_ref.get()
    connections = connections_doc.to_dict() if connections_doc.exists else {}

    followed_users = [
        {
            'username': user,
            'profile_url': details.get('profile_url', '')
        }
        for user, details in connections.items()
    ]

    # Fetch matched alumni (for students) or matched students (for alumni)
    matching_history_ref = db_fire.collection("MatchingHistory").document(current_user.username)
    matching_history = matching_history_ref.get().to_dict()

    matched_users = []
    if matching_history:
        if current_user.role == "Student":
            # For students, fetch matched alumni
            for alumni in matching_history.get("previously_matched_alumni", []):
                alumni_data = db_fire.collection('Alumini').document(alumni['username']).get().to_dict()
                if alumni_data:  # Check if alumni_data is not None
                    matched_users.append({
                        'username': alumni['username'],
                        'profile_url': alumni_data.get('profile_url', '')
                    })
        else:
            # For alumni, fetch matched students
            for student in matching_history.get("previously_matched_students", []):
                student_data = db_fire.collection('Student').document(student['username']).get().to_dict()
                if student_data:  # Check if student_data is not None
                    matched_users.append({
                        'username': student['username'],
                        'profile_url': student_data.get('profile_url', '')
                    })

    # Combine followed users and matched users (remove duplicates)
    all_users = {user['username']: user for user in followed_users + matched_users}.values()

    # Check if the recipient is a matched user or followed user
    is_matched_user = any(user["username"] == recipient for user in matched_users)
    is_followed_user = recipient in connections

    if not is_matched_user and not is_followed_user:
        return jsonify({'error': 'You can only chat with matched users or users you follow.'}), 403

    # Fetch recipient data
    recipient_data = db_fire.collection('Alumini' if current_user.role == "Student" else 'Student').document(recipient).get().to_dict()
    if not recipient_data:
        return jsonify({'error': 'Recipient not found.'}), 404

    return render_template('onechat.html', username=username, user_data=user_data, all_users=all_users, recipient=recipient, recipient_data=recipient_data)


# Join Chat Room for Real-time Updates
@socketio.on('join', namespace='/onechat')
def join_room_event(data):
    room = data.get('room')
    if room:
        join_room(room)
        print(f"User joined room: {room}")