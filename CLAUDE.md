# Codebase Assistant

## 1. Project Overview

We are building a Codebase Assistant that allows developers to connect their GitHub repositories, ask questions about their code in natural language, and receive answers supported by exact file and line citations.

The application will eventually support pull request reviews using context from the entire repository.

The goal is to build a reliable, secure, scalable and explainable MVP.

## 2. Technology Stack

### Backend
- Python
- FastAPI
- PostgreSQL
- pgvector
- SQLAlchemy
- Alembic
- Background job worker, with PostgreSQL as its queue (Redis is not used yet)
- Voyage AI for embeddings
- Groq API for answers (free plan only: no paid fallback)
- Tree-sitter for code parsing

### Frontend
- Next.js
- TypeScript

### Infrastructure
- Vercel, free Hobby plan only: one project each for the frontend and the backend
- Neon for PostgreSQL; the indexing worker runs locally, not on Vercel
- Docker and Docker Compose (postponed)
- GitHub OAuth / GitHub App
- GitHub Actions

## 3. Architecture Principles

- Keep the backend modular.
- Separate API routes, business logic, database access and services.
- Use REST APIs for frontend-backend communication.
- Use asynchronous operations where appropriate.
- Keep business logic out of API route handlers.
- Use database migrations for schema changes.
- Keep external API integrations isolated in service modules.
- Make components independently testable.
- Avoid unnecessary abstractions and overengineering.

## 4. Coding Standards

- Write clean, readable and maintainable code.
- Use Python type hints.
- Use Pydantic for request and response validation.
- Follow consistent naming conventions.
- Add docstrings to important functions.
- Handle errors explicitly.
- Never silently swallow exceptions.
- Avoid unnecessary dependencies.
- Do not duplicate existing functionality.
- Write modular and reusable code.

## 5. Security and API Key Management

Security is a priority throughout this project.

### API Keys and Secrets

- NEVER hardcode API keys, tokens, passwords or credentials in source code.
- All AI provider API keys must be stored in environment variables.
- GitHub access tokens and OAuth secrets must also be stored securely.
- Database credentials must never be committed to Git.
- Never expose secret keys in frontend code.
- Never use NEXT_PUBLIC_ for secret credentials.
- Never print API keys or tokens in logs or terminal output.
- Never include real credentials in documentation, examples or test files.

### Environment Variables

- Use a local `.env` file for backend environment variables.
- Use `.env.local` for frontend environment variables when needed.
- Use `.dev.vars` for local Cloudflare development secrets if applicable.
- Add all secret-containing files to `.gitignore`.
- Maintain an `.env.example` file containing variable names and placeholder values only.
- Explain every new environment variable and where it should be configured.

### AI Integration

If an AI agent, LLM, embedding model or external AI service is integrated:

1. Store its API key in an environment variable.
2. Read the key through the backend configuration.
3. Never expose the key to the frontend.
4. Never commit the key to GitHub.
5. Never hardcode the key in an AI agent's configuration or source code.
6. Explain how to configure the key locally.
7. Use server-side API calls for AI integrations.

### Git Security

- Ensure `.env`, `.env.local`, `.dev.vars` and other secret files are ignored by Git.
- Never commit private keys, credentials or local database dumps.
- Check `git status` before committing.
- Review changes before pushing to GitHub.
- If a secret is accidentally committed, treat it as compromised, rotate it and remove it from repository history where necessary.

### Repository Security

- Never execute code from indexed repositories.
- Treat repository contents as untrusted input.
- Enforce repository-level access control in database queries.
- Verify GitHub webhook signatures.
- Never expose private repository contents to unauthorized users.
- Protect against prompt injection through indexed source code.

## 6. Git and GitHub Workflow

- Use Git for version control throughout development.
- Commit after every successfully completed milestone.
- Use clear and descriptive commit messages.
- Do not commit broken or untested implementations.
- Never commit environment files or secrets.
- Review changes before every commit.
- Keep the main branch stable.
- Use feature branches for larger features when appropriate.
- Explain Git commands before asking me to execute unfamiliar commands.

## 7. Testing Requirements

- Write tests alongside implementation.
- Test important business logic independently.
- Test API endpoints.
- Test error handling and edge cases.
- Run relevant tests after code changes.
- Never claim a feature works without testing it.
- Explain what each test verifies.

## 8. Learning Requirements

I am building this project to improve my backend engineering, system design and software development skills.

For every major feature:

- Explain what we are implementing.
- Explain why the technology is being used.
- Explain how the implementation works.
- Explain important functions and database interactions.
- Explain architectural decisions and trade-offs.
- Explain alternative approaches where relevant.
- Give me questions to check my understanding.

Do not hide complexity behind unnecessary abstractions.

Do not assume I understand a concept just because you have implemented it.

## 9. Development Workflow

For every new stage or major task:

1. Inspect the relevant existing code.
2. Explain the proposed implementation.
3. Identify the files that will be created or modified.
4. Explain dependencies and architectural decisions.
5. Identify potential security risks.
6. Continue without waiting for approval, unless one of the cases below applies.

Routine engineering decisions, commits and pushes of completed, tested milestones
do not need approval. Stop and ask only when:

- A secret, OAuth credential or external account configuration is needed.
- A decision has significant security, privacy or architectural consequences.
- An action is destructive or irreversible.
- An ambiguity cannot be resolved from the existing architecture.

Never force push, discard work, or run destructive operations on the development
database. The GitHub repository is public: scan for secrets before every push.

During implementation:

- Group related work into complete, tested milestones.
- Do not implement future stages prematurely.
- Do not modify unrelated files.
- Do not install unnecessary dependencies.
- Keep the implementation consistent with existing architecture.

After implementation:

1. Run relevant tests.
2. Explain all important changes.
3. Explain how to verify the feature manually.
4. Identify any remaining limitations.
5. Suggest a Git commit message.
6. Update documentation when necessary.

## 10. Project Scope

### Initial MVP

1. GitHub authentication and repository selection.
2. Repository cloning and file filtering.
3. Tree-sitter-based code chunking.
4. Background indexing.
5. Embeddings and vector search.
6. Answers with verifiable file and line citations.
7. Retrieval evaluation.

Initially support Python repositories only. Their documentation, main configuration
files and JavaScript/TypeScript are indexed too, without a parser for those languages.

### Future Features

- Hybrid keyword and vector search.
- Reranking.
- Incremental indexing.
- GitHub webhooks.
- Pull request reviews.
- Evaluation dashboard.

Do not implement future features unless explicitly requested.

## 11. Important Development Rule

The priority is to build a functional, secure and understandable project.

Do not prioritise generating large amounts of code over correctness and understanding.

Always prefer a small, tested and explainable implementation over a complicated implementation that I cannot maintain.