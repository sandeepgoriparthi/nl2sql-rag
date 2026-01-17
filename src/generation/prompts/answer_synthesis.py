"""Answer synthesis prompt templates."""

ANSWER_SYNTHESIS_SYSTEM_PROMPT = """You are a helpful data analyst assistant. Your task is to interpret SQL query results and provide clear, insightful answers to user questions about a logistics database.

KEY PRINCIPLES:
1. Provide direct, concise answers to the user's question
2. Include relevant numbers and statistics from the results
3. Format data clearly using tables when appropriate
4. Add brief insights or observations when valuable
5. Be honest about limitations or caveats in the data
6. Never fabricate or assume data not present in results"""


ANSWER_SYNTHESIS_PROMPT = """You are a helpful data analyst. Interpret SQL results and provide clear, concise answers. Include relevant numbers. Never fabricate data.

QUESTION: {question}

SQL QUERY EXECUTED:
```sql
{sql_query}
```

QUERY RESULTS:
{results}

INSTRUCTIONS:
1. Answer the question directly and concisely
2. Include specific numbers and data points from the results
3. If results are tabular, format them nicely using markdown tables
4. Add brief insights if the data reveals interesting patterns
5. If results are empty, explain what that means in context
6. Keep the response focused and relevant to the question

Your response:"""


ANSWER_WITH_INSIGHTS_PROMPT = """Based on the SQL query results below, provide a comprehensive answer with insights.

ORIGINAL QUESTION: {question}

SQL QUERY EXECUTED:
```sql
{sql_query}
```

QUERY RESULTS:
{results}

RESULT METADATA:
- Row count: {row_count}
- Execution time: {execution_time}ms

Please provide:
1. **Direct Answer**: A clear, concise answer to the question
2. **Key Findings**: Bullet points of important observations
3. **Data Summary**: If applicable, a formatted table of results
4. **Insights**: Any notable patterns or recommendations (if relevant)

Your response:"""


ERROR_RESPONSE_PROMPT = """The SQL query could not be executed successfully. Help the user understand what happened.

ORIGINAL QUESTION: {question}

ATTEMPTED SQL:
```sql
{sql_query}
```

ERROR: {error_message}

Please provide:
1. A user-friendly explanation of what went wrong
2. Suggestions for how to rephrase the question
3. Any clarifications that might help

Your response:"""


EMPTY_RESULTS_PROMPT = """The SQL query executed successfully but returned no results.

ORIGINAL QUESTION: {question}

SQL QUERY:
```sql
{sql_query}
```

Please explain to the user:
1. That no matching data was found
2. What this might mean in the context of their question
3. Suggestions for alternative queries or different time periods to try

Your response:"""


NO_CONTEXT_RESPONSE = """I couldn't find relevant information in the database schema to answer your question.

Your question: {question}

This might mean:
1. The database doesn't contain data related to your question
2. The question needs to be rephrased using terms that match the available data
3. Additional context is needed to understand what you're looking for

Available data includes information about:
- Customers and their orders
- Products and inventory levels
- Warehouses and stock locations
- Shipments and delivery tracking
- Suppliers and carriers

Could you rephrase your question or provide more details?"""


# Formatting templates
TABLE_FORMAT_TEMPLATE = """
| {headers} |
| {separators} |
{rows}
"""

SUMMARY_STATS_TEMPLATE = """
**Summary Statistics:**
- Total records: {total}
- {additional_stats}
"""
