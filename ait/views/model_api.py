from flask import Flask, request, jsonify, render_template, Blueprint
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from ait import db_fire
from firebase_admin import firestore
from flask_login import current_user, login_required
from datetime import datetime, timedelta
from ait.views.notification import create_notification
import logging

model_bp = Blueprint('model', __name__)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Cooldown period - 30 days
COOLDOWN_PERIOD = timedelta(days=1/2)  # days=30
CACHE_TIMEOUT = timedelta(minutes=5)  # Data refresh interval

# Global variables with caching mechanism
similarity_matrix = None
vectorizer = None
students = []
alumni = []
last_refresh_time = datetime.min

# Feature weights for matching algorithm
weights = {
    "Preferred_Industry": 2,
    "Career_Goals": 5,
    "Languages_Spoken": 1,
    "Skills": 8,
    "Location": 1
}


def fetch_students():
    """Fetch all student profiles from Firestore"""
    try:
        students_ref = db_fire.collection("Student").stream()
        return [doc.to_dict() for doc in students_ref if doc.exists]
    except Exception as e:
        logger.error(f"Error fetching students: {str(e)}")
        return []


def fetch_alumni():
    """Fetch all alumni profiles from Firestore"""
    try:
        alumni_ref = db_fire.collection("Alumini").stream()
        return [doc.to_dict() for doc in alumni_ref if doc.exists]
    except Exception as e:
        logger.error(f"Error fetching alumni: {str(e)}")
        return []


def preprocess_profile(profile, weights):
    """Enhanced profile processing with special skill handling"""
    processed_profile = ""

    # Special handling for skills
    if "Skills" in profile:
        skills = profile["Skills"]
        if isinstance(skills, list):
            # Prefix skills with 'skill_' for better matching
            processed_profile += " ".join([f"skill_{skill.lower()}" for skill in skills] * weights["Skills"]) + " "
        elif skills:
            processed_profile += f"skill_{skills.lower()} " * weights["Skills"] + " "

    # Handle other features
    for feature, weight in weights.items():
        if feature == "Skills":  # Already handled
            continue

        value = profile.get(feature, "")

        if isinstance(value, list):
            value = " ".join(map(str, value))

        processed_profile += (" " + str(value).lower().strip()) * weight + " "

    return processed_profile.strip()


def calculate_skill_overlap(student_skills, alumni_skills):
    """Calculate precise skill overlap between student and alumni"""
    if not student_skills or not alumni_skills:
        return 0

    student_skills = set(s.lower() for s in student_skills)
    alumni_skills = set(s.lower() for s in alumni_skills)

    intersection = len(student_skills & alumni_skills)
    union = len(student_skills | alumni_skills)

    return intersection / union if union > 0 else 0


def generate_similarity_matrix():
    """Generate similarity matrix with error handling"""
    try:
        current_students = fetch_students()
        current_alumni = fetch_alumni()

        if not current_students or not current_alumni:
            raise ValueError("Insufficient data for matching")

        all_profiles = (
                [preprocess_profile(s, weights) for s in current_students] +
                [preprocess_profile(a, weights) for a in current_alumni]
        )

        current_vectorizer = TfidfVectorizer(min_df=1, max_df=0.9, ngram_range=(1, 2))
        profile_matrix = current_vectorizer.fit_transform(all_profiles)

        current_similarity = cosine_similarity(
            profile_matrix[:len(current_students)],
            profile_matrix[len(current_students):]
        )

        return current_similarity, current_vectorizer, current_students, current_alumni

    except Exception as e:
        logger.error(f"Error generating similarity matrix: {str(e)}")
        raise


def refresh_matching_data():
    """Refresh the matching data and update global variables"""
    global similarity_matrix, vectorizer, students, alumni, last_refresh_time
    try:
        logger.info("Refreshing matching data...")
        similarity_matrix, vectorizer, students, alumni = generate_similarity_matrix()
        last_refresh_time = datetime.now()
        logger.info(f"Refresh complete. Now have {len(students)} students and {len(alumni)} alumni")
    except Exception as e:
        logger.error(f"Failed to refresh matching data: {str(e)}")
        similarity_matrix, vectorizer, students, alumni = None, None, [], []


