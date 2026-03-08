CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    target_company VARCHAR(120),
    target_role VARCHAR(120)
);

CREATE TABLE IF NOT EXISTS skills (
    user_id INT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    dsa_score INT,
    system_design_score INT,
    behavioral_score INT,
    cs_score INT
);

CREATE TABLE IF NOT EXISTS roadmaps (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id) ON DELETE CASCADE,
    week INT NOT NULL,
    tasks JSONB NOT NULL,
    completion_status BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS user_progress (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(120) NOT NULL,
    date DATE NOT NULL,
    tasks_completed INT NOT NULL,
    tasks_planned INT NOT NULL,
    accuracy FLOAT NOT NULL,
    study_hours FLOAT NOT NULL,
    mock_interview_score FLOAT DEFAULT 0
);
