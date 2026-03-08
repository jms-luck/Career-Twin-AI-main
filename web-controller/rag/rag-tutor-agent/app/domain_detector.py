DOMAIN_KEYWORDS = {
    "AI/ML": {
        "machine learning",
        "deep learning",
        "nlp",
        "computer vision",
        "tensorflow",
        "pytorch",
        "llm",
        "genai",
    },
    "Data Science": {
        "data analysis",
        "statistics",
        "pandas",
        "numpy",
        "tableau",
        "power bi",
        "sql",
        "feature engineering",
    },
    "Web Development": {
        "react",
        "angular",
        "vue",
        "html",
        "css",
        "javascript",
        "node",
        "frontend",
        "backend",
    },
    "Cloud / DevOps": {
        "azure",
        "aws",
        "gcp",
        "docker",
        "kubernetes",
        "terraform",
        "devops",
        "ci/cd",
    },
    "Software Engineering": {
        "java",
        "python",
        "c++",
        "system design",
        "algorithms",
        "microservices",
        "oop",
    },
}


def detect_domain(resume_text: str, job_description: str) -> str:
    combined = f"{resume_text}\n{job_description}".lower()
    best_domain = "Software Engineering"
    best_score = -1

    for domain, keywords in DOMAIN_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in combined)
        if score > best_score:
            best_domain = domain
            best_score = score

    return best_domain
