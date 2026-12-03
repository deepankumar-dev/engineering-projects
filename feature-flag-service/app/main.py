"""FastAPI app: feature flag CRUD API, evaluation endpoint, and a small web dashboard."""
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.models import FeatureFlag
from app.schemas import FlagCreate, FlagUpdate, FlagResponse, EvaluateResponse, TargetingRules
from app.evaluation import evaluate_flag

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Feature Flag Service", version="1.0.0")


def _to_response(flag: FeatureFlag) -> FlagResponse:
    return FlagResponse(
        id=flag.id,
        name=flag.name,
        description=flag.description or "",
        enabled=flag.enabled,
        rollout_percentage=flag.rollout_percentage,
        targeting_rules=TargetingRules(**flag.get_targeting_rules()),
        created_at=flag.created_at,
        updated_at=flag.updated_at,
    )


@app.post("/api/flags", response_model=FlagResponse, status_code=201)
def create_flag(payload: FlagCreate, db: Session = Depends(get_db)):
    existing = db.query(FeatureFlag).filter(FeatureFlag.name == payload.name).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Flag '{payload.name}' already exists")

    flag = FeatureFlag(
        name=payload.name,
        description=payload.description,
        enabled=payload.enabled,
        rollout_percentage=payload.rollout_percentage,
    )
    flag.set_targeting_rules(payload.targeting_rules.model_dump() if payload.targeting_rules else {})
    db.add(flag)
    db.commit()
    db.refresh(flag)
    return _to_response(flag)


@app.get("/api/flags", response_model=list[FlagResponse])
def list_flags(db: Session = Depends(get_db)):
    flags = db.query(FeatureFlag).order_by(FeatureFlag.id).all()
    return [_to_response(f) for f in flags]


@app.get("/api/flags/{flag_name}", response_model=FlagResponse)
def get_flag(flag_name: str, db: Session = Depends(get_db)):
    flag = db.query(FeatureFlag).filter(FeatureFlag.name == flag_name).first()
    if not flag:
        raise HTTPException(status_code=404, detail="Flag not found")
    return _to_response(flag)


@app.put("/api/flags/{flag_name}", response_model=FlagResponse)
def update_flag(flag_name: str, payload: FlagUpdate, db: Session = Depends(get_db)):
    flag = db.query(FeatureFlag).filter(FeatureFlag.name == flag_name).first()
    if not flag:
        raise HTTPException(status_code=404, detail="Flag not found")

    if payload.description is not None:
        flag.description = payload.description
    if payload.enabled is not None:
        flag.enabled = payload.enabled
    if payload.rollout_percentage is not None:
        flag.rollout_percentage = payload.rollout_percentage
    if payload.targeting_rules is not None:
        flag.set_targeting_rules(payload.targeting_rules.model_dump())

    db.commit()
    db.refresh(flag)
    return _to_response(flag)


@app.delete("/api/flags/{flag_name}", status_code=204)
def delete_flag(flag_name: str, db: Session = Depends(get_db)):
    flag = db.query(FeatureFlag).filter(FeatureFlag.name == flag_name).first()
    if not flag:
        raise HTTPException(status_code=404, detail="Flag not found")
    db.delete(flag)
    db.commit()
    return None


@app.get("/api/flags/{flag_name}/evaluate", response_model=EvaluateResponse)
def evaluate(flag_name: str, user_id: Optional[str] = None, environment: Optional[str] = None,
             db: Session = Depends(get_db)):
    flag = db.query(FeatureFlag).filter(FeatureFlag.name == flag_name).first()
    if not flag:
        raise HTTPException(status_code=404, detail="Flag not found")
    enabled, reason = evaluate_flag(flag, user_id, environment)
    return EvaluateResponse(
        flag_name=flag_name, user_id=user_id, environment=environment,
        enabled=enabled, reason=reason,
    )