def get_similarity_data():
    """Get current similarity data, refreshing if cache is stale"""
    global last_refresh_time
    if datetime.now() - last_refresh_time > CACHE_TIMEOUT:
        refresh_matching_data()
    return similarity_matrix, vectorizer, students, alumni


# Initial data load
refresh_matching_data()


def get_enhanced_recommendations(student_idx, excluded_username=None, match_history=None):
    """
    Get recommendations with enhanced skill matching and match history awareness

    Args:
        student_idx: Index of the student in the students list
        excluded_username: Username of alumni to exclude (most recent match)
        match_history: List of previously matched alumni usernames

    Returns:
        List of recommendations with match scores
    """
    student = students[student_idx]
    student_skills = set(s.lower() for s in student.get("Skills", []))

    # Track unique alumni matched (for the "match with 2 different alumni" rule)
    unique_matches = set()
    if match_history:
        unique_matches = set(match_history)

    all_recommendations = []
    for alumni_idx in range(len(alumni)):
        alum = alumni[alumni_idx]
        alum_username = alum.get("username")

        # Skip this alumni if they're the most recently matched one
        if excluded_username and alum_username == excluded_username:
            continue

        # Calculate base similarity
        base_sim = similarity_matrix[student_idx][alumni_idx]

        # Calculate skill overlap
        alumni_skills = set(s.lower() for s in alum.get("Skills", []))
        skill_overlap = calculate_skill_overlap(student.get("Skills", []), alum.get("Skills", []))

        # Combined score (60% base similarity, 40% skill overlap)
        combined_score = 0.6 * base_sim + 0.4 * skill_overlap

        all_recommendations.append({
            "alumni": alum,
            "similarity": combined_score,
            "base_similarity": base_sim,
            "skill_overlap": skill_overlap,
            "matched_skills": list(student_skills & alumni_skills),
            "username": alum_username
        })

    # Sort by combined score then by skill overlap
    all_recommendations.sort(key=lambda x: (-x["similarity"], -x["skill_overlap"]))

    # If we have less than 2 alumni in total, or if student has already matched with 2+ different alumni,
    # we can return all matches without filtering
    if len(alumni) < 2 or len(unique_matches) >= 2:
        return all_recommendations[:1]  # Return top match

    # Otherwise, return top match that isn't the excluded alumni
    return all_recommendations[:1]


@model_bp.route("/model")
@login_required
def model_home():
    """Main model dashboard - refreshes data when opened"""
    try:
        # Refresh data when model page is opened
        refresh_matching_data()

        user_data = db_fire.collection(current_user.role).document(current_user.username).get().to_dict()
        return render_template("model.html", user_data=user_data)
    except Exception as e:
        logger.error(f"Error loading model page: {str(e)}")
        return render_template("error.html", message="Failed to load matching system")


