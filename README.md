# jira-sprints

Extrai, para cada board Jira Cloud indicado, as sprints e as user stories fechadas.

## Setup no GitHub Codespaces
1. Cria um API token em https://id.atlassian.com/manage-profile/security/api-tokens
2. No GitHub: *Settings → Codespaces → Secrets*, cria `JIRA_EMAIL` e `JIRA_API_TOKEN`
   (e dá acesso ao repositório).
3. Abre o repo num Codespace (o `.devcontainer` instala as dependências).
4. Edita `spaces.json` com os URLs dos boards.
5. `python jira_sprints.py spaces.json`

## Input
```json
{ "boards": ["https://x.atlassian.net/jira/software/projects/ABC/boards/1"] }
```
O URL tem de ser de um board (`.../boards/<id>`).

## Output (`output/sprints.json`)
Lista de boards, cada um com as suas sprints. Datas só em `YYYY-MM-DD`, fuso de Lisboa.
```json
[
  {
    "board_url": "...", "board_id": 1, "board_name": "...",
    "sprints": [
      {
        "sprint_id": 10, "title": "Sprint 1", "state": "closed",
        "start_date": "2026-01-05", "end_date": "2026-01-16",
        "actual_end_date": "2026-01-16",
        "closed_stories": [{ "key": "ABC-1", "title": "..." }]
      }
    ]
  }
]
```

## Opções
- `--issue-types "Story,História"` tipos de issue tratados como user story
- `--out ficheiro.json`

## Stories fechadas
Vêm da lista "Completed issues" do Sprint Report (o mesmo critério do burndown), através do
endpoint interno `/rest/greenhopper/1.0/rapid/charts/sprintreport`. Este endpoint não é
documentado oficialmente pela Atlassian, por isso pode mudar sem aviso.