# ---------------------------------------------------------------------------
# Web dashboard (single-page, vanilla JS talking to the JSON API above)
# ---------------------------------------------------------------------------

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Feature Flag Dashboard</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { color-scheme: light dark; }
  body { font-family: -apple-system, Segoe UI, Roboto, Arial, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; background:#f7f8fa; color:#1c1e21; }
  h1 { font-size: 1.6rem; margin-bottom: .2rem; }
  p.subtitle { color:#555; margin-top:0; }
  table { width: 100%; border-collapse: collapse; background:#fff; box-shadow: 0 1px 3px rgba(0,0,0,.1); border-radius: 8px; overflow: hidden;}
  th, td { text-align: left; padding: .7rem .8rem; border-bottom: 1px solid #eee; vertical-align: middle;}
  th { background:#f0f1f3; font-size: .85rem; text-transform: uppercase; color:#666;}
  tr:last-child td { border-bottom: none; }
  .badge { padding: .15rem .5rem; border-radius: 999px; font-size: .75rem; font-weight:600; }
  .badge.on { background:#d7f5e3; color:#137a3c; }
  .badge.off { background:#f5d7d7; color:#a11f1f; }
  .toggle-btn { cursor: pointer; border:none; padding:.35rem .7rem; border-radius:6px; font-size:.8rem; font-weight:600;}
  .toggle-btn.on { background:#137a3c; color:#fff; }
  .toggle-btn.off { background:#a11f1f; color:#fff; }
  .rollout-row { display:flex; align-items:center; gap:.5rem; }
  input[type=range] { width: 120px; }
  .pct-label { font-variant-numeric: tabular-nums; min-width: 2.4em; display:inline-block; }
  form.create-form { background:#fff; padding: 1rem; border-radius:8px; margin-bottom:1.5rem; box-shadow: 0 1px 3px rgba(0,0,0,.1);}
  form.create-form input { margin-right:.5rem; padding:.4rem; border:1px solid #ccc; border-radius:4px; }
  form.create-form button { padding:.45rem .9rem; border:none; border-radius:4px; background:#2563eb; color:#fff; cursor:pointer; font-weight:600;}
  .delete-btn { background:none; border:none; color:#a11f1f; cursor:pointer; font-size:1rem; }
  small.desc { color:#777; }
  .rules { font-size:.75rem; color:#555; }
  #status { font-size:.85rem; color:#137a3c; height:1.2em; }
</style>
</head>
<body>
<h1>Feature Flag Dashboard</h1>
<p class="subtitle">Create, toggle, and roll out flags gradually. Changes are saved via the API instantly.</p>

<form class="create-form" id="createForm">
  <input type="text" id="newName" placeholder="flag_name" required pattern="[a-zA-Z0-9_\\-]+">
  <input type="text" id="newDesc" placeholder="description (optional)">
  <button type="submit">+ Create Flag</button>
</form>
<div id="status"></div>

<table>
  <thead>
    <tr><th>Name</th><th>Status</th><th>Rollout %</th><th>Targeting</th><th></th></tr>
  </thead>
  <tbody id="flagRows"></tbody>
</table>

<script>
const API = "/api/flags";

async function fetchFlags() {
  const res = await fetch(API);
  const flags = await res.json();
  renderFlags(flags);
}

function setStatus(msg) {
  document.getElementById('status').textContent = msg;
  setTimeout(() => { document.getElementById('status').textContent = ''; }, 2500);
}

function renderFlags(flags) {
  const tbody = document.getElementById('flagRows');
  tbody.innerHTML = '';
  flags.forEach(flag => {
    const tr = document.createElement('tr');

    const rules = flag.targeting_rules || {user_ids: [], environments: []};
    const rulesText = [
      rules.environments && rules.environments.length ? 'env: ' + rules.environments.join(',') : null,
      rules.user_ids && rules.user_ids.length ? 'users: ' + rules.user_ids.join(',') : null
    ].filter(Boolean).join(' | ') || '<span class="rules">none</span>';

    tr.innerHTML = `
      <td><strong>${flag.name}</strong><br><small class="desc">${flag.description || ''}</small></td>
      <td>
        <button class="toggle-btn ${flag.enabled ? 'on' : 'off'}" data-name="${flag.name}" data-enabled="${flag.enabled}">
          ${flag.enabled ? 'ENABLED' : 'DISABLED'}
        </button>
      </td>
      <td>
        <div class="rollout-row">
          <input type="range" min="0" max="100" value="${flag.rollout_percentage}" data-name="${flag.name}" class="rollout-slider">
          <span class="pct-label">${flag.rollout_percentage}%</span>
        </div>
      </td>
      <td class="rules">${rulesText}</td>
      <td><button class="delete-btn" data-name="${flag.name}" title="Delete">&#10060;</button></td>
    `;
    tbody.appendChild(tr);
  });

  document.querySelectorAll('.toggle-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const name = btn.dataset.name;
      const newEnabled = btn.dataset.enabled !== 'true';
      await fetch(`${API}/${name}`, {
        method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({enabled: newEnabled})
      });
      setStatus(`${name} -> ${newEnabled ? 'enabled' : 'disabled'}`);
      fetchFlags();
    });
  });

  document.querySelectorAll('.rollout-slider').forEach(slider => {
    slider.addEventListener('change', async () => {
      const name = slider.dataset.name;
      const pct = parseInt(slider.value, 10);
      await fetch(`${API}/${name}`, {
        method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({rollout_percentage: pct})
      });
      setStatus(`${name} rollout -> ${pct}%`);
      fetchFlags();
    });
    slider.addEventListener('input', () => {
      slider.parentElement.querySelector('.pct-label').textContent = slider.value + '%';
    });
  });

  document.querySelectorAll('.delete-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const name = btn.dataset.name;
      if (!confirm(`Delete flag '${name}'?`)) return;
      await fetch(`${API}/${name}`, {method: 'DELETE'});
      setStatus(`${name} deleted`);
      fetchFlags();
    });
  });
}

document.getElementById('createForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const name = document.getElementById('newName').value.trim();
  const description = document.getElementById('newDesc').value.trim();
  const res = await fetch(API, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name, description, enabled: false, rollout_percentage: 0})
  });
  if (res.ok) {
    document.getElementById('newName').value = '';
    document.getElementById('newDesc').value = '';
    setStatus(`Created '${name}'`);
    fetchFlags();
  } else {
    const err = await res.json();
    setStatus('Error: ' + (err.detail || res.statusText));
  }
});

fetchFlags();
setInterval(fetchFlags, 8000);
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return HTMLResponse(content=DASHBOARD_HTML)

# --- fx3d: shared 3D/animation UI layer ---
def _fx3d_load():
    import sys, os
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        p = os.path.join(d, "_shared3d")
        if os.path.isdir(p):
            sys.path.insert(0, p)
            import fx3d
            return fx3d
        d = os.path.dirname(d)
try:
    _fx = _fx3d_load()
    _fx.install_asgi(app)
except Exception:
    pass
# --- end fx3d ---
