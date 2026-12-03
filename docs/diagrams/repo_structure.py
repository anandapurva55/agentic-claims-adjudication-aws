"""Generates docs/images/repo-structure.svg (the README's repository structure picture).

A file tree drawn as SVG, with the official service icons next to the files that use them
(drawing helpers in svgkit.py).

    uv run python docs/diagrams/repo_structure.py
"""
from html import escape

from svgkit import BLUE, GREEN, GREY, LINE, MATERIAL, MONO, ORANGE, SANS, icon_data, write

PY = "programming/language/python.png"
TS = "programming/language/typescript.png"
FOLDER = "folder"

# (depth, name, comment, icon, colour); icon: a diagrams resource path, a Path, or "folder"
TREE = [
    (0, "agentic-claims-adjudication-aws/", "", "onprem/vcs/github.png", GREY),
    (1, "backend/", "", "programming/framework/fastapi.png", GREEN),
    (2, "app/", "", FOLDER, GREEN),
    (3, "api/main.py", "FastAPI: runs, reviews, audit and streaming events", "programming/framework/fastapi.png", GREEN),
    (3, "runner.py", "runs one claim end to end, from intake to decision", PY, GREEN),
    (3, "agents/", "Strands agent graph and the single call baseline", MATERIAL / "robot.svg", GREEN),
    (3, "mcp_servers/", "policy_records and claims_ops MCP servers (stdio)", FOLDER, GREEN),
    (3, "tools.py", "tools the agents call, including policy search", PY, GREEN),
    (3, "rules.py", "rules engine: the decision and the payable amount", PY, GREEN),
    (3, "services/", "Data Automation, vision, guardrail, RAG search, stores", "aws/ml/bedrock.png", GREEN),
    (3, "memory.py", "AgentCore Memory: lessons from adjusters' corrections", PY, GREEN),
    (3, "auth.py", "Cognito token checks and roles", "aws/security/cognito.png", GREEN),
    (3, "telemetry.py", "every model call: tokens, latency and cost", "aws/management/cloudwatch.png", GREEN),
    (3, "alerts.py", "cost, budget and failure rate alerts", "aws/management/cloudwatch.png", GREEN),
    (2, "tests/", "pytest suite (465 tests)", MATERIAL / "folder-test.svg", GREEN),
    (2, "Dockerfile", "container image for ECS on Fargate", "onprem/container/docker.png", GREEN),
    (1, "frontend/", "", "programming/framework/react.png", BLUE),
    (2, "src/components/", "workbench: queue, agent graph, review, security lab", TS, BLUE),
    (2, "src/demo/", "static backend for the interactive demo", TS, BLUE),
    (2, "src/auth.ts", "Cognito sign in with PKCE", TS, BLUE),
    (1, "infra/", "", "aws/devtools/cloud-development-kit.png", ORANGE),
    (2, "app.py", "AWS CDK app with two stacks", PY, ORANGE),
    (2, "adjudication_infra/", "", FOLDER, ORANGE),
    (3, "data_stack.py", "S3, DynamoDB, Knowledge Bases, S3 Vectors, Guardrails", "aws/storage/simple-storage-service-s3.png", ORANGE),
    (3, "app_stack.py", "VPC, ECS on Fargate, ALB, CloudFront, WAF, Cognito", "aws/compute/elastic-container-service.png", ORANGE),
    (2, "tests/", "infrastructure tests", MATERIAL / "folder-test.svg", ORANGE),
    (1, "data/", "generated claims, schedules, rules.json, clause cards", MATERIAL / "database.svg", GREY),
    (1, "evals/", "golden and held-out sets, quality gate, retrieval, photos", MATERIAL / "verified.svg", GREY),
    (1, "redteam/", "30 attacks, the harness and reports", MATERIAL / "lock.svg", GREY),
    (1, "finetune/", "QLoRA on Qwen2.5-3B with SageMaker", "aws/ml/sagemaker.png", GREY),
    (1, "scripts/", "data generation, seeding, checks, demo build", MATERIAL / "folder-scripts.svg", GREY),
    (1, "docs/", "", MATERIAL / "folder-docs.svg", GREY),
    (2, "diagrams/", "scripts and logos that draw the pictures", MATERIAL / "folder-scripts.svg", GREY),
    (2, "images/", "screenshots, diagrams and badges", MATERIAL / "folder-images.svg", GREY),
    (2, "demo/", "capture scripts for the README animations", MATERIAL / "console.svg", GREY),
    (1, ".github/workflows/", "CI, CodeQL, live eval, deploy, Pages", MATERIAL / "folder-gh-workflows.svg", GREY),
    (1, "pyproject.toml", "dependencies and tool settings", MATERIAL / "toml.svg", GREY),
    (1, "uv.lock", "exact version of every package", MATERIAL / "python-misc.svg", GREY),
    (1, "SECURITY.md", "", MATERIAL / "lock.svg", GREY),
    (1, "LICENSE", "", MATERIAL / "certificate.svg", GREY),
]

