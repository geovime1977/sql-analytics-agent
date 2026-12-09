# SQL Analytics Agent — Natural Language to SQL with Anthropic Tool Use

AI agent that converts natural language analytics questions into SQL queries, executes them against a database, and returns interpreted results. Built with Anthropic's native tool use API (ReAct pattern) and SQLite.

## Problem

Business analysts need data but don't know SQL. Every data request creates a ticket for the data team, adding 24–48h latency to business decisions. A SQL Agent eliminates this bottleneck — analysts ask in plain language, the agent queries and interprets.

## Architecture (ReAct Loop)

```
User question
    ↓
Claude reasons → calls describe_table() → observes schema
    ↓
Claude reasons → calls run_sql() → observes results
    ↓
Claude interprets data → returns natural language answer
```

## Database Schema

```sql
clientes (cliente_id, segmento, pais, plano, criado_em, ativo)
eventos  (evento_id, cliente_id, tipo, plataforma, valor, criado_em)
tickets  (ticket_id, cliente_id, categoria, status, prioridade, criado_em, resolvido_em)
```

200 customers · 5,000 events · 800 support tickets

## Demo Results

| Question | Answer |
|---|---|
| Active customers by segment? | smb=84, mid_market=58, enterprise=28 |
| Revenue by country? | CL=R$65,717 · CO=R$64,391 · BR=R$48,455 |
| Open tickets by category? | acesso=35 · faturamento=23 · duvida=23 |
| Avg resolution time by priority? | alta=33.7h · critica=38.0h (**insight: critical tickets take longer!**) |
| Top 5 clients by error count? | cli_0036 (mid_market, 10 errors) · cli_0024 (smb, 10) |

## Tools Available to the Agent

| Tool | Description |
|---|---|
| `list_tables` | Lists all available tables |
| `describe_table` | Returns column names and types for a table |
| `run_sql` | Executes a SELECT query (non-SELECT blocked) |

## Security Guardrails

- Only `SELECT` queries allowed — agent cannot modify data
- Results capped at 50 rows per query
- All SQL errors caught and returned as structured error messages
- `max_turns=8` prevents infinite loops

## Stack

- `anthropic` — Claude Haiku with native tool use
- `sqlite3` — standard library, no external database needed
- No other dependencies

## How to Run

```bash
git clone https://github.com/geovime1977/sql-analytics-agent
cd sql-analytics-agent
pip install -r requirements.txt
export ANTHROPIC_API_KEY="your-key-here"
python sql_agent.py
```

## Production Extensions

- **Production databases** — swap SQLite for Databricks SQL, BigQuery, or Redshift
- **Rich metadata** — add column descriptions and sample values to system prompt for better query generation
- **Query validation** — `EXPLAIN` before executing to catch full-table scans
- **Conversation memory** — multi-turn follow-up questions ("and what about last month?")
- **Visualization** — agent generates matplotlib/plotly code alongside the SQL answer

## Exemplos de Uso

### Instalação
```bash
uv venv && uv pip install -r requirements.txt
```

### Executar
```bash
# veja o README ou os arquivos principais do projeto
```

### Benchmark
<!-- TODO: adicionar métricas de desempenho -->

### Caso Real
<!-- TODO: adicionar caso real de aplicação -->
