import { useEffect, useState } from "react";
import {
  Activity, Bot, ChevronRight, CircleCheck, FolderGit2, Gauge,
  LayoutDashboard, Moon, Plus, Radar, Settings, ShieldCheck, Sun,
} from "lucide-react";

type Health = { status: string; database: string; version: string };
type Project = { id: string; name: string; path: string; repository_url?: string | null };
type ScanReport = {
  root: string; scanned_at: string; file_count: number; directory_count: number;
  extension_counts: Record<string, number>; technologies: string[]; files: string[];
  listed_file_count: number; truncated: boolean; read_only: boolean;
};

export default function App() {
  const [theme, setTheme] = useState<"system" | "light" | "dark">("system");
  const [health, setHealth] = useState<Health | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState("");
  const [path, setPath] = useState("");
  const [error, setError] = useState("");
  const [scanReport, setScanReport] = useState<ScanReport | null>(null);
  const [scanningId, setScanningId] = useState<string | null>(null);
  const [scanError, setScanError] = useState("");

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  async function refresh() {
    try {
      const [h, p] = await Promise.all([
        fetch("/api/health").then((r) => r.json()),
        fetch("/api/projects").then((r) => r.json()),
      ]);
      setHealth(h);
      setProjects(p);
    } catch {
      setHealth(null);
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function scanProject(project: Project) {
    setScanningId(project.id);
    setScanError("");
    setScanReport(null);
    try {
      const response = await fetch(`/api/projects/${project.id}/scan`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "L'analyse a échoué.");
      setScanReport(data as ScanReport);
    } catch (e) {
      setScanError(e instanceof Error ? e.message : "Erreur inconnue pendant l'analyse.");
    } finally {
      setScanningId(null);
    }
  }

  async function addProject(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const response = await fetch("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, path }),
      });
      if (!response.ok) throw new Error("Impossible d'ajouter ce projet.");
      setName("");
      setPath("");
      setShowAdd(false);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur inconnue");
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark"><ShieldCheck size={22} /></div><div><strong>Sentinel</strong><small>PROJECT GUARDIAN</small></div></div>
        <div className="workspace-label">ESPACE DE TRAVAIL</div>
        <nav>
          <a className="nav-item active"><LayoutDashboard size={18} /> Vue d'ensemble</a>
          <a className="nav-item"><FolderGit2 size={18} /> Projets <span className="nav-count">{projects.length}</span></a>
          <a className="nav-item"><Radar size={18} /> Surveillance</a>
          <a className="nav-item"><Activity size={18} /> Activité</a>
          <a className="nav-item"><Bot size={18} /> Agent IA</a>
        </nav>
        <div className="sidebar-bottom">
          <a className="nav-item"><Settings size={18} /> Paramètres</a>
          <div className="local-card"><span className="status-dot" /> <div><strong>Instance locale</strong><small>Vos données restent ici</small></div></div>
          <small className="version">SENTINEL v0.1.0 · PHASE 1</small>
        </div>
      </aside>

      <main className="main">
        <header className="topbar"><div><span className="breadcrumb">Espace de travail</span><ChevronRight size={14}/><strong>Vue d'ensemble</strong></div><div className="top-actions"><span className={`connection ${health ? "online" : "offline"}`}><i />{health ? "API connectée" : "API hors ligne"}</span><button className="icon-button" title="Changer le thème" onClick={() => setTheme(theme === "dark" ? "light" : theme === "light" ? "system" : "dark")}>{theme === "light" ? <Sun size={17}/> : <Moon size={17}/>}</button></div></header>

        <section className="page-heading"><div><div className="eyebrow">CENTRE DE CONTRÔLE</div><h1>Vue d'ensemble</h1><p>Surveillez et maintenez vos projets depuis un seul endroit.</p></div><button className="primary-button" onClick={() => setShowAdd(true)}><Plus size={17}/> Ajouter un projet</button></section>

        <section className="stats-grid">
          <article className="stat-card"><div className="stat-icon purple"><FolderGit2 size={19}/></div><span>Projets enregistrés</span><strong>{projects.length}</strong><small>Dans cette instance</small></article>
          <article className="stat-card"><div className="stat-icon green"><CircleCheck size={19}/></div><span>Services opérationnels</span><strong>—</strong><small>Surveillance à venir</small></article>
          <article className="stat-card"><div className="stat-icon amber"><Radar size={19}/></div><span>Anomalies détectées</span><strong>—</strong><small>Module non activé</small></article>
          <article className="stat-card"><div className="stat-icon blue"><Gauge size={19}/></div><span>État du moteur</span><strong className="engine-state">{health ? "Prêt" : "Arrêté"}</strong><small>{health ? `API v${health.version}` : "Démarrez le backend"}</small></article>
        </section>

        <section className="content-grid">
          <article className="panel projects-panel"><div className="panel-heading"><div><h2>Mes projets</h2><p>Projets enregistrés dans Sentinel</p></div><button className="text-button" onClick={() => setShowAdd(true)}>Ajouter <Plus size={15}/></button></div>
            {projects.length === 0 ? <div className="empty-state"><div className="empty-icon"><FolderGit2 size={25}/></div><strong>Pas encore de projet</strong><p>Ajoutez un dépôt ou un dossier local pour commencer.</p><button className="secondary-button" onClick={() => setShowAdd(true)}><Plus size={16}/> Ajouter mon premier projet</button></div> :
              <div className="project-list">{projects.map((p) => <div className="project-row" key={p.id}><div className="project-avatar"><FolderGit2 size={18}/></div><div className="project-info"><strong>{p.name}</strong><small>{p.path}</small></div><button className="secondary-button scan-button" onClick={() => void scanProject(p)} disabled={scanningId !== null}>{scanningId === p.id ? "Analyse…" : "Analyser"}</button><span className="pill neutral">Enregistré</span></div>)}</div>}
          </article>
          <article className="panel status-panel"><div className="panel-heading"><div><h2>État du système</h2><p>Composants de base</p></div></div><div className="system-row"><span><span className={`mini-dot ${health ? "ok" : "bad"}`}/> API Sentinel</span><strong>{health ? "Connectée" : "Indisponible"}</strong></div><div className="system-row"><span><span className={`mini-dot ${health?.database === "ok" ? "ok" : "bad"}`}/> Base SQLite</span><strong>{health?.database === "ok" ? "Opérationnelle" : "Inconnue"}</strong></div><div className="system-row"><span><span className="mini-dot muted"/> Moteur de surveillance</span><strong className="muted-text">À venir</strong></div><div className="system-row"><span><span className="mini-dot muted"/> Agent IA</span><strong className="muted-text">À venir</strong></div><div className="notice"><ShieldCheck size={17}/><span>Les fonctions d'exécution autonome ne sont pas encore activées.</span></div></article>
        </section>
        {(scanReport || scanError) && <section className="panel scan-panel">
          <div className="panel-heading"><div><h2>Rapport d'analyse</h2><p>{scanReport ? scanReport.root : "Analyse impossible"}</p></div><span className="pill neutral">Lecture seule</span></div>
          {scanError ? <p className="form-error">{scanError}</p> : scanReport && <>
            <div className="scan-summary"><div><strong>{scanReport.file_count}</strong><small>Fichiers inspectés</small></div><div><strong>{scanReport.directory_count}</strong><small>Dossiers parcourus</small></div><div><strong>{scanReport.technologies.length}</strong><small>Technologies repérées</small></div></div>
            <h3>Technologies détectées</h3><div className="tag-list">{scanReport.technologies.length ? scanReport.technologies.map((tech) => <span className="pill neutral" key={tech}>{tech}</span>) : <span className="muted-text">Aucune technologie reconnue automatiquement.</span>}</div>
            <h3>Extensions principales</h3><div className="tag-list">{Object.entries(scanReport.extension_counts).map(([ext, count]) => <span className="pill neutral" key={ext}>{ext} · {count}</span>)}</div>
            <h3>Fichiers (aperçu)</h3><ul className="file-preview">{scanReport.files.slice(0, 40).map((file) => <li key={file}>{file}</li>)}</ul>
            {scanReport.truncated && <p className="muted-text">Aperçu limité : certains fichiers ne sont pas affichés.</p>}
            <small className="muted-text">Analyse structurelle uniquement : Sentinel n'a modifié aucun fichier et n'a pas lu le contenu des fichiers source.</small>
          </>}
        </section>}
        <footer>Sentinel est distribué sous licence CC BY-NC-SA 4.0. <span>Phase 1 · Fondations</span></footer>
      </main>

      {showAdd && <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) setShowAdd(false); }}><form className="modal" onSubmit={addProject}><div className="modal-title"><div><h2>Ajouter un projet</h2><p>Enregistrez un dossier local à surveiller plus tard.</p></div><button type="button" className="icon-button" onClick={() => setShowAdd(false)}>×</button></div><label>Nom du projet<input value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex. ALPÉLYS" required maxLength={120}/></label><label>Chemin local<input value={path} onChange={(e) => setPath(e.target.value)} placeholder="Ex. D:\Projets\ALPELYS" required/></label>{error && <p className="form-error">{error}</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setShowAdd(false)}>Annuler</button><button className="primary-button" type="submit">Enregistrer le projet</button></div></form></div>}
    </div>
  );
}