@model_bp.route("/model/recommend", methods=["POST"])
@login_required
def recommend():
    """Handle matching requests with enhanced skill matching and match history awareness"""
    try:
        # Get current data (will auto-refresh if cache is stale)
        global similarity_matrix, vectorizer, students, alumni
        similarity_matrix, vectorizer, students, alumni = get_similarity_data()

        # Handle both JSON and form data
        if request.is_json:
            data = request.get_json()
        else:
            data = request.form

        student_name = data.get("student_name", "").strip()

        if not student_name:
            return jsonify({"error": "Student name is required"}), 400

        # Fetch current user data
        user_data = db_fire.collection(current_user.role).document(current_user.username).get().to_dict()

        # Fetch and process match history
        matching_history_ref = db_fire.collection("MatchingHistory").document(current_user.username)
        matching_history = matching_history_ref.get().to_dict() or {}
        match_history = matching_history.get("match_history", [])

        # Get most recent match username to avoid immediate repeat
        most_recent_match = None
        if match_history:
            most_recent_match = match_history[-1]

        # Check cooldown status
        if "last_matched_time" in matching_history:
            last_matched = datetime.fromisoformat(matching_history["last_matched_time"])
            if (datetime.now() - last_matched) < COOLDOWN_PERIOD:
                remaining = COOLDOWN_PERIOD - (datetime.now() - last_matched)
                return jsonify({
                    "status": "cooldown",
                    "message": "Matching is on cooldown",
                    "remaining_time": {
                        "days": remaining.days,
                        "hours": int(remaining.seconds / 3600),
                        "total_seconds": int(remaining.total_seconds())
                    },
                    "previous_matches": matching_history.get("previously_matched_alumni", [])
                }), 200

        # Find student index - using username for reliable matching
        student_idx = next(
            (i for i, s in enumerate(students)
             if s.get("username", "").lower() == current_user.username.lower()),
            None
        )

        if student_idx is None:
            logger.error(f"Student not found in students list. Students: {[s.get('username') for s in students]}")
            return jsonify({"error": "Student not found"}), 404

        # Get enhanced recommendations, avoiding the most recent match
        recommendations = get_enhanced_recommendations(
            student_idx,
            excluded_username=most_recent_match,
            match_history=match_history
        )

        if not recommendations:
            return jsonify({"error": "No suitable matches found"}), 404

        # Format results
        formatted_results = []
        for rec in recommendations:
            alum = rec["alumni"]
            formatted_results.append({
                "name": alum.get("name", "Alumni"),
                "industry": alum.get("Preferred_Industry", "N/A"),
                "skills": ", ".join(alum.get("Skills", [])),
                "matched_skills": ", ".join(rec["matched_skills"]),
                "similarity_score": rec["similarity"],
                "role": "Alumini",
                "location": alum.get("city", "Unknown"),
                "username": alum.get("username"),
                "profile_pic": alum.get("profile_url", "/static/default_profile.jpg"),
                "match_details": {
                    "skill_overlap": f"{len(rec['matched_skills'])} skills matched",
                    "match_percentage": f"{rec['similarity'] * 100:.0f}%"
                }
            })

        # Update matching history (only store top match)
        if formatted_results:
            top_match = formatted_results[0]

            # Update match history for student
            match_history.append(top_match["username"])
            # Keep only the most recent 5 matches
            if len(match_history) > 5:
                match_history = match_history[-5:]

            # Update student's matching history
            matching_history_ref.set({
                "last_matched_time": datetime.now().isoformat(),
                "previously_matched_alumni": [top_match],
                "match_history": match_history
            }, merge=True)

            # Update the matching history for the matched alumni
            alumni_username = top_match["username"]
            alumni_matching_history_ref = db_fire.collection("MatchingHistory").document(alumni_username)
            alumni_matching_history = alumni_matching_history_ref.get().to_dict() or {}

            # Create student info to store in alumni's history
            student_info = {
                "name": student_name,
                "role": "Student",
                "username": current_user.username,
                "similarity_score": top_match["similarity_score"],
                "profile_pic": user_data.get("profile_url", "/static/default_profile.jpg"),
                "match_details": top_match["match_details"]
            }

            # Add or update alumni's previously matched students
            if "previously_matched_students" in alumni_matching_history:
                previously_matched = alumni_matching_history.get("previously_matched_students", [])
                previously_matched.append(student_info)
                alumni_matching_history_ref.set({
                    "previously_matched_students": previously_matched
                }, merge=True)
            else:
                alumni_matching_history_ref.set({
                    "previously_matched_students": [student_info]
                }, merge=True)

            # Update alumni's match history list
            alumni_match_history = alumni_matching_history.get("match_history", [])
            alumni_match_history.append(current_user.username)
            if len(alumni_match_history) > 5:
                alumni_match_history = alumni_match_history[-5:]

            alumni_matching_history_ref.set({
                "match_history": alumni_match_history,
                "last_matched_time": datetime.now().isoformat()
            }, merge=True)

            # Notify both parties
            create_notification(
                username=top_match["username"],
                message=f"New match with {student_name}!",
                send_email=True,
                email_subject=f"New buddy match with {student_name}"
            )

            create_notification(
                username=current_user.username,
                message=f"Matched with {top_match['name']}!",
                send_email=True,
                email_subject="Your new alumni buddy match"
            )

        return jsonify({
            "status": "success",
            "matches": formatted_results,
            "cooldown_period_days": COOLDOWN_PERIOD.days
        })

    except Exception as e:
        logger.error(f"Matching error: {str(e)}")
        return jsonify({"error": "Failed to process matching request"}), 500


@model_bp.route("/model/refresh", methods=["POST"])
@login_required
def manual_refresh():
    """Manual endpoint to refresh matching data"""
    try:
        refresh_matching_data()
        return jsonify({
            "status": "success",
            "message": "Matching data refreshed successfully",
            "student_count": len(students),
            "alumni_count": len(alumni)
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500