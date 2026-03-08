from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_documents(docs):
	splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=200)
	chunks = splitter.split_documents(docs)
	return chunks
