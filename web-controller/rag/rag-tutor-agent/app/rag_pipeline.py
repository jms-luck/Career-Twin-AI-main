import os
import re
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, StateGraph
from langchain_openai import AzureChatOpenAI

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))


def _normalize_azure_endpoint(endpoint: str | None) -> str | None:
	if not endpoint:
		return endpoint

	normalized = endpoint.strip().rstrip("/")
	lower_normalized = normalized.lower()

	for suffix in ("/openai/v1", "/openai", "/v1"):
		if lower_normalized.endswith(suffix):
			normalized = normalized[: -len(suffix)]
			break

	return normalized


class TutorState(TypedDict):
	question: str
	context: str
	answer: str


def _get_tutor_llm():
	return AzureChatOpenAI(
		azure_endpoint=_normalize_azure_endpoint(os.getenv("AZURE_OPENAI_ENDPOINT")),
		api_key=os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_KEY"),
		azure_deployment=os.getenv("AZURE_DEPLOYMENT", "gpt-4o"),
		api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-08-01-preview"),
	)


def _prepare_context(state: TutorState):
	context = state.get("context", "").strip()
	if not context:
		context = "No matching study material was retrieved. Use general tutoring knowledge and suggest what to upload."
	return {"context": context}


def _generate_tutor_answer(state: TutorState):
	prompt = f"""
You are an expert personal AI tutor agent.

Use the context to teach clearly. Keep the explanation structured, encouraging, and adaptive for one student.

Context:
{state['context']}

Question:
{state['question']}

Instructions:
1) Start with a one-line learning goal.
2) Explain step-by-step in short sections.
3) Include one short, practical example.
4) Add 2 quick revision points.
5) End with one reflective check question for the student.
6) Output plain text only. Do not use markdown, headings, bullet symbols, or decorative characters.
"""

	response = _get_tutor_llm().invoke(prompt)
	return {"answer": _clean_lecture_text(response.content)}


def _clean_lecture_text(text: str) -> str:
	if not text:
		return ""

	cleaned_lines = []
	for raw_line in text.splitlines():
		line = raw_line.strip()
		line = re.sub(r"^#{1,6}\s*", "", line)
		line = re.sub(r"^[-*•]+\s*", "", line)
		line = re.sub(r"^\d+[.)]\s*", "", line)
		line = line.replace("**", "").replace("__", "")
		line = line.replace("`", "")
		line = re.sub(r"^[>|]+\s*", "", line)
		line = re.sub(r"\s+", " ", line).strip()
		if line:
			cleaned_lines.append(line)

	cleaned_text = "\n\n".join(cleaned_lines)
	return cleaned_text.strip()


def _build_tutor_graph():
	graph = StateGraph(TutorState)
	graph.add_node("prepare_context", _prepare_context)
	graph.add_node("generate_answer", _generate_tutor_answer)
	graph.set_entry_point("prepare_context")
	graph.add_edge("prepare_context", "generate_answer")
	graph.add_edge("generate_answer", END)
	return graph.compile()


TUTOR_GRAPH = _build_tutor_graph()


def generate_answer(context, question):
	result = TUTOR_GRAPH.invoke(
		{
			"context": context,
			"question": question,
			"answer": "",
		}
	)
	return result.get("answer", "")


def extract_topics_from_context(context: str, max_topics: int | None = None) -> list[str]:
	if not context.strip():
		return ["Introduction"]

	# Dynamically determine topic count based on content length
	word_count = len(context.split())
	if max_topics is None:
		if word_count < 500:
			max_topics = 3
		elif word_count < 1500:
			max_topics = 5
		elif word_count < 3000:
			max_topics = 7
		elif word_count < 6000:
			max_topics = 10
		else:
			max_topics = min(15, 5 + word_count // 2000)

	# Sample beginning, middle, and end of the document for comprehensive coverage
	char_budget = 14000
	total_len = len(context)
	if total_len <= char_budget:
		sampled = context
	else:
		third = char_budget // 3
		beginning = context[:third]
		mid_start = (total_len - third) // 2
		middle = context[mid_start : mid_start + third]
		ending = context[-third:]
		sampled = (
			beginning
			+ "\n\n[...middle section...]\n\n"
			+ middle
			+ "\n\n[...later section...]\n\n"
			+ ending
		)

	prompt = f"""You are an expert curriculum designer creating a detailed lesson plan from study material.

Analyze the content below and extract specific, well-defined topics that a student needs to learn.

Rules:
- Each topic must be SPECIFIC and actionable, not vague. 
  BAD: "Introduction", "Basics", "Advanced Topics", "Key Concepts"
  GOOD: "Binary Search Algorithm and Time Complexity", "HTTP Request-Response Lifecycle", "Normalization in Relational Databases"
- Topics should follow a logical teaching progression (foundational first, advanced later).
- Each topic should be distinct — no overlapping or redundant topics.
- Extract between 3 and {max_topics} topics based on the material's breadth and depth.
- If the material covers a single subject deeply, use fewer but more specific subtopics.
- If the material covers multiple subjects, capture each one specifically.
- Output ONLY topic titles, one per line, no numbering, no bullets, no extra text.

Study Material:
{sampled}
"""

	response = _get_tutor_llm().invoke(prompt).content
	topics = [line.strip().lstrip("-•0123456789. ") for line in response.splitlines() if line.strip()]
	seen = set()
	ordered_topics = []
	for topic in topics:
		lower = topic.lower()
		if lower not in seen:
			seen.add(lower)
			ordered_topics.append(topic)

	if not ordered_topics:
		ordered_topics = ["Introduction"]

	return ordered_topics[:max_topics]


def teach_topic(
	context: str,
	topic: str,
	topic_index: int,
	total_topics: int,
	previous_lesson: str = "",
	topic_chunks: list[str] | None = None,
) -> str:
	# Use topic-specific chunks from vector search if available, otherwise fall back to full context
	if topic_chunks:
		teaching_context = "\n\n---\n\n".join(topic_chunks)
	else:
		teaching_context = context

	previous_clause = ""
	if previous_lesson:
		snippet = previous_lesson[:600]
		previous_clause = (
			f" The previous lesson already covered the following (DO NOT repeat this content, "
			f"build on it instead): \"{snippet}\""
		)
	question = (
		f"Teach topic {topic_index + 1} of {total_topics}: \"{topic}\". "
		f"Focus deeply on this specific topic using the provided reference material. "
		f"Teach as a personal tutor: start with why this topic matters, explain core concepts clearly "
		f"for a beginner, use a concrete real-world example, connect with the previous topic if relevant, "
		f"and finish with one practice question.{previous_clause}"
	)
	return generate_answer(teaching_context, question)
