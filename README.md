# NL2SQL RAG System

A production-ready Natural Language to SQL system with Retrieval Augmented Generation (RAG) capabilities for a logistics database.

## Features

- **Natural Language Queries**: Ask questions about your data in plain English
- **RAG-Powered Context**: Automatically retrieves relevant schema context for accurate SQL generation
- **Business Glossary**: Maps business terms to SQL expressions
- **SQL Validation**: Comprehensive safety checks and injection prevention
- **Confidence Scoring**: Transparency about query reliability
- **Streamlit UI**: Interactive chat interface for querying data
- **Local LLM Support**: Runs with Ollama for privacy and cost efficiency

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              User Interface                                  │
│                         (Streamlit Chat Interface)                          │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Orchestration Layer                                │
│                      (LangChain / Custom Pipeline)                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │   Query     │  │  Retriever  │  │    SQL      │  │     Response        │ │
│  │  Analyzer   │──│  (Context)  │──│  Generator  │──│     Generator       │ │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
         │                  │                │                    │
         ▼                  ▼                ▼                    ▼
┌──────────────┐   ┌──────────────┐  ┌──────────────┐   ┌──────────────────┐
│    Query     │   │   Vector DB  │  │   SQL        │   │      LLM         │
│  Validator   │   │   (ChromaDB) │  │   Executor   │   │  (Ollama)        │
└──────────────┘   └──────────────┘  └──────────────┘   └──────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.11+
- Ollama (for local LLM)
- Docker (optional, for containerized deployment)

### Installation

1. **Clone the repository**
   ```bash
   cd nl2sql-rag
   ```

2. **Create virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your settings
   ```

5. **Install Ollama and pull model**
   ```bash
   # Install Ollama from https://ollama.ai
   ollama pull deepseek-coder-v2:latest
   # Or use a smaller model:
   ollama pull phi3:latest
   ```

### Initialize the System

1. **Initialize the database**
   ```bash
   python scripts/init_database.py
   ```

2. **Generate schema embeddings**
   ```bash
   python scripts/embed_schema.py
   ```

3. **Test the pipeline**
   ```bash
   python scripts/test_queries.py
   ```

### Run the Application

```bash
streamlit run app/streamlit_app.py
```

Open http://localhost:8501 in your browser.

## Docker Deployment

```bash
# Build and start services
docker-compose up -d

# Initialize database (first time only)
docker-compose exec nl2sql-app python scripts/init_database.py
docker-compose exec nl2sql-app python scripts/embed_schema.py
```

## Project Structure

```
nl2sql-rag/
├── docker-compose.yml        # Docker orchestration
├── Dockerfile                # Container definition
├── requirements.txt          # Python dependencies
├── .env.example             # Environment template
│
├── src/
│   ├── config.py            # Configuration management
│   ├── database/            # Database layer
│   │   ├── connection.py    # Connection pooling
│   │   ├── schema.py        # Schema introspection
│   │   ├── executor.py      # Safe SQL execution
│   │   └── seed_data.sql    # Sample data
│   ├── embeddings/          # RAG components
│   │   ├── schema_embedder.py
│   │   ├── vector_store.py
│   │   └── business_glossary.py
│   ├── retrieval/           # Context retrieval
│   │   └── context_retriever.py
│   ├── generation/          # SQL & response generation
│   │   ├── sql_generator.py
│   │   ├── response_generator.py
│   │   └── prompts/
│   ├── validation/          # Safety & guardrails
│   │   ├── sql_validator.py
│   │   └── guardrails.py
│   └── pipeline/            # Orchestration
│       └── orchestrator.py
│
├── app/
│   └── streamlit_app.py     # Web UI
│
└── scripts/
    ├── init_database.py     # Database setup
    ├── embed_schema.py      # Embedding generation
    └── test_queries.py      # Pipeline testing
```

## Logistics Database Schema

The system includes a sample logistics database with:

| Table | Description |
|-------|-------------|
| customers | Customer information |
| orders | Customer orders |
| order_items | Order line items |
| products | Product catalog |
| inventory | Stock levels per warehouse |
| warehouses | Warehouse locations |
| shipments | Shipment tracking |
| carriers | Shipping carriers |
| suppliers | Product suppliers |

## Example Queries

- "How many orders were placed last month?"
- "What are our top 5 products by revenue?"
- "Which warehouse has the lowest inventory?"
- "Show me late shipments and their carriers"
- "What is the average order value?"
- "List customers with the most orders"

## Configuration

Key environment variables in `.env`:

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | Database connection string | `sqlite:///./data/logistics.db` |
| `OLLAMA_BASE_URL` | Ollama API endpoint | `http://localhost:11434` |
| `OLLAMA_MODEL` | LLM model to use | `deepseek-coder-v2:latest` |
| `EMBEDDING_MODEL` | Embedding model | `all-MiniLM-L6-v2` |
| `CHROMA_PERSIST_DIR` | Vector DB storage | `./data/chroma` |

## Security Features

- **SQL Injection Prevention**: AST-based query validation
- **Read-Only Mode**: Blocks all data-modifying operations
- **Table Whitelist**: Restricts access to allowed tables
- **Query Timeout**: Prevents long-running queries
- **Dangerous Keyword Detection**: Blocks DDL/DML operations

## Customization

### Adding Business Terms

Edit `src/embeddings/business_glossary.py` to add domain-specific terms:

```python
BusinessTerm(
    term="your_term",
    description="What it means",
    sql_expression="SQL equivalent",
    related_tables=["table1", "table2"],
    category="category",
    synonyms=["synonym1", "synonym2"],
)
```

### Using Different LLMs

Update `.env` to use different Ollama models:
```
OLLAMA_MODEL=llama3:latest
# or
OLLAMA_MODEL=codellama:latest
```

## Troubleshooting

### Ollama Connection Issues
```bash
# Ensure Ollama is running
ollama serve

# Test connection
curl http://localhost:11434/api/tags
```

### Empty Results
- Check if database is initialized: `python scripts/init_database.py`
- Regenerate embeddings: `python scripts/embed_schema.py --clear`

### Low Confidence Warnings
- Rephrase questions to include specific table/column names
- Check business glossary for supported terms

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.11+ |
| LLM | Ollama (DeepSeek-Coder / Phi-3) |
| Embeddings | SentenceTransformers |
| Vector DB | ChromaDB |
| Database | SQLite |
| Framework | LangChain |
| Frontend | Streamlit |
| Deployment | Docker |

## License

MIT License - See LICENSE file for details.
