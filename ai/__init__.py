"""RAG answering and the LangGraph triage agent.

ai/ never touches the database: the backend passes in plain functions
(the 4 agent tools and a retrieve function). Allowed project imports: none,
and no SQLAlchemy or database driver (enforced by .importlinter, ER-C, ER-D).
"""
