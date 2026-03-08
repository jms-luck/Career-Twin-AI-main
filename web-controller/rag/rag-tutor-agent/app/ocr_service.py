import os

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))


def _get_ocr_client():
    try:
        from azure.ai.documentintelligence import DocumentIntelligenceClient
        from azure.core.credentials import AzureKeyCredential
    except ImportError as exc:
        raise RuntimeError(
            "Azure OCR dependency missing. Install 'azure-ai-documentintelligence'."
        ) from exc

    endpoint = (
        os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
        or os.getenv("AZURE_OCR_ENDPOINT")
        or ""
    ).strip()
    key = (
        os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY")
        or os.getenv("AZURE_OCR_KEY")
        or ""
    ).strip()

    if not endpoint or not key:
        raise RuntimeError(
            "Set AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and AZURE_DOCUMENT_INTELLIGENCE_KEY in .env"
        )

    if not endpoint.startswith(("http://", "https://")):
        endpoint = f"https://{endpoint}"

    return DocumentIntelligenceClient(
        endpoint=endpoint,
        credential=AzureKeyCredential(key),
    )


def extract_text_with_azure_ocr(file_path: str) -> str:
    client = _get_ocr_client()

    with open(file_path, "rb") as file_handle:
        poller = client.begin_analyze_document(
            model_id="prebuilt-read",
            body=file_handle,
        )

    result = poller.result()
    lines: list[str] = []

    for page in result.pages or []:
        for line in page.lines or []:
            if line.content:
                lines.append(line.content)

    return "\n".join(lines).strip()
