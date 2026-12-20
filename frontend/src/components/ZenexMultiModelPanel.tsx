import { useCallback, useEffect, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { authHeaders } from '../lib/api';

type CatalogModel = {
  id: string;
  display_name: string;
  license: string;
  disk_mb: number;
  ram_mb: number;
  roles: string[];
  installed: boolean;
  fit: { compatible: boolean; license_ok: boolean; reasons: string[]; hw_tier: string };
};

type OrchState = {
  orchestrator: {
    active_model: string;
    active_role: string;
    active_task_id: string;
    switch_count: number;
    failures: { model_id: string; error: string; ts: number }[];
    history: { event: string; from?: string | null; to: string; role: string; ts: number }[];
  };
  memory: {
    total_process_rss_mb: number;
    budget_mb: number;
    status: string;
  };
};

type TaskMemory = {
  task_id: string;
  original_goal: string;
  active_model: string;
  active_role: string;
  progress_pct: number;
  handoffs: { from_model: string; to_model: string; to_role: string; reason: string; ts: number }[];
};

type HardwareInfo = {
  hardware: {
    tier: string;
    architecture: string;
    ram_total_mb: number;
    disk_free_gb: number;
    acceleration: string[];
  };
};

/**
 * Collapsible Hugging Face multi-model & shared-memory panel styled strictly
 * with existing OpenUltron HUD classes so the original design stays intact.
 */
export function ZenexMultiModelPanel() {
  const [folded, setFolded] = useState(true);
  const [catalog, setCatalog] = useState<CatalogModel[]>([]);
  const [orch, setOrch] = useState<OrchState | null>(null);
  const [tasks, setTasks] = useState<TaskMemory[]>([]);
  const [hw, setHw] = useState<HardwareInfo | null>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try {
      const headers = authHeaders();
      const [cRes, oRes, mRes, hRes] = await Promise.all([
        fetch('/v1/zenex/hf/catalog', { headers }),
        fetch('/v1/zenex/orchestrator/state', { headers }),
        fetch('/v1/zenex/memory', { headers }),
        fetch('/v1/zenex/hardware', { headers }),
      ]);
      if (cRes.ok) setCatalog(await cRes.json());
      if (oRes.ok) setOrch(await oRes.json());
      if (mRes.ok) setTasks(await mRes.json());
      if (hRes.ok) setHw(await hRes.json());
      setError('');
    } catch {
      setError('Multi-Modell-API nicht erreichbar');
    }
  }, []);

  useEffect(() => {
    if (folded) return;
    void refresh();
    const id = window.setInterval(() => void refresh(), 5000);
    return () => clearInterval(id);
  }, [folded, refresh]);

  const downloadModel = async (modelId: string) => {
    setBusy(modelId);
    setError('');
    try {
      const r = await fetch('/v1/zenex/hf/download', {
        method: 'POST',
        headers: { ...authHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_id: modelId, background: true }),
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({ detail: 'Download fehlgeschlagen' }));
        setError(d.detail || 'Download fehlgeschlagen');
      }
      await refresh();
    } finally {
      setBusy('');
    }
  };

  const activeTask = tasks[0];
  const installedCount = catalog.filter((m) => m.installed).length;
  const activeModel = orch?.orchestrator.active_model || 'auto';

  return (
    <aside className={`jv-panel jv-zenex ${folded ? 'jv-folded' : ''}`} aria-label="Multi-Modell-System">
      <button className="jv-fold" onClick={() => setFolded((v) => !v)} aria-expanded={!folded}>
        <h2>Models</h2>
        <span className="jv-sum">{installedCount} inst · {activeModel.split('/').pop()}</span>
        <ChevronDown className="jv-chev" size={16} aria-hidden />
      </button>
      <div className="jv-body" inert={folded}>
        <div>
          {error && <p className="jv-hint" role="alert">{error}</p>}
          {hw && (
            <p className="jv-hint">
              {hw.hardware.architecture} · {(hw.hardware.ram_total_mb / 1024).toFixed(1)} GB RAM · Stufe <b>{hw.hardware.tier}</b> · {hw.hardware.disk_free_gb.toFixed(1)} GB frei
            </p>
          )}
          <dl>
            <dt>Aktiv</dt>
            <dd>{activeModel}{orch?.orchestrator.active_role ? ` (${orch.orchestrator.active_role})` : ''}</dd>
            <dt>Wechsel</dt>
            <dd>{orch?.orchestrator.switch_count ?? 0}</dd>
            <dt>ZENEX RAM</dt>
            <dd>{orch ? `${orch.memory.total_process_rss_mb.toFixed(0)} / ${orch.memory.budget_mb} MB` : '–'}</dd>
            {activeTask && (
              <>
                <dt>Aufgabe</dt>
                <dd>{activeTask.progress_pct}% · {activeTask.original_goal.slice(0, 32)}</dd>
              </>
            )}
          </dl>

          {activeTask?.handoffs?.length ? (
            <ol className="jv-feed">
              {activeTask.handoffs.slice(-3).reverse().map((h, i) => (
                <li key={i}>
                  <b>{h.from_model} → {h.to_model}</b>
                  <span>{h.to_role}: {h.reason}</span>
                </li>
              ))}
            </ol>
          ) : null}

          {orch?.orchestrator.failures?.length ? (
            <p className="jv-hint">
              Letzter Fehler: {orch.orchestrator.failures[orch.orchestrator.failures.length - 1].model_id} — {orch.orchestrator.failures[orch.orchestrator.failures.length - 1].error.slice(0, 80)}
            </p>
          ) : null}

          <ol className="jv-feed">
            {catalog.map((m) => (
              <li key={m.id}>
                <b>{m.display_name}</b>
                <span>
                  {m.license} · {(m.disk_mb / 1024).toFixed(1)} GB · ~{(m.ram_mb / 1024).toFixed(1)} GB RAM
                  {m.installed ? ' · installiert' : !m.fit.compatible ? ' · zu groß/ungeeignet' : ''}
                </span>
                {!m.installed && m.fit.compatible && (
                  <button
                    type="button"
                    className="jv-reset"
                    disabled={busy === m.id}
                    onClick={() => void downloadModel(m.id)}
                  >
                    {busy === m.id ? 'Starte…' : 'Laden (HF)'}
                  </button>
                )}
              </li>
            ))}
          </ol>
        </div>
      </div>
    </aside>
  );
}
