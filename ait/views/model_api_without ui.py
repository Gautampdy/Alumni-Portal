from flask import Flask, request, jsonify
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import random

app = Flask(__name__)

# Load the student and alumni datasets
student_path = 'dataset/indian_students_dataset.csv'
alumni_path = 'dataset/indian_alumni_dataset.csv'

students_df = pd.read_csv(student_path)
alumni_df = pd.read_csv(alumni_path)

# Convert DataFrame to list of dictionaries
students = students_df.to_dict(orient='records')
alumni = alumni_df.to_dict(orient='records')

# Define feature weights
weights = {
    'Preferred_Industry': 1,
    'Career_Goals': 4,
    'Languages': 2,
    'Skills': 5,
    'Location': 1
}


# Preprocess the profiles based on the weighted features
def preprocess_profile(profile, weights):
    processed_profile = ''
    for feature, weight in weights.items():
        feature_value = profile.get(feature, '')
        processed_profile += ' '.join([feature_value] * weight) + ' '
    return processed_profile.lower().strip()


# Generate similarity matrix
def generate_similarity_matrix(students, alumni, weights):
    all_profiles = [preprocess_profile(s, weights) for s in students] + [preprocess_profile(a, weights) for a in alumni]
    vectorizer = TfidfVectorizer()
    profile_matrix = vectorizer.fit_transform(all_profiles)
    return cosine_similarity(profile_matrix[:len(students)], profile_matrix[len(students):]), vectorizer


# Recommend top alumni
def recommend_top_alumni(student_index):
    # similarity_matrix, _ = generate_similarity_matrix(students, alumni, weights)
    #
    # if student_index >= len(students):
    #     return {"error": "Invalid student index"}
    #
    # student = students[student_index]
    # similarity_scores = similarity_matrix[student_index]
    # top_alumni_indices = similarity_scores.argsort()[-10:][::-1]

    # recommended_alumni = []
    # for idx in top_alumni_indices:
    #     recommended_alumni.append({
    #         "name": alumni[idx]['Name'],
    #         "similarity_score": round(similarity_scores[idx], 4)
    #     })
    #
    # return {
    #     "student_name": student['Name'],
    #     "recommended_alumni": recommended_alumni
    # }

    """Asks for a student name, checks if it exists, and recommends top alumni."""
    similarity_matrix, vectorizer = generate_similarity_matrix(students, alumni, weights)

    while True:
        student_name = input("Enter the student's name: ").strip()

        # Find student index
        student_idx = next((i for i, s in enumerate(students) if s['Name'].lower() == student_name.lower()), None)

        if student_idx is None:
            print("Student not found. Please try again.")
            continue  # Ask again if student not found

        similarity_scores = similarity_matrix[student_idx]
        top_alumni_indices = similarity_scores.argsort()[-10:][::-1]

        print(f"\nTop 10 recommended alumni for {student_name}:")

        for idx in top_alumni_indices:
            print(f"{alumni[idx]['Name']} - Similarity Score: {similarity_scores[idx]:.4f}")

        break  # Exit loop once a valid student is processed


# Flask API Endpoint
@app.route('/recommend', methods=['GET'])
def get_recommendations():
    student_index = request.args.get('student_index', default=0, type=int)
    recommendations = recommend_top_alumni(student_index)
    return jsonify(recommendations)


if __name__ == '__main__':
    app.run(debug=True)