# tinted bands behind the three main parts of the system
BANDS = (("backend/", "#E6F4EA"), ("frontend/", "#E8F0FE"), ("infra/", "#FFF4E8"))

ROW, INDENT, ICON, PAD = 30, 26, 20, 24
TOP = 22
COMMENT_X = 360
WIDTH = 900


def folder(x, y, colour):
    return (f'<path d="M{x} {y + 4} a2 2 0 0 1 2-2 h5 l2 2.5 h9 a2 2 0 0 1 2 2 v10 a2 2 0 0 1-2 2 h-16 '
            f'a2 2 0 0 1-2-2 z" fill="{colour}" fill-opacity="0.9"/>')


def last_child_flags():
    """For each row, whether it is the last child of its parent (for drawing elbows and lines)."""
    flags = []
    for i, (d, *_rest) in enumerate(TREE):
        last = True
        for d2, *_ in TREE[i + 1:]:
            if d2 < d:
                break
            if d2 == d:
                last = False
                break
        flags.append(last)
    return flags


def build():
    last = last_child_flags()
    height = TOP + len(TREE) * ROW + PAD
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
           f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Repository structure">',
           f'<rect x="0.75" y="0.75" width="{WIDTH - 1.5}" height="{height - 1.5}" rx="12" fill="#ffffff" stroke="#D0D7DE" stroke-width="1.5"/>']

    for folder_name, colour in BANDS:
        start = next(i for i, r in enumerate(TREE) if r[1] == folder_name)
        end = start
        while end + 1 < len(TREE) and TREE[end + 1][0] > TREE[start][0]:
            end += 1
        x = PAD + TREE[start][0] * INDENT - 8
        out.append(f'<rect x="{x}" y="{TOP + start * ROW + 1}" width="{WIDTH - x - 14}" '
                   f'height="{(end - start + 1) * ROW - 2}" rx="8" fill="{colour}"/>')

    open_levels = []  # depths whose vertical line continues below the current row
    for i, (d, name, comment, icon, colour) in enumerate(TREE):
        y = TOP + i * ROW
        mid = y + ROW / 2
        if d > 0:
            for lvl in open_levels:
                if lvl < d:
                    x = PAD + (lvl - 1) * INDENT + 10
                    out.append(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + ROW}" stroke="{LINE}" stroke-width="1.5"/>')
            x = PAD + (d - 1) * INDENT + 10
            out.append(f'<path d="M{x} {y} V{mid if last[i] else y + ROW} M{x} {mid} H{x + 12}" '
                       f'fill="none" stroke="{LINE}" stroke-width="1.5"/>')
        open_levels = [lvl for lvl in open_levels if lvl < d] + ([d] if not last[i] and d > 0 else [])

        ix = PAD + d * INDENT
        iy = mid - ICON / 2
        if icon == FOLDER:
            out.append(folder(ix, iy, colour))
        else:
            out.append(f'<image x="{ix}" y="{iy}" width="{ICON}" height="{ICON}" '
                       f'preserveAspectRatio="xMidYMid meet" href="{icon_data(icon)}"/>')

        is_dir = name.endswith("/")
        weight = "700" if is_dir or d == 0 else "500"
        fill = colour if is_dir and d > 0 else "#1F2328"
        size = 15 if d == 0 else 13.5
        out.append(f'<text x="{ix + ICON + 8}" y="{mid + 4.5}" font-family="{MONO}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{fill}">{escape(name)}</text>')
        if comment:
            out.append(f'<text x="{COMMENT_X}" y="{mid + 4.5}" font-family="{SANS}" font-size="13" '
                       f'fill="#57606A">{escape(comment)}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    write("repo-structure.svg", build())
