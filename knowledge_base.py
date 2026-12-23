from pathlib import Path
KNOWLEDGE = Path(__file__).parent / 'knowledge'

def retrieve_context(query, role):
    words = set(query.lower().split())
    files = [p for p in KNOWLEDGE.glob('*.txt') if role == 'admin' or p.name != 'admin_rules.txt']
    chunks = []
    for path in files:
        if not path.exists():
            continue
        for block in path.read_text(encoding='utf-8').split('\n\n'):
            score = len(words.intersection(set(block.lower().split())))
            if score:
                chunks.append((score, block))
    return '\n\n'.join((x[1] for x in sorted(chunks, reverse=True)[:4])) or 'Use Nexus policies and available tools.'
