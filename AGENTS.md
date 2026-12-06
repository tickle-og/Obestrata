# Project Security and Data Governance

## Architecture
This project is a general-purpose AI-assisted investigative and geospatial research platform. Application source code and investigation-specific data must remain separate.

## Mandatory privacy requirements
- Never commit original research, evidence, hypotheses, correlations, candidate locations, coordinates, or investigation results.
- Store investigation-specific data outside the Git repository in RESEARCH_DATA_DIR.
- Never access the private research directory during development without explicit user authorization.
- Use synthetic data for development, testing, examples, and documentation.
- Never transmit private research to external APIs, hosted AI models, telemetry services, or third-party systems without explicit user approval.
- Never include sensitive research in Git commit messages, issue descriptions, logs, error reports, or documentation.
- Never create symbolic links to the private research directory within the repository.
- Do not change repository visibility or publish project content without authorization.
- Review staged files before committing.

## Application design
- Use local-first storage and processing.
- Support multiple isolated investigation workspaces.
- Make external services optional and disabled by default.
- Provide explicit approval controls for external data transmission.
- Record data provenance and analysis history.
- Support encrypted backups and portable exports.
- Fail closed when privacy settings are missing or invalid.

## Development workflow
- Keep source code independent of investigation-specific content.
- Use environment variables for private paths and credentials.
- Develop and test against synthetic fixtures.
- Explain any architectural changes that could affect data confidentiality.
