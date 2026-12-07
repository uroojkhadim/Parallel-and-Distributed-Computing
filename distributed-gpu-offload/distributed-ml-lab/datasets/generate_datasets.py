import os
import csv
import numpy as np

def generate_student_performance(filename, num_records=300000):
    print(f"Generating synthetic student performance dataset with {num_records:,} records...")
    np.random.seed(42)
    
    matric = np.random.normal(75, 12, num_records).clip(40, 100).round(1)
    inter = np.random.normal(72, 14, num_records).clip(40, 100).round(1)
    entry_test = np.random.normal(68, 15, num_records).clip(30, 100).round(1)
    attendance = np.random.normal(82, 10, num_records).clip(50, 100).round(1)
    study_hours = np.random.normal(15, 5, num_records).clip(2, 40).round(1)
    
    # Calculate pass probability based on a weighted formula + noise
    score_idx = (0.25 * matric + 0.30 * inter + 0.25 * entry_test + 0.10 * attendance + 0.10 * (study_hours * 2.5))
    noise = np.random.normal(0, 5, num_records)
    passed = ((score_idx + noise) >= 65).astype(int)
    
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['student_id', 'matric_score', 'inter_score', 'entry_test', 'attendance', 'study_hours', 'passed'])
        for i in range(num_records):
            writer.writerow([f"STU-{i+100001}", matric[i], inter[i], entry_test[i], attendance[i], study_hours[i], passed[i]])
            
    print(f"Successfully created {filename} ({os.path.getsize(filename) / (1024*1024):.2f} MB)")

def generate_iris_sample(filename):
    print("Generating Iris dataset sample...")
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    headers = ['sepal_length', 'sepal_width', 'petal_length', 'petal_width', 'species']
    
    np.random.seed(42)
    rows = []
    # Setosa (0), Versicolor (1), Virginica (2)
    for _ in range(500):
        rows.append([round(np.random.normal(5.0, 0.35), 2), round(np.random.normal(3.4, 0.38), 2), round(np.random.normal(1.46, 0.17), 2), round(np.random.normal(0.24, 0.10), 2), 0])
    for _ in range(500):
        rows.append([round(np.random.normal(5.9, 0.51), 2), round(np.random.normal(2.7, 0.31), 2), round(np.random.normal(4.26, 0.46), 2), round(np.random.normal(1.32, 0.19), 2), 1])
    for _ in range(500):
        rows.append([round(np.random.normal(6.5, 0.63), 2), round(np.random.normal(2.9, 0.32), 2), round(np.random.normal(5.55, 0.55), 2), round(np.random.normal(2.02, 0.27), 2), 2])
        
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    print(f"Successfully created {filename}")

if __name__ == '__main__':
    base_dir = os.path.dirname(os.path.abspath(__file__))
    generate_student_performance(os.path.join(base_dir, 'student_performance.csv'), 100000) # 100k for fast lab demo
    generate_iris_sample(os.path.join(base_dir, 'iris.csv'))
