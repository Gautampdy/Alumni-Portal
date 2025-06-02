from flask import Blueprint, render_template, redirect, url_for

# Create a Blueprint for meetings
meeting_bp = Blueprint('meeting', __name__)

@meeting_bp.route('/meeting')
def meeting():
    """Main page with button to go to meeting"""
    return render_template('meeting.html')