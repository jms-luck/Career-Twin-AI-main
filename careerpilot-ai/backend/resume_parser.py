from __future__ import annotations

import re
from io import BytesIO
from typing import List

from docx import Document
from pypdf import PdfReader


KNOWN_SKILLS = [
    "python",
    "machine learning",
    "sql",
    "react",
    "fastapi",
    "docker",
    "aws",
    "azure",
    "javascript",
    "typescript",
    "system design",
    "dsa",
]


def extract_skills_from_text(resume_text: str) -> List[str]:
    text = re.sub(r"\s+", " ", resume_text.lower())
    found = [skill for skill in KNOWN_SKILLS if skill in text]
    return sorted({s.title() for s in found})


DOMAIN_KEYWORDS = {
    "Frontend Development": ["react", "javascript", "typescript", "css", "html", "ui", "frontend"],
    "Backend Development": ["fastapi", "django", "flask", "node", "api", "backend", "microservice"],
    "Data & Machine Learning": ["machine learning", "tensorflow", "pytorch", "pandas", "numpy", "sql"],
    "Cloud & DevOps": ["aws", "azure", "docker", "kubernetes", "devops", "ci/cd", "terraform"],
    "System Design": ["system design", "scalability", "distributed", "load balancer", "cache"],
}


def detect_domains_from_text(resume_text: str) -> List[str]:
    text = re.sub(r"\s+", " ", resume_text.lower())
    domains: List[str] = []
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            domains.append(domain)
    return domains


def extract_text_from_resume_file(filename: str, file_bytes: bytes) -> str:
    lowered = filename.lower()

    if lowered.endswith(".pdf"):
        reader = PdfReader(BytesIO(file_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()

    if lowered.endswith(".docx"):
        doc = Document(BytesIO(file_bytes))
        return "\n".join(p.text for p in doc.paragraphs).strip()

    if lowered.endswith(".txt"):
        return file_bytes.decode("utf-8", errors="ignore").strip()

    raise ValueError("Unsupported resume format. Please upload PDF, DOCX, or TXT.")
