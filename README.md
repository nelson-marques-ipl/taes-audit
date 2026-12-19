# jira-sprints

Extrai, para cada space (board) Jira Cloud indicado, as sprints e as user stories fechadas.

## Setup no GitHub Codespaces
1. Cria um API token em https://id.atlassian.com/manage-profile/security/api-tokens
2. No GitHub: *Settings → Codespaces → Secrets*, cria `JIRA_EMAIL` e `JIRA_API_TOKEN`
   (e dá acesso ao repositório).
3. Abre o repo num Codespace (o `.devcontainer` instala as dependências).
4. Edita `spaces.json` com os URLs dos teus spaces.
5. `python jira_sprints.py spaces.json`

Resultado em `output/sprints.json` e `output/sprints.csv`.

## URLs aceites
- `https://x.atlassian.net/jira/software/projects/ABC/boards/1` (usa esse board)
- `https://x.atlassian.net/jira/software/projects/ABC` (usa todos os boards scrum do projeto)

## Opções
- `--issue-types "Story,História"` tipos de issue tratados como user story
- `--no-resolution-filter` inclui stories resolvidas depois do fim da sprint
- `--out pasta`
