"""
AI Agent para SQL Analytics
Caso E: Agente que converte linguagem natural em queries SQL e executa contra
um banco de dados de analytics, usando Anthropic tool use nativo.
Stack: Anthropic Claude API (tool use) + SQLite
"""

import sqlite3
import json
from anthropic import Anthropic

# ══════════════════════════════════════════════════════════
# 1. BANCO DE DADOS DE ANALYTICS (SQLite)
# ══════════════════════════════════════════════════════════

def create_analytics_db(db_path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS clientes (
        cliente_id    TEXT PRIMARY KEY,
        segmento      TEXT,          -- enterprise | mid_market | smb
        pais          TEXT,
        plano         TEXT,          -- basico | professional | enterprise
        criado_em     DATE,
        ativo         INTEGER        -- 1 = ativo, 0 = churned
    );

    CREATE TABLE IF NOT EXISTS eventos (
        evento_id     TEXT PRIMARY KEY,
        cliente_id    TEXT REFERENCES clientes(cliente_id),
        tipo          TEXT,          -- page_view | purchase | login | error
        plataforma    TEXT,          -- web | android | ios
        valor         REAL,          -- nullable, só para purchase
        criado_em     DATETIME
    );

    CREATE TABLE IF NOT EXISTS tickets (
        ticket_id     TEXT PRIMARY KEY,
        cliente_id    TEXT REFERENCES clientes(cliente_id),
        categoria     TEXT,          -- faturamento | acesso | bug | duvida | cancelamento
        status        TEXT,          -- aberto | em_andamento | resolvido | fechado
        prioridade    TEXT,          -- baixa | media | alta | critica
        criado_em     DATETIME,
        resolvido_em  DATETIME       -- nullable
    );
    """)

    # Dados sintéticos
    import random, uuid
    from datetime import datetime, timedelta
    random.seed(42)

    segmentos = ['enterprise', 'mid_market', 'smb']
    paises    = ['BR', 'AR', 'MX', 'CO', 'CL']
    planos    = ['basico', 'professional', 'enterprise']

    clientes = []
    for i in range(200):
        seg   = random.choices(segmentos, weights=[0.15, 0.30, 0.55])[0]
        plano = 'enterprise' if seg == 'enterprise' else random.choice(['basico', 'professional'])
        clientes.append((
            f"cli_{i:04d}",
            seg,
            random.choice(paises),
            plano,
            (datetime(2024, 1, 1) + timedelta(days=random.randint(0, 480))).date().isoformat(),
            random.choices([1, 0], weights=[0.83, 0.17])[0],
        ))
    conn.executemany("INSERT OR IGNORE INTO clientes VALUES (?,?,?,?,?,?)", clientes)

    eventos = []
    tipos   = ['page_view', 'click', 'purchase', 'login', 'error']
    for _ in range(5000):
        cli  = random.choice(clientes)
        tipo = random.choices(tipos, weights=[0.35, 0.30, 0.10, 0.15, 0.10])[0]
        ts   = datetime(2025, 11, 1) + timedelta(days=random.randint(0, 180),
                                                   hours=random.randint(0, 23))
        valor = round(random.uniform(50, 999), 2) if tipo == 'purchase' else None
        eventos.append((
            str(uuid.uuid4())[:8],
            cli[0],
            tipo,
            random.choice(['web', 'android', 'ios']),
            valor,
            ts.isoformat(),
        ))
    conn.executemany("INSERT OR IGNORE INTO eventos VALUES (?,?,?,?,?,?)", eventos)

    cats   = ['faturamento', 'acesso', 'bug', 'duvida', 'cancelamento']
    status = ['aberto', 'em_andamento', 'resolvido', 'fechado']
    prios  = ['baixa', 'media', 'alta', 'critica']
    tickets_data = []
    for _ in range(800):
        cli  = random.choice(clientes)
        cr   = datetime(2025, 11, 1) + timedelta(days=random.randint(0, 180),
                                                   hours=random.randint(0, 23))
        st   = random.choices(status, weights=[0.15, 0.20, 0.45, 0.20])[0]
        res  = (cr + timedelta(hours=random.randint(1, 72))).isoformat() \
               if st in ('resolvido', 'fechado') else None
        tickets_data.append((
            str(uuid.uuid4())[:8],
            cli[0],
            random.choice(cats),
            st,
            random.choices(prios, weights=[0.30, 0.40, 0.20, 0.10])[0],
            cr.isoformat(),
            res,
        ))
    conn.executemany("INSERT OR IGNORE INTO tickets VALUES (?,?,?,?,?,?,?)", tickets_data)
    conn.commit()
    return conn

conn = create_analytics_db()
print("Banco de dados criado:")
for table in ['clientes', 'eventos', 'tickets']:
    n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"  {table}: {n:,} linhas")

# ══════════════════════════════════════════════════════════
# 2. FERRAMENTAS DO AGENTE
# ══════════════════════════════════════════════════════════

TOOLS = [
    {
        "name": "list_tables",
        "description": "Lista todas as tabelas disponíveis no banco de dados.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "describe_table",
        "description": "Retorna o schema (colunas e tipos) de uma tabela específica.",
        "input_schema": {
            "type": "object",
            "properties": {
                "table_name": {
                    "type": "string",
                    "description": "Nome da tabela a descrever.",
                }
            },
            "required": ["table_name"],
        },
    },
    {
        "name": "run_sql",
        "description": (
            "Executa uma query SQL SELECT no banco de dados e retorna os resultados. "
            "Use apenas SELECT — queries de modificação são bloqueadas."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Query SQL SELECT a executar.",
                }
            },
            "required": ["query"],
        },
    },
]

def list_tables() -> str:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    return json.dumps([r[0] for r in rows])

def describe_table(table_name: str) -> str:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    cols = [{"name": r["name"], "type": r["type"], "notnull": bool(r["notnull"])}
            for r in rows]
    return json.dumps(cols, ensure_ascii=False)

def run_sql(query: str) -> str:
    q = query.strip().upper()
    if not q.startswith("SELECT"):
        return json.dumps({"error": "Apenas queries SELECT são permitidas."})
    try:
        rows = conn.execute(query).fetchmany(50)   # limita a 50 linhas
        data = [dict(r) for r in rows]
        return json.dumps(data, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})

def dispatch_tool(name: str, inputs: dict) -> str:
    if name == "list_tables":
        return list_tables()
    elif name == "describe_table":
        return describe_table(**inputs)
    elif name == "run_sql":
        return run_sql(**inputs)
    return json.dumps({"error": f"Ferramenta desconhecida: {name}"})

# ══════════════════════════════════════════════════════════
# 3. LOOP DO AGENTE
# ══════════════════════════════════════════════════════════

client = Anthropic()

SYSTEM_PROMPT = """Você é um analista de dados especializado em SQL e análise de negócios.

Você tem acesso a um banco de dados SQLite com três tabelas:
- clientes: cadastro de clientes com segmento, país, plano e status
- eventos: eventos de uso da plataforma (page_view, purchase, login, error, click)
- tickets: chamados de suporte com categoria, status e prioridade

Para responder perguntas:
1. Primeiro explore o schema das tabelas relevantes com describe_table
2. Escreva e execute a query SQL mais adequada com run_sql
3. Interprete os resultados e responda em português de forma clara e objetiva

Sempre mostre a query SQL usada. Arredonde valores monetários para 2 casas decimais."""

def run_agent(question: str, max_turns: int = 8) -> str:
    """Loop ReAct: pensa → usa ferramenta → observa → responde."""
    messages = [{"role": "user", "content": question}]
    print(f"\nQ: {question}")
    print(f"{'—'*60}")

    for turn in range(max_turns):
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        # Acumula conteúdo do assistente
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            # Resposta final
            for block in response.content:
                if hasattr(block, "text"):
                    print(f"R: {block.text}")
                    return block.text
            break

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    print(f"  [{block.name}] {json.dumps(block.input)[:80]}")
                    result = dispatch_tool(block.name, block.input)
                    preview = result[:120] + "..." if len(result) > 120 else result
                    print(f"  → {preview}")
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })
            messages.append({"role": "user", "content": tool_results})

    return "Não foi possível gerar uma resposta."

# ══════════════════════════════════════════════════════════
# 4. DEMO — PERGUNTAS DE ANALYTICS
# ══════════════════════════════════════════════════════════

questions = [
    "Quantos clientes ativos existem por segmento?",
    "Qual foi a receita total de compras por país nos últimos 90 dias?",
    "Quais categorias de ticket têm mais casos com status aberto?",
    "Qual é o tempo médio de resolução de tickets por prioridade?",
    "Quais os 5 clientes com mais eventos de erro na plataforma?",
]

print(f"\n{'='*60}")
print(f"  DEMO SQL AGENT — ANALYTICS EM LINGUAGEM NATURAL")
print(f"{'='*60}")

for q in questions:
    run_agent(q)
    print()
